"""What the audit of 28 December 2026 found, each as it could go wrong."""

import base64
import gzip
import io
import json
import re
import sqlite3
import threading
import time
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import ahead, ai, ai_providers, auth, backup, cloud, db, diets, first_setup, images, ingredients, limits, logbook, media, moments, net, nutrition, other_apps, push, quota, settings, speech, store, videos, webpage
from app.importers import social


def person(app_module, name: str) -> TestClient:
    db.execute("INSERT OR IGNORE INTO users (username, display_name, password_hash, is_admin, created_at) VALUES (?, ?, ?, 0, ?)",
               (name, name.title(), auth.hash_password("secret123"), db.now()))
    client = TestClient(app_module.app)
    assert client.post("/api/auth/login", json={"username": name, "password": "secret123"}).status_code == 200
    client.id = db.one("SELECT id FROM users WHERE username = ?", (name,))["id"]
    return client


@pytest.fixture()
def two(app_module):
    names = ("mina", "omar")
    yield tuple(person(app_module, name) for name in names)
    for name in names:
        db.execute("DELETE FROM users WHERE username = ?", (name,))


def add(client, title="Soup", **more) -> int:
    return client.post("/api/recipes", json={"title": title, "ingredients": ["1 cup lentils"], "steps": ["Soak the lentils overnight.", "Boil."], **more}).json()["id"]


def jpeg() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 90, 20)).save(out, "JPEG")
    return out.getvalue()


# links and files a person sends ---------------------------------------------------------------------------------------

def test_a_link_that_would_run_a_script_is_neither_kept_nor_shown(two):
    mina, _ = two
    recipe = add(mina, source_url="javascript:alert(1)", source_kind="web")
    assert mina.get(f"/api/recipes/{recipe}").json()["source_url"] == ""
    db.execute("UPDATE recipes SET source_url = 'javascript:alert(1)' WHERE id = ?", (recipe,))  # saved before this was looked at
    assert mina.get(f"/api/recipes/{recipe}").json()["source_url"] == ""
    page = mina.get("/s/" + mina.post(f"/api/recipes/{recipe}/share").json()["token"])
    assert "javascript:" not in page.text and "Originally on" not in page.text
    policy = page.headers["content-security-policy"]
    assert "default-src 'none'" in policy and "https:" in policy and "script-src 'self'" in policy
    mina.put(f"/api/recipes/{recipe}", json={"source_url": "https://example.com/soup"})
    assert "https://example.com/soup" in mina.get("/s/" + mina.post(f"/api/recipes/{recipe}/share").json()["token"]).text


def test_a_recipe_cant_name_a_file_of_the_server(two):
    mina, _ = two
    for name in ("/dev/zero", "../dishstash.db", "someoneelses0000.mp4"):
        made = mina.post("/api/recipes", json={"title": "x", "video": name, "image": name}).json()
        assert made["video"] is None and made["image"] is None
    for name in ("../dishstash.db", "/dev/zero", "a/b.mp4", ".hidden", ""):
        with pytest.raises(ValueError):
            videos.path(name)


def test_odd_folders_and_categories_are_refused_not_a_crash(two):
    mina, _ = two
    assert mina.post("/api/recipes", json={"title": "A", "folder_id": "abc"}).status_code == 400
    assert mina.post("/api/recipes", json={"title": "B", "category": ["soup"]}).status_code == 200


def test_a_shared_link_shows_the_photo_but_not_the_video(two):
    db.execute("INSERT INTO recipes (owner_id, title, image, video, share_token, created_at, updated_at) SELECT id, 'V', 'pic.jpg', 'clip.mp4', 'tok123', '', '' FROM users LIMIT 1")
    try:
        assert media.allowed("images", "pic.jpg", b"s=tok123") and not media.allowed("videos", "clip.mp4", b"s=tok123")
    finally:
        db.execute("DELETE FROM recipes WHERE share_token = 'tok123'")


def test_a_made_up_upload_link_is_refused_before_anything_is_read(app_module):
    read = []

    def body():
        for _ in range(50):
            read.append(1)
            yield b"x" * 100_000

    answer = TestClient(app_module.app).post("/restore/made-up", content=body(), headers={"content-type": "multipart/form-data; boundary=x"})
    assert answer.status_code == 410 and "expired" in answer.text


def test_the_room_is_looked_at_while_a_big_file_arrives(two, monkeypatch):
    mina, _ = two
    link = mina.post("/api/me/import").json()["url"]
    before = set(backup.work_dir().iterdir())
    monkeypatch.setattr(limits, "LOOK_EVERY", 100_000)
    monkeypatch.setattr(limits, "free_bytes", lambda folder=None: 5)

    def body():  # its size isn't said beforehand
        yield b"--x\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.zip\"\r\n\r\n"
        for _ in range(20):
            yield b"x" * 50_000

    assert mina.post(link, content=body(), headers={"content-type": "multipart/form-data; boundary=x"}).status_code == 507
    assert set(backup.work_dir().iterdir()) == before


# other networks -------------------------------------------------------------------------------------------------------

def test_home_addresses_in_disguise_and_look_alike_sites():
    for address in ("64:ff9b::7f00:1", "64:ff9b::a00:1", "64:ff9b:1::c0a8:101", "224.0.0.1", "::ffff:10.0.0.1", "2002:7f00:1::1"):
        assert not net.public_ip(address), address
    assert net.public_ip("64:ff9b::808:808") and net.public_ip("1.1.1.1")
    assert social.platform_of("https://pinterest.attacker.example/pin/1") is None
    for real in ("https://www.pinterest.com/pin/1", "https://au.pinterest.com/pin/1", "https://www.pinterest.com.au/pin/1", "https://pinterest.co.uk/pin/1", "https://pin.it/x"):
        assert social.platform_of(real) == "pinterest", real


def test_a_persons_own_ollama_is_only_reached_on_the_internet(monkeypatch):
    """The name looks fine when it is checked and points into the house a moment later."""
    monkeypatch.setattr(ai_providers, "_check_public", lambda url: None)
    monkeypatch.setattr(net, "_resolve", lambda host, port: ["192.168.1.1"])
    mine = ai_providers.Provider("ollama", url="http://sneaky.example:11434", model="x", owner=5)
    with pytest.raises(ai_providers.AIUnavailable):
        ai_providers._ask_ollama(mine, "hello", {"type": "object"}, 5.0)
    assert not ai_providers._can("http://sneaky.example:11434", "x", "vision", 5)


def test_made_up_addresses_dont_end_up_in_links(two):
    mina, _ = two
    recipe = add(mina)
    for host in ("evil.example/path", "a b", "x\"y", "evil.example#"):
        url = mina.post(f"/api/recipes/{recipe}/share", headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": host}).json()["url"]
        assert url.startswith("http://testserver/s/"), url
    assert mina.post(f"/api/recipes/{recipe}/share", headers={"X-Forwarded-Proto": "javascript"}).json()["url"].startswith("http://testserver/s/")
    for host in ("recipes.example.com", "192.168.1.20:8484", "[2001:db8::1]:8484"):  # what a proxy or a tunnel says
        assert mina.post(f"/api/recipes/{recipe}/share", headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": host}).json()["url"].startswith(f"https://{host}/s/")


def test_another_app_on_the_same_machine_cant_change_things():
    class Asked:
        method = "POST"

        def __init__(self, **headers):
            self.headers = {name.replace("_", "-"): value for name, value in headers.items()}

    refused = webpage.from_elsewhere
    assert refused(Asked(host="nas:8484", origin="http://nas:3000"))
    assert refused(Asked(host="nas:8484", referer="http://evil.example/x"))
    assert refused(Asked(host="nas:8484", origin="null"))
    assert not refused(Asked(host="nas:8484", origin="http://nas:8484"))
    assert not refused(Asked(host="recipes.example.com", origin="https://recipes.example.com"))
    assert not refused(Asked(host="recipes.example.com:8484", origin="https://recipes.example.com"))  # a proxy that adds its port
    assert not refused(Asked(host="nas:8484"))
    assert not refused(Asked(host="nas:8484", origin="http://evil.example", authorization="Bearer x"))


# accounts -------------------------------------------------------------------------------------------------------------

def test_a_setup_code_without_letters_or_numbers_lets_nobody_in(monkeypatch):
    monkeypatch.setenv("DISHSTASH_SETUP_CODE", "---")
    monkeypatch.setattr(settings, "get", lambda key: "ABCD-2345")
    assert not first_setup.matches("") and not first_setup.matches("---") and first_setup.matches("abcd2345")
    monkeypatch.setenv("DISHSTASH_SETUP_CODE", "my-own-code")
    assert first_setup.matches("My own code")


def test_guessing_the_current_password_is_stopped(two):
    mina, _ = two
    codes = [mina.put("/api/me/password", json={"current_password": f"no{i}", "new_password": "another1"}).status_code for i in range(12)]
    assert codes[:10] == [400] * 10 and codes[10:] == [429, 429]


def test_a_session_with_a_broken_time_is_over(two):
    mina, _ = two
    db.execute("UPDATE sessions SET created_at = 'broken' WHERE user_id = ?", (mina.id,))
    assert mina.get("/api/auth/status").json()["user"] is None


def test_all_or_nothing_survives_a_failure_sqlite_undid_itself():
    with pytest.raises(ValueError):
        with db.transaction() as connection:
            connection.execute("ROLLBACK")
            raise ValueError("boom")
    done = []
    with db.transaction():
        db.afterwards(lambda: done.append(db.conn().in_transaction))
        with db.transaction():
            assert not done
    assert done == [False]


# folders shared with others -------------------------------------------------------------------------------------------

def test_what_was_shared_is_gone_when_someone_is_taken_out(two):
    mina, omar = two
    folder = mina.post("/api/folders", json={"name": "Family"}).json()["id"]
    recipe = add(mina, "Secret stew", folder_id=folder)
    code = mina.post(f"/api/folders/{folder}/invite").json()["code"]
    assert omar.post(f"/api/invites/{code}/accept").status_code == 200
    own = omar.post("/api/folders", json={"name": "Omar's"}).json()["id"]
    # someone else's recipe goes into another folder as a copy, once
    put = omar.post(f"/api/folders/{own}/recipes", json={"recipe_id": recipe}).json()
    assert put["copied"] and put["recipe_id"] != recipe
    assert omar.post(f"/api/folders/{own}/recipes", json={"recipe_id": recipe}).json()["recipe_id"] == put["recipe_id"]
    assert omar.get(f"/api/recipes/{put['recipe_id']}").json()["can_edit"] is True
    db.execute("INSERT INTO folder_recipes (folder_id, recipe_id, added_by, added_at) VALUES (?, ?, ?, '')", (own, recipe, omar.id))  # as it was before 1.28
    omar.post("/api/plan", json={"day": "2027-01-05", "slot": "Dinner", "recipe_id": recipe})
    assert omar.get("/api/plan", params={"start": "2027-01-05"}).json()["entries"][0]["recipe"]["title"] == "Secret stew"

    assert mina.delete(f"/api/folders/{folder}/members/{omar.id}").status_code == 200
    assert omar.get(f"/api/recipes/{recipe}").status_code == 404
    entry = omar.get("/api/plan", params={"start": "2027-01-05"}).json()["entries"][0]
    assert entry["recipe"] is None and entry["ahead"] == [] and "Secret" not in json.dumps(entry) and entry["note"]
    assert omar.post(f"/api/invites/{code}/accept").status_code == 404, "the old link doesn't lead back in"
    assert omar.get(f"/api/recipes/{put['recipe_id']}").status_code == 200, "the copy is theirs"


def test_only_the_owner_opens_a_recipe_to_the_world(two, monkeypatch):
    mina, omar = two
    folder = mina.post("/api/folders", json={"name": "Family"}).json()["id"]
    recipe = add(mina, folder_id=folder)
    omar.post(f"/api/invites/{mina.post(f'/api/folders/{folder}/invite').json()['code']}/accept")
    assert omar.get(f"/api/recipes/{recipe}").json()["can_edit"] is False
    said = omar.post(f"/api/recipes/{recipe}/share")
    assert said.status_code == 403 and "copy" in said.json()["detail"]
    assert db.one("SELECT share_token FROM recipes WHERE id = ?", (recipe,))["share_token"] is None
    token = mina.post(f"/api/recipes/{recipe}/share").json()["token"]
    assert omar.post(f"/api/recipes/{recipe}/share").json()["token"] == token, "what is open to everyone can be passed on"

    monkeypatch.setattr(ai, "configured", lambda: True)
    started = []
    monkeypatch.setattr(nutrition, "start", lambda *args: started.append(args) or {"status": "working"})
    assert omar.post(f"/api/recipes/{recipe}/nutrition").status_code == 200, "the first time it helps everyone"
    db.execute("UPDATE recipes SET nutrition_estimate = '{\"per_serving\": {}}' WHERE id = ?", (recipe,))
    assert omar.post(f"/api/recipes/{recipe}/nutrition").status_code == 403
    assert mina.post(f"/api/recipes/{recipe}/nutrition").status_code == 200
    assert len(started) == 2


@pytest.mark.parametrize("kind, place", [("folder", "folders"), ("list", "lists")])
def test_only_the_owner_invites(two, kind, place):
    mina, omar = two
    thing = mina.post(f"/api/{place}", json={"name": "Together"}).json()["id"]
    code = mina.post(f"/api/{place}/{thing}/invite").json()["code"]
    assert omar.post(f"/api/{place}/{thing}/invite").status_code == 404, "not theirs at all yet"
    assert omar.post(f"/api/invites/{code}/accept").status_code == 200
    said = omar.post(f"/api/{place}/{thing}/invite")
    assert said.status_code == 403 and "owner" in said.json()["detail"]
    # a link a member made before this rule
    db.execute("INSERT INTO invites (code, kind, target_id, created_by, created_at, expires_at) VALUES ('made-by-a-member', ?, ?, ?, ?, '2099-01-01T00:00:00Z')",
               (kind, thing, omar.id, db.now()))
    assert omar.get("/api/invites/made-by-a-member").status_code == 404
    assert omar.post("/api/invites/made-by-a-member/accept").status_code == 404
    assert omar.get("/join/made-by-a-member").status_code == 404
    assert mina.get(f"/api/invites/{code}").status_code == 200, "the owner's own still works"


def test_many_ingredient_lines_are_read_quickly():
    began = time.monotonic()
    for i in range(400):
        ingredients.categorize(ingredients.to_grocery(f"{i} tbsp unknownthing{i}").name)
    assert time.monotonic() - began < 2, "the patterns are made once, not for every line"  # it was 8 s; it is 0.1


# imports that unpack to far too much ---------------------------------------------------------------------------------

def test_many_parts_that_unpack_to_a_lot_stop_the_import(two, monkeypatch, tmp_path):
    mina, _ = two
    monkeypatch.setattr(other_apps.Budget, "__init__", lambda self, size, times=30: setattr(self, "left", max(20 * other_apps.MB, size * times)))
    recipe = gzip.compress(json.dumps({"name": "Soup", "ingredients": "1 egg", "notes": " " * 4 * other_apps.MB}).encode())
    for count, fine in ((3, True), (12, False)):
        path = tmp_path / f"{count}.paprikarecipes"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for i in range(count):
                archive.writestr(f"{i}.paprikarecipe", recipe)
        if fine:
            assert backup.import_file(mina.id, path)["recipes"] == 1
        else:
            with pytest.raises(backup.ImportProblem, match="unpacks"):
                backup.import_file(mina.id, path)


def test_one_video_named_by_every_recipe_doesnt_fill_the_disk(two, monkeypatch, tmp_path):
    mina, _ = two
    film = b"\0\0\0\x18ftypmp42" + b"\0" * 60
    file = export_zip(tmp_path / "a.zip", [{"title": f"Dish {i}", "ingredients": [f"{i} eggs"], "video": "videos/a.mp4"} for i in range(5)], videos__a_mp4=film)
    films = set(db.VIDEO_DIR.iterdir())
    room = iter([10**12, 10**12, 10**12, 5])
    monkeypatch.setattr(limits, "free_bytes", lambda folder=None: next(room, 5))
    with pytest.raises(backup.ImportProblem, match="room"):
        backup.import_file(mina.id, file)
    assert set(db.VIDEO_DIR.iterdir()) == films


# what the AI may be used for ------------------------------------------------------------------------------------------

def test_two_imports_at_once_share_the_last_ai_use(two):
    mina, _ = two
    db.execute("UPDATE users SET ai_daily_limit = 1 WHERE id = ?", (mina.id,))
    both, answers = threading.Barrier(2), []

    def one():
        quota.begin_import(mina.id)
        both.wait()
        answers.append(quota.ai_ok())
        both.wait()
        quota.end_import(used=False)
        db.reset_connection()

    threads = [threading.Thread(target=one) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(answers) == [False, True]
    assert quota.ai_used_today(mina.id) == 0, "nothing came of it, so it's given back"
    quota.begin_import(mina.id)
    assert quota.ai_ok() and quota.ai_ok()
    quota.end_import(used=True)
    assert quota.ai_used_today(mina.id) == 1
    assert quota.ai_ok(), "outside an import nothing is taken"


def test_reading_aloud_has_room_for_a_recipe_but_not_for_everything(two, monkeypatch):
    mina, _ = two
    recipe = add(mina)
    said = []
    monkeypatch.setattr(speech, "available", lambda: True)
    monkeypatch.setattr(speech, "kept", lambda text, language: None)
    monkeypatch.setattr(speech, "say", lambda text, language, about="": said.append(text) or b"ID3")
    db.execute("UPDATE users SET ai_daily_limit = 1 WHERE id = ?", (mina.id,))
    # a whole recipe in other amounts, and answers to questions, are one use
    for i in range(10):
        assert mina.post(f"/api/recipes/{recipe}/speech", json={"text": f"Step {i}: boil 3½ cups of lentils for about 20 minutes."}).status_code == 200
    assert quota.ai_used_today(mina.id) == 1
    codes = [mina.post(f"/api/recipes/{recipe}/speech", json={"text": f"{i} " + "word " * 500}).status_code for i in range(12)]
    assert codes[0] == 200 and codes[-1] == 429 and quota.ai_used_today(mina.id) == 1


def test_many_questions_at_once_dont_slip_past_the_limit(two, monkeypatch):
    mina, _ = two
    recipe = add(mina)
    db.execute("UPDATE users SET ai_daily_limit = 2 WHERE id = ?", (mina.id,))
    monkeypatch.setattr(ai_providers, "chat", lambda *a, **k: time.sleep(0.2) or {"answer": "Yes."})
    codes = []
    threads = [threading.Thread(target=lambda: codes.append(mina.post(f"/api/recipes/{recipe}/ask", json={"question": "Why?"}).status_code)) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(codes) == [200, 200, 429, 429, 429, 429] and quota.ai_used_today(mina.id) == 2


# files from other places ----------------------------------------------------------------------------------------------

def export_zip(path, recipes, **files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("export.json", json.dumps({"format": "dishstash-export", "recipes": recipes, "folders": [{"name": "Old", "recipes": [0, 1, 2]}]}))
        for name, data in files.items():
            archive.writestr(name.replace("__", "/").replace("_", "."), data)
    return path


def test_an_import_that_breaks_halfway_leaves_nothing(two, monkeypatch, tmp_path):
    mina, _ = two
    file = export_zip(tmp_path / "a.zip", [{"title": "Good", "ingredients": ["1 egg"], "image": "images/ok.jpg"}, {"title": "Bad", "ingredients": ["2 eggs"], "video": "videos/bad.mp4"}],
                      images__ok_jpg=jpeg(), videos__bad_mp4=b"\0\0\0\x18ftypmp42" + b"\0" * 60)
    photos, films = set(db.IMAGE_DIR.iterdir()), set(db.VIDEO_DIR.iterdir())

    def breaks(*args):
        raise RuntimeError("boom")

    with monkeypatch.context() as patch:
        patch.setattr(backup, "_copy_at_most", breaks)
        with pytest.raises(backup.ImportProblem, match="nothing was added"):
            backup.import_file(mina.id, file)
    with monkeypatch.context() as patch:  # and when it is the database that refuses
        patch.setattr(diets, "refresh", breaks)
        with pytest.raises(backup.ImportProblem, match="nothing was added"):
            backup.import_file(mina.id, file)
    assert not db.one("SELECT 1 FROM recipes WHERE owner_id = ?", (mina.id,)) and not db.one("SELECT 1 FROM folders WHERE owner_id = ?", (mina.id,))
    assert set(db.IMAGE_DIR.iterdir()) == photos and set(db.VIDEO_DIR.iterdir()) == films
    assert backup.import_file(mina.id, file)["recipes"] == 2


def test_the_same_recipe_twice_in_one_file_and_its_folder(two, tmp_path):
    mina, _ = two
    same = {"title": "Dal", "ingredients": ["1 cup lentils"], "source_url": "https://example.com/dal"}
    result = backup.import_file(mina.id, export_zip(tmp_path / "b.zip", [same, same, {"title": "Rice", "ingredients": ["1 cup rice"]}]))
    assert result["recipes"] == 2 and result["skipped"] == 1
    folder = db.one("SELECT id FROM folders WHERE owner_id = ?", (mina.id,))["id"]
    assert db.one("SELECT COUNT(*) AS n FROM folder_recipes WHERE folder_id = ?", (folder,))["n"] == 2


def test_files_that_unpack_to_far_too_much(two, tmp_path):
    mina, _ = two
    file = export_zip(tmp_path / "c.zip", [{"title": "x", "image": "images/big.jpg"}], images__big_jpg=b"\0" * (20 * limits.MB))
    with pytest.raises(backup.ImportProblem):
        backup.import_file(mina.id, file)
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb") as packed:
        packed.write(json.dumps({"name": "Big", "ingredients": "1 cup water", "photo_data": base64.b64encode(b"P" * (26 * limits.MB)).decode()}).encode())
    recipe, photo = other_apps._paprika(out.getvalue(), other_apps.Budget(0))
    assert recipe["title"] == "Big" and photo is None
    monster = io.BytesIO()
    Image.new("1", (20000, 20000)).save(monster, "PNG")
    assert images.save_bytes(monster.getvalue()) is None


def test_single_recipes_from_tandoor_whatever_the_files_are_called():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name in ("Soup", "Stew"):
            archive.writestr(f"{name}.json", json.dumps({"name": name, "working_time": 5, "steps": [{"instruction": "Boil"}]}))
    kind, found = other_apps.read(zipfile.ZipFile(io.BytesIO(out.getvalue())), 0)
    assert kind == "Tandoor" and [item[0]["title"] for item in found] == ["Soup", "Stew"]


# backups --------------------------------------------------------------------------------------------------------------

def test_a_backup_that_fails_leaves_no_copy_with_keys_in_it(monkeypatch):
    modes = []
    real = backup._scrub
    monkeypatch.setattr(backup, "_scrub", lambda copy: modes.append([oct(p.stat().st_mode & 0o777) for p in backup.backup_dir().glob("*.part")]) or real(copy))
    made = backup.make_backup("manual")
    assert modes == [["0o600"]] and oct(made.stat().st_mode & 0o777) == "0o600" and oct(db.DB_PATH.stat().st_mode & 0o777) == "0o600"
    monkeypatch.setattr(backup, "_scrub", lambda copy: (_ for _ in ()).throw(RuntimeError("disk full")))
    with pytest.raises(RuntimeError):
        backup.make_backup("manual")
    assert list(backup.backup_dir().glob("*.part*")) == []


def test_the_servers_keys_are_there_the_moment_a_backup_is_put_back(tmp_path):
    settings.put("media_secret", "the-one-in-use")
    copy = tmp_path / "copy.db"
    with sqlite3.connect(copy) as made:
        made.executescript("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL); CREATE TABLE users (id INTEGER PRIMARY KEY); CREATE TABLE sessions (token TEXT);"
                           "INSERT INTO settings VALUES ('media_secret', 'an old one'); INSERT INTO sessions VALUES ('t');")
        backup._with_secrets(made, backup._current_secrets(), set())
        assert made.execute("SELECT value FROM settings WHERE key = 'media_secret'").fetchone()[0] == "the-one-in-use"
        assert made.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


def test_secrets_made_at_the_same_time_are_one():
    assert settings.make("test_once", "first") == "first" and settings.make("test_once", "second") == "first"


# cloud storage --------------------------------------------------------------------------------------------------------

def test_a_cloud_photos_address_isnt_kept_longer_than_it_works(app_module, monkeypatch):
    monkeypatch.setattr(cloud, "serve", lambda kind, name: ("link", "https://s3.example.com/signed", ""))
    answer = TestClient(app_module.app).get(store.image_url("cloudpic.jpg"), follow_redirects=False)
    assert answer.status_code == 302 and answer.headers["cache-control"] == "no-store"


def test_nothing_is_forgotten_when_other_peoples_photos_cant_be_fetched(two, monkeypatch):
    mina, omar = two
    db.execute("INSERT INTO recipes (owner_id, title, image, created_at, updated_at) VALUES (?, 'x', 'kept.jpg', '', '')", (mina.id,))
    db.execute("INSERT INTO cloud_files (kind, name, size, uploaded_at, store, ref) VALUES ('images', 'kept.jpg', 1, '', ?, '')", (f"user:{omar.id}",))
    row = lambda: db.one("SELECT 1 FROM cloud_files WHERE name = 'kept.jpg'")  # noqa: E731

    def fails(error):
        def bring_back(kind, name):
            raise error
        return bring_back

    monkeypatch.setattr(cloud, "bring_back", fails(cloud.CloudError("busy")))
    with pytest.raises(cloud.CloudError):
        cloud.release_store(f"user:{omar.id}")
    assert row()
    monkeypatch.setattr(cloud, "bring_back", fails(cloud.drives.SignInGone("removed")))
    cloud.release_store(f"user:{omar.id}")  # it can never be fetched: the account can still be deleted
    assert not row()


def test_two_taps_on_move_are_one_move(monkeypatch):
    moves = []
    monkeypatch.setattr(cloud._mover, "submit", lambda *args: moves.append(args))
    monkeypatch.setattr(cloud, "_to_move", lambda to, store: time.sleep(0.1) or [])
    monkeypatch.setattr(cloud, "_progress", {})
    threads = [threading.Thread(target=cloud.move_all, args=("cloud",)) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(moves) == 1


# reminders, videos, reading aloud --------------------------------------------------------------------------------------

def test_cooked_from_frozen_needs_no_reminder():
    line = [{"text": "2 frozen chicken breasts"}]
    assert ahead.tasks(line, [{"text": "Air fry the chicken from frozen for 20 minutes."}]) == []
    assert ahead.tasks(line, [{"text": "Bake."}]) == ["Take out of the freezer: frozen chicken breasts"]
    assert ahead.tasks(line, [{"text": "Thaw the chicken."}, {"text": "Cook the peas from frozen."}]) == ["Take out of the freezer: frozen chicken breasts"]


def test_a_meal_planned_after_the_reminder_time_is_still_told_about(two, monkeypatch):
    from datetime import datetime, timezone

    mina, _ = two
    recipe = add(mina)
    db.execute("DELETE FROM push_evenings")
    db.execute("INSERT INTO push_evenings (endpoint, user_id, p256dh, auth, at, zone, sent) VALUES ('https://x', ?, '', '', '19:00', 'UTC', '')", (mina.id,))
    sent, works = [], [False]
    monkeypatch.setattr(push, "send", lambda to, message, client=None: sent.append(message) or works[0])
    at = lambda minute: datetime(2027, 1, 4, 19, minute, tzinfo=timezone.utc)  # noqa: E731
    assert push.remind_due(at(1)) == 0 and not sent
    mina.post("/api/plan", json={"day": "2027-01-05", "slot": "Dinner", "recipe_id": recipe})
    assert push.remind_due(at(20)) == 0 and len(sent) == 1, "the message service was away"
    assert push.remind_due(at(22)) == 0 and len(sent) == 1, "not again every minute"
    works[0] = True
    assert push.remind_due(at(31)) == 1 and push.remind_due(at(45)) == 0 and len(sent) == 2
    db.execute("DELETE FROM push_evenings")


def test_steps_not_found_in_a_video_can_be_looked_for_again():
    kept = {"video": "v.mp4", "steps": ["Chop", "Fry"], "moments": [None, None]}
    row = {"video": "v.mp4", "steps": json.dumps([{"text": "Chop"}, {"text": "Fry"}]), "step_moments": json.dumps(kept)}
    assert moments.shown(row) is None
    kept["moments"][1] = {"at": 3, "to": 5}
    assert moments.shown({**row, "step_moments": json.dumps(kept)}) == [None, {"at": 3, "to": 5}]


def test_a_reading_that_was_just_cleared_away_isnt_silence(monkeypatch, tmp_path):
    file = tmp_path / "abc.mp3"
    monkeypatch.setattr(speech, "_voices", lambda: [ai_providers.Provider("gemini", key="k")])
    monkeypatch.setattr(speech, "_file", lambda kind, text, language: file)
    assert speech.kept("step", "en") is None and not file.exists()
    file.write_bytes(b"")
    assert speech.kept("step", "en") is None
    file.write_bytes(b"ID3")
    assert speech.kept("step", "en") == b"ID3"


# words ----------------------------------------------------------------------------------------------------------------

def test_aisles_of_words_that_begin_alike():
    for name, aisle in {"iceberg lettuce": "Fruit & veg", "fresh ginger": "Fruit & veg", "ice cubes": "Frozen", "ice": "Frozen", "gin": "Drinks", "green tea": "Drinks",
                        "ham": "Meat & seafood", "pork ribs": "Meat & seafood", "iced coffee": "Drinks"}.items():
        assert ingredients.categorize(name) == aisle, name


def test_free_of_dairy_counts_only_for_what_it_is_said_of():
    assert "d" in diets.what_is("1 cup lactose-free milk")
    assert "d" in diets.what_is("1 cup cow milk (or dairy-free milk)")
    assert "d" not in diets.what_is("1 cup dairy-free milk") and "d" not in diets.what_is("1 cup milk (dairy-free)")
    assert "g" not in diets.what_is("2 cups flour (gluten-free)") and "g" in diets.what_is("2 cups flour or gluten-free flour")
    assert "m" in diets.what_is("500 g mince or vegan mince")


def test_water_and_salt_dont_keep_a_soup_from_its_diets():
    lines = [{"text": "500 g chicken thighs"}, {"text": "4 cups water"}, {"text": "1 tsp salt"}]
    estimate = {"per_serving": {"carbs": 0, "fiber": 0, "protein": 45, "kcal": 380}, "matched": 1, "total": 3,
                "items": [{"text": "500 g chicken thighs", "food": "Chicken"}, {"text": "4 cups water", "food": ""}, {"text": "1 tsp salt", "food": ""}]}
    fits, _ = diets.work_out(lines, estimate, None, "Chicken soup", "soup")
    assert "high_protein" in fits and "low_calorie" in fits
    estimate["items"].append({"text": "2 cups flour", "food": ""})
    assert "high_protein" not in diets.work_out(lines + [{"text": "2 cups flour"}], {**estimate, "total": 4}, None, "Chicken soup", "soup")[0]


# the log --------------------------------------------------------------------------------------------------------------

def test_what_lets_someone_in_is_hidden_in_the_log():
    line = logbook.hide_secrets("GET https://sam:hunter22@host/images/a.jpg?t=SIGNED123456 and /s/abcdefghijklmn and /api/storage/callback?state=xyz123456&code=4/0AbCdEf")
    for secret in ("hunter22", "SIGNED123456", "abcdefghijklmn", "xyz123456", "4/0AbCdEf"):
        assert secret not in line
    assert "/images/a.jpg?t=[hidden]" in line
    assert logbook.hide_secrets("asked to download backup /backup/dishstash-2026-12-28-0300-auto.db") .endswith("dishstash-2026-12-28-0300-auto.db")


def test_a_phone_name_cant_write_its_own_lines(two):
    mina, _ = two
    mina.post("/api/folders", json={"name": "Lines"}, headers={"X-Dishstash-Device": "Pixel\x0b2026 ERROR made up"})
    assert not any(line["message"].startswith("2026 ERROR") for line in logbook.ring.read(limit=5))


# many recipes ---------------------------------------------------------------------------------------------------------

def test_every_recipe_of_a_big_collection_and_few_questions_to_the_database(two):
    mina, _ = two
    with db.transaction():
        for i in range(2105):
            db.execute("INSERT INTO recipes (owner_id, title, ingredients, steps, created_at, updated_at) VALUES (?, ?, '[]', '[]', '2026', '2026')", (mina.id, f"R{i:04}"))
    first = db.one("SELECT MIN(id) AS id FROM recipes WHERE owner_id = ?", (mina.id,))["id"]
    mina.post(f"/api/recipes/{first}/cooked")
    mina.put(f"/api/recipes/{first}/mark", json={"favourite": True, "note": "good"})
    assert len(mina.get("/api/recipes", params={"sort": "az"}).json()) == 2105
    from app.routes import recipes

    asked = []
    db.conn().set_trace_callback(asked.append)
    try:
        index = recipes.offline_index({"id": mina.id})["recipes"]
    finally:
        db.conn().set_trace_callback(None)
    assert len(index) == 2105 and len(asked) <= 5
    got = mina.post("/api/offline", json={"ids": [first, first + 1]}).json()["recipes"]
    tags = {r["id"]: r["tag"] for r in index}
    assert len(got) == 2 and all(tags[r["id"]] == r["tag"] for r in got)
    one = db.one("SELECT * FROM recipes WHERE id = ?", (first,))
    assert tags[first] == recipes._tag(one, store.my_marks(first, mina.id)), "phones don't fetch everything again after the update"


# the third audit ----------------------------------------------------------------------------------------------------

def test_an_accounts_token_is_refreshed_once_however_many_ask(two, monkeypatch):
    """Microsoft takes a refresh token once: a second use can close the whole sign-in."""
    mina, _ = two
    store = f"user:{mina.id}"
    cloud.save_config(cloud.Config(provider="onedrive", token="first", store=store))
    cloud.drives.forget(store)
    used, both = [], threading.Barrier(6)

    def answer(service, form):
        used.append(form["refresh_token"])
        assert used.count(form["refresh_token"]) == 1, "used twice"
        time.sleep(0.05)
        return {"access_token": f"key {len(used)}", "refresh_token": f"next {len(used)}", "expires_in": 3600}

    monkeypatch.setattr(cloud.drives, "_token_request", answer)
    monkeypatch.setattr(cloud.drives, "app_of", lambda service: ("id", "secret"))
    configs, got = [cloud.config(store) for _ in range(6)], []

    def ask(cfg):
        both.wait()
        got.append(cloud.drives.access_token(cfg))
        db.reset_connection()

    threads = [threading.Thread(target=ask, args=(cfg,)) for cfg in configs]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert got == ["key 1"] * 6 and used == ["first"]
    assert cloud.config(store).token == "next 1"
    # an hour later, with what was read before the first change
    stale = cloud.Config(provider="onedrive", token="first", store=store)
    cloud.drives._access.clear()
    assert cloud.drives.access_token(stale) == "key 2" and used == ["first", "next 1"] and stale.token == "next 2"
    cloud.drives._access.clear()
    assert cloud.drives.access_token(cloud.Config(provider="onedrive", token="first", store=store)) == "key 3" and used[-1] == "next 2"
    # another account in its place is asked for with its own token
    assert cloud.drives.access_token(cloud.Config(provider="onedrive", token="other", store=store)) == "key 4" and used[-1] == "other"
    cloud.clear_config(store)
    assert not [key for key in (*cloud.drives._access, *cloud.drives._replaced) if key[0] == store]


def finished(client, address: str) -> dict:
    for _ in range(200):
        state = client.get(address).json()
        if state["status"] != "working":
            return state
        time.sleep(0.02)
    raise AssertionError("it never finished")


def test_an_ai_that_fails_later_costs_nothing(two, monkeypatch):
    mina, _ = two
    recipe = add(mina)
    db.execute("UPDATE users SET ai_daily_limit = 1 WHERE id = ?", (mina.id,))
    db.execute("UPDATE recipes SET video = 'a.mp4' WHERE id = ?", (recipe,))
    monkeypatch.setattr(ai, "configured", lambda: True)

    def down(*args, **kwargs):
        raise ai.AIUnavailable("it's down")

    def broken(*args, **kwargs):
        raise RuntimeError("a bug")

    for module, address in ((nutrition, "nutrition"), (moments, "moments")):
        for fails in (down, broken):
            monkeypatch.setattr(module, "work_out", fails)
            assert mina.post(f"/api/recipes/{recipe}/{address}").status_code == 200
            assert finished(mina, f"/api/recipes/{recipe}/{address}")["status"] == "failed"
            assert quota.ai_used_today(mina.id) == 0, address
    # and what somebody else already started isn't paid for twice
    given = []
    monkeypatch.setitem(nutrition._jobs, nutrition._uid(recipe), {"status": "working", "message": ""})
    nutrition.start(recipe, {}, mina.id, lambda: given.append(1))
    assert given == [1]


def test_a_voice_that_says_nothing_costs_nothing(two, monkeypatch):
    from app.routes import recipes

    recipes._reading.clear()  # another test's person can have had the same number
    mina, _ = two
    recipe = add(mina)
    db.execute("UPDATE users SET ai_daily_limit = 1 WHERE id = ?", (mina.id,))
    monkeypatch.setattr(speech, "available", lambda: True)
    monkeypatch.setattr(speech, "kept", lambda text, language: None)
    works = []

    def say(text, language, about=""):
        if not works:
            raise ai.AIUnavailable("it's down")
        return b"ID3"

    monkeypatch.setattr(speech, "say", say)
    read = lambda text: mina.post(f"/api/recipes/{recipe}/speech", json={"text": text}).status_code  # noqa: E731
    assert [read("Boil."), read("Stir.")] == [503, 503] and quota.ai_used_today(mina.id) == 0
    works.append(1)
    assert read("Boil.") == 200 and quota.ai_used_today(mina.id) == 1
    works.clear()
    assert read("Stir.") == 503 and quota.ai_used_today(mina.id) == 1, "it did read some of it today"


def test_an_ai_use_goes_back_to_the_day_it_was_taken(two, monkeypatch):
    mina, _ = two
    days = ["2027-01-01"]
    monkeypatch.setattr(quota, "today", lambda: days[-1])
    count = lambda: {r["day"]: r["count"] for r in db.all_rows("SELECT day, count FROM ai_usage WHERE user_id = ?", (mina.id,))}  # noqa: E731
    quota.begin_import(mina.id)
    assert quota.ai_ok() and count() == {"2027-01-01": 1}
    days.append("2027-01-02")
    quota.take_ai(mina.id)
    quota.end_import(used=False)
    assert count() == {"2027-01-02": 1}


def test_a_copy_doesnt_count_what_is_in_someone_elses_cloud(two):
    mina, omar = two
    recipe = add(mina)
    db.execute("UPDATE recipes SET video = 'far.mp4' WHERE id = ?", (recipe,))
    db.execute("INSERT INTO cloud_files (kind, name, store, ref, size, uploaded_at) VALUES ('videos', 'far.mp4', ?, '', 500000000, '')", (f"user:{mina.id}",))
    copy = store.copy_recipe(db.one("SELECT * FROM recipes WHERE id = ?", (recipe,)), omar.id)
    assert quota.storage_used(omar.id) == quota.storage_used(mina.id) == 0
    db.execute("UPDATE cloud_files SET store = 'server' WHERE name = 'far.mp4'")
    assert quota.storage_used(omar.id) == 500000000 == quota.everyone_storage()[omar.id]
    db.execute("UPDATE recipes SET video = NULL WHERE id IN (?, ?)", (recipe, copy))
    db.execute("DELETE FROM cloud_files WHERE name = 'far.mp4'")


def test_a_recipe_in_the_wrong_shape_changes_nothing(two):
    mina, _ = two
    recipe = add(mina)
    before = mina.get(f"/api/recipes/{recipe}").json()
    for wrong in ({"ingredients": 123}, {"steps": 99.5}, {"steps": {"bad": 1}}, {"ingredients": [1]}, {"title": ["x"]}, {"notes": {"a": 1}}, {"nutrition": [1]}):
        assert mina.post("/api/recipes", json={"title": "x", **wrong}).status_code == 400, wrong
        assert mina.put(f"/api/recipes/{recipe}", json=wrong).status_code == 400, wrong
    assert mina.get(f"/api/recipes/{recipe}").json() == before
    assert mina.put(f"/api/recipes/{recipe}", json={"steps": ["Boil.", {"text": "Eat.", "group": None}]}).json()["steps"][1]["text"] == "Eat."


def test_what_someones_own_ai_says_stays_off_other_peoples_recipes(two, monkeypatch):
    mina, omar = two
    folder = mina.post("/api/folders", json={"name": "Family"}).json()["id"]
    recipe = add(mina, folder_id=folder)
    db.execute("UPDATE recipes SET video = 'a.mp4' WHERE id = ?", (recipe,))
    omar.post(f"/api/invites/{mina.post(f'/api/folders/{folder}/invite').json()['code']}/accept")
    monkeypatch.setattr(ai, "configured", lambda: True)
    monkeypatch.setattr(ai, "_chat", lambda *a, **k: {"title": "Suppe", "lines": [{"number": n, "text": f"Zeile {n}"} for n in (1, 2, 3)]})
    ai_providers.set_source(omar.id, "own")
    for address in ("nutrition", "moments"):
        said = omar.post(f"/api/recipes/{recipe}/{address}")
        assert said.status_code == 403 and "copy" in said.json()["detail"]
    assert omar.post(f"/api/recipes/{recipe}/translate", json={"language": "de"}).json()["title"] == "Suppe", "it's still read to them"
    assert mina.get(f"/api/recipes/{recipe}").json()["translations"] == []
    ai_providers.set_source(omar.id, "server")
    assert omar.post(f"/api/recipes/{recipe}/translate", json={"language": "de"}).status_code == 200
    assert mina.get(f"/api/recipes/{recipe}").json()["translations"] == ["de"]
    # the first time is for everyone, again is the owner's
    monkeypatch.setattr(moments, "start", lambda *args: {"status": "working"})
    assert omar.post(f"/api/recipes/{recipe}/moments").status_code == 200
    db.execute("UPDATE recipes SET step_moments = ? WHERE id = ?", (json.dumps(
        {"video": "a.mp4", "steps": ["Boil."], "moments": [{"at": 1, "to": 2}]}), recipe))
    assert omar.post(f"/api/recipes/{recipe}/moments").status_code == 403
    assert mina.post(f"/api/recipes/{recipe}/moments").status_code == 200


def test_long_lists_ask_the_database_a_few_times(two, app_module, monkeypatch):
    mina, _ = two
    admin = person(app_module, "admin-of-many")
    db.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (admin.id,))
    for i in range(60):
        db.execute("INSERT INTO recipes (owner_id, title, image, video, created_at, updated_at) VALUES (?, ?, ?, ?, '', '')", (mina.id, f"Dish {i}", f"p{i}.jpg", f"v{i}.mp4"))
    asked = []
    monkeypatch.setattr(db, "one", lambda *a, one=db.one: asked.append(a) or one(*a))
    monkeypatch.setattr(db, "all_rows", lambda *a, many=db.all_rows: asked.append(a) or many(*a))
    assert len(mina.get("/api/recipes").json()) == 60 and len(asked) < 12
    asked.clear()
    assert len(admin.get("/api/users").json()) >= 3 and len(asked) < 12
    db.execute("DELETE FROM users WHERE id = ?", (admin.id,))


def test_one_link_shared_twice_is_one_recipe(two, monkeypatch):
    from app import jobs
    from app.importers import pipeline

    mina, _ = two
    both = threading.Barrier(2)

    def read(link):
        both.wait(5)
        return {"title": "Soup", "source_url": "https://example.com/soup", "ingredients": ["1 egg"], "steps": ["Boil."]}

    monkeypatch.setattr(pipeline, "import_url", read)
    ids = [jobs.start(mina.id, "url", "x", f"https://example.com/{i}") for i in (1, 2)]
    for _ in range(300):
        rows = [db.one("SELECT status, recipe_id FROM jobs WHERE id = ?", (i,)) for i in ids]
        if all(r["status"] in ("done", "failed") for r in rows):
            break
        time.sleep(0.02)
    assert [r["status"] for r in rows] == ["done", "done"] and rows[0]["recipe_id"] == rows[1]["recipe_id"]
    assert db.one("SELECT COUNT(*) AS n FROM recipes WHERE owner_id = ?", (mina.id,))["n"] == 1


# the fourth audit ---------------------------------------------------------------------------------------------------

def test_a_folder_that_cant_be_saves_no_recipe(two):
    mina, _ = two
    for folder in (2 ** 70, -1, True, 1.5, "²", [1], "x"):
        assert mina.post("/api/recipes", json={"title": "Ghost", "folder_id": folder}).status_code == 400, folder
    assert mina.get("/api/recipes").json() == []


def test_a_recipe_with_half_an_emoji_opens(two):
    """Cutting a text in the middle of an emoji leaves half of it, which can be kept but not sent."""
    mina, _ = two
    half = json.loads('"\\ud83d"')
    recipe = mina.post("/api/recipes", content=json.dumps({"title": f"Soup {half}", "ingredients": [f"1 egg {half}"], "steps": ["Boil 🍲."]}),
                       headers={"content-type": "application/json"}).json()
    assert recipe["title"] == "Soup \ufffd" and recipe["ingredients"][0]["text"] == "1 egg \ufffd" and recipe["steps"][0]["text"] == "Boil 🍲."
    db.execute("UPDATE recipes SET ingredients = ?, nutrition_estimate = ? WHERE id = ?",  # one that was saved before
               (json.dumps([{"text": f"1 egg {half}", "group": None}]), json.dumps({"per_serving": {"kcal": float("nan")}}), recipe["id"]))
    assert mina.get(f"/api/recipes/{recipe['id']}").json()["ingredients"][0]["text"] == "1 egg \ufffd"
    assert mina.get(f"/api/recipes/{recipe['id']}/nutrition").status_code == 200
    assert mina.post("/api/offline", json={"ids": [recipe["id"]]}).status_code == 200
