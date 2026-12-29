"""Favourites, notes and "cooked it", what can I cook, translations, and the phone's offline copy."""
import json

import pytest
from fastapi.testclient import TestClient

from app import fridge


@pytest.fixture(scope="module")
def people(app_module):
    from app import auth, db

    # accounts of their own, so other tests changing passwords don't matter
    clients = []
    for name in ("robin", "marks"):
        db.execute("INSERT INTO users (username, display_name, password_hash, is_admin, created_at) VALUES (?, ?, ?, 0, ?)",
                   (name, name.title(), auth.hash_password("secret123"), db.now()))
        client = TestClient(app_module.app)
        assert client.post("/api/auth/login", json={"username": name, "password": "secret123"}).status_code == 200
        clients.append(client)
    owner, other = clients
    return owner, other


def write(client, title, ingredients, steps=("Cook it.",), **more):
    r = client.post("/api/recipes", json={"title": title, "ingredients": list(ingredients), "steps": list(steps), **more})
    assert r.status_code == 200, r.text
    return r.json()


def test_favourites_notes_and_cooked_are_each_persons_own(people):
    owner, other = people
    recipe = write(owner, "Lamb stew", ["500g lamb", "2 onions"])
    assert (recipe["favourite"], recipe["my_note"], recipe["cooked"], recipe["last_cooked"]) == (False, "", 0, None)
    # someone else can't mark a recipe they can't see
    assert other.put(f"/api/recipes/{recipe['id']}/mark", json={"favourite": True}).status_code == 404
    folder = owner.post("/api/folders", json={"name": "Marks"}).json()["id"]
    owner.post(f"/api/folders/{folder}/recipes", json={"recipe_id": recipe["id"]})
    code = owner.post(f"/api/folders/{folder}/invite").json()["code"]
    assert other.post(f"/api/invites/{code}/accept").status_code == 200

    owner.put(f"/api/recipes/{recipe['id']}/mark", json={"favourite": True})
    owner.put(f"/api/recipes/{recipe['id']}/mark", json={"note": " Less salt next time "})
    assert owner.post(f"/api/recipes/{recipe['id']}/cooked").json()["cooked"] == 1
    assert owner.post(f"/api/recipes/{recipe['id']}/cooked").json()["cooked"] == 2
    assert owner.delete(f"/api/recipes/{recipe['id']}/cooked").json()["cooked"] == 1
    mine = owner.get(f"/api/recipes/{recipe['id']}").json()
    assert mine["favourite"] and mine["my_note"] == "Less salt next time" and mine["cooked"] == 1 and mine["last_cooked"]
    theirs = other.get(f"/api/recipes/{recipe['id']}").json()
    assert (theirs["favourite"], theirs["my_note"], theirs["cooked"]) == (False, "", 0)

    first = owner.get("/api/recipes", params={"sort": "cooked"}).json()[0]
    assert first["id"] == recipe["id"] and first["favourite"] and first["cooked"] == 1
    assert owner.get(f"/api/folders/{folder}").json()["recipes"][0]["favourite"]
    # a shared link shows none of it
    token = owner.post(f"/api/recipes/{recipe['id']}/share").json()["token"]
    assert "Less salt" not in TestClient(owner.app).get(f"/s/{token}").text
    assert "Less salt" not in TestClient(owner.app).get(f"/api/shared/{token}").text


@pytest.mark.parametrize("have, line, same", [
    ("chicken", "800g chicken breast, cubed", True),
    ("onions", "1 large onion, grated", True),
    ("tomatoes", "2 tbsp tomato paste", False),
    ("rice", "1 tbsp rice vinegar", False),
    ("butter", "2 tbsp melted butter", True),
    ("butter", "1 cup peanut butter", False),
    ("milk", "400ml coconut milk", False),
    ("coconut milk", "400ml coconut milk", True),
    ("chicken", "500ml chicken stock", False),
    ("shrimp", "300g prawns, peeled", True),
    ("beef mince", "500g ground beef", True),
    ("مرغ", "800g chicken breast", True),
    ("chicken", "۵۰۰ گرم سینه مرغ", True),
    ("گوجه", "۲ قاشق غذاخوری رب گوجه فرنگی", False),
    ("tomato paste", "۲ قاشق غذاخوری رب گوجه فرنگی", True),
    ("پیاز", "۲ عدد پیاز", True),
    ("egg", "1 eggplant", False),
    ("eggs", "2 eggs, beaten", True),
])
def test_the_same_food_is_found_and_a_different_one_is_not(have, line, same):
    from app.ingredients import to_grocery

    name = to_grocery(line).name
    found = any(fridge._match(h, n) for h in fridge._names(have) for n in fridge._names(name))
    assert found is same, (fridge._names(have), name, fridge._names(name))


def test_what_can_i_cook_puts_the_fewest_missing_first(people):
    _, other = people
    pilaf = write(other, "Chicken pilaf", ["500g chicken thighs", "2 cups basmati rice", "1 onion", "1 tsp salt", "2 tbsp olive oil"])
    curry = write(other, "Chicken curry", ["500g chicken", "400ml coconut milk", "2 tbsp curry paste", "1 onion"])
    write(other, "Banana bread", ["3 bananas", "2 cups flour"])
    found = other.post("/api/recipes/cookable", json={"have": ["chicken, rice and onions"]}).json()["recipes"]
    found = [r for r in found if r["title"] != "Lamb stew"]  # shared with them by another test, and it has onions
    assert [r["title"] for r in found] == ["Chicken pilaf", "Chicken curry"]  # and no banana bread
    assert found[0]["missing"] == [] and found[0]["total"] == 3  # salt and oil never count
    assert found[1]["missing_indexes"] == [1, 2] and len(found[1]["missing"]) == 2
    assert other.post("/api/recipes/cookable", json={"have": [" "]}).status_code == 400
    # "Add what's missing" puts only those on the list
    grocery = other.get("/api/lists").json()[0]["id"]
    added = other.post(f"/api/lists/{grocery}/recipes", json={"recipe_id": curry["id"], "indexes": found[1]["missing_indexes"]})
    assert added.json()["added"] == 2
    assert pilaf["id"] != curry["id"]


def test_a_translation_is_kept_beside_the_recipe_and_made_again_when_it_changes(people, monkeypatch):
    from app import ai, ai_providers

    owner, _ = people
    recipe = write(owner, "Garlic rice", [{"text": "2 cups rice", "group": "Rice"}, {"text": "4 cloves garlic", "group": "Rice"}],
                   ["Wash the rice.", "Cook for 20 minutes."], notes="Rest it.")
    asked = []
    words = {"2 cups rice": "۲ پیمانه برنج", "4 cloves garlic": "۴ حبه سیر", "Wash the rice.": "برنج را بشویید.",
             "Cook for 20 minutes.": "۲۰ دقیقه بپزید.", "Rice": "برنج", "Cook for 25 minutes.": "۲۵ دقیقه بپزید."}

    def answer(prompt, schema, timeout=0):
        asked.append(prompt)
        lines = [line.split(". ", 1) for line in prompt.split("Lines:\n")[1].strip().splitlines()]
        out = [{"number": int(n), "text": words[text]} for n, text in lines]
        if len(asked) == 1:
            out = out[:-1]  # a small model that leaves a line out is asked again
        return {"title": "برنج سیردار", "description": "made up", "notes": "بگذارید بماند.", "lines": out}

    monkeypatch.setattr(ai, "_chat", answer)
    monkeypatch.setattr(ai_providers, "active", lambda *a, **k: ["x"])
    url = f"/api/recipes/{recipe['id']}/translate"
    told = owner.post(url, json={"language": "fa"}).json()
    assert told["title"] == "برنج سیردار" and told["description"] == ""  # nothing to translate, nothing made up
    assert told["ingredients"] == [{"text": "۲ پیمانه برنج", "group": "برنج"}, {"text": "۴ حبه سیر", "group": "برنج"}]
    assert told["steps"][1]["text"] == "۲۰ دقیقه بپزید." and len(asked) == 2
    assert owner.post(url, json={"language": "fa"}).json() == told and len(asked) == 2  # kept
    full = owner.get(f"/api/recipes/{recipe['id']}").json()
    assert full["translations"] == ["fa"] and full["title"] == "Garlic rice"  # the original stays

    grocery = owner.get("/api/lists").json()[0]["id"]
    owner.post(f"/api/lists/{grocery}/recipes", json={"recipe_id": recipe["id"], "language": "fa", "indexes": [1]})
    assert any("garlic" in i["name"] for i in owner.get(f"/api/lists/{grocery}").json()["items"])

    owner.put(f"/api/recipes/{recipe['id']}", json={"steps": ["Wash the rice.", "Cook for 25 minutes."]})
    assert owner.get(f"/api/recipes/{recipe['id']}").json()["translations"] == []
    assert owner.post(url, json={"language": "fa"}).json()["steps"][1]["text"] == "۲۵ دقیقه بپزید."
    assert owner.post(url, json={"language": "xx"}).status_code == 400
    monkeypatch.setattr(ai, "_chat", lambda *a, **k: {"title": "x", "description": "", "notes": "", "lines": []})
    assert owner.post(url, json={"language": "es"}).status_code == 422


def test_the_phone_keeps_only_what_changed(people):
    owner, other = people
    recipe = write(owner, "Offline soup", ["1 leek"])
    index = {r["id"]: r["tag"] for r in owner.get("/api/offline").json()["recipes"]}
    assert recipe["id"] in index
    got = owner.post("/api/offline", json={"ids": [recipe["id"]]}).json()["recipes"]
    assert got[0]["title"] == "Offline soup" and got[0]["tag"] == index[recipe["id"]]
    owner.put(f"/api/recipes/{recipe['id']}/mark", json={"note": "More leek"})
    after = {r["id"]: r["tag"] for r in owner.get("/api/offline").json()["recipes"]}
    assert after[recipe["id"]] != index[recipe["id"]]
    assert {k: v for k, v in after.items() if k != recipe["id"]} == {k: v for k, v in index.items() if k != recipe["id"]}
    # someone else's recipe can't be asked for
    assert other.post("/api/offline", json={"ids": [recipe["id"]]}).json()["recipes"] == []


def test_marks_travel_with_an_export(people, tmp_path):
    from app import backup, db

    owner, other = people
    me = db.one("SELECT id FROM users WHERE username = 'robin'")["id"]
    them = db.one("SELECT id FROM users WHERE username = 'marks'")["id"]
    recipe = write(owner, "Exported pie", ["1 pie crust"])
    owner.put(f"/api/recipes/{recipe['id']}/mark", json={"favourite": True, "note": "Hotter oven"})
    owner.post(f"/api/recipes/{recipe['id']}/cooked")
    path, _ = backup.export(me, False)
    backup.import_file(them, path)
    copied = [r for r in other.get("/api/recipes").json() if r["title"] == "Exported pie"][0]
    full = other.get(f"/api/recipes/{copied['id']}").json()
    assert full["favourite"] and full["my_note"] == "Hotter oven" and full["cooked"] == 1
    json.dumps(full)


def _pcm(seconds=0.3):
    return b"\x10\x00" * int(24000 * seconds)


def test_reading_aloud_must_be_the_step_itself():
    from app.speech import faithful

    assert faithful("Grill for 10 to 12 minutes.", "Grill for ten to twelve minutes.")
    assert faithful("۲۰ دقیقه بپزید.", "بیست دقیقه بپزید")
    assert not faithful("Grill for 10 to 12 minutes.", "Grill for 20 to 12 minutes.")  # another number
    assert not faithful("Grill the chicken for 10 minutes.", "Sure! That sounds delicious, enjoy your meal.")
    assert not faithful("Grill it.", "")


def test_a_step_is_read_by_chatgpt_or_gemini_once_and_kept(people, monkeypatch):
    import base64

    from app import ai_providers, db, speech

    owner, other = people
    recipe = write(owner, "Read me", ["1 egg"], ["Boil the egg for 7 minutes."])
    url = f"/api/recipes/{recipe['id']}/speech"
    on = []
    monkeypatch.setattr(ai_providers, "active", lambda: on)
    # Claude has no voice: the phone is told so and uses its own
    on.append(ai_providers.Provider("claude", True, key="k", model="m"))
    assert owner.post(url, json={"text": "Boil the egg."}).status_code == 503

    sent, answers = [], []

    class Socket:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def send(self, message):
            sent.append(json.loads(message))

        def recv(self, timeout=None):
            return json.dumps(self.events.pop(0))

    def connect(address, key):
        assert key == "sk-test" and "gpt-realtime-2.1-mini" in address
        socket = Socket()
        socket.events = [
            {"type": "session.created"},
            {"type": "response.output_audio.delta", "delta": base64.b64encode(_pcm()).decode()},
            {"type": "response.output_audio_transcript.done", "transcript": answers.pop(0)},
            {"type": "response.done", "response": {"status": "completed"}},
        ]
        return socket

    monkeypatch.setattr(speech, "_connect", connect)
    on.append(ai_providers.Provider("openai", True, key="sk-test", model="gpt-5.4-mini"))
    answers += ["Boil the egg for 9 minutes.", "Boil the egg for seven minutes."]  # read wrong once, then right
    used = lambda: db.one("SELECT COALESCE(SUM(count), 0) AS n FROM ai_usage u JOIN users p ON p.id = u.user_id "
                          "WHERE p.username = 'robin'")["n"]
    before = used()
    first = owner.post(url, json={"text": "Boil the egg for 7 minutes."})
    assert first.status_code == 200 and first.headers["content-type"] == "audio/mpeg" and len(first.content) > 500
    assert answers == [] and "7 minutes" in sent[1]["response"]["input"][0]["content"][0]["text"]
    assert owner.post(url, json={"text": "Boil the egg for 7 minutes."}).content == first.content  # kept: not asked again
    answers.append("Peel it.")
    assert owner.post(url, json={"text": "Peel it."}).status_code == 200
    assert used() == before + 1  # a whole recipe is one AI use
    assert other.post(url, json={"text": "Peel it."}).status_code == 404  # not their recipe

    # read wrong twice: no sound at all rather than a wrong step
    answers += ["Fry it.", "Bake a cake for everyone."]
    assert owner.post(url, json={"text": "Rinse under cold water until cool."}).status_code == 503

    on[:] = [ai_providers.Provider("gemini", True, key="g", model="m")]
    asked = []

    def gemini(provider, method, address, timeout, **kwargs):
        asked.append((address, kwargs["json"]))
        return {"candidates": [{"content": {"parts": [{"inlineData": {"data": base64.b64encode(speech._wav(_pcm())).decode()}}]}}]}

    monkeypatch.setattr(ai_providers, "_send", gemini)
    assert owner.post(url, json={"text": "تخم‌مرغ را بپزید.", "language": "fa"}).status_code == 200
    assert asked[0][0].endswith("gemini-3.8-flash-tts:generateContent")
    assert asked[0][1]["contents"][0]["parts"][0]["text"] == "تخم‌مرغ را بپزید."
