"""Two people at the same list at once, a phone that comes back with ticks from before, and what a phone keeps of a recipe."""

import json
import threading
import time

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import auth, backup, db, shopping, store
from app.routes import groceries, recipes


@pytest.fixture
def cook(app_module):
    user = auth.create_user(f"shopper{time.monotonic_ns()}", "long-enough", "Shopper")
    client = TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(user)}"})
    client.id = user
    client.list = client.post("/api/lists", json={"name": "Shop"}).json()["id"]
    client.path = f"/api/lists/{client.list}"
    client.items = lambda: client.get(client.path).json()["items"]
    yield client
    db.execute("DELETE FROM users WHERE id = ?", (user,))


def test_a_tick_from_before_never_lands_on_another_item(cook):
    cook.post(f"{cook.path}/items", json={"text": "1 cup rice"})
    rice = cook.items()[0]
    assert rice["uid"]
    db.execute("DELETE FROM grocery_items WHERE id = ?", (rice["id"],))
    db.execute("INSERT INTO grocery_items (id, list_id, name, created_at) VALUES (?, ?, 'coffee', ?)", (rice["id"], cook.list, db.now()))
    tick = {"checked": True, "uid": rice["uid"], "was": "rice"}
    assert cook.put(f"{cook.path}/items/{rice['id']}", json=tick).status_code == 404
    # a tick of an older app version, which only knows what it was called
    assert cook.put(f"{cook.path}/items/{rice['id']}", json={"checked": True, "was": "rice"}).status_code == 409
    assert cook.delete(f"{cook.path}/items/{rice['id']}?uid={rice['uid']}").status_code == 200
    coffee = cook.items()[0]
    assert (coffee["name"], coffee["checked"]) == ("coffee", False) and coffee["uid"] not in ("", rice["uid"])
    # its own tick works, also twice, and one from before it was called something else doesn't
    for checked in (True, False, True):
        assert cook.put(f"{cook.path}/items/{coffee['id']}", json={"checked": checked, "uid": coffee["uid"], "was": "coffee"}).status_code == 200
    assert cook.items()[0]["checked"]
    cook.put(f"{cook.path}/items/{coffee['id']}", json={"name": "decaf", "checked": False})
    assert cook.put(f"{cook.path}/items/{coffee['id']}", json={"checked": True, "uid": coffee["uid"], "was": "coffee"}).status_code == 409
    assert not cook.items()[0]["checked"]


def together(*calls):
    """All at the same moment, each in a thread with a connection of its own."""
    ready, problems = threading.Barrier(len(calls)), []

    def run(call):
        try:
            ready.wait(10)
            call()
        except Exception as exc:
            problems.append(exc)
        finally:
            db.reset_connection()

    threads = [threading.Thread(target=run, args=(call,)) for call in calls]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    assert not problems


def test_what_two_people_add_at_once_is_all_there(cook, monkeypatch):
    cook.post(f"{cook.path}/items", json={"text": "1 cup rice"})
    merge = groceries.merge_amounts

    def slowly(*args):
        time.sleep(0.05)  # between reading what is there and writing the sum
        return merge(*args)

    monkeypatch.setattr(groceries, "merge_amounts", slowly)
    user = {"id": cook.id}
    together(*[lambda: groceries.new_item(cook.list, groceries.ItemBody(text="1 cup rice\n1 lemon"), user) for _ in range(4)])
    assert [(i["name"], i["amount"]) for i in cook.items()] == [("rice", "5 cups"), ("lemon", "4")]


def test_a_tick_and_a_new_amount_at_once_both_stay(cook):
    for turn in range(15):
        cook.post(f"{cook.path}/clear", json={"which": "all"})
        cook.post(f"{cook.path}/items", json={"text": "2 lemons"})
        item, user = cook.items()[0], {"id": cook.id}
        together(lambda: groceries.update_item(cook.list, item["id"], groceries.ItemUpdate(checked=True), user),
                 lambda: groceries.update_item(cook.list, item["id"], groceries.ItemUpdate(amount=f"{turn} kg", name="limes"), user))
        after = cook.items()[0]
        assert (after["checked"], after["amount"], after["name"]) == (True, f"{turn} kg", "limes")


def test_a_list_changed_twice_in_a_second_says_so_twice(cook, monkeypatch):
    seen = set()
    for text in ("salt", "pepper", "oil"):
        seen.add(cook.post(f"{cook.path}/items", json={"text": text}).json()["updated_at"])
        time.sleep(0.003)
    assert len(seen) == 3


def test_every_change_of_a_recipe_reaches_the_phones_copy(cook, monkeypatch):
    monkeypatch.setattr(db, "now", lambda: "2026-12-31T00:00:00Z")
    made = {"title": "Soup", "ingredients": ["1 onion"], "steps": ["Boil."], "notes": "one"}
    recipe = cook.post("/api/recipes", json=made).json()["id"]

    def tag():
        return next(r["tag"] for r in cook.get("/api/offline").json()["recipes"] if r["id"] == recipe)

    seen = [tag()]
    assert tag() == seen[0]  # nothing changed
    for change in ({"notes": "two"}, {"notes": "three"}, {"steps": ["Boil it."]}, {"ingredients": ["2 onions"]}, {"title": "Onion soup"}, {"servings": 4}):
        made |= change
        assert cook.put(f"/api/recipes/{recipe}", json=made).status_code == 200
        seen.append(tag())
    cook.put(f"/api/recipes/{recipe}/mark", json={"note": "mine"})
    seen.append(tag())
    assert len(set(seen)) == len(seen) and tag() == seen[-1]
    assert recipes._tag  # the same one comes with the recipe itself
    assert cook.post("/api/offline", json={"ids": [recipe]}).json()["recipes"][0]["tag"] == seen[-1]


# the dishes a list is for -----------------------------------------------------------------------------------------------

def dish(cook, title, *ingredients, image="", **more):
    recipe = cook.post("/api/recipes", json={"title": title, "ingredients": list(ingredients), "steps": []}).json()["id"]
    if image:
        db.execute("UPDATE recipes SET image = ? WHERE id = ?", (image, recipe))
    return recipe


def test_a_new_dish_has_its_photo_on_an_old_item_too(cook, app_module):
    cook.post(f"{cook.path}/items", json={"text": "1 cup rice"})
    db.execute("UPDATE grocery_items SET created_at = '2020-01-01T00:00:00Z' WHERE list_id = ?", (cook.list,))
    recipe = dish(cook, "Pilaf", "1 cup rice", image="pilaf.jpg")
    cook.post(f"{cook.path}/recipes", json={"recipe_id": recipe})
    shown = cook.get(cook.path).json()["dishes"]
    assert len(shown) == 1 and "pilaf.jpg" in shown[0]["image"] and set(shown[0]) == {"id", "title", "image"}
    # someone who has the list but not the recipe sees its name only
    guest = auth.create_user(f"guest{time.monotonic_ns()}", "long-enough", "Guest")
    db.execute("INSERT INTO grocery_members (list_id, user_id, joined_at) VALUES (?, ?, ?)", (cook.list, guest, db.now()))
    theirs = TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(guest)}"}).get(cook.path).json()["dishes"]
    assert theirs == [{"id": recipe, "title": "Pilaf", "image": None}]
    # the recipe goes and its number with it: the next one isn't on the list
    db.execute("DELETE FROM recipes WHERE id = ?", (recipe,))
    db.execute("INSERT INTO recipes (id, owner_id, title, image, created_at, updated_at) VALUES (?, ?, 'Cake', 'cake.jpg', '2019-01-01T00:00:00Z', ?)", (recipe, cook.id, db.now()))
    assert cook.get(cook.path).json()["dishes"] == [{"id": None, "title": "Pilaf", "image": None}]
    # added now, it is a dish of its own
    db.execute("UPDATE recipes SET ingredients = ? WHERE id = ?", (json.dumps([{"text": "1 cup rice", "group": None}]), recipe))
    cook.post(f"{cook.path}/recipes", json={"recipe_id": recipe})
    shown = cook.get(cook.path).json()
    assert [(d["id"], d["title"]) for d in shown["dishes"]] == [(None, "Pilaf"), (recipe, "Cake")] and shown["items"][0]["dishes"] == [0, 1]
    db.execute("DELETE FROM users WHERE id = ?", (guest,))


def test_dishes_put_on_by_an_older_version_go_by_their_time(cook):
    recipe = dish(cook, "Pilaf", image="pilaf.jpg")
    for made, there in (("2100-01-01T00:00:00Z", True), ("2020-01-01T00:00:00Z", False)):
        db.execute("DELETE FROM grocery_items WHERE list_id = ?", (cook.list,))
        db.execute("INSERT INTO grocery_items (list_id, name, recipes, recipe_title, created_at) VALUES (?, 'rice', ?, 'Pilaf', ?)",
                   (cook.list, json.dumps([{"id": recipe, "title": "Pilaf"}]), made))
        assert bool(cook.get(cook.path).json()["dishes"][0]["image"]) is there


def test_a_list_for_more_than_forty_dishes_knows_them_all(cook):
    numbers = [dish(cook, f"Dish {n}", "1 cup rice") for n in range(45)]
    for number in numbers:
        cook.post(f"{cook.path}/recipes", json={"recipe_id": number})
    shown = cook.get(cook.path).json()
    assert [(i["name"], i["amount"], i["dishes"]) for i in shown["items"]] == [("rice", "45 cups", list(range(45)))]
    assert [d["id"] for d in shown["dishes"]] == numbers
    path, _ = backup.export(cook.id, False)
    db.execute("DELETE FROM grocery_lists WHERE id = ?", (cook.list,))
    backup.import_file(cook.id, path)
    again = next(l["id"] for l in cook.get("/api/lists").json() if l["name"] == "Shop")
    assert [d["title"] for d in cook.get(f"/api/lists/{again}").json()["dishes"]] == [f"Dish {n}" for n in range(45)]


# lists of before names were made plain ------------------------------------------------------------------------------------

PLAIN_RICE = [("rice", "2 cups", "Pantry", "One, Two")]


@pytest.mark.parametrize("names,after", [
    (["برنج", "rice"], PLAIN_RICE), (["rice", "برنج"], PLAIN_RICE), (["cooked rice", "rice"], PLAIN_RICE), (["rice", "cooked rice"], PLAIN_RICE)])
def test_old_lists_are_tidied_the_same_in_any_order(cook, names, after):
    def put(name, amount, title, checked=0, category="Other"):
        db.execute("INSERT INTO grocery_items (list_id, name, amount, category, checked, recipe_title, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (cook.list, name, amount, category, checked, title, db.now()))

    def now():
        return [(i["name"], i["amount"], i["category"], i["recipe_title"]) for i in cook.items()]

    for name, title in zip(names, ("One", "Two")):
        put(name, "1 cup", title)
    rest = [("rice", "200 g", "Pantry", "Three"), ("rice", "3 cups", "Other", ""), ("rice", "1 cup", "Other", "Four"), ("Basmati from the corner shop", "1 kg", "Snacks", "Five")]
    put("rice", "200 g", "Three")
    put("rice", "3 cups", "")  # typed by hand
    put("rice", "1 cup", "Four", checked=1)
    put("Basmati from the corner shop", "1 kg", "Five", category="Snacks")
    db.execute("DELETE FROM settings WHERE key = 'groceries_plain'")
    shopping.tidy_lists()
    assert now() == after + rest
    for value in ("2", "1", None):  # a second start, one after the first version of this, and one from an old backup
        db.execute("DELETE FROM settings WHERE key = 'groceries_plain'")
        if value:
            db.execute("INSERT INTO settings (key, value) VALUES ('groceries_plain', ?)", (value,))
        shopping.tidy_lists()
        assert now() == after + rest


def test_a_server_that_tidied_before_does_the_rest_and_leaves_what_was_written_since(cook):
    for name in ("cooked rice", "rice", "برنج"):
        db.execute("INSERT INTO grocery_items (list_id, name, amount, category, recipe_title, created_at) VALUES (?, ?, '1 cup', 'Other', 'One', ?)", (cook.list, name, db.now()))
    db.execute("INSERT INTO settings (key, value) VALUES ('groceries_plain', '1') ON CONFLICT(key) DO UPDATE SET value = '1'")
    shopping.tidy_lists()
    assert [(i["name"], i["amount"]) for i in cook.items()] == [("rice", "2 cups"), ("برنج", "1 cup")]


def test_nobody_changes_an_item_of_another_list(cook):
    other = cook.post("/api/lists", json={"name": "Other"}).json()["id"]
    cook.post(f"{cook.path}/items", json={"text": "salt"})
    item = cook.items()[0]
    with pytest.raises(HTTPException) as refused:
        groceries.update_item(other, item["id"], groceries.ItemUpdate(checked=True), {"id": cook.id})
    assert refused.value.status_code == 404 and store.require_list(other, cook.id)
