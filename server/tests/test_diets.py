"""Which diets a recipe fits, from its ingredients, its nutrition and the AI."""

import json

import pytest

from app import ai, categories, db, diets, settings
from tests.test_categories import clients  # noqa: F401  (a fixture)


def fits(lines, estimate=None, said=None, title="", category=""):
    return diets.work_out([{"text": line} for line in lines], estimate, said, title, category)


# these came first; the tests that are about them leave the later ones out
FIRST = {"carnivore", "keto", "low_carb", "high_protein", "mediterranean", "vegetarian", "vegan", "gluten_free", "dairy_free"}


def first(found):
    return [name for name in (found[0] if isinstance(found, tuple) else found) if name in FIRST]


def numbers(carbs, fiber, protein, matched=3, total=3, kcal=500):
    return {"per_serving": {"carbs": carbs, "fiber": fiber, "protein": protein, "kcal": kcal}, "matched": matched, "total": total}


def test_garlic_bread_is_not_keto():
    # seen 27 Dec 2026: "نون‌سیر گومبولی" was among the keto recipes
    dough = ["۳ پیمانه آرد", "۱ پیمانه شیر ولرم", "۱ قاشق غذاخوری خمیرمایه", "۵۰ گرم کره", "۳ حبه سیر"]
    small_ball = numbers(10.2, 0.5, 2, kcal=75)
    assert first(fits(dough, small_ball, title="نون‌سیر گومبولی", category="bread")) == ["vegetarian"]
    topping = ["۵۰ گرم کره", "۳ حبه سیر", "جعفری خرد شده", "پنیر پیتزا"]  # the flour didn't come along
    assert first(fits(topping, title="نون‌سیر گومبولی", category="bread")) == ["vegetarian"]
    assert first(fits(topping, small_ball, title="نون‌سیر گومبولی", category="bread")) == ["vegetarian"]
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
    assert (first(fits(lines)), fits(lines)[1]) == (wanted.split(), "rules")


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
    lines = ["500g chicken thighs", "1 onion", "2 tbsp zizzle paste"]
    assert fits(lines) == ([], "unclear")
    assert fits(lines, said=["vegetarian", "vegan", "carnivore", "low_carb", "dairy_free"]) == (["low_carb", "dairy_free"], "ai")
    assert fits(lines, said=[]) == ([], "ai")
    # with nobody to ask, the numbers still tell
    assert fits(lines, numbers(8, 2, 41)) == (["keto", "low_carb", "high_protein"], "unclear")


def test_the_nutrition_numbers_win_over_a_spoon_of_sugar():
    stew = ["1kg beef", "2 onions", "3 tbsp sugar"]
    assert "keto" not in fits(stew)[0]
    assert first(fits(stew, numbers(9, 1.5, 48))) == ["keto", "low_carb", "high_protein", "gluten_free", "dairy_free"]
    assert first(fits(["2kg onions", "100g butter"], numbers(38, 6, 5))) == ["vegetarian", "gluten_free"]  # onions add up
    # an estimate that couldn't match the flour says nothing about carbs
    assert "keto" not in fits(["500g flour", "2 eggs"], numbers(2, 0, 12, matched=1, total=2))[0]


def test_diets_follow_the_recipe_and_a_persons_choice_stays(clients):  # noqa: F811
    owner, guest = clients
    recipe = owner.post("/api/recipes", json={"title": "Pan steak", "ingredients": ["1 steak", "20g butter"], "diets": ["vegan"],
                                              "diets_from": "you"}).json()
    assert first(recipe["diets"]) == ["carnivore", "keto", "low_carb", "gluten_free"] and recipe["diets_from"] == "rules"
    path = f"/api/recipes/{recipe['id']}"
    tags = lambda: {r["id"]: r["tag"] for r in owner.get("/api/offline").json()["recipes"]}  # noqa: E731
    before = tags()[recipe["id"]]
    assert next(r for r in owner.get("/api/recipes").json() if r["id"] == recipe["id"])["diets"] == recipe["diets"]
    owner.put(path, json={**recipe, "ingredients": ["1 steak", "20g butter", "2 potatoes"]})
    assert first(owner.get(path).json()["diets"]) == ["gluten_free"]
    assert tags()[recipe["id"]] != before

    assert owner.put(f"{path}/diets", json={"diets": ["keto", "high_protein"]}).json() == {"diets": ["keto", "high_protein"], "diets_from": "you"}
    owner.put(path, json={**recipe, "ingredients": ["1 cup sugar"]})
    assert owner.get(path).json()["diets"] == ["keto", "high_protein"]
    copy = owner.post(f"{path}/copy").json()["id"]
    assert owner.get(f"/api/recipes/{copy}").json()["diets_from"] == "you"
    back = owner.put(f"{path}/diets", json={"diets": None}).json()
    assert (first(back["diets"]), back["diets_from"]) == (["vegetarian", "vegan", "gluten_free", "dairy_free"], "rules")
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
    assert first(owner.get(f"/api/recipes/{clear}").json()["diets"]) == ["keto", "low_carb", "gluten_free", "dairy_free"]
    odd = owner.get(f"/api/recipes/{unclear}").json()
    assert (first(odd["diets"]), odd["diets_from"], odd["category"]) == (["vegetarian", "vegan", "dairy_free"], "ai", "soup")
    assert any("zizzle" in prompt for prompt in asked) and not any("Beef soup" in prompt for prompt in asked)


def test_the_ai_is_offered_every_diet():
    assert ai.RECIPE_SCHEMA["properties"]["diets"]["items"]["enum"] == list(diets.NAMES)
    assert [line.split(":")[0] for line in diets.GUIDE.splitlines()] == list(diets.NAMES)
    assert json.loads(json.dumps(ai.META_SCHEMA))["properties"]["diets"]


@pytest.mark.parametrize("lines, fit, not_fit", [
    # koobideh and joojeh: meat with a little onion for the taste
    (["500g lamb mince", "1 onion, grated", "2 cloves garlic", "1 tsp sumac", "salt"], "keto_carnivore paleo", "carnivore pescatarian"),
    (["۵۰۰ گرم گوشت چرخ‌کرده", "۲ عدد پیاز رنده شده", "زردچوبه", "۲ قاشق غذاخوری آبلیمو"], "keto_carnivore", "carnivore"),
    (["800g chicken breast", "1 onion, sliced", "½ cup Greek yoghurt", "2 tbsp lemon juice", "¼ cup olive oil"], "keto_carnivore", "paleo"),
    (["800g ribeye steak", "2 tbsp butter"], "carnivore keto_carnivore", "paleo"),
    (["500g beef", "6 onions"], "", "keto_carnivore"),
    (["500g beef", "۵۰۰ گرم پیاز"], "", "keto_carnivore"),
    (["500g beef", "1 onion", "4 tomatoes"], "paleo", "keto_carnivore"),
    (["6 eggs", "4 cups parsley"], "", "keto_carnivore"),
    (["500g beef", "1 onion", "1 potato"], "", "keto_carnivore paleo"),
    (["1 onion", "2 tbsp olive oil"], "", "keto_carnivore"),
    # paleo
    (["4 salmon fillets", "2 sweet potatoes", "200g green beans", "olive oil"], "paleo pescatarian", ""),
    (["500g beef", "1 can kidney beans"], "", "paleo"),
    (["500g chicken", "2 tbsp soy sauce"], "", "paleo"),
    (["500g chicken", "2 tbsp peanut butter"], "", "paleo nut_free"),
    # pescatarian
    (["200g tuna", "2 eggs", "50g cheese"], "pescatarian", "vegetarian egg_free"),
    (["500g mushrooms", "1 cup chicken stock"], "", "pescatarian"),
    # eggs and nuts, also where they hide
    (["2 cups flour", "1 cup sugar", "3 eggs"], "nut_free", "egg_free"),
    (["200g tofu", "2 tbsp mayonnaise"], "", "egg_free"),
    (["200g tofu", "2 tbsp vegan mayonnaise"], "egg_free nut_free", ""),
    (["2 cups flour", "1 flax egg", "1 cup sugar"], "egg_free", ""),
    (["1 eggplant", "2 tomatoes"], "egg_free nut_free", ""),
    (["500g chicken", "100g walnuts", "1 cup pomegranate molasses"], "egg_free", "nut_free"),
    (["۵۰۰ گرم مرغ", "۲ پیمانه گردو", "رب انار"], "", "nut_free"),
    (["۲ عدد بادمجان", "۲ عدد گوجه"], "nut_free", ""),
    (["500g pasta", "4 tbsp pesto"], "", "nut_free"),
    (["400g tofu", "1 can water chestnuts", "1 tsp nutmeg", "1 cup coconut milk"], "nut_free", ""),
    (["500g pasta", "2 tomatoes (without nuts)"], "nut_free", ""),
    (["1 cauliflower", "100g vegan cheese"], "", "nut_free"),
    # pork and alcohol
    (["500g beef", "1 cup red wine"], "", "no_pork_alcohol"),
    (["500g beef", "2 tbsp red wine vinegar"], "no_pork_alcohol", ""),
    (["4 eggs", "6 rashers bacon"], "", "no_pork_alcohol"),
    (["4 eggs", "6 slices turkey bacon"], "no_pork_alcohol", ""),
    (["500g salmon", "2 tbsp mirin"], "", "no_pork_alcohol"),
    (["500g beef sausages", "1 onion"], "no_pork_alcohol", ""),
    (["500g sausages", "1 onion"], "", "no_pork_alcohol"),
    (["500g hamburger mince", "1 ginger root"], "no_pork_alcohol", ""),
])
def test_the_later_diets(lines, fit, not_fit):
    found = fits(lines)[0]
    assert set(fit.split()) <= set(found) and not set(not_fit.split()) & set(found), found


def test_low_calorie_is_about_a_whole_meal():
    soup = ["1 onion", "3 carrots", "1 cup lentils"]
    assert "low_calorie" not in fits(soup)[0]  # nobody counted
    assert "low_calorie" in fits(soup, numbers(30, 9, 14, kcal=260), title="Lentil soup", category="soup")[0]
    assert "low_calorie" not in fits(soup, numbers(30, 9, 14, kcal=520), category="soup")[0]
    # one garlic bread ball has 75 kcal because it's small
    assert "low_calorie" not in fits(["3 cups flour", "50g butter"], numbers(10, 0, 2, kcal=75), title="Garlic bread", category="bread")[0]


def test_what_isnt_in_the_list_isnt_promised():
    # the title gives it away, or a cake came in without its batter
    assert "nut_free" not in fits(["500g chicken", "1 onion"], title="Satay chicken")[0]
    assert "egg_free" not in fits(["500g herbs", "1 onion"], title="کوکو سبزی")[0]
    assert not {"nut_free", "egg_free"} & set(fits(["100g butter", "1 tsp vanilla"], title="Butter cake", category="dessert")[0])
    # an ingredient nobody knows: only what the AI says, and never against what is known
    odd = ["500g zizzle", "50g almonds"]
    assert fits(odd)[0] == []
    assert fits(odd, said=["nut_free", "egg_free", "paleo"])[0] == ["paleo", "egg_free"]


def test_older_ai_answers_are_asked_again_when_there_are_more_diets(clients, monkeypatch):  # noqa: F811
    owner, _ = clients
    recipe = owner.post("/api/recipes", json={"title": "Zizzle bowl", "ingredients": ["2 cups zizzle"]}).json()["id"]
    db.execute("UPDATE recipes SET diets_ai = '[\"vegan\"]', diets_from = 'ai', category_from = 'title' WHERE id = ?", (recipe,))
    settings.put("diets_known", "keto")
    categories.sort_saved()
    row = db.one("SELECT diets, diets_from FROM recipes WHERE id = ?", (recipe,))
    assert row["diets_from"] == "unclear" and "vegan" in json.loads(row["diets"])  # kept until there's a new answer
    assert settings.get("diets_known") == ",".join(diets.NAMES)


# as saved on 31 Dec 2026: only "gluten free" and the like, although it is meat with one onion
DONER = ["750 gr Rindfleisch aus der Keule", "550 gr Rinderhackfleisch", "54 g Salz", "20 g Paprika", "3 g Oregano", "2 g Pfeffer",
         "2-4 g Kreuzkümmel", "1 Zwiebel"]
IN_ENGLISH = ["750 gr beef from the leg", "550 gr ground beef", "54 g salt", "20 g paprika", "3 g oregano", "2 g pepper", "2-4 g cumin", "1 onion"]
STEPS = ["Das Fleisch in dünne Scheiben schneiden und mit den Gewürzen mischen.", "Auf den Spieß stecken und für 2 Stunden grillen."]
MEATY = {"keto_carnivore", "keto", "low_carb", "paleo", "gluten_free", "dairy_free"}


def test_a_recipe_in_another_language_is_judged_by_what_it_is_in_english():
    def judged(lines, meant, estimate=None):
        return set(diets.work_out([{"text": line} for line in lines], estimate, [], "Döner", "kebab", dict(zip(lines, meant)))[0])

    assert MEATY <= judged(DONER, IN_ENGLISH) and "carnivore" not in judged(DONER, IN_ENGLISH)
    # the whole spit as one serving has more than 10 g of carbs, which is next to nothing of its calories
    assert MEATY | {"high_protein"} <= judged(DONER, IN_ENGLISH, numbers(16, 5, 270, matched=8, total=8, kcal=2700))
    # "Paprika" can be the vegetable, and five onions are more than a little
    assert "keto_carnivore" not in judged(["500 g Rind", "3 rote Paprika"], ["500 g beef", "3 red bell peppers"])
    assert "keto_carnivore" not in judged(["500 g Rind", "5 Zwiebeln"], ["500 g beef", "5 onions"])
    assert "nut_free" not in judged(["500 g Rind", "50 g Haselnüsse"], ["500 g beef", "50 g hazelnuts"])
    assert "keto" not in judged(["500 g Rind", "300 g Kartoffeln"], ["500 g beef", "300 g potatoes"])


def test_the_translation_and_the_nutrition_say_what_the_ingredients_are(clients, monkeypatch):  # noqa: F811
    owner, _ = clients
    recipe = owner.post("/api/recipes", json={"title": "Döner", "category": "kebab", "ingredients": DONER, "steps": STEPS}).json()["id"]
    db.execute("UPDATE recipes SET diets_ai = '[\"gluten_free\"]' WHERE id = ?", (recipe,))
    diets.refresh(recipe)
    assert owner.get(f"/api/recipes/{recipe}").json()["diets"] == ["gluten_free"]

    lines = [*IN_ENGLISH, "Slice the meat.", "Grill it."]
    monkeypatch.setattr(ai, "_chat", lambda *_, **__: {"title": "Doner", "description": "", "notes": "", "lines": [
        {"number": i, "text": line} for i, line in enumerate(lines, start=1)]})
    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "gemma3:4b")
    try:
        assert owner.post(f"/api/recipes/{recipe}/translate", json={"language": "en"}).status_code == 200
    finally:
        settings.put("ollama_url", "")
        settings.put("ollama_model", "")
    now = owner.get(f"/api/recipes/{recipe}").json()
    assert MEATY <= set(now["diets"]) and now["diets_from"] == "rules"

    db.execute("DELETE FROM recipe_translations WHERE recipe_id = ?", (recipe,))
    names = ["beef leg raw", "ground beef raw", "table salt", "paprika powder", "oregano dried", "black pepper", "cumin seed", "onion raw"]
    estimate = {**numbers(4, 1, 65, matched=6, total=8, kcal=675), "items": [{"text": t, "name": n, "food": ""} for t, n in zip(DONER, names)]}
    db.execute("UPDATE recipes SET nutrition_estimate = ? WHERE id = ?", (json.dumps(estimate), recipe))
    diets.refresh(recipe)
    assert MEATY <= set(owner.get(f"/api/recipes/{recipe}").json()["diets"])


def test_the_ai_is_asked_once_what_foreign_ingredients_are(clients, monkeypatch):  # noqa: F811
    owner, _ = clients
    recipe = owner.post("/api/recipes", json={"title": "Döner", "category": "kebab", "ingredients": DONER, "steps": STEPS}).json()["id"]
    english = owner.post("/api/recipes", json={"title": "Stew", "category": "stew", "ingredients": ["500g beef", "2 tbsp zizzle paste", "1 onion"],
                                               "steps": ["Heat the oil in a pot and add the beef.", "Mix with the salt and cook for 60 minutes."]}).json()["id"]
    db.execute("UPDATE recipes SET diets_ai = '[]' WHERE id IN (?, ?)", (recipe, english))
    asked = []

    def answer(prompt, schema, timeout=0):
        asked.append(prompt)
        found = []
        for line in prompt.split("RECIPES:")[1].splitlines():
            if line.strip():
                foods = [{"line": i, "english": said} for i, said in enumerate([said for said in IN_ENGLISH if "oregano" not in said and "paprika" not in said], start=1)]
                found.append({"number": int(line.split(".")[0]), "category": "other", "diets": [], "foods": foods if "Zwiebel" in line else []})
        return {"recipes": found}

    monkeypatch.setattr(ai, "_chat", answer)
    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "gemma3:4b")
    try:
        categories.sort_saved()
        now = owner.get(f"/api/recipes/{recipe}").json()
        assert MEATY <= set(now["diets"]) and now["diets_from"] == "rules"
        assert owner.get(f"/api/recipes/{english}").json()["diets_from"] == "ai"  # in English there is nothing to say in English
        line = next(line for p in asked for line in p.splitlines() if "Rinderhack" in line)
        assert "IN ENGLISH: 1) 750 gr Rindfleisch aus der Keule 2)" in line and "20 g Paprika" not in line.split("IN ENGLISH: ")[1]
        copy = owner.post(f"/api/recipes/{recipe}/copy").json()["id"]
        assert MEATY <= set(owner.get(f"/api/recipes/{copy}").json()["diets"])
        # an AI that leaves the foods out isn't asked about them at every start
        db.execute("UPDATE recipes SET diets_foods = NULL WHERE id = ?", (recipe,))
        monkeypatch.setattr(ai, "_chat", lambda prompt, *_, **__: asked.append(prompt) or {"recipes": [{"number": 1, "category": "other", "diets": ["gluten_free"]}]})
        categories.sort_saved()
        assert owner.get(f"/api/recipes/{recipe}").json()["diets_from"] == "ai"
        asked.clear()
        categories.sort_saved()
        assert not any("Rinderhack" in p for p in asked)
    finally:
        settings.put("ollama_url", "")
        settings.put("ollama_model", "")


@pytest.mark.parametrize("line, kind", [
    # seen 1 Jan 2027: with these two a kabob of beef and lamb wasn't keto
    ("Juice of half a lemon", "p"), ("1 small Serrano or jalapeño, finely diced (optional)", "p"),
    ("Juice and zest of 1 lime", "p"), ("200 ml orange juice", "c"), ("1 tin tomatoes with their juice", "p"), ("½ cup crème fraîche", "d"),
    # one word of these is another food
    ("2 beef tomatoes", "p"), ("200 g oyster mushrooms", "p"), ("2 celery ribs", "p"), ("100 g goat's cheese", "d"), ("6 quail eggs", "e"),
    ("400 g butternut squash", "c"), ("1 spaghetti squash", "p"), ("100 g sugar snap peas", "p"), ("2 tbsp corn oil", "p"), ("corn, peanut or vegetable oil", "p"),
    ("250 g cherry or grape tomatoes", "p"), ("2 tbsp cider or red wine vinegar", "p"), ("1 banana shallot", "p"), ("1 vanilla bean", ""), ("1 tuna steak", "f"),
    ("1 can white kidney or cannellini beans", "c"), ("2 cups tapioca flour", "c"), ("1 tbsp malt vinegar", "gp"), ("1 corn-fed chicken", "m"), ("4 salmon fillets, pin bones removed", "f"),
    ("100 g parmesan (or a vegetarian alternative)", "d"), ("1 red pepper, diced", "p"), ("1 tsp crushed red pepper", ""), ("2 bay leaves", ""), ("2 lemon soles", "f"),
    # and these it didn't know
    ("4 peaches", "p"), ("1 bunch radishes", "p"), ("2 red chillies", "p"), ("50 ml brandy", "p"), ("1 cup half-and-half", "d"), ("300 g pizza dough", "cg"), ("2 tbsp horseradish", "p"),
    ("100 g arugula", "p"), ("500 g halibut", "f"), ("1 tsp caraway seeds", ""), ("2 heads bok choy", "p"), ("1 cup dried cranberries", "c"), ("200 g orzo", "cg"), ("4 rashers gammon", "m"),
])
def test_everyday_ingredients_are_what_they_are(line, kind):
    assert diets.what_is(line) == kind


KABOBS = ["1 lb 80/20 ground beef", "1/2 lb ground lamb", "A couple generous pinches of salt", "1 tbsp paprika", "2 tsp aleppo pepper or chili flakes", "1/2 tsp turmeric",
          "1 tsp coriander powder", "4-6 garlic cloves, finely minced", "1 large handful fresh parsley", "1 small Serrano or jalapeño, finely diced (optional)",
          "2 tbsp mayo", "4 tbsp sour cream", "1/2 tbsp sumac", "Juice of half a lemon"]


def test_kabobs_with_a_garlic_sauce_are_keto():
    assert {"keto_carnivore", "keto", "low_carb", "gluten_free"} <= set(fits(KABOBS)[0]) and fits(KABOBS)[1] == "rules"
    assert not {"dairy_free", "egg_free"} & set(fits(KABOBS)[0])
    # the chilli wasn't in the food table, which changes nothing about a pound and a half of meat
    estimate = {**numbers(6, 2, 38, matched=12, total=14, kcal=575), "items": [
        {"text": line, "food": "" if "Serrano" in line or "salt" in line else "x", "grams": 450 if "beef" in line else 10} for line in KABOBS]}
    assert {"keto_carnivore", "keto", "high_protein"} <= set(fits(KABOBS, estimate)[0])


def test_a_spoon_of_sugar_is_not_a_sweet_dish():
    assert "keto" in fits(["500g beef", "1 tsp sugar"])[0]
    assert "keto" not in fits(["500g beef", "2 tbsp honey"])[0] and "low_carb" in fits(["500g beef", "2 tbsp honey"])[0]
    assert not {"keto", "low_carb"} & set(fits(["500g beef", "1/2 cup sugar"])[0])
    assert not {"keto", "low_carb"} & set(fits(["500g beef", "2 potatoes"])[0])
