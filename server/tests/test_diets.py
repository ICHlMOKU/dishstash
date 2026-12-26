"""Which diets a recipe fits, from its ingredients, its nutrition and the AI."""

import json

import pytest

from app import ai, categories, db, diets, settings
from tests.test_categories import clients  # noqa: F401  (a fixture)


def fits(lines, estimate=None, said=None, title="", category=""):
    return diets.work_out([{"text": line} for line in lines], estimate, said, title, category)


def numbers(carbs, fiber, protein, matched=3, total=3, kcal=500):
    return {"per_serving": {"carbs": carbs, "fiber": fiber, "protein": protein, "kcal": kcal}, "matched": matched, "total": total}


def test_garlic_bread_is_not_keto():
    # seen 27 Dec 2026: "نون‌سیر گومبولی" was among the keto recipes
    dough = ["۳ پیمانه آرد", "۱ پیمانه شیر ولرم", "۱ قاشق غذاخوری خمیرمایه", "۵۰ گرم کره", "۳ حبه سیر"]
    small_ball = numbers(10.2, 0.5, 2, kcal=75)
    assert fits(dough, small_ball, title="نون‌سیر گومبولی", category="bread")[0] == ["vegetarian"]
    topping = ["۵۰ گرم کره", "۳ حبه سیر", "جعفری خرد شده", "پنیر پیتزا"]  # the flour didn't come along
    assert fits(topping, title="نون‌سیر گومبولی", category="bread")[0] == ["vegetarian"]
    assert fits(topping, small_ball, title="نون‌سیر گومبولی", category="bread")[0] == ["vegetarian"]
    assert "keto" in fits(topping, title="Garlic butter", category="sauce")[0]  # as a sauce it is
    # bread that really is keto still counts
    assert "keto" in fits(["2 cups almond flour", "3 eggs", "50g butter"], title="Almond bread", category="bread")[0]
    assert fits(["۱ عدد نون باگت", "۲ پیمانه ارد"])[1] == "rules"


@pytest.mark.parametrize("lines, wanted", [
    (["800g ribeye steak", "2 tbsp butter", "Salt and black pepper"], "carnivore keto low_carb gluten_free"),
    (["4 eggs", "6 rashers bacon", "50g cheddar cheese"], "carnivore keto low_carb gluten_free"),
    (["800g chicken breast", "1 onion, grated", "½ cup Greek yoghurt", "¼ tsp saffron"], "keto low_carb gluten_free"),
    (["500g bread flour", "7g yeast", "400ml warm water", "60ml olive oil"], "vegetarian vegan dairy_free"),
    (["300g tofu", "3 tbsp soy sauce", "2 spring onions"], "keto low_carb vegetarian vegan dairy_free"),
    (["200g almond flour", "3 eggs", "100g sugar"], "vegetarian gluten_free dairy_free"),
    (["1 cup coconut milk", "2 tbsp peanut butter"], "keto low_carb vegetarian vegan gluten_free dairy_free"),
    (["۵۰۰ گرم گوشت چرخ‌کرده", "۱ عدد پیاز رنده شده", "نمک و فلفل به مقدار لازم"], "keto low_carb gluten_free dairy_free"),
    (["۲ پیمانه برنج", "۱۰۰ گرم کره", "زعفران دم‌کرده"], "vegetarian gluten_free"),
    (["1 tbsp Worcestershire sauce", "2 tomatoes"], "keto low_carb dairy_free"),  # anchovies and malt
    ([], ""),
])
def test_the_ingredients_say_which_diets_it_fits(lines, wanted):
    assert fits(lines) == (wanted.split(), "rules")


@pytest.mark.parametrize("lines, wanted", [
    (["4 salmon fillets", "2 tomatoes", "2 tbsp olive oil"], True),
    (["500g chicken breast", "1 zucchini", "3 tbsp olive oil", "1 cup rice"], True),
    (["1 can kidney beans", "1 onion", "2 tomatoes"], True),
    (["۲ عدد بادمجان", "۳ عدد گوجه‌فرنگی", "روغن زیتون"], True),
    (["۵۰۰ گرم فیله ماهی", "۱ عدد پیاز"], True),
    (["500g beef mince", "2 tomatoes", "olive oil"], False),
    (["4 salmon fillets", "2 tomatoes", "50g butter"], False),
    (["500g chicken breast", "1 onion"], False),  # nothing typical in it
    (["200g almonds", "1 cup sugar"], False),
])
def test_mediterranean(lines, wanted):
    assert ("mediterranean" in fits(lines)[0]) == wanted


def test_an_unknown_ingredient_is_left_to_the_ai_but_never_against_a_known_one():
    lines = ["500g chicken thighs", "1 onion", "2 tbsp gochujang"]
    assert fits(lines) == ([], "unclear")
    assert fits(lines, said=["vegetarian", "vegan", "carnivore", "low_carb", "dairy_free"]) == (["low_carb", "dairy_free"], "ai")
    assert fits(lines, said=[]) == ([], "ai")
    # with nobody to ask, the numbers still tell
    assert fits(lines, numbers(8, 2, 41)) == (["keto", "low_carb", "high_protein"], "unclear")


def test_the_nutrition_numbers_win_over_a_spoon_of_sugar():
    stew = ["1kg beef", "2 onions", "1 tsp sugar"]
    assert "keto" not in fits(stew)[0]
    assert fits(stew, numbers(9, 1.5, 48))[0] == ["keto", "low_carb", "high_protein", "gluten_free", "dairy_free"]
    assert fits(["2kg onions", "100g butter"], numbers(38, 6, 5))[0] == ["vegetarian", "gluten_free"]  # onions add up
    # an estimate that couldn't match the flour says nothing about carbs
    assert "keto" not in fits(["500g flour", "2 eggs"], numbers(2, 0, 12, matched=1, total=2))[0]


def test_diets_follow_the_recipe_and_a_persons_choice_stays(clients):  # noqa: F811
    owner, guest = clients
    recipe = owner.post("/api/recipes", json={"title": "Pan steak", "ingredients": ["1 steak", "20g butter"], "diets": ["vegan"],
                                              "diets_from": "you"}).json()
    assert recipe["diets"] == ["carnivore", "keto", "low_carb", "gluten_free"] and recipe["diets_from"] == "rules"
    path = f"/api/recipes/{recipe['id']}"
    tags = lambda: {r["id"]: r["tag"] for r in owner.get("/api/offline").json()["recipes"]}  # noqa: E731
    before = tags()[recipe["id"]]
    assert next(r for r in owner.get("/api/recipes").json() if r["id"] == recipe["id"])["diets"] == recipe["diets"]
    owner.put(path, json={**recipe, "ingredients": ["1 steak", "20g butter", "2 potatoes"]})
    assert owner.get(path).json()["diets"] == ["gluten_free"]
    assert tags()[recipe["id"]] != before

    assert owner.put(f"{path}/diets", json={"diets": ["keto", "high_protein"]}).json() == {"diets": ["keto", "high_protein"], "diets_from": "you"}
    owner.put(path, json={**recipe, "ingredients": ["1 cup sugar"]})
    assert owner.get(path).json()["diets"] == ["keto", "high_protein"]
    copy = owner.post(f"{path}/copy").json()["id"]
    assert owner.get(f"/api/recipes/{copy}").json()["diets_from"] == "you"
    assert owner.put(f"{path}/diets", json={"diets": None}).json() == {"diets": ["vegetarian", "vegan", "gluten_free", "dairy_free"], "diets_from": "rules"}
    assert owner.put(f"{path}/diets", json={"diets": ["moon"]}).status_code == 400
    assert guest.put(f"{path}/diets", json={"diets": []}).status_code in (403, 404)


def test_saved_recipes_get_their_diets_and_the_ai_only_the_unclear_ones(clients, monkeypatch):  # noqa: F811
    owner, _ = clients
    clear = owner.post("/api/recipes", json={"title": "Beef soup", "ingredients": ["500g beef", "1 onion"]}).json()["id"]
    unclear = owner.post("/api/recipes", json={"title": "Odd soup", "ingredients": ["2 cups zizzle"]}).json()["id"]
    db.execute("UPDATE recipes SET diets = '[]', diets_from = '' WHERE id IN (?, ?)", (clear, unclear))
    asked = []

    def answer(prompt, schema, timeout=0):
        asked.append(prompt)
        listed = [line for line in prompt.split("RECIPES:")[1].splitlines() if line.strip()]
        return {"recipes": [{"number": int(line.split(".")[0]), "category": "rice", "diets": ["vegan", "made up"]} for line in listed]}

    monkeypatch.setattr(ai, "_chat", answer)
    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "gemma3:4b")
    try:
        categories.sort_saved()
    finally:
        settings.put("ollama_url", "")
        settings.put("ollama_model", "")
    assert owner.get(f"/api/recipes/{clear}").json()["diets"] == ["keto", "low_carb", "gluten_free", "dairy_free"]
    odd = owner.get(f"/api/recipes/{unclear}").json()
    assert (odd["diets"], odd["diets_from"], odd["category"]) == (["vegetarian", "vegan", "dairy_free"], "ai", "soup")
    assert any("zizzle" in prompt for prompt in asked) and not any("Beef soup" in prompt for prompt in asked)


def test_the_ai_is_offered_every_diet():
    assert ai.RECIPE_SCHEMA["properties"]["diets"]["items"]["enum"] == list(diets.NAMES)
    assert [line.split(":")[0] for line in diets.GUIDE.splitlines()] == list(diets.NAMES)
    assert json.loads(json.dumps(ai.META_SCHEMA))["properties"]["diets"]
