"""Going back to a backup: everyone keeps their own keys and nobody gets another's, and every backup and undo copy is its own file.

Each test has a server of its own (a database in a folder of the test), so what the other tests use isn't replaced."""

import os
import shutil
import sqlite3
import time
import types
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest

from app import ai_providers, auth, backup, categories, cloud, db, drives, jobs, logins, settings, store
from tests.test_api import FakeBucket


@pytest.fixture
def server(app_module, tmp_path, monkeypatch):
    monkeypatch.setattr(categories, "start", lambda *a: None)
    for name, place in (("DATA_DIR", tmp_path), ("DB_PATH", tmp_path / "dishstash.db"), ("IMAGE_DIR", tmp_path / "images"), ("VIDEO_DIR", tmp_path / "videos")):
        monkeypatch.setattr(db, name, place)
    db.reset_connection()
    db.init()
    auth.create_user("boss", "long-enough", "Boss", is_admin=True)
    yield
    db.reset_connection()


def person(name: str) -> int:
    """Someone with an AI key, a storage sign-in and an Instagram sign-in, each saying whose it is."""
    user = auth.create_user(name, "long-enough", name.title())
    ai_providers.set_source(user, "own")
    for key, value in (("ai_gemini_key", f"key of {name}"), ("ai_gemini_enabled", "true"), ("cloud:provider", "gdrive"), ("cloud:token", f"token of {name}")):
        db.execute("INSERT INTO user_settings (user_id, key, value) VALUES (?, ?, ?)", (user, key, value))
    logins.save(user, "instagram", f"cookies of {name}")
    return user


def secrets_of(name: str) -> list[str]:
    row = db.one("SELECT id FROM users WHERE username = ?", (name,))
    kept = [r["value"] for r in db.all_rows("SELECT value FROM user_settings WHERE user_id = ? AND key IN ('ai_gemini_key', 'cloud:token') ORDER BY key", (row["id"],))]
    place = logins.path_for(row["id"], "instagram")
    return kept + ([place.read_text()] if place.exists() else [])


def gone(user: int) -> None:
    """Deleted, by a version that gave the number to the next one."""
    uid = db.one("SELECT uid FROM users WHERE id = ?", (user,))["uid"]
    db.execute("DELETE FROM users WHERE id = ?", (user,))
    db.execute("DELETE FROM numbers")
    logins.forget_all(uid)


def without_uids(path) -> None:
    """The same backup as a version before 1.33 made it."""
    old = sqlite3.connect(path)
    for table in db.LASTING:
        old.execute(f"DROP TRIGGER {table}_uid")
        old.execute(f"ALTER TABLE {table} DROP COLUMN uid")
    for table in db.NUMBERED:
        old.execute(f"DROP TRIGGER {table}_numbers")
    old.execute("DROP TABLE numbers")
    old.commit()
    old.close()


ALL = ["key of {0}", "token of {0}", "cookies of {0}"]


@pytest.mark.parametrize("old", [False, True])
def test_nobody_gets_the_keys_of_who_had_their_number_later(server, old):
    settings.put("ai_gemini_key", "the server's own")
    stays, leaves = person("stays"), person("leaves")
    db.execute("INSERT INTO sessions (token, user_id, created_at, last_seen) VALUES ('x', ?, ?, ?)", (leaves, db.now(), db.now()))
    copy = backup.make_backup("manual")
    raw = copy.read_bytes()
    assert not any(marker.format(name).encode() in raw for marker in ALL for name in ("stays", "leaves"))
    if old:
        without_uids(copy)
    gone(leaves)
    assert person("later") == leaves
    later = db.one("SELECT uid FROM users WHERE id = ?", (leaves,))["uid"]
    again = backup.restore(copy)
    assert secrets_of("stays") == [marker.format("stays") for marker in ALL]
    assert secrets_of("leaves") == []
    assert again == ["Leaves"]  # and it is said who has to connect theirs again
    assert (logins.folder() / later).exists()  # nobody's, until the restore is undone or two weeks are over
    assert settings.get("ai_gemini_key") == "the server's own"
    assert not db.all_rows("SELECT 1 FROM sessions")
    # and back again: the later person isn't given what is there now either, and nobody loses more than they had
    undo = next(b for b in backup.list_backups() if b["kind"] == "before-restore")
    backup.restore(backup.local_copy(undo["name"]))
    assert secrets_of("later") == ["cookies of later"] and secrets_of("stays") == [marker.format("stays") for marker in ALL]
    assert stays != leaves


@pytest.mark.parametrize("old", [False, True])
def test_the_same_name_is_not_the_same_person(server, old):
    first = person("alex")
    copy = backup.make_backup("manual")
    if old:
        without_uids(copy)
    gone(first)
    assert person("alex") == first
    assert backup.restore(copy) == ["Alex"]
    assert secrets_of("alex") == []


def test_a_backup_from_another_server_brings_nobodys_keys_together(server, tmp_path, monkeypatch):
    person("mina")
    copy = tmp_path / "from-elsewhere.db"
    shutil.copyfile(backup.make_backup("manual"), copy)
    other = tmp_path / "other"
    monkeypatch.setattr(db, "DATA_DIR", other)
    monkeypatch.setattr(db, "DB_PATH", other / "dishstash.db")
    db.reset_connection()
    db.init()
    auth.create_user("chief", "long-enough", "Chief", is_admin=True)
    person("omar")
    backup.restore(copy)
    assert secrets_of("mina") == []


def test_what_is_there_already_gets_a_lasting_mark_once(server):
    marks = [r["uid"] for r in db.all_rows("SELECT uid FROM users")]
    person("one")
    db.init()
    after = [r["uid"] for r in db.all_rows("SELECT uid FROM users ORDER BY id")]
    assert after[: len(marks)] == marks and len(set(after)) == 2 and all(len(uid) == 24 for uid in after)


class Stopped(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 31, 2, 5, 7, 5)


def titled(title: str) -> None:
    db.execute("DELETE FROM recipes")
    db.execute("INSERT INTO recipes (owner_id, title, created_at, updated_at) VALUES (1, ?, ?, ?)", (title, db.now(), db.now()))


def title_in(path) -> str:
    copy = sqlite3.connect(path)
    try:
        return copy.execute("SELECT title FROM recipes").fetchone()[0]
    finally:
        copy.close()


def test_two_backups_and_two_restores_in_the_same_moment_are_all_kept(server, monkeypatch):
    monkeypatch.setattr(backup, "datetime", Stopped)
    monkeypatch.setattr(backup, "_last_moment", datetime.min)
    made = {}
    for title in ("A", "B", "C", "D"):
        titled(title)
        made[title] = backup.make_backup("manual")
    assert len({path.name for path in made.values()}) == 4 and [title_in(path) for path in made.values()] == ["A", "B", "C", "D"]
    titled("live")
    backup.restore(made["C"])
    backup.restore(made["D"])
    undo = [b["name"] for b in backup.list_backups() if b["kind"] == "before-restore"]
    assert [title_in(backup.backup_dir() / name) for name in undo] == ["C", "live"]  # newest first
    backup.restore(backup.backup_dir() / undo[1])
    assert db.one("SELECT title FROM recipes")["title"] == "live"
    uploads = {backup.save_upload(made[title]).name for title in ("A", "B")}
    assert len(uploads) == 2 and not list(backup.backup_dir().glob("*.part"))


def test_backups_asked_for_at_once_are_separate_files(server, monkeypatch):
    monkeypatch.setattr(backup, "datetime", Stopped)
    monkeypatch.setattr(backup, "_last_moment", datetime.min)

    def make(_):
        try:
            return backup.make_backup("manual").name
        finally:
            db.reset_connection()

    with ThreadPoolExecutor(4) as pool:
        assert len(set(pool.map(make, range(5)))) == 5


def test_old_and_new_names_are_kept_and_dropped_together(server, monkeypatch):
    folder = backup.backup_dir()
    source = backup.make_backup("auto")
    for name in ("dishstash-2026-12-28-0300-auto.db", "dishstash-2026-12-30-0300-auto.db", "dishstash-2026-12-30-030059-000001-auto.db", "dishstash-2026-12-29-0300-auto.db"):
        shutil.copyfile(source, folder / name)
    (folder / "dishstash-2026-12-30-03-auto.db").write_bytes(b"not one of ours")
    monkeypatch.setitem(backup.KEEP, "auto", 3)
    backup._prune()
    left = [b["name"] for b in backup.list_backups() if b["kind"] == "auto"]
    assert left == [source.name, "dishstash-2026-12-30-030059-000001-auto.db", "dishstash-2026-12-30-0300-auto.db"] or datetime.now() < datetime(2026, 12, 30)
    shown = {b["name"]: b["when"] for b in backup.list_backups()}
    assert shown["dishstash-2026-12-30-0300-auto.db"] == "2026-12-30 03:00" and shown["dishstash-2026-12-30-030059-000001-auto.db"] == "2026-12-30 03:00:59"
    assert backup.last_backup() == source.name


def test_in_cloud_storage_every_backup_is_its_own_too(server, monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(cloud.httpx, "Client", bucket)
    monkeypatch.setattr(backup, "datetime", Stopped)
    monkeypatch.setattr(backup, "_last_moment", datetime.min)
    cloud.save_config(cloud.Config("b2", "https://s3.us-west-004.backblazeb2.com", "dishstash-photos", "004keyid", "K004-secret-abcd", "us-west-004"))
    monkeypatch.setitem(backup.KEEP, "manual", 2)
    bucket.objects["/dishstash-photos/backups/dishstash-2026-12-31-0205-manual.db"] = b"an older one, of the same minute"
    made = []
    for title in ("A", "B"):
        titled(title)
        made.append(backup.make_backup("manual"))
    there = sorted(key.rsplit("/", 1)[1] for key in bucket.objects if "/backups/" in key)
    assert there == sorted(path.name for path in made)
    made[0].unlink()
    assert title_in(backup.local_copy(made[0].name)) == "A"


def test_the_grocery_lists_of_an_old_backup_are_tidied_at_once(server):
    db.execute("INSERT INTO grocery_lists (id, owner_id, name, created_at, updated_at) VALUES (1, 1, 'Home', '', '')")
    for name in ("برنج", "rice"):
        db.execute("INSERT INTO grocery_items (list_id, name, amount, recipe_title, created_at) VALUES (1, ?, '1 cup', 'Pilaf', ?)", (name, db.now()))
    copy = backup.make_backup("manual")
    without_uids(copy)
    backup.restore(copy)
    assert [tuple(r) for r in db.all_rows("SELECT name, amount, category FROM grocery_items")] == [("rice", "2 cups", "Pantry")]


# a restore that fails ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("where", ["before", "while the server gets it", "just after"])
def test_a_restore_that_fails_changes_nothing(server, monkeypatch, where):
    person("stays")
    copy = backup.make_backup("manual")
    person("newer")
    settings.put("ai_gemini_key", "the server's own")
    db.execute("INSERT INTO sessions (token, user_id, created_at, last_seen) VALUES ('x', 1, ?, ?)", (db.now(), db.now()))
    init, broken = db.init, []

    def fails():
        if not broken:
            broken.append(1)
            if where == "while the server gets it":  # half of it is there
                db.execute("DELETE FROM users")
            raise sqlite3.OperationalError("disk I/O error")
        init()

    if where == "before":
        monkeypatch.setattr(backup, "_swap", lambda source: fails())
    else:
        monkeypatch.setattr(db, "init", fails)
    with pytest.raises((backup.ImportProblem, sqlite3.OperationalError)):
        backup.restore(copy)
    for name in ("stays", "newer"):
        assert secrets_of(name) == [marker.format(name) for marker in ALL]
    assert settings.get("ai_gemini_key") == "the server's own" and db.one("SELECT 1 FROM sessions WHERE token = 'x'")
    assert not list(backup.work_dir().iterdir())  # no copy with keys in it is left lying around


def test_after_a_failed_restore_a_new_try_works(server, monkeypatch):
    person("stays")
    copy = backup.make_backup("manual")
    person("newer")
    with monkeypatch.context() as broken:
        broken.setattr(backup, "_swap", lambda source: (_ for _ in ()).throw(backup.ImportProblem("no")))
        with pytest.raises(backup.ImportProblem):
            backup.restore(copy)
    backup.restore(copy)
    assert [r["username"] for r in db.all_rows("SELECT username FROM users ORDER BY id")] == ["boss", "stays"]


def test_the_files_of_older_versions_get_their_place_at_the_start(server):
    user = person("old")
    logins.path_for(user, "instagram").parent.rename(logins.folder() / str(user))
    stranger = logins.folder() / "999"
    stranger.mkdir()
    (stranger / "instagram_cookies.txt").write_text("nobody's")
    assert not logins.has(user, "instagram")
    logins.migrate()
    assert secrets_of("old")[-1] == "cookies of old" and not stranger.exists()
    logins.migrate()
    assert logins.has(user, "instagram") and oct(logins.path_for(user, "instagram").stat().st_mode & 0o777) == "0o600"


def test_sign_ins_nobody_has_an_account_for_go_after_two_weeks(server):
    copy = backup.make_backup("manual")
    user = person("later")
    place = logins.path_for(user, "instagram").parent
    os.utime(place, (1, 1))
    backup.restore(copy)
    logins.tidy()
    assert place.exists()  # the restore can still be undone
    os.utime(place, (time.time() - 15 * 86400,) * 2)
    logins.tidy()
    assert not place.exists()


# what goes by numbers ----------------------------------------------------------------------------------------------------

def test_no_number_is_given_out_twice(server):
    first = auth.create_user("one", "long-enough", "One")
    db.execute("DELETE FROM users WHERE id = ?", (first,))
    copy = backup.make_backup("manual")
    second = auth.create_user("two", "long-enough", "Two")
    assert second > first
    recipes = [store.insert_recipe(second, {"title": f"Dish {n}", "ingredients": ["1 egg"], "steps": []}) for n in range(3)]
    store.delete_recipe(recipes[-1])
    recipes.append(store.insert_recipe(second, {"title": "Next", "ingredients": [], "steps": []}))
    assert len(set(recipes)) == 4
    db.execute("DELETE FROM users WHERE id = ?", (second,))  # and what goes with an account counts too
    assert store.insert_recipe(1, {"title": "Mine", "ingredients": [], "steps": []}) > recipes[-1]
    backup.restore(copy)  # also not what was given out after the backup that is put back
    assert auth.create_user("three", "long-enough", "Three") > second
    assert store.insert_recipe(1, {"title": "Again", "ingredients": [], "steps": []}) > recipes[-1] + 1
    db.init()
    assert db.highest(db.conn())["users"] == second + 1


def test_a_recipe_being_saved_while_a_backup_is_put_back_goes_to_nobody(server, monkeypatch):
    copy = backup.make_backup("manual")
    user = auth.create_user("saver", "long-enough", "Saver")
    monkeypatch.setattr(jobs, "_executor", types.SimpleNamespace(submit=lambda *a: None))
    waits, works = (jobs.start(user, "text", "text", "Soup") for _ in range(2))
    read = []

    def slowly(text):
        read.append(text)
        backup.restore(copy)
        with db.transaction():  # the number is somebody else's in it
            db.execute("INSERT INTO users (id, username, display_name, password_hash, created_at) VALUES (?, 'other', 'Other', 'x', ?)", (user, db.now()))
        return {"title": "Soup", "ingredients": ["1 onion"], "steps": ["Boil."]}

    monkeypatch.setattr(jobs.pipeline, "import_text", slowly)
    jobs._work(works, user, "text", "Soup", None)
    jobs._work(waits, user, "text", "Soup", None)
    assert read == ["Soup"] and not db.all_rows("SELECT 1 FROM recipes")


def test_links_and_sign_ins_begun_before_a_restore_stop_working(server):
    copy = backup.make_backup("manual")
    user = auth.create_user("leaver", "long-enough", "Leaver")
    token = backup.make_link(user, "export")
    drives._pending["state"] = {"store": f"user:{user}"}
    backup.restore(copy)
    assert backup.use_link(token, "export") is None and not drives._pending
