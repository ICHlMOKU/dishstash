"""Plan my week: only your own recipes, only what fits, and never a meal you already planned."""

import json
import random
from datetime import date, timedelta

import pytest

from app import ai_providers, db, store, weekplan
from tests.test_ai_providers import clean_ai  # noqa: F401

MONDAY = date.today() + timedelta(days=7 - date.today().weekday())
DAYS = [(MONDAY + timedelta(days=n)).isoformat() for n in range(7)]
DISHES = [("Lemon chicken", "chicken", 30, ["500 g chicken thighs", "2 lemons", "1 cup yogurt"]), ("Yogurt lamb kebab", "kebab", 35, ["500 g lamb", "1 cup yogurt", "1 bunch parsley"]),
          ("Spaghetti", "pasta", 20, ["200 g spaghetti", "50 g parmesan", "1 lemon"]), ("Beef stew", "stew", 180, ["1 kg beef", "3 carrots", "2 potatoes"]),
          ("Fried rice", "rice", 25, ["2 cups rice", "3 eggs", "1 cup peas"]), ("Fish tacos", "burger", 25, ["400 g white fish", "8 tortillas", "1 cabbage"]),
          ("Tomato soup", "soup", 40, ["1 kg tomatoes", "1 cup cream"]), ("Meatballs", "meat", None, ["500 g ground beef", "1 egg"]),
          ("Banana cake", "dessert", 60, ["3 bananas", "2 cups flour"]), ("Omelette", "egg", 10, ["3 eggs", "50 g cheese"]), ("Garlic sauce", "sauce", 5, ["1 cup yogurt"])]


@pytest.fixture
def planner(app_module, clean_ai):  # noqa: F811
    from fastapi.testclient import TestClient

    from app import auth

    user = auth.create_user(f"planner{random.randrange(10**9)}", "long-enough", "Planner")
    ids = {}
    for title, kind, minutes, ingredients in DISHES:
        ids[title] = store.insert_recipe(user, {"title": title, "total_minutes": minutes, "ingredients": ingredients, "steps": ["Cook it."], "category": kind, "category_from": "you"})
    client = TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(user)}"})
    client.user, client.ids = user, ids
    return client


def titles(answer):
    return [idea["recipe"] and idea["recipe"]["title"] for idea in answer["ideas"]]


def test_a_week_of_dinners_without_an_ai(planner):
    answer = planner.post("/api/plan/ideas", json={"days": DAYS, "slots": ["Dinner"]}).json()
    found = titles(answer)
    assert len(found) == 7 and None not in found and len(set(found)) == 7
    assert not {"Banana cake", "Garlic sauce"} & set(found)  # not a dinner
    assert answer["by_ai"] is False and planner.get(f"/api/plan?start={DAYS[0]}").json()["entries"] == []  # nothing planned yet
    for idea in answer["ideas"]:
        if idea["why"]:
            assert idea["why"].startswith("Shares ") and " with " in idea["why"]


def test_time_and_diet_are_never_bent(planner):
    answer = planner.post("/api/plan/ideas", json={"days": DAYS, "slots": ["Dinner"], "max_minutes": 30}).json()
    found = [t for t in titles(answer) if t]
    assert set(found) == {"Lemon chicken", "Spaghetti", "Fried rice", "Fish tacos", "Omelette"}
    assert any("no recipe" in note for note in answer["notes"]) and any("say how long" in note for note in answer["notes"])
    answer = planner.post("/api/plan/ideas", json={"days": DAYS, "slots": ["Dinner"], "diets": ["vegan"]}).json()
    assert not any(titles(answer))


def test_whats_planned_stays_and_isnt_repeated(planner):
    planner.post("/api/plan", json={"day": DAYS[2], "slot": "Dinner", "recipe_id": planner.ids["Spaghetti"]})
    answer = planner.post("/api/plan/ideas", json={"days": DAYS[:4], "slots": ["Dinner"]}).json()
    assert [idea["day"] for idea in answer["ideas"]] == [DAYS[0], DAYS[1], DAYS[3]]
    assert "Spaghetti" not in titles(answer) and any("already planned" in note for note in answer["notes"])


def test_all_new_and_one_more_idea(planner):
    first = [i["recipe"]["id"] for i in planner.post("/api/plan/ideas", json={"days": DAYS[:3]}).json()["ideas"]]
    again = [i["recipe"]["id"] for i in planner.post("/api/plan/ideas", json={"days": DAYS[:3], "avoid": first}).json()["ideas"]]
    assert not set(first) & set(again)
    everything = list(planner.ids.values())
    assert None not in titles(planner.post("/api/plan/ideas", json={"days": DAYS[:3], "avoid": everything}).json())  # better again than nothing
    assert titles(planner.post("/api/plan/ideas", json={"days": DAYS[:1], "avoid": everything, "quick": True}).json()) == [None]  # one more: none left


def test_only_meals_of_the_same_week_are_named():
    def dish(number):
        found = object.__new__(weekplan.Dish)
        found.id, found.foods = number, ["butter"]
        return found
    sunday_before = (MONDAY - timedelta(days=1)).isoformat()
    assert weekplan.shares(DAYS[0], dish(1), [(sunday_before, dish(2))]) == ""
    assert weekplan.shares(DAYS[0], dish(1), [(DAYS[6], dish(2))]) == "Shares butter with Sunday"


def test_the_ai_chooses_only_from_the_list(planner, monkeypatch):
    asked = []

    def chat(prompt, schema, timeout=0, pictures=None):
        asked.append(prompt)
        rows = {line.split(" | ")[1]: int(line.split(" | ")[0]) for line in prompt.split("RECIPES")[1].splitlines()[1:] if " | " in line}
        return {"meals": [{"meal": 1, "recipe": rows["Beef stew"]}, {"meal": 2, "recipe": 0}, {"meal": 3, "recipe": 999}, {"meal": 4, "recipe": rows["Beef stew"]}, {"meal": "x"}]}

    monkeypatch.setattr(ai_providers, "chat", chat)
    monkeypatch.setattr(weekplan.ai, "configured", lambda: True)
    answer = planner.post("/api/plan/ideas", json={"days": DAYS[:4], "slots": ["Dinner"], "wish": "stew on Monday, eating out Tuesday"}).json()
    found = titles(answer)
    assert answer["by_ai"] and found[0] == "Beef stew" and found[1] is None and found[2] and found[3] and found.count("Beef stew") == 1
    assert 'asks: "stew on Monday, eating out Tuesday"' in asked[0] and "Monday dinner" in asked[0]
    assert db.one("SELECT count FROM ai_usage WHERE user_id = ?", (planner.user,))["count"] == 1


def test_when_the_ai_fails_the_week_is_still_filled_and_says_so(planner, monkeypatch):
    def chat(*_, **__):
        raise ai_providers.AIUnavailable("busy")

    monkeypatch.setattr(ai_providers, "chat", chat)
    monkeypatch.setattr(weekplan.ai, "configured", lambda: True)
    answer = planner.post("/api/plan/ideas", json={"days": DAYS[:3], "wish": "something light"}).json()
    assert all(titles(answer)) and not answer["by_ai"] and "wasn't used" in " ".join(answer["notes"])


def test_another_idea_for_one_meal(planner):
    first = planner.post("/api/plan/ideas", json={"days": DAYS[:3], "slots": ["Dinner"]}).json()["ideas"]
    others = [{"day": i["day"], "recipe_id": i["recipe"]["id"]} for i in first[1:]]
    turned_down = [first[0]["recipe"]["id"]]
    seen = set()
    for _ in range(6):
        idea = planner.post("/api/plan/ideas", json={"days": [DAYS[0]], "slots": ["Dinner"], "others": others, "avoid": turned_down, "quick": True}).json()["ideas"][0]
        assert idea["recipe"]["id"] not in turned_down + [o["recipe_id"] for o in others]
        turned_down.append(idea["recipe"]["id"])
        seen.add(idea["recipe"]["title"])
    assert len(seen) == 6
    assert planner.post("/api/plan/ideas", json={"days": [DAYS[0]], "others": others, "avoid": list(planner.ids.values()), "quick": True}).json()["ideas"][0]["recipe"] is None


def test_shared_shopping_wins(planner):
    """With yoghurt bought for one dinner, the next one more often uses it too."""
    rows = db.all_rows("SELECT * FROM recipes WHERE owner_id = ?", (planner.user,))
    dishes, _ = weekplan.fitting(rows, {}, {}, [], 0, date.today())
    by = {d.title: d for d in dishes}
    assert weekplan.shares(DAYS[1], by["Yogurt lamb kebab"], [(DAYS[0], by["Lemon chicken"]), (DAYS[2], by["Beef stew"])]) == "Shares yogurt with Monday"
    assert weekplan.shares(DAYS[1], by["Beef stew"], [(DAYS[0], by["Lemon chicken"])]) == ""
    after = [0, 0]
    for seed in range(200):
        chosen = {(DAYS[0], "Dinner"): by["Lemon chicken"]}
        weekplan.pick([by["Yogurt lamb kebab"], by["Fish tacos"]], [(DAYS[1], "Dinner")], chosen, random.Random(seed))
        after[chosen[(DAYS[1], "Dinner")].title == "Yogurt lamb kebab"] += 1
    assert after[1] > after[0]


def test_the_whole_week_is_planned_at_once_or_not_at_all(planner):
    meals = [{"day": DAYS[0], "slot": "Dinner", "recipe_id": planner.ids["Beef stew"]}, {"day": DAYS[1], "slot": "Dinner", "recipe_id": 987654}]
    assert planner.post("/api/plan/many", json={"meals": meals}).status_code == 404
    assert planner.get(f"/api/plan?start={DAYS[0]}").json()["entries"] == []
    assert len(planner.post("/api/plan/many", json={"meals": meals[:1]}).json()["ids"]) == 1
    assert planner.get(f"/api/plan?start={DAYS[0]}").json()["entries"][0]["recipe"]["title"] == "Beef stew"


def test_someone_elses_recipes_stay_out(planner, app_module):
    from app import auth

    other = auth.create_user(f"else{random.randrange(10**9)}", "long-enough", "Else")
    store.insert_recipe(other, {"title": "Secret stew", "category": "stew", "category_from": "you", "ingredients": ["1 kg secret"], "steps": ["x"]})
    for _ in range(5):
        assert "Secret stew" not in titles(planner.post("/api/plan/ideas", json={"days": DAYS}).json())
    assert json.dumps(planner.post("/api/plan/ideas", json={"days": []}).status_code) == "422"
