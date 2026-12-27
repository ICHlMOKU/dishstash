"""Always at home, the evening before, and questions while cooking."""

import json
import random
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from app import ahead, ai_providers, db, helper, pantry, push
from tests.test_ai_providers import clean_ai  # noqa: F401
from tests.test_push import APPLE


@pytest.fixture
def cook(app_module, clean_ai):  # noqa: F811
    from fastapi.testclient import TestClient

    from app import auth

    user = auth.create_user(f"cook{random.randrange(10**9)}", "long-enough", "Cook")
    client = TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(user)}"})
    client.user = user
    return client


# always at home -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("line", ["1 tsp salt", "Salt and pepper to taste", "2 tbsp olive oil", "1 cup boiling water", "½ tsp freshly ground black pepper", "نمک و فلفل", "3 cloves garlic, minced",
                                  "1 cup all-purpose flour", "2 tbsp white sugar", "50 g unsalted butter, softened", "2 cups basmati rice", "سیر ۲ حبه"])
def test_these_are_at_home(line):
    assert pantry.Pantry([*pantry.START, "Garlic", "flour", "sugar", "Butter", "rice"]).has(line)


@pytest.mark.parametrize("line", ["2 tbsp brown sugar", "100 g almond flour", "2 tbsp peanut butter", "1 tsp garlic powder", "2 tbsp rice vinegar", "1 cup coconut water", "2 tbsp sesame oil",
                                  "1 red pepper", "2 spring onions", "1 lemon", "200 ml buttermilk", "1 tbsp fish sauce", "1 tsp cayenne pepper", "2 cups arborio rice"])
def test_these_have_to_be_bought(line):
    assert not pantry.Pantry([*pantry.START, "Garlic", "flour", "sugar", "Butter", "rice", "onion", "fish"]).has(line)


def test_only_what_is_on_the_list_counts():
    assert not pantry.Pantry([]).has("1 tsp salt")
    assert not pantry.Pantry(["Salt"]).has("salt and pepper") and pantry.Pantry(["Salt", "Black pepper"]).has("salt and pepper")


def test_it_stays_off_the_grocery_list_unless_picked(cook):
    assert cook.get("/api/me/pantry").json()["foods"] == ["Salt", "Pepper", "Oil", "Water"]
    assert cook.put("/api/me/pantry", json={"foods": ["salt", "Garlic, eggs", "garlic", " "]}).json()["foods"] == ["Salt", "Garlic", "Eggs"]
    recipe = cook.post("/api/recipes", json={"title": "Pasta", "ingredients": ["200 g spaghetti", "2 cloves garlic", "1 tsp salt", "2 tbsp olive oil"], "steps": ["Cook."]}).json()["id"]
    basket = cook.get("/api/lists").json()[0]["id"]
    answer = cook.post(f"/api/lists/{basket}/recipes", json={"recipe_id": recipe}).json()
    assert answer["added"] == 2 and answer["at_home"] == ["garlic", "salt"]
    assert {i["name"] for i in cook.get(f"/api/lists/{basket}").json()["items"]} == {"spaghetti", "olive oil"}
    assert cook.post(f"/api/lists/{basket}/recipes", json={"recipe_id": recipe, "indexes": [1]}).json() == {"added": 1, "at_home": []}  # picked by hand
    cook.post("/api/plan", json={"day": "2027-02-01", "slot": "Dinner", "recipe_id": recipe})
    assert cook.post("/api/plan/to-list", json={"start": "2027-02-01", "days": 7, "list_id": basket}).json() == {"recipes": 1, "items": 2, "at_home": ["garlic", "salt"]}
    found = cook.post("/api/recipes/cookable", json={"have": ["spaghetti"]}).json()["recipes"][0]
    assert found["missing"] == ["olive oil"]  # taken off the list of what's always there


def test_it_travels_with_an_export(cook):
    from app import auth, backup

    cook.put("/api/me/pantry", json={"foods": ["Rice"]})
    path, _ = backup.export(cook.user, False)
    other = auth.create_user(f"other{random.randrange(10**9)}", "long-enough", "Other")
    backup.import_file(other, path)
    assert pantry.get(other) == ["Rice"]


# the evening before ---------------------------------------------------------------------------------------------------

def said(*steps, ingredients=()):
    return ahead.tasks([{"text": t} for t in ingredients], [{"text": s} for s in steps])


@pytest.mark.parametrize("step", ["Cover and marinate in the fridge overnight.", "Soak the beans for 8 hours.", "Marinate for at least 6 hours or up to 2 days.", "Chill for 4-6 hours.", "Soak the chickpeas the night before.",
                                  "Let the dough rest for 24 hours.", "مرغ را یک شب در یخچال بگذارید.", "لوبیا را ۸ ساعت خیس کنید.", "Die Bohnen über Nacht einweichen.", "Laisser reposer toute la nuit."])
def test_this_starts_the_evening_before(step):
    assert said(step) == [step]


@pytest.mark.parametrize("step", ["Marinate for 2 hours.", "Rest for 5 minutes.", "Cook on low for 8 hours.", "Keeps in the fridge overnight.", "Store leftovers in the fridge for 2 days.", "Chill for 30 minutes.", "Refrigerate for up to 3 days.",
                                  "Bake for 45 minutes at 180 °C.", "Leftovers can rest overnight."])
def test_this_doesnt(step):
    assert said(step) == []


def test_only_the_sentence_that_matters_and_whats_in_the_freezer():
    assert said("Mix the yogurt and saffron. Add the chicken and marinate overnight. Grill it.", ingredients=["400 g frozen prawns", "1 cup frozen peas", "2 lemons"]) == [
        "Take out of the freezer: frozen prawns", "Add the chicken and marinate overnight."]


def plan(cook, day, title="Lamb stew", step="Soak the beans overnight."):
    recipe = cook.post("/api/recipes", json={"title": title, "ingredients": ["1 cup beans"], "steps": [step]}).json()["id"]
    cook.post("/api/plan", json={"day": day.isoformat(), "slot": "Dinner", "recipe_id": recipe})


def test_the_plan_says_it_and_the_phone_can_ask(cook):
    day = date(2027, 3, 10)
    plan(cook, day)
    plan(cook, day + timedelta(days=1), "Toast", "Toast it.")
    entries = cook.get("/api/plan?start=2027-03-08").json()["entries"]
    assert [e["ahead"] for e in entries] == [["Soak the beans overnight."], []]
    assert cook.get("/api/plan/evenings?start=2027-03-08&days=14").json()["evenings"] == [
        {"day": "2027-03-09", "title": "Tonight, for tomorrow: Lamb stew", "body": "Soak the beans overnight."}]
    plan(cook, day, "Kebab", "Marinate overnight.")
    evening = cook.get("/api/plan/evenings?start=2027-03-09&days=1").json()["evenings"][0]
    assert evening["title"] == "Tonight, for tomorrow's meals" and evening["body"] == "Lamb stew: Soak the beans overnight.\nKebab: Marinate overnight."


def test_a_browser_is_reminded_once_at_its_own_time(cook, monkeypatch):
    sent = []
    monkeypatch.setattr(push, "send", lambda to, message, client=None: sent.append((to["endpoint"], message)) or True)
    mine = {**APPLE, "endpoint": f"https://web.push.apple.com/evening{cook.user}"}
    db.execute("DELETE FROM push_evenings")
    assert cook.put("/api/push/evening", json={"at": "19:00", "zone": "Australia/Brisbane", "subscription": mine}).status_code == 200
    assert cook.post("/api/push/evening/now", json={"endpoint": mine["endpoint"]}).json() == {"at": "19:00"}
    plan(cook, date(2027, 4, 11))
    at = lambda hour, minute=0, day=10: datetime(2027, 4, day, hour - 10, minute, tzinfo=timezone.utc)  # noqa: E731  Brisbane is ten hours ahead
    assert push.remind_due(at(18, 59)) == 0
    assert push.remind_due(at(19, 1)) == 1 and push.remind_due(at(19, 2)) == 0
    assert sent[0][1]["title"] == "Tonight, for tomorrow: Lamb stew" and sent[0][1]["url"] == "/plan"
    assert push.remind_due(at(19, 0, 11)) == 0  # nothing the next evening
    cook.post("/api/push/evening/stop", json={"endpoint": mine["endpoint"]})
    assert cook.post("/api/push/evening/now", json={"endpoint": mine["endpoint"]}).json() == {"at": None}


def test_a_wrong_time_place_or_address_is_refused(cook):
    good = {"at": "19:00", "zone": "Australia/Brisbane", "subscription": APPLE}
    for wrong in ({"at": "25:00"}, {"at": "7pm"}, {"zone": "../../etc/passwd"}):
        assert cook.put("/api/push/evening", json={**good, **wrong}).status_code == 422
    for wrong in ({"zone": "Mars/Olympus"}, {"subscription": {**APPLE, "endpoint": "https://192.168.1.1/x"}}):
        assert cook.put("/api/push/evening", json={**good, **wrong}).status_code == 400


def test_a_browser_that_is_gone_isnt_written_to_again(cook):
    db.execute("INSERT OR REPLACE INTO push_evenings (endpoint, user_id, p256dh, auth, at, zone) VALUES (?, ?, ?, ?, '19:00', 'UTC')",
               (APPLE["endpoint"], cook.user, APPLE["keys"]["p256dh"], APPLE["keys"]["auth"]))
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(410)))
    push.send({"endpoint": APPLE["endpoint"], **APPLE["keys"]}, {"title": "x"}, client)
    assert not db.one("SELECT 1 FROM push_evenings WHERE endpoint = ?", (APPLE["endpoint"],))


# questions ------------------------------------------------------------------------------------------------------------

def ollama():
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('ollama_url', 'http://ollama.test'), ('ollama_model', 'small')")


def test_a_question_gets_the_recipe_as_shown_and_what_was_said_before(cook, monkeypatch):
    asked = []
    monkeypatch.setattr(ai_providers, "chat", lambda prompt, schema, timeout=0, pictures=None: asked.append(prompt) or {"answer": "Yes. Use **half a cup**\nof yogurt."})
    recipe = cook.post("/api/recipes", json={"title": "Skewers", "ingredients": ["1 cup cream"], "steps": ["Mix.", "Grill."]}).json()["id"]
    answer = cook.post(f"/api/recipes/{recipe}/ask", json={"question": "Can I use yogurt?", "step": 1, "ingredients": ["2 cups cream"], "servings": "8 servings",
                                                          "before": [{"question": "How hot?", "answer": "Very."}]})
    assert answer.json() == {"answer": "Yes. Use half a cup of yogurt."}
    prompt = asked[0]
    assert "- 2 cups cream" in prompt and "1 cup cream" not in prompt and "1. Mix.\n2. Grill." in prompt and "at step 2" in prompt
    assert "They asked: How hot?\nYou answered: Very." in prompt and prompt.rstrip().endswith("QUESTION: Can I use yogurt?")
    assert db.one("SELECT count FROM ai_usage WHERE user_id = ?", (cook.user,))["count"] == 1


def test_no_question_no_ai_and_no_answer(cook, monkeypatch):
    recipe = cook.post("/api/recipes", json={"title": "Skewers", "steps": ["Mix."]}).json()["id"]
    assert cook.post(f"/api/recipes/{recipe}/ask", json={"question": "  "}).status_code == 400
    assert cook.post(f"/api/recipes/{recipe}/ask", json={"question": "x" * 500}).status_code == 400
    assert cook.post(f"/api/recipes/{recipe}/ask", json={"question": "Why?"}).status_code == 503
    monkeypatch.setattr(ai_providers, "chat", lambda *a, **k: {"answer": " "})
    assert cook.post(f"/api/recipes/{recipe}/ask", json={"question": "Why?"}).status_code == 503
    assert cook.post("/api/recipes/999999/ask", json={"question": "Why?"}).status_code == 404
    assert not db.one("SELECT 1 FROM ai_usage WHERE user_id = ?", (cook.user,))


def test_a_long_answer_ends_at_a_sentence(monkeypatch):
    monkeypatch.setattr(ai_providers, "chat", lambda *a, **k: {"answer": "It is fine. " * 200})
    assert len(helper.ask("T", "", [], [], None, [], "Why?")) <= helper.MOST_ANSWER and json.dumps(helper.ask("T", "", [], [], None, [], "Why?")).endswith('."')
