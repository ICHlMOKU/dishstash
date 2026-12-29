"""What recipes put on the grocery list is called what it is in a shop, and says which dish it is for (29 Dec: "it just needs
to add normal, like rice")."""

import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from app import backup, db, diets, fridge, ingredients, shopping


@pytest.fixture(scope="module")
def cook(app_module):
    from app import auth

    for name in ("shopper", "shopmate"):
        db.execute("INSERT INTO users (username, display_name, password_hash, is_admin, created_at) VALUES (?, ?, ?, 0, ?)",
                   (name, name.title(), auth.hash_password("secret123"), db.now()))
    client = TestClient(app_module.app)
    assert client.post("/api/auth/login", json={"username": "shopper", "password": "secret123"}).status_code == 200
    client.id = db.one("SELECT id FROM users WHERE username = 'shopper'")["id"]
    client.other = TestClient(app_module.app)
    client.other.post("/api/auth/login", json={"username": "shopmate", "password": "secret123"})
    return client


def bought(line: str) -> tuple[str, str, str]:
    item = shopping.to_buy(ingredients.to_grocery(line))
    return item.name, item.amount, shopping.aisle(item.name)


@pytest.mark.parametrize("line,name,amount,aisle", [
    ("۲ پیمانه برنج آبکش شده", "rice", "2 cups", "Pantry"),
    ("۱ پیمانه ماست چکیده پرچرب", "Greek yoghurt", "1 cup", "Dairy & eggs"),
    ("۳ عدد تخم مرغ", "eggs", "3", "Dairy & eggs"),
    ("۳ قاشق غذاخوری زعفران دم کرده غلیظ", "saffron", "", "Herbs & spices"),
    ("۱ قاشق غذاخوری زعفران دم‌کرده", "saffron", "", "Herbs & spices"),
    ("سینه مرغ پخته و ریش‌ریش شده", "chicken breast", "", "Meat & seafood"),
    ("۴ قاشق غذاخوری زرشک", "barberries (zereshk)", "4 tbsp", "Pantry"),
    ("۲ قاشق غذاخوری کره", "butter", "2 tbsp", "Dairy & eggs"),
    ("نمک و فلفل به مقدار لازم", "salt and pepper", "", "Herbs & spices"),
    ("به دلخواه خلال پسته", "slivered pistachios", "", "Pantry"),
    ("۱ لیتر آب برای پختن برنج", "water", "1 l", "Drinks"),
    ("جعفری و گشنیز خرد شده", "parsley and coriander", "", "Fruit & veg"),
    ("رب گوجه‌فرنگی ۲ ق‌غ", "tomato paste", "2 tbsp", "Pantry"),
    ("نخود فرنگی منجمد", "frozen peas", "", "Frozen"),
    ("آب پرتقال", "orange juice", "", "Drinks"),
    ("۲ عدد به", "quinces", "2", "Fruit & veg"),
    ("2 cups cooked rice", "rice", "2 cups", "Pantry"),
    ("1 cup cooked and shredded chicken breast", "chicken breast", "1 cup", "Meat & seafood"),
    ("3 tbsp bloomed saffron", "saffron", "", "Herbs & spices"),
    ("4 hard-boiled eggs", "eggs", "4", "Dairy & eggs"),
    ("Oil for frying", "Oil", "", "Pantry"),
    # what it is sold in is the amount, not the food (29 Dec: "block softened cream cheese", 1)
    ("1 block softened cream cheese", "cream cheese", "1 block", "Dairy & eggs"),
    ("1 (8 oz) block cream cheese, softened", "cream cheese", "1 block", "Dairy & eggs"),
    ("340 g bag frozen chopped spinach", "frozen spinach", "340 g", "Frozen"),
    ("1 12-oz bag frozen chopped spinach", "frozen spinach", "1 bag", "Frozen"),
    ("400 g can chopped tomatoes", "canned tomatoes", "400 g", "Pantry"),
    ("2 loaves bread", "bread", "2 loaves", "Bakery"),
    ("a dash of hot sauce", "hot sauce", "", "Pantry"),
    ("a few sprigs of thyme", "thyme", "", "Herbs & spices"),
    ("200 g canned tuna", "canned tuna", "200 g", "Pantry"),
    # these are what they're called
    ("2 hot dogs", "hot dogs", "2", "Other"), ("1 tbsp hot sauce", "hot sauce", "1 tbsp", "Pantry"), ("100 g dark chocolate", "dark chocolate", "100 g", "Pantry"),
    ("200 g cold smoked salmon", "cold smoked salmon", "200 g", "Meat & seafood"), ("1 tsp baking soda", "baking soda", "1 tsp", "Pantry"),
])
def test_what_to_buy(line, name, amount, aisle):
    assert bought(line) == (name, amount, aisle)


def test_a_word_that_is_only_a_word_is_no_food():
    # "به" is a quince and also "to"
    assert shopping.shop_name("سس مخصوص به سبک خانه") == "سس مخصوص به سبک خانه"


def test_every_food_the_server_knows_in_persian_has_its_name_and_aisle():
    known = [word for words in diets._FOODS.values() for word in words.split(",")] + list(fridge._PERSIAN)
    assert not [word for word in known if not shopping.shop_name(word).isascii()]
    assert not [name for name in shopping._FOODS if shopping.aisle(name) == "Other"]
    said = {}
    for name, words in shopping._FOODS.items():
        for word in words.split(","):
            assert said.setdefault(fridge.plain(word), name) == name, f"{word} is two things"


def test_two_dishes_share_a_list(cook):
    cook.get("/api/lists")
    list_id = cook.post("/api/lists", json={"name": "Friday"}).json()["id"]
    cook.put("/api/me/pantry", json={"foods": []})
    first = cook.post("/api/recipes", json={"title": "ته‌چین, مرغ", "ingredients": ["۲ پیمانه برنج آبکش شده", "۲ عدد پیاز", "زعفران دم کرده ۳ ق‌غ", "زعفران دم کرده ۱ ق‌غ"]}).json()
    second = cook.post("/api/recipes", json={"title": "Onion soup, French", "ingredients": ["3 onions, sliced", "1 l beef stock"]}).json()
    for recipe in (first, second, second):
        cook.post(f"/api/lists/{list_id}/recipes", json={"recipe_id": recipe["id"]})
    cook.post(f"/api/lists/{list_id}/items", json={"text": "پیاز ۱ عدد\nسرکه\nMilk"})
    data = cook.get(f"/api/lists/{list_id}").json()
    assert [(d["id"], d["title"]) for d in data["dishes"]] == [(first["id"], "ته‌چین, مرغ"), (second["id"], "Onion soup, French")]
    items = {i["name"]: i for i in data["items"]}
    assert set(items) == {"rice", "onions", "saffron", "beef stock", "سرکه", "Milk"}, "what was typed by hand keeps its words"
    assert items["onions"]["amount"] == "9" and items["onions"]["dishes"] == [0, 1]
    assert items["rice"]["dishes"] == [0] and items["beef stock"]["dishes"] == [1] and items["Milk"]["dishes"] == []
    assert items["سرکه"]["category"] == "Pantry"
    assert items["onions"]["recipe_title"] == "ته‌چین, مرغ, Onion soup, French", "older apps still say what it is for"


def test_a_shared_list_shows_the_dish_without_the_photo_of_someone_elses_recipe(cook):
    list_id = cook.post("/api/lists", json={"name": "Shared"}).json()["id"]
    recipe = cook.post("/api/recipes", json={"title": "Secret cake", "ingredients": ["200 g flour"]}).json()
    db.execute("UPDATE recipes SET image = 'cake.jpg' WHERE id = ?", (recipe["id"],))
    cook.post(f"/api/lists/{list_id}/recipes", json={"recipe_id": recipe["id"]})
    code = cook.post(f"/api/lists/{list_id}/invite").json()["code"]
    assert cook.other.post(f"/api/invites/{code}/accept").status_code == 200
    assert "cake.jpg" in cook.get(f"/api/lists/{list_id}").json()["dishes"][0]["image"]
    assert cook.other.get(f"/api/lists/{list_id}").json()["dishes"] == [{"id": recipe["id"], "title": "Secret cake", "image": None}]
    # the recipe goes, and a newer one gets its number: the list doesn't show that one's photo
    db.execute("DELETE FROM recipes WHERE id = ?", (recipe["id"],))
    db.execute("UPDATE grocery_items SET created_at = '2026-01-01T00:00:00Z' WHERE list_id = ?", (list_id,))
    db.execute("INSERT INTO recipes (id, owner_id, title, image, created_at, updated_at) VALUES (?, ?, 'Another', 'other.jpg', ?, ?)", (recipe["id"], cook.id, db.now(), db.now()))
    assert cook.get(f"/api/lists/{list_id}").json()["dishes"][0]["image"] is None


def test_always_at_home_knows_the_plain_name(cook):
    cook.put("/api/me/pantry", json={"foods": ["Greek yoghurt", "Rice"]})
    recipe = cook.post("/api/recipes", json={"title": "Test", "ingredients": ["۱ پیمانه ماست چکیده", "۲ پیمانه برنج", "۱ پیمانه برنج قهوه‌ای"]}).json()
    list_id = cook.post("/api/lists", json={"name": "Home"}).json()["id"]
    assert cook.post(f"/api/lists/{list_id}/recipes", json={"recipe_id": recipe["id"]}).json() == {"added": 1, "at_home": ["Greek yoghurt", "rice"]}
    assert [i["name"] for i in cook.get(f"/api/lists/{list_id}").json()["items"]] == ["brown rice"]


def test_what_was_on_a_list_already_is_made_plain_once(cook):
    list_id = cook.post("/api/lists", json={"name": "Old"}).json()["id"]
    recipe = cook.post("/api/recipes", json={"title": "ته‌چین", "ingredients": ["۱ عدد پیاز"]}).json()

    def old(name, amount, title, recipe_id=None, checked=0):
        db.execute("INSERT INTO grocery_items (list_id, name, amount, category, checked, recipe_id, recipe_title, created_at) VALUES (?, ?, ?, 'Other', ?, ?, ?, ?)",
                   (list_id, name, amount, checked, recipe_id, title, db.now()))

    old("برنج آبکش شده", "2 cups", "ته‌چین", recipe["id"])
    old("زعفران دم کرده غلیظ", "3 tbsp", "ته‌چین", recipe["id"])
    old("زعفران دم‌کرده", "1 tbsp", "ته‌چین", recipe["id"])
    old("برنج", "1 cup", "Kateh")
    old("تخم مرغ", "3 pieces", "ته‌چین", recipe["id"])
    old("نان", "", "")  # typed by hand
    old("کره", "1 tbsp", "ته‌چین", recipe["id"], checked=1)
    db.execute("DELETE FROM settings WHERE key = 'groceries_plain'")
    shopping.tidy_lists()
    data = cook.get(f"/api/lists/{list_id}").json()
    assert [(i["name"], i["amount"], i["category"], i["dishes"]) for i in data["items"]] == [
        ("rice", "3 cups", "Pantry", [0, 1]), ("saffron", "", "Herbs & spices", [0]), ("eggs", "3", "Dairy & eggs", [0]), ("نان", "", "Other", []), ("کره", "1 tbsp", "Other", [0])]
    assert [d["title"] for d in data["dishes"]] == ["ته‌چین", "Kateh"]
    db.execute("UPDATE grocery_items SET name = 'برنج' WHERE list_id = ? AND name = 'rice'", (list_id,))
    shopping.tidy_lists()  # a second start leaves what someone wrote since
    assert "برنج" in [i["name"] for i in cook.get(f"/api/lists/{list_id}").json()["items"]]


def test_the_dishes_go_along_in_an_export(cook):
    path, _ = backup.export(cook.id, False)
    with zipfile.ZipFile(path) as archive:
        data = json.loads(archive.read("export.json"))
    friday = next(l for l in data["lists"] if l["name"] == "Friday")
    onions = next(i for i in friday["items"] if i["name"] == "onions")
    assert onions["dishes"] == ["ته‌چین, مرغ", "Onion soup, French"] and "recipes" not in onions
