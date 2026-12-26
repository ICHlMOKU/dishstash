"""Recipes sorted into kinds of dishes by themselves."""

import json

import pytest

from fastapi.testclient import TestClient

from app import ai, categories, db, settings


@pytest.fixture(scope="module")
def clients(app_module):
    from app import auth

    people = []
    for name in ("sorter", "other"):
        db.execute("INSERT OR IGNORE INTO users (username, display_name, password_hash, is_admin, created_at) VALUES (?, ?, ?, 0, ?)",
                   (name, name.title(), auth.hash_password("secret123"), db.now()))
        people.append(TestClient(app_module.app))
        assert people[-1].post("/api/auth/login", json={"username": name, "password": "secret123"}).status_code == 200
    return people


TITLES = """Pizza sauce|sauce
Homemade Pizza Dough|pizza
Margherita Pizza|pizza
Banana Bread|dessert
Garlic naan bread|bread
Crispy Garlic Butter Chicken Thighs|chicken
Lemon Butter Spaghetti|pasta
Saffron Rice with Tahdig|rice
Shirazi Salad|salad
Kuku Sabzi|egg
Ghormeh Sabzi|stew
Joojeh Kabab|kebab
Steak with mushroom sauce|meat
Chicken in creamy sauce|chicken
Chicken fried rice|rice
Chicken noodle soup|soup
Turkey sausage|chicken
Beef burger|burger
Rice pudding|dessert
Butter chicken|stew
Tzatziki|sauce
Salmon rice bowl|rice
Garlic noodles|pasta
Chocolate chip cookies|dessert
Strawberry jam|pickle
Price of eggs|egg
Shakshuka|egg
Pancakes|egg
Cheeseburgers|burger
Mashed potatoes|vegetable
Mango smoothie|drink
کوبیده مرغ دو رنگ|kebab
خوراک زبان با شوید باقالی پلو|meat
باقالی پلو با ماهیچه|rice
زرشک پلو با مرغ|rice
مرغ با سس قارچ|chicken
سس قارچ|sauce
سس مخصوص پیتزا|sauce
پیتزا مخصوص|pizza
نان بربری|bread
نون خامه‌ای|dessert
خورشت قیمه|stew
قورمه‌سبزی|stew
ته‌چین مرغ|rice
آش رشته|soup
کتلت|meat
میرزا قاسمی|vegetable
سالاد الویه|salad
ترشی لیته|pickle
کوکو سبزی|egg
تاس کباب|stew
کیک هویج|dessert
ماکارونی|pasta
دلمه برگ مو|vegetable
جوجه‌کباب|kebab
کباب تابه‌ای|kebab
چلو کباب|kebab
شیر برنج|dessert
ماهی شکم پر|seafood
Poulet rôti|chicken
Gâteau au chocolat|dessert
Arroz con pollo|rice
Sweet and sour chicken|chicken
Sweet potato fries|snack
Roast potatoes|vegetable
Chicken pie|chicken
One pan salmon|seafood
کیک قهوه|dessert
مربای گل رز|pickle"""


@pytest.mark.parametrize("line", TITLES.splitlines())
def test_the_title_says_what_kind_of_dish_it_is(line):
    title, wanted = line.split("|")
    assert categories.work_out(title, [])[0] == wanted


def test_without_a_telling_title_the_main_ingredient_decides():
    foods = [{"text": "2 tbsp olive oil"}, {"text": "1 cup chicken stock"}, {"text": "500g beef mince"}]
    assert categories.work_out("Mum's special", foods) == ("meat", "guess")
    assert categories.work_out("Mum's special", []) == ("other", "guess")
    assert categories.work_out("Mum's special", foods, "stew") == ("stew", "ai")  # the AI read the whole recipe
    assert categories.work_out("Pizza sauce", [], "something new") == ("sauce", "title")


def test_a_recipe_is_sorted_when_saved_and_a_persons_choice_stays(clients):
    owner, guest = clients
    sauce = owner.post("/api/recipes", json={"title": "Garlic sauce", "ingredients": ["1 cup yoghurt"]}).json()
    assert sauce["category"] == "sauce"
    listed = next(r for r in owner.get("/api/recipes").json() if r["id"] == sauce["id"])
    assert listed["category"] == "sauce"
    tag = {r["id"]: r["tag"] for r in owner.get("/api/offline").json()["recipes"]}[sauce["id"]]
    path = f"/api/recipes/{sauce['id']}"

    owner.put(path, json={**sauce, "title": "Garlic bread"})
    assert owner.get(path).json()["category"] == "bread"  # a new title, another kind of dish
    assert owner.put(f"{path}/category", json={"category": "snack"}).json() == {"category": "snack", "category_from": "you"}
    owner.put(path, json={**sauce, "title": "Garlic pizza"})
    assert owner.get(path).json()["category"] == "snack"  # what the person picked stays
    assert {r["id"]: r["tag"] for r in owner.get("/api/offline").json()["recipes"]}[sauce["id"]] != tag

    assert owner.put(f"{path}/category", json={"category": "nonsense"}).status_code == 400
    assert guest.put(f"{path}/category", json={"category": "rice"}).status_code in (403, 404)
    assert owner.put(f"{path}/category", json={"category": ""}).json() == {"category": "pizza", "category_from": "title"}


def test_recipes_saved_before_are_sorted_and_the_ai_gets_the_unclear_ones(clients, monkeypatch):
    owner, _ = clients
    clear = owner.post("/api/recipes", json={"title": "Zereshk polo", "ingredients": []}).json()["id"]
    unclear = owner.post("/api/recipes", json={"title": "Grandma's Friday", "ingredients": ["1 secret"]}).json()["id"]
    mine = owner.post("/api/recipes", json={"title": "Grandma's Sunday", "ingredients": []}).json()["id"]
    owner.put(f"/api/recipes/{mine}/category", json={"category": "drink"})
    db.execute("UPDATE recipes SET category = '', category_from = '' WHERE id IN (?, ?)", (clear, unclear))
    asked = []

    def answer(prompt, schema, timeout=0):
        asked.append(prompt)
        listed = [line for line in prompt.split("RECIPES:")[1].splitlines() if line.strip()]
        return {"recipes": [{"number": int(line.split(".")[0]), "category": "stew"} for line in listed] + [{"number": 99, "category": "rice"}]}

    monkeypatch.setattr(ai, "_chat", answer)
    categories.sort_saved()  # no AI switched on: titles only
    assert not asked
    row = lambda i: tuple(db.one("SELECT category, category_from FROM recipes WHERE id = ?", (i,)))  # noqa: E731
    assert row(clear) == ("rice", "title") and row(unclear) == ("other", "guess") and row(mine) == ("drink", "you")
    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "gemma3:4b")
    try:
        categories.sort_saved()
    finally:
        settings.put("ollama_url", "")
        settings.put("ollama_model", "")
    assert row(unclear) == ("stew", "ai") and row(clear) == ("rice", "title") and row(mine) == ("drink", "you")
    assert any("Grandma's Friday (1 secret)" in prompt for prompt in asked) and not any("Zereshk" in prompt for prompt in asked)


def test_the_ai_is_offered_every_category_and_only_those():
    assert set(ai.RECIPE_SCHEMA["properties"]["category"]["enum"]) == set(categories.NAMES)
    assert [line.split(":")[0] for line in categories.GUIDE.splitlines()] == list(categories.NAMES)
    json.dumps(ai.META_SCHEMA)
