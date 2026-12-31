"""Files people bring along: a good one from each recipe app, and then the same with every single part of it wrong, one after
the other. Nothing may break the server, neither while the file is read nor afterwards, when what came in is opened."""

import copy
import io
import json
import sqlite3
import zipfile

import pytest
from fastapi.testclient import TestClient

from app import auth, backup, db, nutrition

from .test_other_apps import mealie, paprika, picture, zipped

HALF = json.loads('"\\ud83d"')  # half of an emoji
ODD = [None, True, -1, 2 ** 70, float("nan"), "", HALF, "9" * 30, [[1]], {"a": 1}]


def places(node, path=()):
    """Every part of a file: each value, and each thing values are in."""
    yield path
    if isinstance(node, dict):
        for key in node:
            yield from places(node[key], (*path, key))
    elif isinstance(node, list):
        for index in range(len(node)):
            yield from places(node[index], (*path, index))


def changed(node, path, value):
    if not path:
        return value
    node = copy.deepcopy(node)
    at = node
    for key in path[:-1]:
        at = at[key]
    at[path[-1]] = value
    return node


@pytest.fixture()
def mover(app_module, monkeypatch):
    from app import categories

    monkeypatch.setattr(categories, "start", lambda *args: None)
    user = auth.create_user("everyfile", "long-enough", "Every File")
    client = TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(user)}", "Accept": "application/json"})
    client.id = user
    yield client
    db.execute("DELETE FROM users WHERE id = ?", (user,))


def bring(client, data: bytes):
    return client.post(client.post("/api/me/import").json()["url"], files={"file": ("x.zip", data)})


def still_works(client) -> str:
    """Everything that shows a recipe, asked for with what was just brought in; what it was that failed."""
    recipes = [r["id"] for r in client.get("/api/recipes").json()]
    for method, address, body in [("GET", "/api/recipes?sort=az", None), ("GET", "/api/offline", None), ("POST", "/api/offline", {"ids": recipes}), ("GET", "/api/folders", None),
                                  ("GET", "/api/lists", None), ("POST", "/api/recipes/cookable", {"have": ["egg"]}),
                                  ("POST", "/api/plan/ideas", {"days": ["2027-01-05"], "slots": ["Dinner"], "quick": True}),
                                  *(("GET", f"/api/recipes/{r}", None) for r in recipes), *(("GET", f"/api/recipes/{r}/nutrition", None) for r in recipes),
                                  *(("GET", f"/api/lists/{x['id']}", None) for x in client.get("/api/lists").json())]:
        answer = client.request(method, address, json=body)
        if answer.status_code != 200:
            return f"{method} {address}: {answer.status_code}"
    return ""


def empty(client) -> None:
    for table, column in (("recipes", "owner_id"), ("folders", "owner_id"), ("grocery_lists", "owner_id"), ("user_settings", "user_id")):
        db.execute(f"DELETE FROM {table} WHERE {column} = ?", (client.id,))


LINE = {"food": {"name": "flour", "plural_name": None}, "unit": {"name": "g"}, "amount": "250.0", "note": "", "order": 0, "is_header": False, "no_amount": False}
OURS = {
    "format": backup.FORMAT, "version": 1, "from": "Sam", "settings": {"units": "metric", "pantry": "[\"Salt\"]"},
    "recipes": [{"title": "Soup", "description": "Good", "source_url": "https://example.com/soup", "source_kind": "web", "category": "soup", "category_from": "you", "diets": ["vegan"], "diets_from": "you",
                 "diets_ai": ["vegan"], "author": "Sam", "servings": 4, "yields_text": "", "prep_minutes": 5, "cook_minutes": 10, "total_minutes": 15,
                 "ingredients": [{"text": "1 cup lentils", "group": "Soup"}], "steps": [{"text": "Boil.", "group": None}], "nutrition": {"Calories": "200"},
                 "nutrition_estimate": {"per_serving": {"kcal": 200, "protein": 9.5, "fat": 1, "carbs": 30, "fiber": 5, "sugar": 2, "sodium": 100}, "servings": 4, "daily_percent": 10, "matched": 1, "total": 1,
                                        "items": [{"text": "1 cup lentils", "name": "lentils raw", "food": "Lentils, raw", "grams": 192, "kcal": 676}], "source": "USDA", "made_at": "2026-12-01T00:00:00Z"},
                 "notes": "Salt it", "image": "images/a.jpg", "video": "videos/a.mp4", "mine": {"favourite": True, "my_note": "Yum", "cooked_at": ["2026-12-01T18:00:00Z"]}},
                {"title": "The other one", "ingredients": ["1 egg"], "steps": ["Fry."]}],
    "folders": [{"name": "Family", "recipes": [0, 1]}], "lists": [{"name": "Shop", "items": [{"name": "milk", "amount": "1 l", "category": "Dairy & eggs", "checked": 0, "recipe_title": "Soup"}]}],
}
FILM = b"\0\0\0\x18ftypmp42" + b"\0" * 60
TANDOOR = {"name": "Flatbread", "working_time": 20, "waiting_time": 60, "servings": 4, "servings_text": "breads", "source_url": "", "nutrition": {"calories": 1},
           "steps": [{"name": "Dough", "order": 0, "instruction": "Mix {{ ingredients[0] }}.", "ingredients": [LINE]}]}
LOOSE = {"name": "Pancakes", "recipeYield": 4, "prepTime": "PT10M", "recipeIngredient": ["2 eggs", {"quantity": 1, "unit": {"name": "cup"}, "food": {"name": "milk"}, "note": "", "title": ""}],
         "recipeInstructions": [{"name": "Batter", "itemListElement": [{"text": "Whisk."}]}, "Fry."], "recipeCategory": ["Breakfast"], "nutrition": {"calories": "200 kcal"}, "notes": [{"title": "a", "text": "b"}]}
FILES = {
    "dishstash": (OURS, lambda data: zipped({"export.json": json.dumps(data), "images/a.jpg": picture(), "videos/a.mp4": FILM})),
    "mealie": (mealie()[1], lambda data: zipped({"database.json": json.dumps(data)})),
    "tandoor": (TANDOOR, lambda data: zipped({"1.zip": zipped({"recipe.json": json.dumps(data), "image.jpg": picture()}), "2.zip": zipped({"recipe.json": TANDOOR | {"name": "Fine"}})})),
    "loose": (LOOSE, lambda data: zipped({"a/recipe.json": LOOSE | {"name": "Fine"}, "b/recipe.json": json.dumps(data)})),
    "paprika": ({"name": "Rice", "ingredients": "1 cup rice", "directions": "Boil.", "servings": "4", "prep_time": "5 min", "categories": ["Dinner"], "photos": [{"data": "eA=="}], "photo_data": "eA==", "on_favorites": True},
                lambda data: zipped({"a.paprikarecipe": __import__("gzip").compress(json.dumps(data).encode()), "b.paprikarecipe": paprika()})),
}


@pytest.mark.parametrize("app", FILES)
def test_a_file_with_any_part_of_it_wrong(mover, app):
    good, packed = FILES[app]
    assert bring(mover, packed(good)).status_code == 200 and still_works(mover) == ""
    broken = []
    for path in places(good):
        for value in ODD:
            empty(mover)
            try:
                answer = bring(mover, packed(changed(good, path, value)))
                wrong = "" if answer.status_code in (200, 400) else f"{answer.status_code}"
                if answer.status_code == 200:
                    wrong = still_works(mover)
                elif "nothing was added" in answer.text:
                    wrong = "one odd value cost the whole file"
            except Exception as exc:  # what a person would see as "Internal Server Error"
                wrong = f"{exc.__class__.__name__}: {str(exc)[:80]}"
            if wrong:
                broken.append(f"{path} = {str(value)[:30]!a}: {wrong}")
    assert not broken, f"{len(broken)}\n" + "\n".join(broken[:40])


def test_an_odd_part_doesnt_cost_the_rest(mover):
    for path, value in ((("recipes", 0, "image"), ["bad"]), (("recipes", 0, "video"), {"a": 1}), (("folders",), 123), (("lists", 0, "items"), 123), (("recipes", 0, "nutrition_estimate"), {"per_serving": 5})):
        empty(mover)
        assert bring(mover, FILES["dishstash"][1](changed(OURS, path, value))).status_code == 200, path
        assert {r["title"] for r in mover.get("/api/recipes").json()} == {"Soup", "The other one"}, path
    empty(mover)
    cut = changed(OURS, ("recipes", 0, "title"), "Soup " + HALF)
    assert bring(mover, FILES["dishstash"][1](cut)).status_code == 200
    assert {r["title"] for r in mover.get("/api/recipes").json()} == {"Soup \ufffd", "The other one"}


def test_an_estimate_survives_an_export(mover):
    estimate = OURS["recipes"][0]["nutrition_estimate"]
    assert nutrition.from_file(estimate) == estimate


def test_zips_that_cant_be_opened(mover):
    whole = bytearray(FILES["dishstash"][1](OURS))
    locked = bytearray(whole)
    for mark, flags in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):  # as if it had a password
        at = locked.find(mark)
        while at >= 0:
            locked[at + flags] |= 1
            at = locked.find(mark, at + 4)
    said = bring(mover, bytes(locked))
    assert said.status_code == 400 and "password" in said.json()["detail"]
    odd = bytearray(whole)  # packed in a way nobody knows
    at = odd.find(b"PK\x01\x02")
    while at >= 0:
        odd[at + 10] = 77
        at = odd.find(b"PK\x01\x02", at + 4)
    assert bring(mover, bytes(odd)).status_code == 400
    deep = io.BytesIO()
    with zipfile.ZipFile(deep, "w") as archive:
        archive.writestr("export.json", "[" * 200_000)
    assert bring(mover, deep.getvalue()).status_code == 400
    for cut in range(0, len(whole), 97):  # and damaged anywhere
        hurt = bytearray(whole)
        hurt[cut] ^= 0xFF
        assert bring(mover, bytes(hurt)).status_code in (200, 400), cut
        assert bring(mover, bytes(whole[:cut])).status_code == 400, cut
    empty(mover)


def test_a_backup_that_isnt_one_changes_nothing(app_module, tmp_path):
    admin = auth.create_user("restorer", "long-enough", "Restorer")
    db.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (admin,))
    client = TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(admin)}", "Accept": "application/json"})

    def made(sql: str) -> bytes:
        path = tmp_path / "made.db"
        path.unlink(missing_ok=True)
        with sqlite3.connect(path) as other:
            other.executescript(sql)
        other.close()
        return path.read_bytes()

    ready = made("".join(line for line in db.conn().iterdump()))
    files = {
        "nothing": b"", "words": b"hello", "cut": ready[: len(ready) // 2],
        "other tables": made("CREATE TABLE a (b)"),
        "the names only": made("CREATE TABLE users (a); CREATE TABLE recipes (b); CREATE TABLE settings (c)"),
        "a column short": made("".join(line for line in db.conn().iterdump()).replace("display_name", "shown_name")),
        "a list with a table's name": made("CREATE TABLE x (a); CREATE TABLE users (a); CREATE TABLE recipes (b); CREATE VIEW sessions AS SELECT 1 AS token; CREATE TABLE settings (key, value)"),
    }
    before, there = [tuple(r) for r in db.all_rows("SELECT * FROM users")], len(backup.list_backups())
    for name, data in files.items():
        answer = client.post(client.post("/api/backups/upload").json()["url"], files={"file": ("x.db", data)})
        assert answer.status_code == 400, name
        assert [tuple(r) for r in db.all_rows("SELECT * FROM users")] == before, name
        assert len(backup.list_backups()) == there, f"{name} isn't kept as a backup"
    db.execute("DELETE FROM users WHERE id = ?", (admin,))


def test_a_backup_from_an_older_version_is_brought_up_to_date(app_module, tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as old:
        db.conn().backup(old)
        for table, columns in (("recipes", ("video", "nutrition_estimate", "category_from", "diets_from", "diets_ai", "diets_foods", "step_moments")),
                               ("users", ("ai_daily_limit", "storage_limit_mb", "ai_source", "must_change_password", "ai_allowed"))):
            for column in columns:
                old.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
        old.execute("DROP TABLE push_timers")
        assert db.missing_columns(old)
        db.bring_up_to_date(old)
        assert db.missing_columns(old) == []
    old.close()
