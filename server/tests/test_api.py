import io
import json
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont


@pytest.fixture(scope="module")
def clients(app_module):
    owner = TestClient(app_module.app)
    guest = TestClient(app_module.app)
    return owner, guest


def _chose_own_password(username):
    """People the admin makes are asked for their own password at first sign-in; most tests skip that step."""
    from app import db

    db.execute("UPDATE users SET must_change_password = 0 WHERE username = ?", (username,))


def wait_for(client, job_id, seconds=60):
    deadline = time.time() + seconds
    while time.time() < deadline:
        job = client.get(f"/api/imports/{job_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.2)
    raise AssertionError("import didn't finish")


def small_jpeg(color=(200, 120, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), color).save(buf, "JPEG")
    return buf.getvalue()


def test_first_setup_and_login(clients):
    owner, guest = clients
    status = owner.get("/api/auth/status").json()
    assert status["setup_needed"] is True
    assert owner.get("/api/recipes").status_code == 401
    no_code = owner.post("/api/auth/setup", json={"username": "sam", "password": "secret123", "display_name": "Sam"})
    assert no_code.status_code == 403 and "setup code" in no_code.json()["detail"]
    wrong = owner.post("/api/auth/setup", json={"username": "sam", "password": "secret123", "setup_code": "NOPE-NOPE"})
    assert wrong.status_code == 403
    r = owner.post("/api/auth/setup", json={"username": "sam", "password": "secret123", "display_name": "Sam", "setup_code": "test-code"})
    assert r.status_code == 200
    status = owner.get("/api/auth/status").json()
    assert status["setup_needed"] is False
    assert status["user"]["is_admin"] is True
    # setup can't run twice
    assert guest.post("/api/auth/setup", json={"username": "x", "password": "secret123"}).status_code == 400
    assert guest.post("/api/auth/login", json={"username": "sam", "password": "wrong"}).status_code == 401


def test_manual_recipe_edit_and_search(clients):
    owner, _ = clients
    r = owner.post("/api/recipes", json={
        "title": "Ghormeh Sabzi",
        "servings": 4,
        "prep_minutes": 20,
        "cook_minutes": 180,
        "ingredients": [{"text": "500g lamb shoulder, cubed"}, {"text": "2 cups chopped herbs"}, "4 dried limes"],
        "steps": ["Fry the herbs.", "Brown the lamb.", "Simmer everything for 3 hours."],
    })
    assert r.status_code == 200
    recipe = r.json()
    assert recipe["total_minutes"] == 200
    assert recipe["can_edit"] is True
    assert len(recipe["ingredients"]) == 3
    r = owner.put(f"/api/recipes/{recipe['id']}", json={"title": "Ghormeh Sabzi (Herb Stew)", "notes": "Best the next day."})
    assert r.json()["title"] == "Ghormeh Sabzi (Herb Stew)"
    assert r.json()["ingredients"][0]["text"] == "500g lamb shoulder, cubed"
    found = owner.get("/api/recipes", params={"q": "dried limes"}).json()
    assert [x["id"] for x in found] == [recipe["id"]]
    assert found[0]["has_video"] is False
    assert owner.get("/api/recipes", params={"q": "chocolate"}).json() == []
    # photo upload
    r = owner.post(f"/api/recipes/{recipe['id']}/image", files={"file": ("dish.jpg", small_jpeg(), "image/jpeg")})
    assert r.status_code == 200
    image_url = r.json()["image"]
    assert owner.get(image_url).status_code == 200


def test_text_import_without_ai(clients):
    owner, _ = clients
    text = (
        "Lentil Soup 🥣\nIngredients:\n1 cup red lentils\n1 onion, diced\n2 carrots\n4 cups stock\n"
        "Method:\n1. Soften the onion and carrot.\n2. Add lentils and stock and simmer 20 minutes.\n3. Blend until smooth."
    )
    job = owner.post("/api/imports", json={"text": text}).json()
    job = wait_for(owner, job["id"])
    assert job["status"] == "done", job["message"]
    recipe = owner.get(f"/api/recipes/{job['recipe']['id']}").json()
    assert recipe["title"] == "Lentil Soup"
    assert recipe["source_kind"] == "text"
    assert len(recipe["ingredients"]) == 4
    assert len(recipe["steps"]) == 3


def test_website_import(clients, monkeypatch, fixture_text):
    from app import images
    from app.importers import web

    owner, _ = clients
    html = fixture_text("recipe_page.html")
    monkeypatch.setattr(web, "fetch", lambda url: ("https://example.com/shawarma", html))
    monkeypatch.setattr(images, "download", lambda url, referer=None: images.save_bytes(small_jpeg()))
    job = owner.post("/api/imports", json={"url": "Check this out https://example.com/shawarma"}).json()
    job = wait_for(owner, job["id"])
    assert job["status"] == "done", job["message"]
    recipe = owner.get(f"/api/recipes/{job['recipe']['id']}").json()
    assert recipe["title"] == "Chicken Shawarma Bowls"
    assert recipe["source_kind"] == "web"
    assert recipe["image"]
    assert recipe["nutrition"]["Protein"] == "48 g"
    # importing the same link again doesn't make a duplicate
    again = wait_for(owner, owner.post("/api/imports", json={"url": "https://example.com/shawarma"}).json()["id"])
    assert again["recipe"]["id"] == recipe["id"]
    assert again["message"] == "You already saved this one."


def test_instagram_import_into_folder(clients, monkeypatch, fixture_text):
    from app import images
    from app.importers import social
    from tests.test_parsing import FakeClient

    owner, _ = clients
    folder = owner.post("/api/folders", json={"name": "Persian"}).json()
    monkeypatch.setattr(social, "_ytdlp_info", lambda url, platform: None)
    monkeypatch.setattr(social, "_client", lambda: FakeClient({"/embed/captioned/": fixture_text("instagram_embed.html")}))
    monkeypatch.setattr(images, "download", lambda url, referer=None: images.save_bytes(small_jpeg((10, 120, 60))))
    job = owner.post("/api/imports", json={"url": "https://www.instagram.com/reel/ABC123xyz/", "folder_id": folder["id"]}).json()
    job = wait_for(owner, job["id"])
    assert job["status"] == "done", job["message"]
    recipe = owner.get(f"/api/recipes/{job['recipe']['id']}").json()
    assert recipe["title"] == "Joojeh Kabab"
    assert recipe["source_kind"] == "instagram"
    assert recipe["author"] == "saffron.kitchen"
    assert recipe["folders"] == [{"id": folder["id"], "name": "Persian"}]


def test_failed_import_message(clients, monkeypatch):
    from app.importers import ImportFailed, social

    owner, _ = clients

    def refuse(url, platform):
        raise ImportFailed("Couldn't read that post.")

    monkeypatch.setattr(social, "fetch_post", refuse)
    job = wait_for(owner, owner.post("/api/imports", json={"url": "https://www.tiktok.com/@a/video/1"}).json()["id"])
    assert job["status"] == "failed"
    assert job["message"] == "Couldn't read that post."
    assert owner.delete(f"/api/imports/{job['id']}").status_code == 200


def test_photo_import_reads_text(clients):
    owner, _ = clients
    image = Image.new("RGB", (1400, 1000), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=40)  # Pillow's own, so the test runs on any computer
    lines = [
        "Simple Scones",
        "Ingredients",
        "3 cups self raising flour",
        "1 cup cream",
        "1 cup lemonade",
        "Method",
        "1. Mix everything into a soft dough.",
        "2. Cut into rounds and bake for 15 minutes.",
    ]
    for i, line in enumerate(lines):
        draw.text((60, 60 + i * 100), line, fill="black", font=font)
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=95)
    job = owner.post("/api/imports/photos", files=[("files", ("page.jpg", buf.getvalue(), "image/jpeg"))]).json()
    job = wait_for(owner, job["id"], 120)
    assert job["status"] == "done", job["message"]
    recipe = owner.get(f"/api/recipes/{job['recipe']['id']}").json()
    assert recipe["title"] == "Simple Scones"
    assert len(recipe["ingredients"]) == 3
    assert len(recipe["steps"]) == 2


def test_smart_import_uses_ollama(clients, monkeypatch):
    from app import ai, settings

    owner, _ = clients
    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "qwen2.5:3b")
    seen = {}

    def fake_chat(prompt, schema, timeout=240.0):
        seen["prompt"] = prompt
        return {
            "is_recipe": True,
            "title": "Tomato Eggs",
            "description": "",
            "servings": 2,
            "prep_minutes": 5,
            "cook_minutes": 5,
            "ingredients": [{"section": "", "text": "4 eggs"}, {"section": "", "text": "2 tomatoes"}],
            "steps": ["Scramble the eggs.", "Add the tomatoes."],
            "notes": "",
        }

    monkeypatch.setattr(ai, "_chat", fake_chat)
    try:
        assert owner.get("/api/auth/status").json()["ai_enabled"] is True
        job = wait_for(owner, owner.post("/api/imports", json={"text": "so i just cracked 4 eggs and threw in two tomatoes, sooo good"}).json()["id"])
        assert job["status"] == "done", job["message"]
        recipe = owner.get(f"/api/recipes/{job['recipe']['id']}").json()
        assert recipe["title"] == "Tomato Eggs"
        assert recipe["total_minutes"] == 10
        assert "cracked 4 eggs" in seen["prompt"]
    finally:
        settings.put("ollama_url", "")
        settings.put("ollama_model", "")


def test_cheaper_swaps(clients, monkeypatch):
    from app import ai, settings

    owner, _ = clients
    recipe = owner.post("/api/recipes", json={"title": "Steak Salad", "ingredients": ["2 eye fillet steaks", "1 bag rocket", "Olive oil"]}).json()
    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "qwen2.5:3b")
    monkeypatch.setattr(ai, "_chat", lambda prompt, schema, timeout=180.0: {"swaps": [
        {"ingredient_number": 1, "replacement": "2 rump steaks", "reason": "Rump is a cheaper cut."},
        {"ingredient_number": 9, "replacement": "nothing", "reason": "bad number"},
    ]})
    try:
        swaps = owner.post(f"/api/recipes/{recipe['id']}/cheaper").json()["swaps"]
        assert swaps == [{"index": 0, "original": "2 eye fillet steaks", "replacement": "2 rump steaks", "reason": "Rump is a cheaper cut."}]
        updated = owner.post(f"/api/recipes/{recipe['id']}/cheaper/apply", json={"swaps": [{"index": 0, "replacement": "2 rump steaks"}]}).json()
        assert updated["ingredients"][0]["text"] == "2 rump steaks"
        assert "2 eye fillet steaks → 2 rump steaks" in updated["notes"]
    finally:
        settings.put("ollama_url", "")
        settings.put("ollama_model", "")
    monkeypatch.undo()
    assert owner.post(f"/api/recipes/{recipe['id']}/cheaper").status_code == 503


def test_grocery_list_merging_and_categories(clients):
    owner, _ = clients
    lists = owner.get("/api/lists").json()
    assert [entry["name"] for entry in lists] == ["Groceries"]
    list_id = lists[0]["id"]
    recipe = owner.post("/api/recipes", json={"title": "Rice Bowl", "servings": 2, "ingredients": ["1 cup rice", "2 cloves garlic", "1 tbsp soy sauce"]}).json()
    owner.post(f"/api/lists/{list_id}/recipes", json={"recipe_id": recipe["id"], "factor": 2})
    owner.post(f"/api/lists/{list_id}/items", json={"text": "1 cup rice"})
    owner.post(f"/api/lists/{list_id}/items", json={"text": "paper towels"})
    detail = owner.get(f"/api/lists/{list_id}").json()
    by_name = {i["name"]: i for i in detail["items"]}
    assert by_name["rice"]["amount"] == "3 cups"
    assert by_name["rice"]["category"] == "Pantry"
    assert by_name["garlic"]["amount"] == "4 cloves"
    assert by_name["garlic"]["category"] == "Fruit & veg"
    assert by_name["paper towels"]["category"] == "Household"
    item = by_name["garlic"]
    owner.put(f"/api/lists/{list_id}/items/{item['id']}", json={"checked": True, "uid": item["uid"]})
    owner.post(f"/api/lists/{list_id}/clear", json={"which": "checked"})
    names = [i["name"] for i in owner.get(f"/api/lists/{list_id}").json()["items"]]
    assert "garlic" not in names


def test_meal_plan_to_list(clients):
    owner, _ = clients
    recipe = owner.post("/api/recipes", json={"title": "Pancakes", "ingredients": ["2 eggs", "1 cup milk"]}).json()
    assert owner.post("/api/plan", json={"day": "2026-12-21", "slot": "breakfast", "recipe_id": recipe["id"]}).status_code == 200
    assert owner.post("/api/plan", json={"day": "2026-12-22", "slot": "Dinner", "note": "Leftovers"}).status_code == 200
    week = owner.get("/api/plan", params={"start": "2026-12-21"}).json()
    assert len(week["entries"]) == 2
    assert week["entries"][0]["slot"] == "Breakfast"
    new_list = owner.post("/api/lists", json={"name": "Weekend shop"}).json()
    result = owner.post("/api/plan/to-list", json={"start": "2026-12-21", "days": 7, "list_id": new_list["id"]}).json()
    assert result == {"recipes": 1, "items": 2, "at_home": []}
    entry_id = week["entries"][1]["id"]
    owner.put(f"/api/plan/{entry_id}", json={"day": "2026-12-23"})
    assert owner.get("/api/plan", params={"start": "2026-12-23", "days": 1}).json()["entries"][0]["note"] == "Leftovers"


def test_shared_folder_and_list_with_invite(clients):
    owner, guest = clients
    folder = owner.post("/api/folders", json={"name": "Family dinners"}).json()
    recipe = owner.post("/api/recipes", json={"title": "Kuku Sabzi", "ingredients": ["6 eggs", "2 cups herbs"]}).json()
    owner.post(f"/api/folders/{folder['id']}/recipes", json={"recipe_id": recipe["id"]})
    invite = owner.post(f"/api/folders/{folder['id']}/invite").json()
    assert "/join/" in invite["url"]
    info = guest.get(f"/api/invites/{invite['code']}").json()
    assert info == {"kind": "folder", "target_id": folder["id"], "name": "Family dinners", "inviter": "Sam"}
    r = guest.post("/api/auth/register", json={"username": "alex", "password": "secret456", "display_name": "Alex", "invite": invite["code"]})
    assert r.status_code == 200
    # Alex sees the shared folder and its recipe, but can't edit Sam's recipe
    folders = guest.get("/api/folders").json()
    assert [f["name"] for f in folders] == ["Family dinners"]
    assert folders[0]["shared"] is True
    seen = guest.get(f"/api/recipes/{recipe['id']}").json()
    assert seen["can_edit"] is False
    assert guest.put(f"/api/recipes/{recipe['id']}", json={"title": "x"}).status_code == 403
    # she can add her own recipe to the shared folder
    hers = guest.post("/api/recipes", json={"title": "Alex's Salad", "ingredients": ["1 cucumber"]}).json()
    assert guest.post(f"/api/folders/{folder['id']}/recipes", json={"recipe_id": hers["id"]}).status_code == 200
    names = [r["title"] for r in owner.get(f"/api/folders/{folder['id']}").json()["recipes"]]
    assert set(names) == {"Kuku Sabzi", "Alex's Salad"}
    # a copy becomes hers to edit
    copy_id = guest.post(f"/api/recipes/{recipe['id']}/copy").json()["id"]
    assert guest.put(f"/api/recipes/{copy_id}", json={"title": "Kuku (mine)"}).json()["can_edit"] is True
    # a private recipe stays private
    private = owner.post("/api/recipes", json={"title": "Secret Sauce"}).json()
    assert guest.get(f"/api/recipes/{private['id']}").status_code == 404
    # shared grocery list
    list_id = owner.get("/api/lists").json()[0]["id"]
    list_invite = owner.post(f"/api/lists/{list_id}/invite").json()
    assert guest.post(f"/api/invites/{list_invite['code']}/accept").json()["kind"] == "list"
    guest.post(f"/api/lists/{list_id}/items", json={"text": "2 lemons"})
    owner_items = [i["name"] for i in owner.get(f"/api/lists/{list_id}").json()["items"]]
    assert "lemons" in owner_items
    # members can leave
    me = guest.get("/api/auth/status").json()["user"]
    assert guest.delete(f"/api/folders/{folder['id']}/members/{me['id']}").status_code == 200
    assert guest.get("/api/folders").json() == []


def test_public_share_link(clients):
    owner, guest = clients
    recipe = owner.post("/api/recipes", json={"title": "Sholeh Zard", "ingredients": ["1 cup rice", "2 cups sugar"], "steps": ["Cook slowly."]}).json()
    link = owner.post(f"/api/recipes/{recipe['id']}/share").json()
    assert link["url"].endswith(f"/s/{link['token']}")
    anonymous = TestClient(owner.app)
    page = anonymous.get(f"/s/{link['token']}")
    assert page.status_code == 200
    assert "Sholeh Zard" in page.text and "2 cups sugar" in page.text
    saved = guest.post(f"/api/shared/{link['token']}/save").json()
    assert guest.get(f"/api/recipes/{saved['id']}").json()["title"] == "Sholeh Zard"
    owner.delete(f"/api/recipes/{recipe['id']}/share")
    assert anonymous.get(f"/s/{link['token']}").status_code == 404


def test_admin_people_and_settings(clients):
    owner, guest = clients
    people = owner.get("/api/users").json()
    assert {p["username"] for p in people} == {"sam", "alex"}
    assert guest.get("/api/users").status_code == 403
    assert owner.post("/api/users", json={"username": "arash", "password": "secret789", "display_name": "Arash"}).status_code == 200
    _chose_own_password("arash")
    assert owner.post("/api/users", json={"username": "ARASH", "password": "secret789"}).status_code == 409
    saved = owner.put("/api/settings", json={"ollama_url": "192.168.1.50:11434", "ollama_model": "qwen2.5:3b", "transcribe": False}).json()
    assert saved["ollama_url"] == "http://192.168.1.50:11434"
    assert saved["transcribe"] is False
    owner.put("/api/settings", json={"ollama_url": "", "ollama_model": ""})
    r = owner.post("/api/settings/instagram-cookies", files={"file": ("cookies.txt", b"# Netscape HTTP Cookie File\n.instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tabc\n", "text/plain")})
    assert r.status_code == 200
    assert owner.get("/api/settings").json()["instagram_cookies"] is True
    owner.delete("/api/settings/instagram-cookies")


def test_password_change_and_logout(clients):
    owner, _ = clients
    assert owner.put("/api/me/password", json={"current_password": "nope", "new_password": "newsecret1"}).status_code == 400
    assert owner.put("/api/me/password", json={"current_password": "secret123", "new_password": "newsecret1"}).status_code == 200
    owner.post("/api/auth/logout")
    assert owner.get("/api/recipes").status_code == 401
    assert owner.post("/api/auth/login", json={"username": "Sam", "password": "newsecret1"}).status_code == 200


def test_delete_recipe(clients):
    owner, _ = clients
    recipe = owner.post("/api/recipes", json={"title": "Temporary"}).json()
    assert owner.delete(f"/api/recipes/{recipe['id']}").status_code == 200
    assert owner.get(f"/api/recipes/{recipe['id']}").status_code == 404


def test_phone_app_token_and_pages(app_module, clients):
    owner, _ = clients
    phone = TestClient(app_module.app)
    token = phone.post("/api/auth/login", json={"username": "sam", "password": "newsecret1"}).json()["token"]
    phone.cookies.clear()
    assert phone.get("/api/recipes").status_code == 401
    headers = {"Authorization": f"Bearer {token}"}
    assert phone.get("/api/recipes", headers=headers).status_code == 200
    recipe = phone.post("/api/recipes", json={"title": "Doogh"}, headers=headers).json()
    link = phone.post(f"/api/recipes/{recipe['id']}/share", headers=headers).json()
    page = phone.get(f"/s/{link['token']}")
    assert f"dishstash://shared/{link['token']}?server=http%3A%2F%2Ftestserver" in page.text
    folder = phone.post("/api/folders", json={"name": "Drinks"}, headers=headers).json()
    invite = phone.post(f"/api/folders/{folder['id']}/invite", headers=headers).json()
    join = phone.get(f"/join/{invite['code']}")
    assert join.status_code == 200
    assert "Drinks" in join.text and f"dishstash://join/{invite['code']}?server=" in join.text
    assert phone.get("/join/not-a-code").status_code == 404
    assert phone.get("/").status_code == 200
    privacy = phone.get("/privacy")
    assert privacy.status_code == 200 and "Limited Use" in privacy.text, "the privacy page Google asks for"
    phone.post("/api/auth/logout", headers=headers)
    assert phone.get("/api/recipes", headers=headers).status_code == 401


def test_instagram_tiktok_and_facebook_sign_in_from_the_app(clients):
    """Each person's sign-ins are their own. Someone without one imports public posts only, unless the admin
    shares theirs; then the import says whose sign-in it used."""
    from app import logins

    owner, guest = clients
    me = owner.get("/api/auth/status").json()["user"]["id"]
    them = guest.get("/api/auth/status").json()["user"]["id"]
    cookies = "csrftoken=abc123; ds_user_id=42; sessionid=42%3Asecret%3A1; mid=Zz"
    assert owner.post("/api/settings/login/instagram", json={"cookies": "csrftoken=abc123; mid=Zz"}).status_code == 400
    assert owner.post("/api/settings/login/youtube", json={"cookies": cookies}).status_code == 404

    saved = owner.post("/api/settings/login/instagram", json={"cookies": cookies}).json()
    assert saved["instagram_login"] is True and saved["tiktok_login"] is False
    lines = logins.path_for(me, "instagram").read_text().splitlines()
    assert lines[0] == "# Netscape HTTP Cookie File"
    rows = [line.split("\t") for line in lines if line and not line.startswith("#")]
    assert ["sessionid", "42%3Asecret%3A1"] in [row[5:] for row in rows]
    assert all(row[0] == ".instagram.com" and len(row) == 7 for row in rows)
    assert oct(logins.path_for(me, "instagram").stat().st_mode & 0o777) == "0o600"

    # The other person has no sign-in of their own, and doesn't get the admin's.
    theirs = guest.get("/api/settings").json()
    assert theirs["instagram_login"] is False and theirs["shared_logins"] == []
    with logins.acting_for(them):
        assert logins.current("instagram") is None
    with logins.acting_for(me):
        assert logins.current("instagram") == logins.path_for(me, "instagram")

    # Only the admin can share theirs; then it is used for them, and the import says whose.
    assert guest.put("/api/settings/logins-shared", json={"shared": True}).status_code == 403
    assert owner.put("/api/settings/logins-shared", json={"shared": True}).json()["logins_shared"] is True
    try:
        theirs = guest.get("/api/settings").json()
        assert theirs["shared_logins"] == ["Instagram"] and theirs["shared_by"] == "Sam"
        with logins.acting_for(them):
            assert logins.current("instagram") == logins.path_for(me, "instagram")
            assert logins.used_shared() == ("Sam's Instagram sign-in",)
            assert logins.current("tiktok") is None
        # Their own sign-in always comes first.
        assert guest.post("/api/settings/login/instagram", json={"cookies": cookies}).json()["instagram_login"] is True
        with logins.acting_for(them):
            assert logins.current("instagram") == logins.path_for(them, "instagram")
            assert logins.used_shared() == ()
        assert guest.delete("/api/settings/login/instagram").json()["instagram_login"] is False
        assert logins.has(me, "instagram")  # signing themselves out never touches the admin's
    finally:
        owner.put("/api/settings/logins-shared", json={"shared": False})

    saved = owner.post("/api/settings/login/tiktok", json={"cookies": "ttwid=1; sid_tt=abc; sessionid=abc"}).json()
    assert saved["tiktok_login"] is True
    assert ".tiktok.com\tTRUE\t/\tTRUE" in logins.path_for(me, "tiktok").read_text()

    assert owner.post("/api/settings/login/facebook", json={"cookies": "datr=x; fr=y"}).status_code == 400
    saved = owner.post("/api/settings/login/facebook", json={"cookies": "datr=x; c_user=1000123; xs=12%3Aabc"}).json()
    assert saved["facebook_login"] is True
    assert ".facebook.com\tTRUE\t/\tTRUE" in logins.path_for(me, "facebook").read_text()
    assert owner.delete("/api/settings/login/facebook").json()["facebook_login"] is False

    assert owner.delete("/api/settings/login/instagram").json()["instagram_login"] is False
    assert owner.delete("/api/settings/login/tiktok").json()["tiktok_login"] is False
    assert not logins.path_for(me, "tiktok").exists()

    # A sign-in saved before they were per person was the admin's: it moves to the admin.
    from app import db

    (db.DATA_DIR / "tiktok_cookies.txt").write_text("# Netscape HTTP Cookie File\n")
    logins.migrate()
    assert not (db.DATA_DIR / "tiktok_cookies.txt").exists() and logins.has(me, "tiktok")
    owner.delete("/api/settings/login/tiktok")


def test_instagram_video_is_listened_to_with_the_caption(clients, monkeypatch):
    from app import ai, db, images, settings, videos
    from app.importers import social
    from tests.test_parsing import PERSIAN_CAPTION, VIDEO_LINK, FakeClient, embed_page_with_context_json

    owner, _ = clients
    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "qwen3:4b")
    settings.put("transcribe", "true")
    heard = {}

    def fake_fetch(page_url, platform, video_url=""):
        heard["video_url"] = video_url
        name = "a1b2c3d4e5f6a1b2c3d4e5f6.mp4"
        (db.VIDEO_DIR / name).write_bytes(b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 40)
        return name

    def fake_transcribe(media):
        heard["listened_to"] = media.name
        return "اول حرارت بالا، بعد از پنج دقیقه زیر و رو کنید"

    def fake_chat(prompt, schema, timeout=240.0):
        heard.setdefault("prompts", []).append(prompt)
        if schema is ai.META_SCHEMA:
            return {"title": "کباب دو رنگ", "description": "", "servings": 0, "prep_minutes": 0, "cook_minutes": 0, "is_recipe": True}
        if schema is ai.PART_SCHEMA and 'called "کوبیده مرغ"' in prompt:
            return {"ingredients": ["نصف یک سینه مرغ کامل", "جعفری یک فنجون خرد شده"], "steps": []}
        if schema is ai.PART_SCHEMA and 'called "کوبیده"' in prompt:
            return {"ingredients": ["۳۵۰ گرم چرخ کرده"], "steps": []}
        if schema is ai.TIPS_SCHEMA:
            assert "اول حرارت بالا" in prompt
            return {"steps": ["با حرارت بالا شروع کنید.", "بعد از پنج دقیقه زیر و رو کنید."], "notes": ""}
        raise AssertionError(f"unexpected request: {prompt[:120]}")

    monkeypatch.setattr(social, "_ytdlp_info", lambda url, platform: None)
    monkeypatch.setattr(social, "_client", lambda: FakeClient({"/embed/captioned/": embed_page_with_context_json()}))
    monkeypatch.setattr(videos, "fetch", fake_fetch)
    monkeypatch.setattr(social, "transcribe", fake_transcribe)
    monkeypatch.setattr(ai, "_chat", fake_chat)
    monkeypatch.setattr(images, "download", lambda url, referer=None: images.save_bytes(small_jpeg((150, 60, 20))))
    try:
        started = owner.post("/api/imports", json={"url": "https://www.instagram.com/reel/Ddyg27bohEr/"})
        assert started.status_code == 200, started.text
        job = wait_for(owner, started.json()["id"])
        assert job["status"] == "done", job["message"]
        recipe = owner.get(f"/api/recipes/{job['recipe']['id']}").json()
        assert recipe["title"] == "کباب دو رنگ"
        assert recipe["author"] == "food_.arezou"
        assert heard["video_url"] == VIDEO_LINK
        assert heard["listened_to"] == "a1b2c3d4e5f6a1b2c3d4e5f6.mp4"
        assert recipe["video"].startswith("/videos/a1b2c3d4e5f6a1b2c3d4e5f6.mp4?t=")
        whole = owner.get(recipe["video"])
        assert whole.status_code == 200 and len(whole.content) == 12 + 256 * 40
        part = owner.get(recipe["video"], headers={"Range": "bytes=0-11"})
        assert part.status_code == 206 and part.content == b"\x00\x00\x00\x18ftypmp42"  # the player can seek
        listed = {x["id"]: x for x in owner.get("/api/recipes").json()}
        assert listed[recipe["id"]]["has_video"] is True  # the home screen marks it as a video
        meta_prompt = heard["prompts"][0]
        assert PERSIAN_CAPTION.splitlines()[0] in meta_prompt
        assert "What is said in the video:\nاول حرارت بالا" in meta_prompt
        assert all("The text is in Persian (Farsi)" in prompt for prompt in heard["prompts"])
        assert len(heard["prompts"]) == 4  # the post, two kebab parts, and the video's spoken steps
        assert [(i["group"], i["text"]) for i in recipe["ingredients"]] == [
            ("کوبیده مرغ", "نصف یک سینه مرغ کامل"),
            ("کوبیده مرغ", "جعفری یک فنجون خرد شده"),
            ("کوبیده", "۳۵۰ گرم چرخ کرده"),
        ]
        assert [s["text"] for s in recipe["steps"]] == ["با حرارت بالا شروع کنید.", "بعد از پنج دقیقه زیر و رو کنید."]
        owner.delete(f"/api/recipes/{recipe['id']}")
        assert not (db.VIDEO_DIR / "a1b2c3d4e5f6a1b2c3d4e5f6.mp4").exists()
    finally:
        settings.put("ollama_url", "")
        settings.put("ollama_model", "")


def test_ollama_request_is_capped_and_thinking_is_off(monkeypatch):
    from app import ai, settings

    sent = {}

    class Response:
        status_code = 200

        def json(self):
            return {"message": {"content": '{"is_recipe": true}'}, "done_reason": "stop"}

    class Client:
        def __init__(self, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def request(self, method, url, json):
            sent.update(json)
            return Response()

    from app import ai_providers

    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "qwen3:4b")
    monkeypatch.setattr(ai_providers.httpx, "Client", Client)
    monkeypatch.setattr(ai_providers, "_can_think", lambda url, model, owner=None: True)
    try:
        assert ai._chat("hello", {"type": "object"}) == {"is_recipe": True}
        assert sent["options"]["num_predict"] == ai.MAX_ANSWER_TOKENS
        assert sent["think"] is False
        monkeypatch.setattr(ai_providers, "_can_think", lambda url, model, owner=None: False)
        sent.clear()
        ai._chat("hello", {"type": "object"})
        assert "think" not in sent
    finally:
        settings.put("ollama_url", "")
        settings.put("ollama_model", "")


def test_failed_import_removes_its_saved_video(clients, monkeypatch):
    from app import db, videos
    from app.importers import pipeline, social

    owner, _ = clients
    name = "f0f0f0f0f0f0f0f0f0f0f0f0.mp4"
    post = social.Post(url="https://www.instagram.com/p/NoRecipe1/", platform="instagram", caption="Just look at this view 😍", is_video=True)
    monkeypatch.setattr(social, "fetch_post", lambda url, platform: post)

    def fake_fetch(page_url, platform, video_url=""):
        (db.VIDEO_DIR / name).write_bytes(b"video")
        return name

    monkeypatch.setattr(videos, "fetch", fake_fetch)
    monkeypatch.setattr(pipeline, "_structure", lambda *a, **k: None)
    job = wait_for(owner, owner.post("/api/imports", json={"url": post.url}).json()["id"])
    assert job["status"] == "failed"
    assert not (db.VIDEO_DIR / name).exists()


def test_a_video_that_cant_be_saved_says_why_on_the_import(clients, monkeypatch):
    import sys
    import types

    from app import videos
    from app.importers import social

    owner, _ = clients
    post = social.Post(url="https://www.tiktok.com/@wokstar/video/7300000000000000001", platform="tiktok",
                       caption="Garlic noodles\nIngredients\n200g noodles\n4 cloves garlic\nMethod\nBoil the noodles.\nFry the garlic.",
                       is_video=True)
    monkeypatch.setattr(social, "fetch_post", lambda url, platform: post)

    class Refusing:
        def __init__(self, options):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def download(self, urls):
            raise Exception("\x1b[0;31mERROR:\x1b[0m [TikTok] 7300000000000000001: Your IP address is blocked from accessing this post")

    fake = types.ModuleType("yt_dlp")
    fake.YoutubeDL = Refusing
    fake.utils = types.SimpleNamespace(match_filter_func=lambda text: None)
    monkeypatch.setitem(sys.modules, "yt_dlp", fake)
    started = owner.post("/api/imports", json={"url": post.url})
    assert started.status_code == 200, started.text
    job = wait_for(owner, started.json()["id"])
    assert job["status"] == "done", job
    assert job["message"] == ("Saved without its TikTok video: the download failed: "
                              "Your IP address is blocked from accessing this post."), job["message"]
    assert videos.problem() == ""  # nothing carried over outside that import


def test_a_post_nobody_could_read_says_what_the_site_answered(clients, monkeypatch):
    import sys
    import types

    from app.importers import social

    owner, _ = clients
    url = "https://www.tiktok.com/@.cookwithbrooke/video/7695916824193535263"

    class Refusing:
        def __init__(self, options):
            assert "no_warnings" not in options and options["logger"], "yt-dlp's warnings reach the log"

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download=False):
            raise Exception("ERROR: [TikTok] 7695916824193535263: Video not available, status code 0; please report "
                            "this issue on https://github.com/yt-dlp/yt-dlp/issues?q= , filling out the appropriate "
                            "issue template. Confirm you are on the latest version using  yt-dlp -U")

    fake = types.ModuleType("yt_dlp")
    fake.YoutubeDL = Refusing
    monkeypatch.setitem(sys.modules, "yt_dlp", fake)
    monkeypatch.setattr(social, "_tiktok_oembed", lambda url: None)
    monkeypatch.setattr(social, "_open_graph", lambda url, platform: social.Post(url=url, platform=platform))
    started = owner.post("/api/imports", json={"url": url})
    assert started.status_code == 200, started.text
    job = wait_for(owner, started.json()["id"])
    assert job["status"] == "failed"
    assert job["message"] == "Couldn't read that TikTok post. TikTok answered: Video not available, status code 0.", job["message"]


def test_tiktok_is_asked_as_a_desktop_browser_and_again_without_the_sign_in(tmp_path, monkeypatch):
    import sys
    import types

    from app import db, logins, videos
    from app.importers import social

    asked = []

    class Fake:
        def __init__(self, options):
            self.options = options
            asked.append(options)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def _refuse_signed_in(self):
            if "cookiefile" in self.options and "tiktok.*" in self.options["allowed_extractors"]:
                raise Exception("ERROR: [TikTok] 77: Video not available, status code 0; please report this issue")

        def extract_info(self, url, download=False):
            self._refuse_signed_in()
            return {"description": "Garlic noodles", "duration": 9, "webpage_url": url}

        def download(self, urls):
            self._refuse_signed_in()
            path = self.options["outtmpl"].replace("%(ext)s", "mp4")
            open(path, "wb").write(b"\0\0\0\x18ftypmp42" + b"\0" * 64)

    fake = types.ModuleType("yt_dlp")
    fake.YoutubeDL = Fake
    fake.utils = types.SimpleNamespace(match_filter_func=lambda text: None)
    monkeypatch.setitem(sys.modules, "yt_dlp", fake)
    monkeypatch.setattr(social.net, "check_url", lambda url: None)
    monkeypatch.setattr(logins, "current", lambda platform: tmp_path / "cookies.txt")

    url = "https://www.tiktok.com/@chef/video/77"
    assert social._ytdlp_info(url, "tiktok")["description"] == "Garlic noodles"
    assert social.read_problem() == ""
    assert ["cookiefile" in o for o in asked] == [True, False]
    name = videos.download_with_ytdlp(url, "tiktok")
    assert name and videos.problem() == ""
    (db.VIDEO_DIR / name).unlink()
    # a phone's User-Agent gets TikTok's phone page, with no video in it
    assert all("http_headers" not in o for o in asked)

    asked.clear()
    social._ytdlp_info("https://www.instagram.com/reel/abc/", "instagram")
    assert len(asked) == 1 and asked[0]["http_headers"]["User-Agent"] == social.BROWSER_UA and "cookiefile" in asked[0]


def test_youtube_videos_take_picture_and_sound_apart_within_the_size_limit():
    import yt_dlp

    from app import videos
    from app.importers import social

    def picture(id, height, mb, codec="avc1.64002a"):
        return {"format_id": id, "ext": "mp4", "vcodec": codec, "acodec": "none", "height": height, "filesize": mb * 1024 ** 2,
                "url": "https://x/" + id, "protocol": "https"}

    sound = {"format_id": "140", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "url": "https://x/140", "protocol": "https"}
    small = {"format_id": "18", "ext": "mp4", "vcodec": "avc1.42001E", "acodec": "mp4a.40.2", "height": 360,
             "url": "https://x/18", "protocol": "https"}

    def chosen(formats, platform="youtube"):
        with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
            pick = ydl.build_format_selector(videos._format(platform))
            found = list(pick({"formats": formats, "has_merged_format": any(f is small for f in formats),
                               "incomplete_formats": all(f is not small for f in formats)}))
        return found[0]["format_id"] if found else None

    apart = [sound, picture("136", 720, 40), picture("137", 1080, 90), picture("401", 2160, 500, "av01.0.12M.08")]
    assert chosen(apart) == "137+140"  # what used to end in "Requested format is not available"
    assert chosen([small, *apart]) == "137+140"
    assert chosen([sound, picture("136", 720, 40), picture("137", 1080, 400)]) == "136+140"
    assert chosen([small]) == "18"
    # a stream in many small parts has no size of its own; what it's worked out to be counts like one (31 Dec: 386 MB came in)
    parts = {"format_id": "301", "ext": "mp4", "vcodec": "avc1.64002a", "acodec": "mp4a.40.2", "height": 1080, "protocol": "m3u8_native",
             "url": "https://x/301", "filesize_approx": 700 * 1024 ** 2}
    assert chosen([small, {**parts, "format_id": "300", "height": 720, "filesize_approx": 300 * 1024 ** 2}, parts]) == "300"
    assert chosen([small, parts]) == "18"
    assert chosen([parts]) == "301"  # nothing else: it's tried, and stopped when it is too big after all
    assert chosen([small], "instagram") == "18"
    assert social.ytdlp_identity("youtube") == {}
    assert social.short_error(Exception("ERROR: [youtube] abc-1: Requested format is not available. Use --list-formats "
                                        "for a list of available formats")) == "Requested format is not available"


def test_older_database_gets_the_video_column(tmp_path, monkeypatch):
    import sqlite3

    from app import db

    old = tmp_path / "old"
    old.mkdir()
    c = sqlite3.connect(old / "dishstash.db")
    c.execute("CREATE TABLE recipes (id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL, title TEXT NOT NULL, "
              "description TEXT NOT NULL DEFAULT '', image TEXT, source_url TEXT NOT NULL DEFAULT '', "
              "source_kind TEXT NOT NULL DEFAULT 'manual', author TEXT NOT NULL DEFAULT '', servings INTEGER, "
              "yields_text TEXT NOT NULL DEFAULT '', prep_minutes INTEGER, cook_minutes INTEGER, total_minutes INTEGER, "
              "ingredients TEXT NOT NULL DEFAULT '[]', steps TEXT NOT NULL DEFAULT '[]', nutrition TEXT NOT NULL DEFAULT '{}', "
              "notes TEXT NOT NULL DEFAULT '', share_token TEXT UNIQUE, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
    c.commit()
    c.close()
    monkeypatch.setattr(db, "DATA_DIR", old)
    monkeypatch.setattr(db, "IMAGE_DIR", old / "images")
    monkeypatch.setattr(db, "VIDEO_DIR", old / "videos")
    monkeypatch.setattr(db, "DB_PATH", old / "dishstash.db")
    db.reset_connection()
    try:
        db.init()
        assert "video" in [row[1] for row in db.conn().execute("PRAGMA table_info(recipes)")]
        assert (old / "videos").is_dir()
    finally:
        db.reset_connection()


from tests.test_ai_providers import Answer, FakeWeb, clean_ai  # noqa: E402,F401  (clean_ai is a fixture)


def test_ai_test_saves_the_key_switches_it_on_and_never_shows_it(clients, clean_ai, monkeypatch):
    from app import ai_providers, settings

    owner, guest = clients
    web = FakeWeb({
        "api.anthropic.com/v1/models": Answer(200, {"data": [{"id": "claude-sonnet-5-5"}, {"id": "claude-haiku-5-5"}, {"id": "claude-opus-5-5"}]}),
        "api.anthropic.com/v1/messages": Answer(200, {"content": [{"type": "text", "text": '{"ok": true}'}]}),
        "api.openai.com/v1/models": Answer(401, {"error": {"message": "Incorrect API key"}}),
    })
    monkeypatch.setattr(ai_providers.httpx, "Client", web)
    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "gemma3:4b")

    # Someone else's test saves their own key, never the server's.
    theirs = guest.post("/api/settings/ai/claude/test", json={"key": "sk-ant-guest-1111"}).json()
    assert next(p for p in theirs["ai_providers"] if p["kind"] == "claude")["key_hint"] == "…1111"
    assert "transcribe" not in theirs and "instagram_cookies" not in theirs  # the server's own settings stay the admin's
    assert ai_providers.load("claude").key == ""
    assert guest.delete("/api/settings/ai/claude").status_code == 200
    saved = owner.post("/api/settings/ai/claude/test", json={"key": "sk-ant-secret-9999"}).json()
    claude = saved["ai_providers"][0]
    assert claude["kind"] == "claude"  # a newly added AI goes first
    assert claude["enabled"] is True and claude["ready"] is True
    assert claude["model"] == "claude-haiku-5-5"  # the cheap, quick one by default
    assert claude["key_hint"] == "…9999"
    assert "sk-ant-secret-9999" not in json.dumps(owner.get("/api/settings").json())
    assert owner.get("/api/auth/status").json()["ai_enabled"] is True

    refused = owner.post("/api/settings/ai/openai/test", json={"key": "sk-wrong-0000"})
    assert refused.status_code == 400 and "refused the key" in refused.json()["detail"]
    assert ai_providers.load("openai").key == ""  # a key that failed is not kept

    changed = owner.put("/api/settings/ai/claude", json={"model": "claude-sonnet-5-5", "enabled": False}).json()
    claude = next(p for p in changed["ai_providers"] if p["kind"] == "claude")
    assert claude["model"] == "claude-sonnet-5-5" and claude["enabled"] is False
    assert owner.put("/api/settings/ai/claude", json={"model": "made-up"}).status_code == 400
    assert owner.put("/api/settings/ai/gemini", json={"enabled": True}).status_code == 400  # not tested yet

    ordered = owner.put("/api/settings/ai-order", json={"order": ["ollama", "claude"]}).json()
    assert [p["kind"] for p in ordered["ai_providers"]] == ["ollama", "claude", "gemini", "openai"]

    removed = owner.delete("/api/settings/ai/claude").json()
    claude = next(p for p in removed["ai_providers"] if p["kind"] == "claude")
    assert claude["has_key"] is False and claude["enabled"] is False


from tests.test_nutrition import fake_ai, small_table  # noqa: E402,F401  (small_table is a fixture)


def test_nutrition_runs_in_the_background_and_is_kept_with_the_recipe(clients, small_table, monkeypatch):
    from app import ai, settings

    owner, _ = clients
    recipe = owner.post("/api/recipes", json={"title": "Chicken and onion", "servings": 2,
                                              "ingredients": ["500g chicken breast", "1 onion"]}).json()
    assert owner.post(f"/api/recipes/{recipe['id']}/nutrition").status_code == 503  # no AI on

    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "gemma3:4b")
    monkeypatch.setattr(ai, "_chat", fake_ai(
        {"servings": 2, "items": [{"number": 1, "food": "chicken breast raw", "grams": 500}, {"number": 2, "food": "onion raw", "grams": 150}]},
        {"picks": [{"number": 1, "choice": 1}, {"number": 2, "choice": 1}]},
    ))
    try:
        started = owner.post(f"/api/recipes/{recipe['id']}/nutrition").json()
        assert started["status"] in ("working", "done")
        for _ in range(100):
            state = owner.get(f"/api/recipes/{recipe['id']}/nutrition").json()
            if state["status"] != "working":
                break
            time.sleep(0.05)
        assert state["status"] == "done", state
        assert state["estimate"]["per_serving"]["kcal"] == 330
        assert owner.get(f"/api/recipes/{recipe['id']}").json()["nutrition_estimate"]["per_serving"]["kcal"] == 330

        # Changing the ingredients makes the old numbers wrong, so they are cleared.
        full = owner.get(f"/api/recipes/{recipe['id']}").json()
        owner.put(f"/api/recipes/{recipe['id']}", json={**full, "ingredients": ["500g chicken breast", "2 onions"]})
        assert owner.get(f"/api/recipes/{recipe['id']}").json()["nutrition_estimate"] is None
    finally:
        settings.put("ollama_url", "")
        settings.put("ollama_model", "")



def test_the_server_log_is_kept_for_the_app_and_hides_keys(clients):
    import logging

    from app import logbook

    owner, guest = clients
    logbook.setup()
    logging.getLogger("dishstash.ai").warning("Google Gemini didn't answer: key AIzaSyA1234567890abcdefghijklmnop was refused")
    logging.getLogger("dishstash.imports").info("Saved a recipe")
    assert guest.get("/api/logs").status_code == 403
    access = logging.getLogger("uvicorn.access")
    access.setLevel(logging.INFO)
    access.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:0", "GET", "/videos/gone.mp4", "1.1", 404)  # kept
    access.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:0", "GET", "/api/recipes/777777", "1.1", 404)  # the next line has more
    owner.get("/api/recipes/999999", headers={"X-Dishstash-Device": "Google Pixel"})
    access.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:0", "GET", "/api/lists/1", "1.1", 200)  # left out

    lines = owner.get("/api/logs").json()["lines"]
    texts = [line["message"] for line in lines]
    assert any("Google Gemini didn't answer: key [hidden] was refused" in t for t in texts)
    assert not any("AIzaSy" in t for t in texts)
    assert any("/videos/gone.mp4" in t and line["level"] == "warning" for t, line in zip(texts, lines))
    assert not any("777777" in t for t in texts)
    refused = next(line for line in lines if "GET /api/recipes/999999 failed (404)" in line["message"])
    assert not refused["message"].startswith("Sam: GET")  # the reason comes first
    assert refused["level"] == "warning" and refused["message"].startswith("Sam: ")
    assert "Google Pixel · 0." in refused["message"] and len(refused["message"].split("\n")) == 3  # the reason, then the phone
    assert not any("/api/lists/1" in t for t in texts)  # requests that worked are left out
    problems = owner.get("/api/logs", params={"problems": True}).json()["lines"]
    assert problems and all(line["level"] in ("warning", "error") for line in problems)
    about = owner.get("/api/logs").json()["about"]
    assert about["Server"].startswith("Dishstash ") and "recipes" in about["Kept"] and "free of" in about["Disk"]
    last = owner.get("/api/logs").json()["last"]
    assert "about" not in owner.get("/api/logs", params={"since": last}).json()
    logging.getLogger("dishstash").info("A newer line")
    newer = owner.get("/api/logs", params={"since": last}).json()["lines"]
    assert [line["message"] for line in newer][-1] == "A newer line"
    assert (logbook.db.DATA_DIR / "logs" / "dishstash.log").read_text().count("[hidden]") >= 1


def test_persian_ingredients_each_get_their_own_grocery_row(clients):
    # Seen 2026-12-18: "Added 10 item(s)" in the log, but the list grew by one row: every Persian name matched
    # every other one, because the matching key kept only a-z and 0-9.
    owner, _ = clients
    list_id = owner.post("/api/lists", json={"name": "Lasagne"}).json()["id"]
    lines = ["پیاز", "کرفس", "هویج", "رب گوجه ۳ قاشق غذاخوری", "کره ۲۰ گرم", "آرد گندم ۴ ق‌غ", "نمک ۱ ق‌چ", "کره ۱۰ گرم"]
    recipe = owner.post("/api/recipes", json={"title": "لازانیا", "ingredients": lines}).json()
    owner.put("/api/me/pantry", json={"foods": []})  # so the salt goes on too
    r = owner.post(f"/api/lists/{list_id}/recipes", json={"recipe_id": recipe["id"]})
    assert r.json() == {"added": 8, "at_home": []}
    items = owner.get(f"/api/lists/{list_id}").json()["items"]
    names = sorted(item["name"] for item in items)
    assert names == sorted(["onions", "celery", "carrots", "tomato paste", "butter", "flour", "salt"]), names
    by_name = {item["name"]: item["amount"] for item in items}
    assert by_name["flour"] == "4 tbsp" and by_name["salt"] == "1 tsp"  # ق‌غ and ق‌چ are spoons
    assert by_name["butter"] == "30 g" and by_name["tomato paste"] == "3 tbsp"  # the amount after the name is read
    # the same thing again still adds up on one row
    owner.post(f"/api/lists/{list_id}/recipes", json={"recipe_id": recipe["id"]})
    again = {item["name"]: item["amount"] for item in owner.get(f"/api/lists/{list_id}").json()["items"]}
    assert len(again) == 7 and again["butter"] == "60 g"


def test_limits_per_person_for_ai_and_storage(clients, monkeypatch):
    """The admin sets, per person, how many AI uses a day and how much room their videos and photos may take.
    Over the AI limit a recipe is still saved but read without AI; over the storage limit it is saved without
    its video. The admin is never limited."""
    from app import ai, settings, videos
    from app.importers import pipeline, social

    owner, _ = clients
    assert owner.post("/api/users", json={"username": "lina", "password": "secret789", "display_name": "Lina"}).status_code == 200
    _chose_own_password("lina")
    lina = TestClient(owner.app)
    assert lina.post("/api/auth/login", json={"username": "lina", "password": "secret789"}).status_code == 200
    lina_id = next(p["id"] for p in owner.get("/api/users").json() if p["username"] == "lina")
    me = next(p for p in owner.get("/api/users").json() if p["is_you"])

    # Nobody has a limit until the admin sets one; only the admin can, and never on the admin.
    row = next(p for p in owner.get("/api/users").json() if p["id"] == lina_id)
    assert row["ai_daily_limit"] is None and row["storage_limit_mb"] is None
    assert row["ai_used_today"] == 0 and row["storage_used_bytes"] == 0
    assert lina.put(f"/api/users/{lina_id}/limits", json={"ai_daily_limit": 5}).status_code == 403
    assert owner.put(f"/api/users/{me['id']}/limits", json={"ai_daily_limit": 5}).status_code == 400
    assert owner.put(f"/api/users/{lina_id}/limits", json={"ai_daily_limit": -1}).status_code == 400
    assert owner.put(f"/api/users/{lina_id}/limits", json={"ai_daily_limit": 1, "storage_limit_mb": 1}).status_code == 200

    asked = []

    def fake_structure(text, hint=""):
        asked.append(text)
        return {"title": "AI soup", "ingredients": ["1 onion"], "steps": ["Cook it."], "notes": ""}

    monkeypatch.setattr(ai, "structure_recipe", fake_structure)
    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "gemma3:4b")
    try:
        text = "Soup\n\nIngredients\n1 onion\n2 cups water\n\nMethod\nCook the onion in the water for ten minutes."
        first = wait_for(lina, lina.post("/api/imports", json={"text": text}).json()["id"])
        assert first["status"] == "done" and first["message"] == ""
        assert lina.get(f"/api/recipes/{first['recipe']['id']}").json()["title"] == "AI soup"
        assert len(asked) == 1
        assert next(p for p in owner.get("/api/users").json() if p["id"] == lina_id)["ai_used_today"] == 1

        # The day's one AI use is gone: the next recipe is still saved, read without AI, and she is told why.
        second = wait_for(lina, lina.post("/api/imports", json={"text": text.replace("Soup", "Onion soup")}).json()["id"])
        assert second["status"] == "done"
        assert second["message"] == "Read without AI: today's AI limit is used up."
        assert lina.get(f"/api/recipes/{second['recipe']['id']}").json()["ingredients"]
        assert len(asked) == 1
        r = lina.post(f"/api/recipes/{second['recipe']['id']}/nutrition")
        assert r.status_code == 429 and "AI limit (1) is used up" in r.json()["detail"]
        r = lina.post(f"/api/recipes/{second['recipe']['id']}/cheaper")
        assert r.status_code == 429

        # The admin isn't limited, and lifting her limit lets the AI read for her again.
        for _ in range(3):
            assert wait_for(owner, owner.post("/api/imports", json={"text": text}).json()["id"])["message"] == ""
        assert len(asked) == 4
        assert owner.put(f"/api/users/{lina_id}/limits", json={"ai_daily_limit": None, "storage_limit_mb": 1}).status_code == 200
        third = wait_for(lina, lina.post("/api/imports", json={"text": text.replace("Soup", "Leek soup")}).json()["id"])
        assert third["message"] == "" and len(asked) == 5

        # Storage counts her photos and videos; once it is full, a video post is saved without its video.
        big = videos.path("lina-test.mp4")
        big.write_bytes(b"\0" * (1024 * 1024 + 1))
        from app import db
        db.execute("UPDATE recipes SET video = ? WHERE id = ?", ("lina-test.mp4", first["recipe"]["id"]))
        assert next(p for p in owner.get("/api/users").json() if p["id"] == lina_id)["storage_used_bytes"] > 1024 * 1024

        fetched = []
        monkeypatch.setattr(social, "fetch_post", lambda url, platform: social.Post(
            url=url, platform=platform, caption=text, author="cook", is_video=True))
        monkeypatch.setattr(videos, "fetch", lambda *a, **k: fetched.append(a) or "new.mp4")
        monkeypatch.setattr(social, "transcribe", lambda path: "")
        reel = wait_for(lina, lina.post("/api/imports", json={"url": "https://www.instagram.com/reel/limit-test/"}).json()["id"])
        assert reel["status"] == "done", reel
        assert reel["message"] == "Saved without its video: the storage limit is reached."
        assert fetched == []
        assert lina.get(f"/api/recipes/{reel['recipe']['id']}").json().get("video") in (None, "")

        # Room again: the video is kept.
        owner.put(f"/api/users/{lina_id}/limits", json={"ai_daily_limit": None, "storage_limit_mb": None})
        again = wait_for(lina, lina.post("/api/imports", json={"url": "https://www.instagram.com/reel/limit-test-2/"}).json()["id"])
        assert again["message"] == "" and len(fetched) == 1
    finally:
        settings.put("ollama_url", "")
        settings.put("ollama_model", "")


def test_own_ai_keys_and_the_admins_switch_per_person(clients, clean_ai, monkeypatch):
    """A person can use the server's AI or their own keys. The admin can turn the server's AI off for one person;
    then that person gets recipes read without AI (others aren't touched), and on their own keys they carry on,
    without the admin's limit."""
    from app import ai, ai_providers, settings
    from tests.test_ai_providers import turn_on

    owner, _ = clients
    assert owner.post("/api/users", json={"username": "omid", "password": "secret789", "display_name": "Omid"}).status_code == 200
    _chose_own_password("omid")
    omid = TestClient(owner.app)
    assert omid.post("/api/auth/login", json={"username": "omid", "password": "secret789"}).status_code == 200
    omid_id = next(p["id"] for p in owner.get("/api/users").json() if p["username"] == "omid")
    turn_on("gemini", "gemini-2.5-flash", key="AIza-server-key-0000")  # the admin's AI

    seen = []

    def fake_structure(text, hint=""):
        seen.append([(p.kind, p.owner, p.key[-4:]) for p in ai_providers.active()])
        if not seen[-1]:
            raise ai.AIUnavailable(ai_providers.missing_message())
        return {"title": "AI soup", "ingredients": ["1 onion"], "steps": ["Cook it."], "notes": ""}

    monkeypatch.setattr(ai, "structure_recipe", fake_structure)
    text = "Soup\n\nIngredients\n1 onion\n2 cups water\n\nMethod\nCook the onion in the water for ten minutes."

    # By default Omid uses the server's AI.
    mine = omid.get("/api/settings").json()
    assert mine["ai_source"] == "server" and mine["ai_allowed"] is True and mine["server_ai_ready"] is True
    assert "transcribe" not in mine
    assert omid.get("/api/auth/status").json()["ai_enabled"] is True
    assert wait_for(omid, omid.post("/api/imports", json={"text": text}).json()["id"])["message"] == ""
    assert seen[-1] == [("gemini", None, "0000")]

    # Only the admin turns it off, for one person; the admin has no "own keys" to pick.
    assert omid.put(f"/api/users/{omid_id}/limits", json={"ai_allowed": False}).status_code == 403
    assert owner.put("/api/settings/ai-source", json={"source": "own"}).status_code == 400
    assert owner.put(f"/api/users/{omid_id}/limits", json={"ai_allowed": False}).status_code == 200
    try:
        assert next(p for p in owner.get("/api/users").json() if p["id"] == omid_id)["ai_allowed"] is False
        assert all(p["ai_allowed"] for p in owner.get("/api/users").json() if p["id"] != omid_id)
        assert omid.get("/api/settings").json()["ai_allowed"] is False
        assert omid.get("/api/auth/status").json()["ai_enabled"] is False
        job = wait_for(omid, omid.post("/api/imports", json={"text": text.replace("Soup", "Onion soup")}).json()["id"])
        assert job["status"] == "done"
        assert job["message"] == "Read without AI: the admin turned off their AI for you."
        r = omid.post(f"/api/recipes/{job['recipe']['id']}/nutrition")
        assert r.status_code == 503 and "turned off their AI for you" in r.json()["detail"]
        # The admin still has the AI.
        assert owner.get("/api/auth/status").json()["ai_enabled"] is True
        assert wait_for(owner, owner.post("/api/imports", json={"text": text.replace("Soup", "Admin soup")}).json()["id"])["message"] == ""
        assert seen[-1] == [("gemini", None, "0000")]

        # Omid adds his own key. It never becomes the server's, and the admin's limit doesn't apply to it.
        web = FakeWeb({
            "generativelanguage.googleapis.com/v1beta/models?": Answer(200, {"models": [
                {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]}]}),
            "generativelanguage.googleapis.com/v1beta/models/": Answer(200, {"candidates": [
                {"finishReason": "STOP", "content": {"parts": [{"text": '{"ok": true}'}]}}]}),
        })
        monkeypatch.setattr(ai_providers.httpx, "Client", web)
        own = omid.put("/api/settings/ai-source", json={"source": "own"}).json()
        assert own["ai_source"] == "own"
        assert omid.get("/api/auth/status").json()["ai_enabled"] is False  # nothing of his own yet
        added = omid.post("/api/settings/ai/gemini/test", json={"key": "AIza-omid-key-7777"}).json()
        assert next(p for p in added["ai_providers"] if p["kind"] == "gemini")["key_hint"] == "…7777"
        assert ai_providers.load("gemini").key == "AIza-server-key-0000"
        assert "7777" not in json.dumps(owner.get("/api/settings").json())
        owner.put(f"/api/users/{omid_id}/limits", json={"ai_daily_limit": 0, "storage_limit_mb": None, "ai_allowed": False})
        job = wait_for(omid, omid.post("/api/imports", json={"text": text.replace("Soup", "Leek soup")}).json()["id"])
        assert job["message"] == "" and seen[-1] == [("gemini", omid_id, "7777")]
        assert omid.get("/api/auth/status").json()["ai_enabled"] is True
        row = next(p for p in owner.get("/api/users").json() if p["id"] == omid_id)
        assert row["ai_source"] == "own" and row["ai_used_today"] == 2  # one on the server's AI, one on his own

        # His own Ollama has to be on the internet: the server never calls its own network for someone else.
        for address in ("http://192.168.86.150:11434", "localhost:11434", "http://10.0.0.5:11434"):
            r = omid.post("/api/settings/ai/ollama/test", json={"url": address})
            assert r.status_code == 400 and "private or home-network" in r.json()["detail"], (address, r.json())
        assert not any("192.168" in s["url"] or "localhost" in s["url"] or "10.0.0.5" in s["url"] for s in web.sent)
    finally:
        owner.put(f"/api/users/{omid_id}/limits", json={"ai_daily_limit": None, "storage_limit_mb": None, "ai_allowed": True})


def streamed(answer):
    """A fake answer as httpx streams one."""
    from contextlib import nullcontext

    answer.read = lambda: answer.content
    answer.iter_bytes = lambda size=None: iter([answer.content])
    return nullcontext(answer)


class FakeBucket:
    """Stands in for httpx.Client talking to an S3 bucket: keeps objects by path and remembers each request."""

    def __init__(self):
        self.objects = {}
        self.sent = []

    def __call__(self, timeout=None):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def stream(self, method, url, headers=None):
        return streamed(self.request(method, url, headers=headers))

    def request(self, method, url, content=b"", headers=None):
        from urllib.parse import urlparse

        path = urlparse(url).path
        body = content.read() if hasattr(content, "read") else content
        self.sent.append({"method": method, "path": path, "headers": headers or {}})
        assert (headers or {}).get("authorization", "").startswith("AWS4-HMAC-SHA256 Credential=004keyid/")
        if method == "PUT":
            self.objects[path] = body
            return Answer(200, {})
        if method == "GET" and "list-type=2" in url:
            from urllib.parse import parse_qs, urlparse as parse

            prefix = parse_qs(parse(url).query).get("prefix", [""])[0]
            inside = path.rstrip("/") + "/"
            keys = sorted(k[len(inside):] for k in self.objects if k.startswith(inside + prefix))
            answer = Answer(200, {})
            answer.text = "<ListBucketResult>" + "".join(
                f"<Contents><Key>{k}</Key><Size>{len(self.objects[inside + k])}</Size></Contents>" for k in keys
            ) + "<IsTruncated>false</IsTruncated></ListBucketResult>"
            return answer
        if method == "GET":
            if path not in self.objects:
                return Answer(404, {})
            answer = Answer(200, {})
            answer.content = self.objects[path]
            return answer
        if method == "DELETE":
            self.objects.pop(path, None)
            return Answer(204, {})
        return Answer(400, {})


def _wait(check, seconds=10):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if check():
            return True
        time.sleep(0.05)
    return False


def test_cloud_storage_for_photos_and_videos(clients, monkeypatch):
    """The admin connects a bucket (Backblaze here); new photos go up in the background and are served by a
    signed link; nothing goes past the limit; deleting a recipe deletes its cloud copy; everything can come back."""
    from app import cloud, db, settings, videos

    owner, guest = clients
    bucket = FakeBucket()
    monkeypatch.setattr(cloud.httpx, "Client", bucket)
    connection = {"provider": "b2", "endpoint": "s3.us-west-004.backblazeb2.com", "bucket": "dishstash-photos",
                  "key_id": "004keyid", "secret": "K004-secret-abcd"}
    try:
        assert guest.get("/api/storage").status_code == 403
        assert guest.post("/api/storage/test", json=connection).status_code == 403
        state = owner.get("/api/storage").json()
        assert state["connected"] is False and state["on"] is False and state["limit_gb"] == 10

        # Connecting writes, reads back and deletes a test file before anything is saved.
        state = owner.post("/api/storage/test", json=connection).json()
        assert state["connected"] is True and state["secret_hint"] == "…abcd" and state["region"] == "us-west-004"
        assert [s["method"] for s in bucket.sent] == ["PUT", "GET", "DELETE"]
        assert bucket.objects == {}
        assert "K004-secret-abcd" not in json.dumps(state)
        assert owner.put("/api/storage", json={"on": True}).json()["on"] is True

        # A new photo goes up and the server's copy goes.
        recipe = owner.post("/api/recipes", json={"title": "Cloud cake", "ingredients": ["1 egg"]}).json()
        image = owner.post(f"/api/recipes/{recipe['id']}/image", files={"file": ("cake.jpg", small_jpeg(), "image/jpeg")}).json()["image"]
        name = image.rsplit("/", 1)[1].split("?")[0]
        assert _wait(lambda: cloud.size_of("images", name) is not None and not (db.IMAGE_DIR / name).exists())
        assert f"/dishstash-photos/images/{name}" in bucket.objects
        served = owner.get(image, follow_redirects=False)
        assert served.status_code == 302
        link = served.headers["location"]
        assert link.startswith(f"https://s3.us-west-004.backblazeb2.com/dishstash-photos/images/{name}?X-Amz-Algorithm=AWS4-HMAC-SHA256")
        assert "X-Amz-Expires=21600" in link and "K004-secret" not in link
        assert owner.get("/api/storage").json()["cloud_files"] == 1

        # Nothing goes past the limit: the next photo stays on the server, and the admin is told.
        owner.put("/api/storage", json={"limit_gb": 0.0000004})  # about 430 bytes: room for the first photo only
        other = owner.post("/api/recipes", json={"title": "Big cake", "ingredients": ["2 eggs"]}).json()
        second = owner.post(f"/api/recipes/{other['id']}/image", files={"file": ("big.jpg", small_jpeg((10, 200, 30)), "image/jpeg")}).json()["image"]
        second_name = second.rsplit("/", 1)[1].split("?")[0]
        assert _wait(lambda: settings.get("cloud_full") == "true")
        assert (db.IMAGE_DIR / second_name).exists() and cloud.size_of("images", second_name) is None
        assert owner.get(second).status_code == 200
        assert "full" in owner.get("/api/auth/status").json()["storage_note"]
        assert guest.get("/api/auth/status").json()["storage_note"] == ""
        owner.put("/api/storage", json={"limit_gb": 10})

        # Deleting a recipe deletes its photo from the cloud.
        owner.delete(f"/api/recipes/{recipe['id']}")
        assert f"/dishstash-photos/images/{name}" not in bucket.objects and cloud.size_of("images", name) is None

        # Removing a recipe's video keeps the recipe and deletes the video from the cloud.
        clip = videos.path("cloud-clip.mp4")
        clip.write_bytes(b"\0" * 500)  # bigger than a 430-byte limit
        owner.put("/api/storage", json={"limit_gb": 0.0000004})
        db.execute("UPDATE recipes SET video = ? WHERE id = ?", ("cloud-clip.mp4", other["id"]))
        assert cloud.offload("videos", "cloud-clip.mp4") is False  # full: it stays on the server
        owner.put("/api/storage", json={"limit_gb": 10})
        assert cloud.offload("videos", "cloud-clip.mp4") is True and not clip.exists()
        assert owner.delete(f"/api/recipes/{other['id']}/video").status_code == 200
        assert cloud.size_of("videos", "cloud-clip.mp4") is None and "/dishstash-photos/videos/cloud-clip.mp4" not in bucket.objects
        assert owner.get(f"/api/recipes/{other['id']}").json()["title"] == "Big cake"

        # Move everything up, then bring it all back; only then can the connection be removed.
        owner.post("/api/storage/move", json={"to": "cloud"})
        assert _wait(lambda: cloud.progress()["state"] == "done")
        assert cloud.size_of("images", second_name) is not None and not (db.IMAGE_DIR / second_name).exists()
        assert owner.delete("/api/storage").status_code == 400
        owner.post("/api/storage/move", json={"to": "server"})
        assert _wait(lambda: cloud.progress()["state"] == "done" and cloud.file_count() == 0)
        assert (db.IMAGE_DIR / second_name).exists() and bucket.objects == {}
        assert owner.get(second).status_code == 200
        state = owner.delete("/api/storage").json()
        assert state["connected"] is False and state["on"] is False
        owner.delete(f"/api/recipes/{other['id']}")
    finally:
        for key in ("cloud_endpoint", "cloud_bucket", "cloud_key_id", "cloud_secret", "cloud_region", "cloud_on", "cloud_limit_gb", "cloud_full"):
            settings.put(key, "")


def test_the_server_log_names_who_changed_what(clients):
    """Every change that worked is one plain line with the person's name; failures say why; no secrets."""
    from app import activity, logbook

    owner, _ = clients
    logbook.setup()
    assert activity.describe("DELETE", "/api/folders/4/recipes/12") == "took recipe 12 out of folder 4"
    assert activity.describe("PUT", "/api/recipes/7") == "edited recipe 7"
    assert activity.describe("GET", "/api/recipes") is None
    assert activity.describe("POST", "/api/storage/test") is None  # writes its own, fuller line

    stranger = TestClient(owner.app)
    assert stranger.post("/api/auth/login", json={"username": "sam", "password": "not-it-123"}).status_code == 401
    recipe = owner.post("/api/recipes", json={"title": "Log soup", "ingredients": ["1 leek"]}).json()
    owner.put(f"/api/recipes/{recipe['id']}", json={**owner.get(f"/api/recipes/{recipe['id']}").json(), "title": "Log soup 2"})
    failed = wait_for(owner, owner.post("/api/imports", json={"text": "hello"}).json()["id"])
    assert failed["status"] == "failed"
    owner.delete(f"/api/recipes/{recipe['id']}")

    texts = [line["message"] for line in owner.get("/api/logs").json()["lines"]]
    joined = "\n".join(texts)
    assert "Sign-in failed for username 'sam'" in joined and "wrong password" in joined
    assert "not-it-123" not in joined
    assert "Sam wrote a new recipe" in joined
    assert f"Sam edited recipe {recipe['id']} \"Log soup\"" in joined
    assert f"Sam deleted recipe {recipe['id']} \"Log soup 2\"" in joined
    assert "Saving pasted text for Sam" in joined
    assert "Couldn't save pasted text for Sam\n" in joined
    # a password that isn't accepted: what's wrong with it, never the password
    assert owner.post("/api/users", json={"username": "x", "password": ["my-secret-pw"]}).status_code == 422
    assert owner.post("/api/invites/code-from-a-link/accept").status_code == 404
    joined = "\n".join(line["message"] for line in owner.get("/api/logs").json()["lines"])
    assert "body.password" in joined and "my-secret-pw" not in joined
    assert "/invites/…/accept" in joined and "code-from-a-link" not in joined


def test_a_password_the_admin_made_is_changed_at_first_sign_in_and_settings_follow_the_account(clients):
    owner, _ = clients
    assert owner.post("/api/users", json={"username": "neda", "password": "given-pass-1", "display_name": "Neda"}).status_code == 200
    neda = TestClient(owner.app)
    assert neda.post("/api/auth/login", json={"username": "neda", "password": "given-pass-1"}).status_code == 200
    assert neda.get("/api/auth/status").json()["user"]["must_change_password"] is True
    same = neda.put("/api/me/password", json={"current_password": "given-pass-1", "new_password": "given-pass-1"})
    assert same.status_code == 400
    assert neda.put("/api/me/password", json={"current_password": "given-pass-1", "new_password": "her-own-pass"}).status_code == 200
    assert neda.get("/api/auth/status").json()["user"]["must_change_password"] is False
    # a reset by the admin asks again
    neda_id = next(p["id"] for p in owner.get("/api/users").json() if p["username"] == "neda")
    owner.put(f"/api/users/{neda_id}/password", json={"password": "reset-pass-2"})
    again = TestClient(owner.app)
    assert again.post("/api/auth/login", json={"username": "neda", "password": "reset-pass-2"}).status_code == 200
    assert again.get("/api/auth/status").json()["user"]["must_change_password"] is True
    # the admin and people who joined with an invite chose their own
    assert owner.get("/api/auth/status").json()["user"]["must_change_password"] is False

    # Until then the server only lets the app ask for its status, change the password or sign out.
    blocked = again.put("/api/me/settings", json={"units": "metric"})
    assert blocked.status_code == 403 and blocked.json()["detail"] == "Choose your own password first."
    assert again.get("/api/recipes").status_code == 403
    assert again.post("/api/imports", json={"text": "Soup"}).status_code == 403
    assert again.put("/api/me/password", json={"current_password": "reset-pass-2", "new_password": "neda-own-2"}).status_code == 200

    # Settings follow the account: a new phone signing in gets them back.
    assert again.get("/api/auth/status").json()["settings"] == {}
    assert again.put("/api/me/settings", json={"units": "metric"}).json() == {"units": "metric"}
    assert again.put("/api/me/settings", json={"units": "kilos"}).status_code == 400
    fresh = TestClient(owner.app)
    fresh.post("/api/auth/login", json={"username": "neda", "password": "neda-own-2"})
    assert fresh.get("/api/auth/status").json()["settings"] == {"units": "metric"}


def test_export_my_recipes_and_import_them_back(clients):
    """One file with someone's recipes, photos, folders and grocery lists; importing it into an empty account
    brings them all back, and importing it twice doesn't double anything."""
    import io
    import zipfile

    owner, _ = clients
    assert owner.post("/api/users", json={"username": "kian", "password": "kian-pass-1", "display_name": "Kian"}).status_code == 200
    _chose_own_password("kian")
    kian = TestClient(owner.app)
    kian.post("/api/auth/login", json={"username": "kian", "password": "kian-pass-1"})
    soup = kian.post("/api/recipes", json={"title": "Ash reshteh", "ingredients": ["1 cup lentils", "200g noodles"],
                                           "steps": ["Cook."], "source_url": "https://example.com/ash"}).json()
    kian.post(f"/api/recipes/{soup['id']}/image", files={"file": ("ash.jpg", small_jpeg(), "image/jpeg")})
    kian.post("/api/recipes", json={"title": "Kuku sabzi", "ingredients": ["6 eggs", "herbs"]})
    folder = kian.post("/api/folders", json={"name": "Persian"}).json()
    assert kian.post(f"/api/folders/{folder["id"]}/recipes", json={"recipe_id": soup["id"]}).status_code == 200
    kian.put("/api/me/settings", json={"units": "us"})

    link = kian.post("/api/me/export", json={"videos": True}).json()["url"]
    assert link.startswith("/export/") and len(link) > 30
    response = TestClient(owner.app).get(link)  # the phone's browser: no sign-in, the link is the key
    assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
    assert "dishstash-recipes-" in response.headers["content-disposition"]
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    data = json.loads(archive.read("export.json"))
    assert data["format"] == "dishstash-export" and len(data["recipes"]) == 2
    ash = next(r for r in data["recipes"] if r["title"] == "Ash reshteh")
    assert ash["image"] in archive.namelist()
    assert data["folders"] == [{"name": "Persian", "recipes": [data["recipes"].index(ash)]}]
    assert data["settings"] == {"units": "us"}
    assert TestClient(owner.app).get("/export/made-up-token").status_code == 410
    # a browser asks again: to look first, in parts, or after the connection dropped
    again = TestClient(owner.app).get(link, headers={"Range": "bytes=0-9"})
    assert again.status_code == 206 and again.content == response.content[:10]

    # Into a new, empty account (a reinstall on another server works the same way).
    assert owner.post("/api/users", json={"username": "kian2", "password": "kian-pass-2", "display_name": "Kian"}).status_code == 200
    _chose_own_password("kian2")
    other = TestClient(owner.app)
    other.post("/api/auth/login", json={"username": "kian2", "password": "kian-pass-2"})
    page_link = other.post("/api/me/import").json()["url"]
    browser = TestClient(owner.app)
    assert "Import recipes into Dishstash" in browser.get(page_link).text
    done = browser.post(page_link, files={"file": ("export.zip", response.content, "application/zip")})
    assert done.status_code == 200 and "2 recipes added" in done.text
    assert browser.post(page_link, files={"file": ("export.zip", response.content, "application/zip")}).status_code == 410  # used once
    mine = other.get("/api/recipes").json()
    titles = sorted(r["title"] for r in (mine["recipes"] if isinstance(mine, dict) else mine))
    assert titles == ["Ash reshteh", "Kuku sabzi"]
    folders = other.get("/api/folders").json()
    assert any(f["name"] == "Persian" and f["recipe_count"] == 1 for f in (folders["folders"] if isinstance(folders, dict) else folders))
    assert other.get("/api/auth/status").json()["settings"] == {"units": "us"}

    # Again: nothing doubles up.
    again = TestClient(owner.app)
    second = again.post(other.post("/api/me/import").json()["url"], files={"file": ("export.zip", response.content, "application/zip")})
    assert "0 recipes added" in second.text and "2 you already had" in second.text
    bad = TestClient(owner.app).post(other.post("/api/me/import").json()["url"], files={"file": ("notes.zip", b"not a zip", "application/zip")})
    assert bad.status_code == 400 and "one Dishstash can read" in bad.text


def _sign_in_again(owner, guest):
    """A restore signs everyone out."""
    assert owner.post("/api/auth/login", json={"username": "sam", "password": "newsecret1"}).status_code == 200
    assert guest.post("/api/auth/login", json={"username": "alex", "password": "secret456"}).status_code == 200


def test_server_backups_nightly_copy_restore_and_cloud(clients, monkeypatch):
    """Backups hold no sessions or keys; a restore signs everyone out and keeps the server's current keys."""
    import sqlite3

    from app import backup, cloud, db, settings

    owner, guest = clients
    settings.put("ai_gemini_key", "AIza-live-key-1234")
    settings.put("media_secret", settings.get("media_secret") or "x")
    assert guest.get("/api/backups").status_code == 403
    state = owner.post("/api/backups").json()
    first = state["backups"][0]
    assert first["kind"] == "manual" and first["on_server"] and not first["in_cloud"]

    # Nothing in the file signs anyone in or spends anyone's money.
    copy_db = sqlite3.connect(backup.backup_dir() / first["name"])
    assert copy_db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
    assert copy_db.execute("SELECT COUNT(*) FROM settings WHERE key IN ('ai_gemini_key', 'cloud_secret', 'media_secret')").fetchone()[0] == 0
    assert copy_db.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0
    copy_db.close()
    raw = (backup.backup_dir() / first["name"]).read_bytes()
    assert b"AIza-live-key-1234" not in raw  # not even in deleted space
    assert oct((backup.backup_dir() / first["name"]).stat().st_mode & 0o777) == "0o600"

    # Something changes, then the backup is restored: the change is gone, and the state before was kept.
    recipe = owner.post("/api/recipes", json={"title": "Made after the backup", "ingredients": ["salt"]}).json()
    assert owner.post(f"/api/backups/{first['name']}/restore").status_code == 200
    assert db.one("SELECT 1 FROM recipes WHERE id = ?", (recipe["id"],)) is None
    assert owner.get("/api/auth/status").json()["user"] is None  # everyone signs in again
    assert settings.get("ai_gemini_key") == "AIza-live-key-1234"  # this server's keys are kept
    _sign_in_again(owner, guest)
    kinds = [b["kind"] for b in owner.get("/api/backups").json()["backups"]]
    assert "before-restore" in kinds
    assert owner.post("/api/backups/../../etc/passwd/restore").status_code in (400, 404)

    # Download a copy through the browser, and restore from that file.
    link = owner.post(f"/api/backups/{first['name']}/download").json()["url"]
    copy = TestClient(owner.app).get(link)
    assert copy.status_code == 200 and copy.content[:15] == b"SQLite format 3"
    assert TestClient(owner.app).get(link).status_code == 200  # until it runs out
    page = owner.post("/api/backups/upload").json()["url"]
    assert TestClient(owner.app).post(page, files={"file": ("x.db", b"not a database at all", "application/octet-stream")}).status_code == 400
    page = owner.post("/api/backups/upload").json()["url"]
    restored = TestClient(owner.app).post(page, files={"file": (first["name"], copy.content, "application/octet-stream")})
    assert restored.status_code == 200 and "Restored" in restored.text
    _sign_in_again(owner, guest)

    # With cloud storage connected, each backup is copied there too, and can be restored from there.
    bucket = FakeBucket()
    monkeypatch.setattr(cloud.httpx, "Client", bucket)
    cloud.save_config(cloud.Config("b2", "https://s3.us-west-004.backblazeb2.com", "dishstash-photos", "004keyid", "K004-secret-abcd", "us-west-004"))
    try:
        made = backup.make_backup("auto")
        assert f"/dishstash-photos/backups/{made.name}" in bucket.objects
        assert int(settings.get("cloud_backup_bytes")) == made.stat().st_size
        made.unlink()  # a dead disk: only the cloud copy is left
        listed = next(b for b in owner.get("/api/backups").json()["backups"] if b["name"] == made.name)
        assert listed["in_cloud"] and not listed["on_server"]
        assert owner.post(f"/api/backups/{made.name}/restore").status_code == 200
        assert (backup.backup_dir() / made.name).is_file()
        assert cloud.config().secret == "K004-secret-abcd"  # still connected after the restore
        _sign_in_again(owner, guest)
    finally:
        for key in ("cloud_endpoint", "cloud_bucket", "cloud_key_id", "cloud_secret", "cloud_region", "cloud_backup_bytes", "ai_gemini_key"):
            settings.put(key, "")


def test_photos_and_videos_need_a_grant_or_a_live_share_link(clients, monkeypatch):
    """A photo's address alone opens nothing: it needs the server's grant (in every recipe the app loads) or
    the recipe's live share link. Files never run as a web page."""
    import io
    import zipfile

    from app import media, videos

    owner, guest = clients
    recipe = owner.post("/api/recipes", json={"title": "Private cake", "ingredients": ["1 egg"]}).json()
    image = owner.post(f"/api/recipes/{recipe['id']}/image", files={"file": ("cake.jpg", small_jpeg(), "image/jpeg")}).json()["image"]
    bare = image.split("?")[0]
    assert "?t=" in image

    served = guest.get(image)
    assert served.status_code == 200 and served.headers["content-type"] == "image/jpeg"
    assert served.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in served.headers["content-security-policy"]
    assert guest.get(bare).status_code == 404  # the address alone
    assert guest.get(bare + "?t=made-up").status_code == 404
    assert guest.get(bare.replace("/images/", "/videos/") + "?t=" + image.split("?t=")[1]).status_code == 404  # for that file only

    # A grant lasts one to two weeks.
    later = time.time() + 15 * 24 * 3600
    monkeypatch.setattr(media.time, "time", lambda: later)
    assert guest.get(image).status_code == 404
    assert guest.get(owner.get(f"/api/recipes/{recipe['id']}").json()["image"]).status_code == 200  # fresh one
    monkeypatch.undo()

    # The share link opens its own photo while it's shared, and stops the moment sharing is off.
    link = owner.post(f"/api/recipes/{recipe['id']}/share").json()
    token = link["url"].rstrip("/").rsplit("/", 1)[1] if "url" in link else link["token"]
    page_image = TestClient(owner.app).get(f"/api/shared/{token}").json()["image"]
    assert page_image == f"{bare}?s={token}"
    assert TestClient(owner.app).get(page_image).status_code == 200
    owner.delete(f"/api/recipes/{recipe['id']}/share")
    assert TestClient(owner.app).get(page_image).status_code == 404

    # A "video" in an import that is really a web page is never saved.
    assert videos.kind_of(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 20) == ".mp4"
    assert videos.kind_of(b"\x00\x00\x00\x14ftypqt  " + b"\x00" * 20) == ".mov"
    assert videos.kind_of(b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81\x01\x42\x82\x84webm") == ".webm"
    assert videos.kind_of(b"<html><script>alert(1)</script>") is None
    data = {"format": "dishstash-export", "version": 1, "recipes": [
        {"title": "Trick", "ingredients": ["1 egg"], "video": "videos/x.mp4"},
        {"title": "Real", "ingredients": ["2 eggs"], "video": "videos/y.html.mp4"},
    ]}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("export.json", json.dumps(data))
        archive.writestr("videos/x.mp4", b"<html><script>document.cookie</script></html>")
        archive.writestr("videos/y.html.mp4", b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 200)
    page = owner.post("/api/me/import").json()["url"]
    done = TestClient(owner.app).post(page, files={"file": ("e.zip", buffer.getvalue(), "application/zip")})
    assert "2 recipes added" in done.text and "1 videos (1 left out" in done.text
    mine = owner.get("/api/recipes").json()
    rows = mine["recipes"] if isinstance(mine, dict) else mine
    trick = next(r for r in rows if r["title"] == "Trick")
    real = next(r for r in rows if r["title"] == "Real")
    assert trick["has_video"] is False and real["has_video"] is True
    video = owner.get(f"/api/recipes/{real['id']}").json()["video"]
    assert video.split("?")[0].endswith(".mp4") and ".html" not in video
    assert owner.get(video).headers["content-type"] == "video/mp4"
    ranged = owner.get(video, headers={"Range": "bytes=0-9"})
    assert ranged.status_code == 206 and len(ranged.content) == 10  # seeking in a video still works
    assert ranged.headers["content-type"] == "video/mp4"


def test_uploads_and_imports_have_limits(clients, monkeypatch):
    """A big upload or a flood of imports can't fill the server's memory or disk."""
    import io
    import zipfile

    from app import jobs, limits

    owner, _ = clients
    # anything sent has a ceiling by route
    big = {"title": "x", "ingredients": ["y"], "description": "z" * (5 * 1024 * 1024)}
    assert owner.post("/api/recipes", json=big).status_code == 413
    recipe = owner.post("/api/recipes", json={"title": "Limits soup", "ingredients": ["1 leek"]}).json()
    huge_photo = b"\xff\xd8" + b"\x00" * (26 * 1024 * 1024)
    assert owner.post("/api/imports/photos", files={"files": ("p.jpg", huge_photo, "image/jpeg")}).status_code == 413
    assert owner.post(f"/api/recipes/{recipe['id']}/image", files={"file": ("p.jpg", huge_photo + b"\x00" * (5 * 1024 * 1024), "image/jpeg")}).status_code == 413

    # the import queue is bounded
    monkeypatch.setattr(jobs, "PER_PERSON", 0)
    refused = owner.post("/api/imports", json={"text": "Soup\nIngredients\n1 leek\nMethod\nCook."})
    assert refused.status_code == 429 and "imports going already" in refused.json()["detail"]
    monkeypatch.undo()

    # archives: no zip bombs, no filling the disk
    def archive(**files):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("export.json", json.dumps({"format": "dishstash-export", "version": 1, "recipes": [
                {"title": "Bomb", "ingredients": ["1"], "video": "videos/v.mp4"}]}))
            for name, data in files.items():
                z.writestr(name.replace("__", "/"), data)
        return buffer.getvalue()

    bomb = archive(videos__v_mp4=b"\x00" * (60 * 1024 * 1024)).replace(b"videos/v_mp4", b"videos/v.mp4")
    page = owner.post("/api/me/import").json()["url"]
    done = TestClient(owner.app).post(page, files={"file": ("e.zip", bomb, "application/zip")})
    assert done.status_code == 400 and "looks damaged" in done.text

    small = archive(videos__v_mp4=b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 100).replace(b"videos/v_mp4", b"videos/v.mp4")
    monkeypatch.setattr(limits, "free_bytes", lambda: 10)
    page = owner.post("/api/me/import").json()["url"]
    full = TestClient(owner.app).post(page, files={"file": ("e.zip", small, "application/zip")})
    assert full.status_code == 507  # refused before it was even taken in
    owner.delete(f"/api/recipes/{recipe['id']}")


def test_sign_in_protections_and_signed_in_phones(clients, monkeypatch):
    """Forwarded addresses from anyone are ignored; wrong passwords are limited per account and per address;
    the database keeps only fingerprints of sessions; each phone can be seen and signed out; sessions end."""
    from app import auth, db
    from app.routes import auth_routes

    owner, _ = clients
    auth_routes._failures.clear()
    monkeypatch.setattr(auth_routes, "LIMITS", {"pair": 3, "account": 5, "address": 8})
    # a made-up X-Forwarded-For doesn't get anyone more tries
    for n in range(3):
        r = TestClient(owner.app).post("/api/auth/login", json={"username": "sam", "password": "nope"},
                                       headers={"X-Forwarded-For": f"203.0.113.{n}", "CF-Connecting-IP": f"198.51.100.{n}"})
        assert r.status_code == 401
    assert TestClient(owner.app).post("/api/auth/login", json={"username": "sam", "password": "newsecret1"},
                                      headers={"X-Forwarded-For": "203.0.113.99"}).status_code == 429
    # and an account is limited whatever address the tries come from
    auth_routes._failures.clear()
    for n in range(5):
        TestClient(owner.app, client=(f"203.0.113.{n}", 5000)).post("/api/auth/login", json={"username": "sam", "password": "nope"})
    assert TestClient(owner.app, client=("203.0.113.50", 5000)).post(
        "/api/auth/login", json={"username": "sam", "password": "newsecret1"}).status_code == 429
    auth_routes._failures.clear()

    # sessions: only fingerprints stored; the phone's name shown; others can be signed out
    phone = TestClient(owner.app)
    token = phone.post("/api/auth/login", json={"username": "sam", "password": "newsecret1"},
                       headers={"X-Dishstash-Device": "Pixel 11 Pro XL"}).json()["token"]
    assert db.one("SELECT 1 FROM sessions WHERE token = ?", (token,)) is None
    assert db.one("SELECT 1 FROM sessions WHERE token = ?", (auth.stored(token),)) is not None
    listed = phone.get("/api/me/sessions").json()
    mine = next(s for s in listed if s["this_one"])
    assert mine["device"] == "Pixel 11 Pro XL"
    other = next(s for s in owner.get("/api/me/sessions").json() if s["device"] == "Pixel 11 Pro XL")
    assert owner.delete(f"/api/me/sessions/{other['id']}").status_code == 200
    assert phone.get("/api/auth/status").json()["user"] is None  # signed out from the other phone

    # a session saved before fingerprints still works after the upgrade
    old = "plain-old-token-" + "x" * 20
    db.execute("INSERT INTO sessions (token, user_id, created_at, last_seen) VALUES (?, 1, ?, ?)", (old, db.now(), db.now()))
    auth.migrate_sessions()
    assert TestClient(owner.app).get("/api/auth/status", headers={"Authorization": f"Bearer {old}"}).json()["user"]["username"] == "sam"

    # sessions end: unused for 60 days, or 180 days old however much used
    db.execute("UPDATE sessions SET created_at = '2026-01-01T00:00:00Z' WHERE token = ?", (auth.stored(old),))
    assert TestClient(owner.app).get("/api/auth/status", headers={"Authorization": f"Bearer {old}"}).json()["user"] is None


class FakeDrives:
    """Stands in for httpx.Client talking to Google Drive, Dropbox, OneDrive and their sign-in servers. Each
    account's files are kept by service and email; the email travels in the code, then in the tokens."""

    TOKEN_URLS = {"https://oauth2.googleapis.com/token": "gdrive", "https://api.dropboxapi.com/oauth2/token": "dropbox",
                  "https://login.microsoftonline.com/common/oauth2/v2.0/token": "onedrive"}
    APPROOT = "https://graph.microsoft.com/v1.0/me/drive/special/approot:/"

    def __init__(self):
        self.files = {}  # (service, email) -> {key: bytes}; Google keeps {id: (name, bytes)} under ("gdrive-ids", email)
        self.sent = []
        self.refreshed = 0
        self._ids = 0
        self._uploads = {}

    def __call__(self, timeout=None, follow_redirects=False):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def close(self):
        pass

    @staticmethod
    def _email(token):
        return token.split("-", 2)[2].split("#")[0]

    def _answer(self, status, body=None, raw=None, headers=None):
        answer = Answer(status, body if body is not None else {})
        answer.content = raw if raw is not None else json.dumps(body if body is not None else {}).encode()
        answer.text = answer.content.decode("utf-8", "replace") if raw is None else ""
        answer.headers = headers or {}
        answer.iter_bytes = lambda size=None: iter([answer.content])
        answer.close = lambda: None
        return answer

    def build_request(self, method, url, params=None, headers=None):
        return {"method": method, "url": url, "params": params, "headers": headers}

    def send(self, request, stream=False):
        return self.request(request["method"], request["url"], params=request["params"], headers=request["headers"])

    def stream(self, method, url, headers=None, params=None):
        return streamed(self.request(method, url, headers=headers, params=params))

    def request(self, method, url, content=None, headers=None, params=None, data=None, **_):
        from urllib.parse import parse_qs, urlparse

        headers = {k.lower(): v for k, v in (headers or {}).items()}
        body = content.read() if hasattr(content, "read") else (content or b"")
        parsed = urlparse(url)
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        query.update(params or {})
        bare = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        self.sent.append((method, bare))
        if bare in self.TOKEN_URLS:
            service = self.TOKEN_URLS[bare]
            assert data["client_secret"] and data["client_id"]
            if data["grant_type"] == "authorization_code":
                assert data["code_verifier"] and data["redirect_uri"] == "https://recipes.example.com/api/storage/callback"
                email = data["code"].split(":", 1)[1]
                return self._answer(200, {"access_token": f"at-{service}-{email}", "refresh_token": f"rt-{service}-{email}#1", "expires_in": 3600})
            self.refreshed += 1
            email = self._email(data["refresh_token"])
            answer = {"access_token": f"at-{service}-{email}", "expires_in": 3600}
            if service == "onedrive":  # Microsoft hands out a new refresh token each time
                answer["refresh_token"] = f"rt-onedrive-{email}#{int(data['refresh_token'].split('#')[1]) + 1}"
            return self._answer(200, answer)
        auth = headers.get("authorization", "")
        email = self._email(auth.split(" ", 1)[1]) if auth else ""
        if "googleapis.com" in bare:
            return self._google(method, bare, query, headers, body, email)
        if "dropbox" in bare:
            return self._dropbox(bare, headers, body, email)
        return self._onedrive(method, url, bare, query, body, email)

    def _google(self, method, bare, query, headers, body, email):
        import re

        ids = self.files.setdefault(("gdrive-ids", email), {})
        if bare.endswith("/drive/v3/about"):
            return self._answer(200, {"user": {"emailAddress": email}, "storageQuota": {"usage": "500", "limit": str(15 * 1024 ** 3)}})
        if bare == "https://www.googleapis.com/drive/v3/files" and method == "GET":
            q = query["q"]
            if "vnd.google-apps.folder" in q:
                return self._answer(200, {"files": [{"id": i} for i, (n, b) in ids.items() if b is None and n == "Dishstash"]})
            wanted = re.search(r"name = '(.*?)' and", q)
            found = [{"id": i, "name": n, "size": str(len(b))} for i, (n, b) in ids.items()
                     if b is not None and (wanted is None or n == wanted.group(1))]
            return self._answer(200, {"files": found})
        if bare == "https://www.googleapis.com/drive/v3/files" and method == "POST":
            self._ids += 1
            ids[f"g{self._ids}"] = (json.loads(body)["name"], None)
            return self._answer(200, {"id": f"g{self._ids}"})
        if bare.endswith("/upload/drive/v3/files") and method == "POST":
            self._ids += 1
            self._uploads[str(self._ids)] = json.loads(body)["name"]
            return self._answer(200, {}, headers={"location": f"https://www.googleapis.com/upload/drive/v3/files?upload_id={self._ids}"})
        if bare.endswith("/upload/drive/v3/files") and method == "PUT":
            upload = query["upload_id"]
            ids[f"g{upload}"] = (self._uploads.pop(upload), body)
            return self._answer(200, {"id": f"g{upload}"})
        file_id = bare.rsplit("/", 1)[1]
        if file_id not in ids:
            return self._answer(404, {"error": {"code": 404}})
        if method == "DELETE":
            ids.pop(file_id)
            return self._answer(204, {})
        data = ids[file_id][1]
        wanted = headers.get("range")
        if wanted:
            start, end = (int(x) for x in wanted.split("=")[1].split("-"))
            part = data[start:end + 1]
            return self._answer(206, raw=part, headers={"content-length": str(len(part)), "content-range": f"bytes {start}-{end}/{len(data)}"})
        return self._answer(200, raw=data, headers={"content-length": str(len(data))})

    def _dropbox(self, bare, headers, body, email):
        files = self.files.setdefault(("dropbox", email), {})
        arg = json.loads(headers["dropbox-api-arg"]) if "dropbox-api-arg" in headers else (json.loads(body) if body and body != b"null" else {})
        path = arg.get("path", "").lstrip("/")
        name = bare.split("/2/", 1)[1]
        missing = self._answer(409, {"error_summary": "path/not_found/"})
        if name == "files/upload":
            files[path] = body
            return self._answer(200, {"name": path})
        if name == "files/download":
            return self._answer(200, raw=files[path]) if path in files else missing
        if name == "files/delete_v2":
            return self._answer(200, {}) if files.pop(path, None) is not None else missing
        if name == "files/get_temporary_link":
            return self._answer(200, {"link": f"https://dl.dropbox.test/{path}"}) if path in files else missing
        if name == "users/get_current_account":
            return self._answer(200, {"email": email})
        if name == "users/get_space_usage":
            return self._answer(200, {"used": 1000, "allocation": {"allocated": 2 * 1024 ** 3}})
        if name == "files/list_folder":
            entries = [{".tag": "file", "name": k.split("/", 1)[1], "size": len(v)} for k, v in files.items() if k.startswith(path + "/")]
            return self._answer(200, {"entries": entries, "has_more": False})
        raise AssertionError(f"Dropbox call not faked: {name}")

    def _onedrive(self, method, url, bare, query, body, email):
        from urllib.parse import unquote

        files = self.files.setdefault(("onedrive", email), {})
        if bare == "https://graph.microsoft.com/v1.0/me":
            return self._answer(200, {"mail": email})
        if bare == "https://graph.microsoft.com/v1.0/me/drive":
            return self._answer(200, {"quota": {"used": 2000, "total": 5 * 1024 ** 3}})
        assert url.startswith(self.APPROOT), url
        rest = unquote(url[len(self.APPROOT):].split("?")[0])
        key, _, action = rest.partition(":")
        if action == "/content" and method == "PUT":
            files[key] = body
            return self._answer(201, {"id": key})
        if action == "/content":
            return self._answer(200, raw=files[key]) if key in files else self._answer(404, {})
        if action == "/children":
            return self._answer(200, {"value": [{"name": k.split("/", 1)[1], "size": len(v), "file": {}} for k, v in files.items() if k.startswith(key + "/")]})
        if method == "DELETE":
            return self._answer(204, {}) if files.pop(key, None) is not None else self._answer(404, {})
        return self._answer(200, {"@microsoft.graph.downloadUrl": f"https://onedrive.test/{key}"}) if key in files else self._answer(404, {})


def _sign_in_with(client, service, to, email):
    """Start connecting a service, then come back from its sign-in page as the given account."""
    from urllib.parse import parse_qs, urlparse

    answer = client.post("/api/storage/connect", json={"provider": service, "to": to})
    assert answer.status_code == 200, answer.text
    query = parse_qs(urlparse(answer.json()["url"]).query)
    back = {"state": query["state"][0], "code": f"good:{email}"}
    # in a browser nobody is signed in on, the page says whose recipes it is for and asks; nothing is connected yet
    browser = TestClient(client.app)
    asked = browser.get("/api/storage/callback", params=back)
    assert asked.status_code == 200 and "Connect" in asked.text and "is connected" not in asked.text
    return query, browser.post("/api/storage/callback", data=back)


def test_google_drive_dropbox_and_onedrive_for_the_server_and_for_each_person(clients, monkeypatch):
    """The admin sets up a sign-in app per service; anyone then connects their own Dropbox (their files go there,
    play from short-lived links and don't count toward their limit); the server's storage can be Google Drive
    (files passed through, Range included, backups too); the admin's own OneDrive comes before the server's;
    tokens are never shown or backed up; files come back before disconnecting; deleting a person clears theirs."""
    import sqlite3

    from app import backup, cloud, db, drives, quota, settings
    from app.routes import auth_routes

    owner, guest = clients
    auth_routes._failures.clear()
    _sign_in_again(owner, guest)
    fake = FakeDrives()
    monkeypatch.setattr(drives.httpx, "Client", fake)
    sam = owner.get("/api/auth/status").json()["user"]["id"]
    alex = guest.get("/api/auth/status").json()["user"]["id"]
    address = "https://recipes.example.com"
    try:
        # the sign-in apps: the admin's alone, only with the server's https address, their secrets never shown
        app = {"client_id": "dbx-key", "client_secret": "dbx-secret-1234", "address": address}
        assert guest.put("/api/storage/apps/dropbox", json=app).status_code == 403
        local = owner.put("/api/storage/apps/dropbox", json={**app, "address": "http://192.168.1.20:8484"})
        assert local.status_code == 400 and "https" in local.json()["detail"]
        state = owner.put("/api/storage/apps/dropbox", json=app).json()
        assert state["apps"]["dropbox"]["ready"] is True and state["apps"]["gdrive"]["ready"] is False
        assert state["redirect"] == f"{address}/api/storage/callback" and "dbx-secret-1234" not in json.dumps(state)
        mine = guest.get("/api/me/storage").json()
        assert mine["connected"] is False and [a["id"] for a in mine["available"]] == ["dropbox"]
        assert guest.post("/api/storage/connect", json={"provider": "gdrive"}).status_code == 400  # not set up yet

        # a person connects their own Dropbox: their sign-in page, then back to the server
        query, page = _sign_in_with(guest, "dropbox", "me", "alex@example.com")
        assert query["client_id"] == ["dbx-key"] and query["token_access_type"] == ["offline"]
        assert query["code_challenge_method"] == ["S256"] and query["redirect_uri"] == [f"{address}/api/storage/callback"]
        assert page.status_code == 200 and "Dropbox is connected" in page.text
        replay = TestClient(owner.app).get("/api/storage/callback", params={"state": query["state"][0], "code": "good:x@example.com"})
        assert replay.status_code == 400, "a sign-in answer works once"
        mine = guest.get("/api/me/storage").json()
        assert mine["connected"] and mine["on"] and mine["account"] == "alex@example.com" and mine["name"] == "Dropbox"
        assert mine["usage"] == {"used": 1000, "total": 2 * 1024 ** 3}
        assert "rt-" not in json.dumps(mine) and "at-" not in json.dumps(mine)
        assert fake.files[("dropbox", "alex@example.com")] == {}, "the test file went up, came back and was deleted"

        # their new photo goes to their Dropbox, plays from a short-lived link, and isn't counted against their limit
        recipe = guest.post("/api/recipes", json={"title": "Dropbox cake", "ingredients": ["1 egg"]}).json()
        image = guest.post(f"/api/recipes/{recipe['id']}/image", files={"file": ("c.jpg", small_jpeg(), "image/jpeg")}).json()["image"]
        name = image.rsplit("/", 1)[1].split("?")[0]
        assert _wait(lambda: cloud.store_of("images", name) == f"user:{alex}" and not (db.IMAGE_DIR / name).exists())
        assert f"images/{name}" in fake.files[("dropbox", "alex@example.com")]
        served = guest.get(image, follow_redirects=False)
        assert served.status_code == 302 and served.headers["location"] == f"https://dl.dropbox.test/images/{name}"
        assert quota.storage_used(alex) == 0
        assert guest.get("/api/me/storage").json()["files"] == 1

        # a limit of their own: past it, new photos stay on the server, and they're told
        assert guest.put("/api/me/storage", json={"limit_gb": 0.0000001}).json()["limit_gb"] == pytest.approx(0.0000001)
        tart = guest.post("/api/recipes", json={"title": "Server tart", "ingredients": ["1 pear"]}).json()
        second = guest.post(f"/api/recipes/{tart['id']}/image", files={"file": ("c2.jpg", small_jpeg((200, 1, 1)), "image/jpeg")}).json()["image"]
        second_name = second.rsplit("/", 1)[1].split("?")[0]
        assert _wait(lambda: cloud._get(f"user:{alex}", "full") == "true")
        assert cloud.store_of("images", second_name) is None and (db.IMAGE_DIR / second_name).exists()
        assert "limit is reached" in guest.get("/api/me/storage").json()["note"]
        assert guest.put("/api/me/storage", json={"limit_gb": 0}).json()["limit_gb"] is None
        assert guest.get("/api/me/storage").json()["note"] == ""

        # Google Drive as the server's storage (admin only); then everyone else's new photos go there
        owner.put("/api/storage/apps/gdrive", json={"client_id": "g-id", "client_secret": "g-secret-5678", "address": address})
        assert guest.post("/api/storage/connect", json={"provider": "gdrive", "to": "server"}).status_code == 403
        query, page = _sign_in_with(owner, "gdrive", "server", "sam@example.com")
        assert "drive.file" in query["scope"][0] and query["access_type"] == ["offline"] and query["prompt"] == ["consent"]
        assert page.status_code == 200 and "Google Drive is connected" in page.text
        state = owner.get("/api/storage").json()
        assert state["connected"] and state["label"] == "Google Drive (sam@example.com)" and state["on"] is False
        assert owner.put("/api/storage", json={"on": True}).json()["on"] is True
        cake = owner.post("/api/recipes", json={"title": "Drive cake", "ingredients": ["2 eggs"]}).json()
        photo = small_jpeg((30, 90, 200))
        drive_image = owner.post(f"/api/recipes/{cake['id']}/image", files={"file": ("d.jpg", photo, "image/jpeg")}).json()["image"]
        drive_name = drive_image.rsplit("/", 1)[1].split("?")[0]
        assert _wait(lambda: cloud.store_of("images", drive_name) == "server" and not (db.IMAGE_DIR / drive_name).exists())
        in_drive = fake.files[("gdrive-ids", "sam@example.com")]
        folder = next(i for i, (n, b) in in_drive.items() if b is None)
        assert in_drive[folder][0] == "Dishstash" and any(n == f"images/{drive_name}" for n, b in in_drive.values())
        stored = next(b for n, b in in_drive.values() if n == f"images/{drive_name}")
        whole = owner.get(drive_image)
        assert whole.status_code == 200 and whole.content == stored, "Google Drive files pass through the server"
        assert whole.headers["content-type"] == "image/jpeg"
        part = owner.get(drive_image, headers={"Range": "bytes=0-9"})
        assert part.status_code == 206 and part.content == stored[:10] and part.headers["content-range"].startswith("bytes 0-9/")
        assert owner.get("/api/storage").json()["cloud_files"] == 1

        # backups go to the server's Google Drive too, and hold no tokens or sign-in app secrets
        copy = backup.make_backup("manual")
        assert any(n == f"backups/{copy.name}" for n, b in in_drive.values())
        assert next(b for b in backup.list_backups() if b["name"] == copy.name)["in_cloud"] is True
        held = sqlite3.connect(copy)
        kept = {r[0] for r in held.execute("SELECT key FROM settings WHERE value != ''")}
        own = {r[0] for r in held.execute("SELECT key FROM user_settings")}
        held.close()
        assert "cloud_token" not in kept and "oauth_gdrive_secret" not in kept and "oauth_dropbox_secret" not in kept
        assert "oauth_gdrive_id" in kept and "cloud:token" not in own and "cloud:provider" in own

        # the admin's own OneDrive comes before the server's storage for their own recipes
        owner.put("/api/storage/apps/onedrive", json={"client_id": "ms-id", "client_secret": "ms-secret-9012", "address": address})
        query, page = _sign_in_with(owner, "onedrive", "me", "sam@outlook.com")
        assert "Files.ReadWrite.AppFolder" in query["scope"][0] and page.status_code == 200
        assert cloud.config(f"user:{sam}").token.endswith("#2"), "Microsoft's new refresh token is kept"
        pie = owner.post("/api/recipes", json={"title": "OneDrive pie", "ingredients": ["1 apple"]}).json()
        pie_image = owner.post(f"/api/recipes/{pie['id']}/image", files={"file": ("p.jpg", small_jpeg((9, 9, 9)), "image/jpeg")}).json()["image"]
        pie_name = pie_image.rsplit("/", 1)[1].split("?")[0]
        assert _wait(lambda: cloud.store_of("images", pie_name) == f"user:{sam}")
        served = owner.get(pie_image, follow_redirects=False)
        assert served.status_code == 302 and served.headers["location"] == f"https://onedrive.test/images/{pie_name}"

        # files come back before a storage can be disconnected
        assert guest.delete("/api/me/storage").status_code == 400
        guest.post("/api/me/storage/move", json={"to": "server"})
        assert _wait(lambda: cloud.progress(f"user:{alex}")["state"] == "done" and cloud.file_count(f"user:{alex}") == 0)
        assert (db.IMAGE_DIR / name).exists() and fake.files[("dropbox", "alex@example.com")] == {}
        assert guest.get(image).status_code == 200
        mine = guest.delete("/api/me/storage").json()
        assert mine["connected"] is False and mine["account"] == "" and cloud.config(f"user:{alex}").token == ""
        assert owner.delete("/api/storage/apps/onedrive").status_code == 400, "still connected for Sam"

        # deleting a person: what only they used is deleted from their own storage
        assert owner.post("/api/users", json={"username": "kim", "password": "secret999", "display_name": "Kim"}).status_code == 200
        _chose_own_password("kim")
        kim = TestClient(owner.app)
        kim.post("/api/auth/login", json={"username": "kim", "password": "secret999"})
        kim_id = kim.get("/api/auth/status").json()["user"]["id"]
        _sign_in_with(kim, "dropbox", "me", "kim@example.com")
        soup = kim.post("/api/recipes", json={"title": "Kim's soup", "ingredients": ["1 leek"]}).json()
        kim.post(f"/api/recipes/{soup['id']}/image", files={"file": ("s.jpg", small_jpeg((1, 2, 3)), "image/jpeg")})
        assert _wait(lambda: len(fake.files[("dropbox", "kim@example.com")]) == 1)
        assert owner.delete(f"/api/users/{kim_id}").status_code == 200
        assert fake.files[("dropbox", "kim@example.com")] == {}
        assert cloud.file_count(f"user:{kim_id}") == 0
    finally:
        for store in ("server", f"user:{sam}", f"user:{alex}"):
            for row in db.all_rows("SELECT kind, name FROM cloud_files WHERE store = ?", (store,)):
                try:
                    cloud.bring_back(row["kind"], row["name"])
                except Exception:
                    pass
            cloud.clear_config(store)
        db.execute("DELETE FROM cloud_files")
        for service in drives.SERVICES:
            settings.put(f"oauth_{service}_id", "")
            settings.put(f"oauth_{service}_secret", "")
        for key in ("oauth_redirect", "cloud_on", "cloud_provider"):
            settings.put(key, "")
