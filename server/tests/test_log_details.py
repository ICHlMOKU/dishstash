"""The log says what exactly was changed, read, found and counted, and keeps to itself what is only somebody's own."""

from urllib.parse import unquote

import pytest

from app import activity, ai, ai_providers, logbook, nutrition, parts, quota
from app.importers import creator_site, pipeline

from .test_creator_site import internet, page, post  # noqa: F401

pytestmark = pytest.mark.usefixtures("app_module")


def said(answer) -> str:
    return unquote(answer.headers.get("X-Dishstash-Said", ""))


def last(words: str) -> str:
    return next(line["message"] for line in reversed(logbook.ring.read(limit=2000)) if words in line["message"])


def test_lists_and_changes_in_words():
    told = activity.listen()
    activity.tell_change("units", "as written", "as written")
    activity.tell_change("favourite", False, True)
    activity.tell_change("servings", None, 4)
    activity.tell_list("steps", ["a", "b"], ["b", "c"])
    activity.tell_list("steps", ["a", "b"], ["b", "a"])
    assert [text for text, _ in told] == ["favourite: no → yes", "servings: nothing → 4", "steps: added c, removed a", "steps: put in another order"]


def test_what_goes_in_a_header_stays_short_and_plain():
    sent = activity.said("PUT", "/api/recipes/7", {"recipe 7": "قرمه سبزی"}, [("steps: added " + "é" * 1400, False)])
    assert sent.isascii() and len(sent) <= 2000 and unquote(sent).startswith('edited recipe 7 "قرمه سبزی"\nsteps: added é') and unquote(sent).endswith("…")
    assert activity.said("POST", "/api/imports", {}, []) == ""


def test_somebodys_own_things_arent_in_the_admins_log():
    told = [("favourite: no → yes", False), ("note: nothing → too salty", True)]
    activity.record("PUT", "/api/recipes/7/mark", 200, "Sam", told=told)
    assert "favourite: no → yes" in last("Sam changed") and "salty" not in last("Sam changed")
    activity.record("PUT", "/api/recipes/7/mark", 200, "Ann", told=told, own=True, took=0.01)
    assert last("Ann changed").endswith("too salty")  # and no "0.0 s"


def test_an_ais_answer_as_somebody_reads_it():
    assert ai_providers.in_short({"is_recipe": True, "title": "Kebab", "notes": "", "ingredients": [{"text": "1 onion"}, {"text": "salt"}]}) == \
        "is recipe: yes · title: Kebab · ingredients (2): 1 onion; salt"
    assert ai_providers.in_short({"items": [{"number": 1, "food": "beef raw", "grams": 454.0}]}) == "items: 1 beef raw 454.0"
    assert len(ai_providers.in_short({"steps": ["word " * 400]})) < 800 and ai_providers.in_short({}) == "nothing"


def test_an_ingredient_as_it_was_counted():
    assert nutrition._counted({"text": "1 lb mince", "food": "Beef, ground, raw", "grams": 454, "kcal": 1152}) == "1 lb mince = Beef, ground, raw · 454 g · 1152 kcal"
    assert nutrition._counted({"text": "sumac", "name": "sumac", "food": "", "grams": 3}) == "sumac = not found in the food table (sumac, 3 g)"
    assert nutrition._counted({"text": "water", "food": "", "grams": 0}) == "water = nothing to count"


def table(*names):
    nutrition._index.clear()
    nutrition._foods = []
    for name in names:
        food = nutrition.Food(len(nutrition._foods), name, dict.fromkeys(nutrition.NUTRIENTS, 1.0), frozenset(nutrition._words(name)))
        for word in food.words:
            nutrition._index.setdefault(word, []).append(len(nutrition._foods))
        nutrition._foods.append(food)


@pytest.fixture()
def foods(monkeypatch):
    monkeypatch.setattr(nutrition, "_foods", None)
    monkeypatch.setattr(nutrition, "_index", {})
    table(*[f"Beef, {cut}, raw" for cut in ("loin", "rib", "round", "chuck", "brisket", "flank", "shank", "tongue")], "Soup, beef broth or bouillon canned, ready-to-serve",
          "Bread, crumbs, dry, grated, plain", "Bread, white", "Spices, pepper, red or cayenne", "Spices, oregano, dried", "Spices, coriander seed", "Salad dressing, mayonnaise, regular",
          "Spearmint, fresh", "Onions, raw", "Onions, cooked, boiled", "Beef, ground, 80% lean meat / 20% fat, raw")


@pytest.mark.parametrize("name,found", [
    ("beef broth", "Soup, beef broth"), ("breadcrumbs", "Bread, crumbs"), ("bread crumbs dry", "Bread, crumbs"), ("chili flakes dried", "Spices, pepper, red"), ("aleppo pepper", "Spices, pepper, red"),
    ("Italian seasoning", "Spices, oregano"), ("coriander powder", "Spices, coriander"), ("mayo", "Salad dressing"), ("fresh mint", "Spearmint"), ("onion raw", "Onions, raw"),
    ("onion boiled", "Onions, cooked"), ("ground beef raw", "Beef, ground")])
def test_foods_under_the_name_people_use(foods, name, found):
    assert nutrition.search(name)[0].description.startswith(found)


def test_a_story_above_the_ingredients_is_no_ingredient_list():
    text = "Meatballs in a creamy tomato sauce with spinach.\nPublished 3 January 2026\nPrep time\n15\nminutes\nServes 2\n4.9 (12 reviews)\n\nFor the meatballs:\n400 g beef\n\nFor the sauce:\n80 g spinach"
    assert [part.name for part in parts.split_parts(text)] == ["meatballs", "sauce"]
    assert [part.name for part in parts.split_parts("2 cups flour\n200 g butter\n3 star anise\n\nFor the sauce:\n80 g spinach")] == ["", "sauce"]


def test_to_taste_comes_after_the_food():
    assert ai._lines(["to taste salt and pepper", " 1 onion "]) == ["salt and pepper, to taste", "1 onion"]


@pytest.mark.parametrize("caption,dish", [("Want the full recipe?\nLamb kabobs", "Lamb kabobs"), ("Comment KEBAB and I'll send it\nFollow for more!", ""), ("Lamb kabobs recipe", "Lamb kabobs")])
def test_a_call_to_the_reader_is_no_dish(caption, dish):
    assert creator_site.dish_in(caption) == dish


def site(internet, *dishes):
    import json
    internet["https://shredexample.com/wp-json/wp/v2/search"] = json.dumps([{"url": f"https://shredexample.com/{n}", "title": title} for n, (title, _) in enumerate(dishes)])
    for n, (title, foods) in enumerate(dishes):
        internet[f"https://shredexample.com/{n}"] = page(title, foods)


HAVE = ["minced beef", "parmesan", "spinach", "sun-dried tomatoes", "basil"]


def test_the_page_that_has_far_more_of_it_than_the_others(internet):  # noqa: F811
    site(internet, ("Swedish Meatballs", ("400 g minced beef", "1 egg")), ("Tuscan Style Marry Me Meatballs", ("400 g minced beef", "50 g parmesan", "80 g spinach", "1 egg")))
    found = creator_site.find(post("It freezes well. shredexample.com"), ["Meatballs"], "", HAVE)
    assert found["page"].endswith("/1")
    assert "60% of what's in the video" in last("Tuscan Style Marry Me Meatballs\": only") and "has 2 pages about it, 2 with a name like it" in last("has 2 pages")


def test_two_pages_as_good_as_each_other_say_nothing(internet):  # noqa: F811
    foods = ("400 g minced beef", "50 g parmesan", "80 g spinach")
    site(internet, ("Swedish Meatballs", foods), ("Greek Meatballs", foods))
    assert creator_site.find(post("shredexample.com"), ["Meatballs"], "", HAVE) is None


def test_a_recipe_from_the_website_isnt_called_read_from_the_screen():
    quota.begin_import(0)
    quota.note(pipeline.FROM_THE_SCREEN, fine=True)
    pipeline._of_post({"title": "Kabobs"}, post("x"), "instagram", "https://shredexample.com/1")
    assert quota.notes() == "" and quota.how_read() == "read from https://shredexample.com/1"


def test_every_change_says_what_changed(owner):
    recipe = owner.post("/api/recipes", json={"title": "Logged stew", "ingredients": ["1 onion"], "steps": ["Cook it."]}).json()["id"]
    assert said(owner.put(f"/api/recipes/{recipe}/mark", json={"favourite": True})) == f'changed their favourite or note on recipe {recipe} "Logged stew"\nfavourite: no → yes'
    edited = said(owner.put(f"/api/recipes/{recipe}", json={"title": "Logged soup", "ingredients": ["2 onions"]}))
    assert "title: Logged stew → Logged soup" in edited and "ingredients: added 2 onions, removed 1 onion" in edited and "steps" not in edited and "servings" not in edited
    assert edited.partition("\n")[2] in last(f"edited recipe {recipe}")
    owner.put("/api/me/settings", json={"units": "metric"})
    assert "units: grams and ml → cups and ounces" in said(owner.put("/api/me/settings", json={"units": "us"}))
    assert "at home: added milk (goes off 2027-05-04)" in said(owner.put("/api/me/food", json={"food": [{"name": "milk", "goes_off": "2027-05-04"}]}))
    assert "calories: nothing → 2000" in said(owner.put("/api/me/target", json={"kcal": 2000}))
    meal = owner.post("/api/plan", json={"day": "2027-05-04", "slot": "Dinner", "recipe_id": recipe})
    assert said(meal).endswith('"Logged soup" for dinner on 2027-05-04')
    assert said(owner.put(f"/api/plan/{meal.json()['id']}", json={"day": "2027-05-05"})).endswith('"Logged soup": dinner on 2027-05-04 → dinner on 2027-05-05')
    assert said(owner.delete(f"/api/plan/{meal.json()['id']}")).endswith('"Logged soup", dinner on 2027-05-05')
    groceries = owner.post("/api/lists", json={"name": "Shop"}).json()["id"]
    item = owner.post(f"/api/lists/{groceries}/items", json={"text": "2 lemons"})
    assert said(item).endswith("added 2 lemons")
    one = owner.get(f"/api/lists/{groceries}").json()["items"][0]
    ticked = owner.put(f"/api/lists/{groceries}/items/{one['id']}", json={"checked": True, "uid": one["uid"]})
    assert ticked.status_code == 200 and "ticked off" in said(ticked)
    owner.get(f"/api/widget?day=2027-05-04&list_id={groceries}")
    before = len(logbook.ring.lines)
    assert '0 things to buy on "Shop"' in last("The Home Screen widget of")
    owner.get(f"/api/widget?day=2027-05-04&list_id={groceries}")
    assert len(logbook.ring.lines) == before  # nothing new to say
    assert said(owner.post(f"/api/lists/{groceries}/clear", json={"which": "checked"})).partition("\n")[2].startswith("1 items: ")
    assert said(owner.get("/api/me/food")) == ""
    assert owner.get("/favicon.ico").headers["content-type"] == "image/png"
