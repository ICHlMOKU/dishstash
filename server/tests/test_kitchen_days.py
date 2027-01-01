"""What a day's meals add up to, food that goes off, stars and photos of what was cooked, printing, and the phone's widget."""

import io
import json
from datetime import date

import pytest
from PIL import Image

from app import ahead, cloud, db, eating, quota

DAY = "2027-05-04"


@pytest.fixture(scope="module")
def sam(owner):
    return Somebody(owner)


@pytest.fixture(scope="module")
def other(app_module, owner):
    from fastapi.testclient import TestClient

    from app import auth
    db.execute("INSERT INTO users (username, display_name, password_hash, created_at) VALUES ('lena-days', 'Lena', ?, ?)", (auth.hash_password("secret123"), db.now()))
    client = TestClient(app_module.app)
    assert client.post("/api/auth/login", json={"username": "lena-days", "password": "secret123"}).status_code == 200
    return Somebody(client)


class Somebody:
    def __init__(self, client):
        self.http, self.id = client, client.get("/api/auth/status").json()["user"]["id"]

    def recipe(self, title, ingredients=("1 onion",), steps=("Cook it.",), **more):
        answer = self.http.post("/api/recipes", json={"title": title, "ingredients": list(ingredients), "steps": list(steps), **more})
        assert answer.status_code == 200, answer.text
        return answer.json()["id"]


def jpeg(color="#c60"):
    out = io.BytesIO()
    Image.new("RGB", (60, 40), color).save(out, "JPEG")
    return {"file": ("dish.jpg", out.getvalue(), "image/jpeg")}


def estimate(recipe_id, kcal=500, **more):
    per = {"kcal": kcal, "protein": 30.0, "fat": 20.0, "carbs": 42.0, "fiber": 2.0, **more}
    db.execute("UPDATE recipes SET nutrition_estimate = ? WHERE id = ?",
               (json.dumps({"per_serving": per, "servings": 2, "matched": 1, "total": 1, "items": [{"text": "1 onion", "food": "Onion", "grams": 100}]}), recipe_id))


def plan(who, day=DAY):
    return who.http.get(f"/api/plan?start={day}&days=7").json()


def test_a_planned_meal_says_what_a_serving_has(sam):
    known, unknown = sam.recipe("Counted stew"), sam.recipe("Uncounted stew")
    written = sam.recipe("Written stew", nutrition={"Calories": "1,250 kcal", "Protein": "30,5 g", "Carbs": "12 g", "Fibre": "4 g"})
    estimate(known)
    for recipe in (known, unknown, written):
        assert sam.http.post("/api/plan", json={"day": DAY, "slot": "Dinner", "recipe_id": recipe}).status_code == 200
    found = {e["recipe"]["title"]: e["recipe"]["serving"] for e in plan(sam)["entries"]}
    assert found["Counted stew"] == {"kcal": 500, "protein": 30.0, "carbs": 40.0, "fat": 20.0}
    assert found["Uncounted stew"] is None
    assert found["Written stew"] == {"kcal": 1250, "protein": 30.5, "carbs": 8.0, "fat": None}


@pytest.mark.parametrize("text,value", [("389 kcal", 389), ("1,250 calories", 1250), ("1.5 g", 1.5), ("2,5 g", 2.5), ("1000 kJ", 239.0), ("", None), ("a lot", None)])
def test_numbers_as_recipe_pages_write_them(text, value):
    assert eating._number(text) == (None if value is None else pytest.approx(value, abs=0.1))


def test_an_estimate_that_missed_half_the_dish_isnt_counted(sam):
    half = sam.recipe("Half known")
    db.execute("UPDATE recipes SET nutrition_estimate = ? WHERE id = ?", (json.dumps(
        {"per_serving": {"kcal": 90}, "items": [{"text": "a", "food": "Onion", "grams": 50}, {"text": "b", "food": None, "grams": 500}]}), half))
    assert eating.serving(db.one("SELECT * FROM recipes WHERE id = ?", (half,))) is None


def test_my_own_target(sam, other):
    assert plan(sam)["target"] == {"kcal": None, "protein": None, "carbs": None}
    assert sam.http.put("/api/me/target", json={"kcal": 1800, "protein": 120}).json() == {"kcal": 1800, "protein": 120, "carbs": None}
    assert plan(sam)["target"] == {"kcal": 1800, "protein": 120, "carbs": None}
    assert plan(other)["target"]["kcal"] is None
    assert sam.http.put("/api/me/target", json={"kcal": 20}).status_code == 422
    assert sam.http.put("/api/me/target", json={}).json()["kcal"] is None


def test_food_that_goes_off_is_reminded_of_with_a_dish(sam, other):
    sam.recipe("Spinach pie", ["500 g spinach", "4 eggs"])
    sam.recipe("Spinach lasagne", ["500 g spinach", "ricotta", "lasagne sheets"])
    food = [{"name": " Spinach ", "goes_off": "2027-06-10"}, {"name": "eggs"}, {"name": "spinach", "goes_off": "2027-06-11"}, {"name": ""}, {"name": "milk", "goes_off": "soon"}]
    assert sam.http.put("/api/me/food", json={"food": food}).json()["food"] == [
        {"name": "spinach", "goes_off": "2027-06-11"}, {"name": "eggs", "goes_off": None}, {"name": "milk", "goes_off": None}]
    assert other.http.get("/api/me/food").json() == {"food": []}
    assert ahead.evenings(sam.id, date(2027, 6, 9), 7) == [
        {"day": "2027-06-10", "title": "Use it before it goes off", "body": "Spinach goes off tomorrow. Spinach pie uses it."}]
    assert ahead.evenings(sam.id, date(2027, 6, 11), 7) == []
    # together with something to soak for tomorrow it is one message
    beans = sam.recipe("Bean soup", ["250 g dried beans, soaked overnight"])
    sam.http.post("/api/plan", json={"day": "2027-06-11", "slot": "Dinner", "recipe_id": beans})
    assert sam.http.get("/api/plan/evenings?start=2027-06-10&days=1").json()["evenings"] == [
        {"day": "2027-06-10", "title": "Tonight, for tomorrow: Bean soup", "body": "250 g dried beans, soaked overnight\nSpinach goes off tomorrow. Spinach pie uses it."}]


def test_what_goes_off_first_is_cooked_first(sam):
    sam.recipe("Plain omelette", ["4 eggs"])
    found = sam.http.post("/api/recipes/cookable", json={"have": ["eggs", "spinach"], "soon": ["spinach"]}).json()["recipes"]
    assert [r["title"] for r in found[:2]] == ["Spinach pie", "Spinach lasagne"] and found[0]["uses_soon"] == ["spinach"]
    assert sam.http.post("/api/recipes/cookable", json={"have": ["eggs", "spinach"]}).json()["recipes"][0]["uses_soon"] == []


def test_stars_and_a_photo_each_time(sam, other):
    dish = sam.recipe("Starred dish")
    path = f"/api/recipes/{dish}/cooked"
    first = sam.http.post(path).json()["cooks"][0]["id"]
    second = sam.http.post(path).json()["cooks"][0]["id"]
    sam.http.put(f"{path}/{first}", json={"stars": 2})
    marks = sam.http.put(f"{path}/{second}", json={"stars": 5}).json()
    assert (marks["cooked"], marks["stars"]) == (2, 3.5)
    assert [c["stars"] for c in marks["cooks"]] == [5, 2]
    assert sam.http.put(f"{path}/{second}", json={"stars": 6}).status_code == 422
    before = quota.storage_used(sam.id)
    shown = sam.http.post(f"{path}/{second}/image", files=jpeg()).json()["cooks"][0]["photo"]
    assert sam.http.get(shown).headers["content-type"] == "image/jpeg"
    assert quota.storage_used(sam.id) > before
    name = shown.split("/")[2].split("?")[0]
    assert cloud._in_use("images", name) and ("images", name) in cloud._to_move("cloud", "server")
    assert sam.http.post(f"{path}/{second}/image", files={"file": ("x.jpg", b"no", "image/jpeg")}).status_code == 400
    # nobody else's
    assert other.http.put(f"{path}/{second}", json={"stars": 1}).status_code == 404
    listed = {r["title"]: r for r in sam.http.get("/api/recipes?sort=stars").json()}
    assert next(iter(listed)) == "Starred dish" and listed["Starred dish"]["stars"] == 3.5
    # another photo takes its place, and taking it back takes the photo along
    again = sam.http.post(f"{path}/{second}/image", files=jpeg("#06c")).json()["cooks"][0]["photo"]
    assert not (db.IMAGE_DIR / name).exists()
    left = sam.http.delete(path).json()
    assert (left["cooked"], left["stars"]) == (1, 2)
    assert not (db.IMAGE_DIR / again.split("/")[2].split("?")[0]).exists()
    assert sam.http.delete(f"{path}/{first}").json()["cooks"] == []


def test_the_photos_go_with_the_recipe(sam):
    dish = sam.recipe("Short-lived dish")
    cook = sam.http.post(f"/api/recipes/{dish}/cooked").json()["cooks"][0]["id"]
    photo = sam.http.post(f"/api/recipes/{dish}/cooked/{cook}/image", files=jpeg()).json()["cooks"][0]["photo"].split("/")[2].split("?")[0]
    assert (db.IMAGE_DIR / photo).exists()
    assert sam.http.get("/api/offline").json()["recipes"]
    sam.http.delete(f"/api/recipes/{dish}")
    assert not (db.IMAGE_DIR / photo).exists()


def test_all_of_it_travels_with_an_export(sam, other):
    from app import backup
    dish = sam.recipe("Travelling dish", ["1 turnip"])
    cook = sam.http.post(f"/api/recipes/{dish}/cooked").json()["cooks"][0]["id"]
    sam.http.put(f"/api/recipes/{dish}/cooked/{cook}", json={"stars": 4})
    sam.http.post(f"/api/recipes/{dish}/cooked/{cook}/image", files=jpeg())
    sam.http.put("/api/me/target", json={"kcal": 1900})
    sam.http.put("/api/me/food", json={"food": [{"name": "turnips", "goes_off": "2027-06-20"}]})
    path, _ = backup.export(sam.id, False)
    backup.import_file(other.id, path)
    there = next(r for r in other.http.get("/api/recipes").json() if r["title"] == "Travelling dish")
    cooks = other.http.get(f"/api/recipes/{there['id']}").json()["cooks"]
    assert [c["stars"] for c in cooks] == [4] and other.http.get(cooks[0]["photo"]).status_code == 200
    assert plan(other)["target"]["kcal"] == 1900
    assert other.http.get("/api/me/food").json()["food"] == [{"name": "turnips", "goes_off": "2027-06-20"}]


def test_a_recipe_for_paper(sam):
    dish = sam.recipe("Soup <b>& bread", ["1 kg flour", "2 eggs"], ["Mix.", "Bake."], notes="Good <i>cold")
    page = sam.http.post(f"/api/recipes/{dish}/print", json={}).json()
    assert page["title"] == "Soup <b>& bread" and "<script" not in page["html"]
    assert "Soup &lt;b&gt;&amp; bread" in page["html"] and "1 kg flour" in page["html"] and "Good &lt;i&gt;cold" in page["html"]
    shown = sam.http.post(f"/api/recipes/{dish}/print", json={"title": "Soup", "servings": "8 servings", "ingredients": ["2 kg flour", "4 eggs"], "steps": ["only one"]}).json()["html"]
    assert "2 kg flour" in shown and "1 kg flour" not in shown and "8 servings" in shown and "Mix." in shown and "only one" not in shown


def test_a_folder_as_a_cookbook(sam, other):
    folder = sam.http.post("/api/folders", json={"name": "Sunday <food>"}).json()["id"]
    assert sam.http.get(f"/api/folders/{folder}/print").status_code == 400
    for title in ("Zucchini bake", "Apple cake"):
        sam.http.post(f"/api/folders/{folder}/recipes", json={"recipe_id": sam.recipe(title)})
    page = sam.http.get(f"/api/folders/{folder}/print").json()["html"]
    assert "Sunday &lt;food&gt;" in page and "2 recipes" in page and page.count("<article") == 2
    assert page.index("<h1 dir=\"auto\">Apple cake") < page.index("<h1 dir=\"auto\">Zucchini bake")
    assert other.http.get(f"/api/folders/{folder}/print").status_code == 404


def test_what_the_widget_shows(sam, other):
    day = "2027-08-01"
    dish = sam.recipe("Widget dinner", total_minutes=35)
    sam.http.post("/api/plan", json={"day": day, "slot": "Dinner", "recipe_id": dish})
    sam.http.post("/api/plan", json={"day": day, "slot": "Dinner", "note": "Leftovers"})
    sam.http.post("/api/plan", json={"day": day, "slot": "Lunch", "note": "Not this"})
    list_id = sam.http.post("/api/lists", json={"name": "Market"}).json()["id"]
    for text in ("2 lemons", "bread"):
        sam.http.post(f"/api/lists/{list_id}/items", json={"text": text})
    told = sam.http.get(f"/api/widget?day={day}&list_id={list_id}").json()
    assert [(d["title"], d["total_minutes"]) for d in told["dinner"]] == [("Widget dinner", 35), ("Leftovers", None)]
    assert told["groceries"]["name"] == "Market" and told["groceries"]["left"] == 2
    # a list that isn't theirs is never shown
    theirs = other.http.get(f"/api/widget?day={day}&list_id={list_id}").json()
    assert theirs["dinner"] == [] and (theirs["groceries"] is None or theirs["groceries"]["id"] != list_id)
    assert sam.http.get("/api/widget?day=today").status_code == 400
