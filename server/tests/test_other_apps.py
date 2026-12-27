"""Files from Paprika, Mealie and Tandoor, made here the way those apps write them."""

import base64
import gzip
import io
import json
import random
import uuid
import zipfile

import pytest
from PIL import Image

from app import backup, db, other_apps, store


def picture() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (60, 40), "#c60").save(out, "JPEG")
    return out.getvalue()


def zipped(files: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data if isinstance(data, (bytes, str)) else json.dumps(data))
    return out.getvalue()


@pytest.fixture
def bring(app_module, tmp_path):
    from app import auth

    user = auth.create_user(f"mover{random.randrange(10**9)}", "long-enough", "Mover")

    def run(data: bytes, name="export.zip"):
        path = tmp_path / name
        path.write_bytes(data)
        result = backup.import_file(user, path)
        rows = db.all_rows("SELECT * FROM recipes WHERE owner_id = ? ORDER BY id", (user,))
        return result, [store.recipe_full(row, user) for row in rows]

    run.user = user
    return run


PAPRIKA = {
    "name": "Saffron Chicken", "ingredients": "2 lbs chicken thighs\n1/2 tsp saffron\n\nFor the sauce:\n1 cup yogurt", "directions": "1. Heat the oven to *400°F*.\n\n2. Mix [photo:one] and bake.\n",
    "description": "", "notes": "Better the next day.", "nutritional_info": "", "servings": "Serves 4-6", "prep_time": "20 min", "cook_time": "1 hr 10 min", "total_time": "", "source": "Example Kitchen",
    "source_url": "https://example.com/saffron-chicken", "categories": ["Dinner", "Chicken"], "on_favorites": True, "rating": 5, "photo_data": base64.b64encode(picture()).decode(), "uid": "A1"}


def paprika(**change) -> bytes:
    return gzip.compress(json.dumps({**PAPRIKA, **change}).encode())


def test_paprika(bring):
    file = zipped({"Saffron Chicken.paprikarecipe": paprika(), "Toast.paprikarecipe": paprika(name="Toast", source_url="", ingredients="1 slice bread", directions="Toast it.", photo_data=None, categories=[], on_favorites=False),
                   "Broken.paprikarecipe": b"not a recipe"})
    result, recipes = bring(file, "My Recipes.paprikarecipes")
    assert (result["from"], result["recipes"], result["photos"], result["unreadable"], result["folders"]) == ("Paprika", 2, 1, 1, 2)
    chicken = recipes[0]
    assert [i["text"] for i in chicken["ingredients"]] == ["2 lbs chicken thighs", "1/2 tsp saffron", "1 cup yogurt"] and [i["group"] for i in chicken["ingredients"]] == [None, None, "For the sauce"]
    assert [s["text"] for s in chicken["steps"]] == ["Heat the oven to 400°F.", "Mix and bake."]
    assert (chicken["servings"], chicken["prep_minutes"], chicken["cook_minutes"], chicken["total_minutes"], chicken["author"]) == (4, 20, 70, 90, "Example Kitchen")
    assert chicken["favourite"] and chicken["image"] and chicken["notes"] == "Better the next day." and {f["name"] for f in chicken["folders"]} == {"Dinner", "Chicken"}
    again, _ = bring(file)
    assert (again["recipes"], again["skipped"], again["folders"]) == (0, 2, 0)


def test_one_recipe_shared_from_paprika(bring):
    result, recipes = bring(paprika(), "Saffron Chicken.paprikarecipe")
    assert result["recipes"] == 1 and recipes[0]["title"] == "Saffron Chicken"


def test_two_recipes_from_one_page_both_come(bring):
    result, _ = bring(zipped({"a.paprikarecipe": paprika(), "b.paprikarecipe": paprika(name="The rice", ingredients="1 cup rice")}))
    assert result["recipes"] == 2


def mealie() -> dict:
    ids = {name: str(uuid.uuid4()) for name in ("recipe", "other", "gram", "chicken", "onion", "category")}
    return ids, {
        "recipes": [{"id": ids["recipe"], "name": "Chicken Stew", "slug": "chicken-stew", "description": "Slow and **good**", "recipe_servings": 4.0, "recipe_yield": "", "prep_time": "15 minutes", "perform_time": "1 hour 30 minutes",
                     "total_time": None, "org_url": "https://example.com/stew"}, {"id": ids["other"], "name": "Stock", "recipe_servings": 0}],
        "ingredient_units": [{"id": ids["gram"], "name": "gram", "plural_name": "grams", "abbreviation": "g", "use_abbreviation": True}],
        "ingredient_foods": [{"id": ids["chicken"], "name": "chicken thigh", "plural_name": None}, {"id": ids["onion"], "name": "onion", "plural_name": "onions"}],
        "recipes_ingredients": [
            {"id": 3, "position": 2, "recipe_id": ids["recipe"], "title": "To serve", "quantity": 0, "unit_id": None, "food_id": None, "note": "Fresh bread"},
            {"id": 1, "position": 0, "recipe_id": ids["recipe"], "title": "", "quantity": 500.0, "unit_id": ids["gram"], "food_id": ids["chicken"], "note": "cubed"},
            {"id": 2, "position": 1, "recipe_id": ids["recipe"], "title": None, "quantity": 1.5, "unit_id": None, "food_id": ids["onion"], "note": ""}],
        "recipe_instructions": [{"position": 1, "recipe_id": ids["recipe"], "title": "", "text": "Simmer."}, {"position": 0, "recipe_id": ids["recipe"], "title": "Start", "text": "Brown the chicken."}],
        "notes": [{"recipe_id": ids["recipe"], "title": "Tip", "text": "Freezes well."}], "recipe_nutrition": [{"recipe_id": ids["recipe"], "calories": "420", "protein_content": "38", "fat_content": None}],
        "categories": [{"id": ids["category"], "name": "Stews"}], "recipes_to_categories": [{"recipe_id": ids["recipe"].replace("-", ""), "category_id": ids["category"]}]}


@pytest.mark.parametrize("inside", ["", "mealie_2026.12.01/"])
def test_a_mealie_backup(bring, inside):
    ids, tables = mealie()
    result, recipes = bring(zipped({f"{inside}database.json": tables, f"{inside}data/recipes/{ids['recipe']}/images/original.webp": picture(), "__MACOSX/._x": b""}))
    assert (result["from"], result["recipes"], result["photos"], result["folders"]) == ("Mealie", 2, 1, 1)
    stew = recipes[0]
    assert [i["text"] for i in stew["ingredients"]] == ["500 g chicken thigh, cubed", "1 ½ onions", "Fresh bread"] and stew["ingredients"][2]["group"] == "To serve"
    assert [(s["text"], s["group"]) for s in stew["steps"]] == [("Brown the chicken.", "Start"), ("Simmer.", "Start")]
    assert (stew["servings"], stew["prep_minutes"], stew["cook_minutes"], stew["notes"], stew["description"]) == (4, 15, 90, "Tip: Freezes well.", "Slow and good")
    assert stew["nutrition"] == {"Calories": "420", "Protein": "38"} and stew["folders"][0]["name"] == "Stews" and recipes[1]["servings"] is None


def test_recipes_mealie_exported_one_by_one(bring):
    row = {"name": "Soup", "slug": "soup", "recipe_servings": 2, "org_url": None, "recipe_ingredient": [{"quantity": 2.0, "unit": {"name": "cup", "plural_name": "cups"}, "food": {"name": "lentil", "plural_name": "lentils"}, "note": "", "title": None}],
           "recipe_instructions": [{"title": "", "text": "Boil.\n\nSeason."}], "recipe_category": [{"name": "Soups"}], "notes": []}
    result, recipes = bring(zipped({"recipes/soup/soup.json": row, "recipes/soup/images/original.webp": picture()}))
    assert result["from"] == "Mealie" and [i["text"] for i in recipes[0]["ingredients"]] == ["2 cups lentil"] and [s["text"] for s in recipes[0]["steps"]] == ["Boil.", "Season."] and result["photos"] == 1


def test_schema_org_recipes_as_nextcloud_keeps_them(bring):
    row = {"@type": "Recipe", "name": "Pancakes", "recipeYield": 4, "prepTime": "PT0H10M", "cookTime": "PT20M", "recipeIngredient": ["## Batter", "2 eggs", "1 cup milk"], "url": "https://example.com/p",
           "recipeInstructions": [{"@type": "HowToSection", "name": "Batter", "itemListElement": [{"text": "Whisk."}]}, "Fry."], "recipeCategory": "Breakfast", "nutrition": {"calories": "200 kcal"}}
    result, recipes = bring(zipped({"Recipes/Pancakes/recipe.json": row, "Recipes/Pancakes/full.jpg": picture()}))
    cake = recipes[0]
    assert result["photos"] == 1 and [(i["text"], i["group"]) for i in cake["ingredients"]] == [("2 eggs", "Batter"), ("1 cup milk", "Batter")]
    assert (cake["servings"], cake["prep_minutes"], cake["cook_minutes"], cake["nutrition"], [s["text"] for s in cake["steps"]]) == (4, 10, 20, {"Calories": "200 kcal"}, ["Whisk.", "Fry."])


def test_tandoor(bring):
    line = lambda food, amount="1.0000000000000000", unit=None, note="", order=0, **more: {"food": food and {"name": food, "plural_name": None}, "unit": unit and {"name": unit, "plural_name": None}, "amount": amount, "note": note, "order": order, "is_header": False, "no_amount": False, **more}  # noqa: E731,E501
    row = {"name": "Flatbread", "description": None, "keywords": [{"name": "bread"}], "working_time": 20, "waiting_time": 60, "servings": 4, "servings_text": "breads", "source_url": "https://example.com/bread", "nutrition": None, "internal": True,
           "steps": [{"name": "Bake", "order": 1, "instruction": "Fry until **golden**.", "ingredients": [line("oil", no_amount=True)]},
                     {"name": "Dough", "order": 0, "instruction": "# Mix\nMix {{ ingredients[0] }} with the {{ ingredients[1].food }}.\n1. Rest.",
                      "ingredients": [line("flour", "250.0000", "g", "sifted", 1), line("yogurt", "0.5000", "cup", "", 2), line(None, "0", note="Extras", order=3, is_header=True), line("salt", "0.2500", "tsp", "", 4)]}]}
    one = zipped({"recipe.json": row, "image.jpg": picture()})
    result, recipes = bring(zipped({"12.zip": one, "13.zip": b"broken"}))
    assert (result["from"], result["recipes"], result["photos"], result["unreadable"]) == ("Tandoor", 1, 1, 1)
    bread = recipes[0]
    assert [(i["text"], i["group"]) for i in bread["ingredients"]] == [("250 g flour, sifted", "Dough"), ("½ cup yogurt", "Dough"), ("¼ tsp salt", "Extras"), ("oil", "Bake")]
    assert [s["text"] for s in bread["steps"]] == ["Mix 250 g flour, sifted with the yogurt.", "Rest.", "Fry until golden."]
    assert (bread["prep_minutes"], bread["cook_minutes"], bread["total_minutes"], bread["servings"], bread["yields_text"]) == (20, 60, 80, 4, "4 breads")
    assert bring(one)[0]["skipped"] == 1  # a single recipe's file, already here


@pytest.mark.parametrize("data", [b"hello", zipped({"readme.txt": "hi"}), zipped({"package.json": {"name": "x"}}), zipped({"database.json": [1, 2]})])
def test_other_files_are_refused_in_plain_words(bring, data):
    with pytest.raises(backup.ImportProblem, match="Paprika, Mealie and Tandoor|could be read"):
        bring(data)


def test_a_recipe_that_unpacks_to_far_too_much_is_left_out(bring, monkeypatch):
    monkeypatch.setattr(other_apps, "MOST_TEXT", 100_000)
    result, _ = bring(zipped({"a.paprikarecipe": gzip.compress(b" " * 5_000_000), "b.paprikarecipe": paprika(photo_data=None)}))
    assert (result["recipes"], result["unreadable"]) == (1, 1)


@pytest.mark.parametrize("text,wanted", [("PT1H30M", 90), ("1 hr 30 min", 90), ("1 1/2 hours", 90), ("½ hour", 30), ("1:15", 75), ("45", 45), ("20 mins", 20), ("2 Stunden", 120), ("1 h", 60), ("1 day", 1440), ("", None), ("a while", None), (None, None), (25, 25), ("PT0M", None)])
def test_times(text, wanted):
    assert other_apps.minutes(text) == wanted


def test_the_page_says_where_they_came_from(app_module, bring):
    from fastapi.testclient import TestClient

    from app import auth

    client = TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(bring.user)}"})
    where = client.post("/api/me/import").json()["url"]
    assert "Paprika" in client.get(where).text
    answer = client.post(where, files={"file": ("x.paprikarecipes", zipped({"a.paprikarecipe": paprika()}))}, headers={"Accept": "application/json"}).json()
    assert answer["lines"][:2] == ["1 recipe added from Paprika", "0 you already had"]
