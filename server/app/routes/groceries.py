"""Grocery lists that can be shared, sorted into shop aisles."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import activity, auth, db, pantry, shopping, store, translate
from ..ingredients import CATEGORIES, merge_amounts, to_grocery
from .invites import create_invite
from .share import public_base

log = logging.getLogger("dishstash.groceries")
router = APIRouter(prefix="/api")


class ListBody(BaseModel):
    name: str


class ItemBody(BaseModel):
    text: str
    category: str | None = None


class ItemUpdate(BaseModel):
    uid: str | None = None  # which item is meant: its number can have gone to another one since
    was: str | None = None  # what it was called when it was ticked without a connection
    checked: bool | None = None
    # which phone or browser ticked it and the number of the tick, which only goes up: a slow one can arrive after a newer one
    device: str | None = Field(None, max_length=64)
    seq: int | None = Field(None, ge=1, lt=2**53)
    old: bool = False  # from a version that gave ticks no number: its number is about when it was made
    name: str | None = None
    amount: str | None = None
    category: str | None = None


class RecipeToList(BaseModel):
    recipe_id: int
    factor: float = 1.0
    indexes: list[int] | None = None
    language: str | None = None  # the translation being read: its words go on the list


class ClearBody(BaseModel):
    which: str = "checked"


# Arabic letter forms that Persian text also uses, and the zero-width joiner inside Persian words.
_SAME_LETTERS = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "\u200c": " "})


@lru_cache(maxsize=20_000)  # every line that is added is compared with all that are there
def _key(name: str) -> str:
    """What two grocery names must share to be one row: their letters and digits in any language, so "Onions"
    matches "onion" and "پیاز" matches "پیاز" but not "کرفس". Empty when a name has no letters at all."""
    key = re.sub(r"[^\w ]|_", "", name.lower().translate(_SAME_LETTERS))
    key = re.sub(r"\s+", " ", key).strip()
    if not key.isascii():
        return key
    if key.endswith("oes") and len(key) > 5:
        return key[:-2]
    if key.endswith("ies") and len(key) > 5:
        return key[:-3] + "y"
    if key.endswith("es") and len(key) > 4 and key[-3] in "sxz":
        return key[:-2]
    if key.endswith("s") and not key.endswith("ss") and len(key) > 3:
        return key[:-1]
    return key


def _list_name(value: str) -> str:
    name = value.strip()[:80]
    if not name:
        raise HTTPException(400, "Give the list a name.")
    return name


def ensure_default_list(user_id: int) -> None:
    exists = db.one(
        "SELECT 1 FROM grocery_lists l WHERE l.owner_id = :uid OR EXISTS "
        "(SELECT 1 FROM grocery_members m WHERE m.list_id = l.id AND m.user_id = :uid)",
        {"uid": user_id},
    )
    if not exists:
        stamp = db.now()
        db.execute(  # asked for twice at once, it's still one list
            f"INSERT INTO grocery_lists (id, owner_id, name, created_at, updated_at) SELECT {db.next_id('grocery_lists')}, :uid, 'Groceries', :now, :now WHERE NOT EXISTS "
            "(SELECT 1 FROM grocery_lists WHERE owner_id = :uid)",
            {"uid": user_id, "now": stamp},
        )


def add_item(list_id: int, user_id: int, text: str, recipe_id: int | None = None, recipe_title: str = "", factor: float = 1.0,
             category: str | None = None, recipe_uid: str = "") -> None:
    line = to_grocery(text, factor)
    if not line.name:
        return
    # what is typed by hand keeps its words, and still counts as the same food
    line = shopping.to_buy(line) if recipe_title else shopping.counted(line)
    if category not in CATEGORIES:
        category = shopping.aisle(line.name)
    key = _key(shopping.shop_name(line.name))
    for item in db.all_rows("SELECT * FROM grocery_items WHERE list_id = ? AND checked = 0", (list_id,)) if key else []:
        if _key(shopping.shop_name(item["name"])) != key:
            continue
        merged = merge_amounts(item["amount"], line)
        if merged is not None:
            dishes = shopping.with_dish(shopping.sure(shopping.dishes_of(item), item["created_at"]), recipe_id, recipe_title, recipe_uid)
            db.execute(
                "UPDATE grocery_items SET amount = ?, recipe_title = ?, recipes = ? WHERE id = ?",
                (merged, shopping.titles(dishes), json.dumps(dishes, ensure_ascii=False), item["id"]),
            )
            return
    db.execute(
        "INSERT INTO grocery_items (id, list_id, name, amount, category, checked, recipe_id, recipe_title, recipes, added_by, created_at) "
        f"VALUES ({db.next_id('grocery_items')}, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)",
        (list_id, line.name[:200], line.amount[:60], category, recipe_id, recipe_title[:300],
         json.dumps(shopping.with_dish([], recipe_id, recipe_title, recipe_uid), ensure_ascii=False), user_id, db.now()),
    )


def add_recipe_to_list(list_id: int, user_id: int, recipe_row, factor: float, indexes: list[int] | None) -> tuple[int, list[str]]:
    """How many went on the list, and what was left off because this person always has it. What was picked by hand always goes on."""
    ingredients = json.loads(recipe_row["ingredients"] or "[]")
    count, at_home = 0, []
    always = pantry.of(user_id)
    with db.transaction():  # every ingredient, or none
        for i, item in enumerate(ingredients):
            if indexes is not None and i not in indexes:
                continue
            if indexes is None and always.has(item["text"]):
                name = shopping.shop_name(to_grocery(item["text"]).name)
                if name and name not in at_home:
                    at_home.append(name)
                continue
            add_item(list_id, user_id, item["text"], recipe_row["id"], recipe_row["title"], factor, recipe_uid=recipe_row["uid"])
            count += 1
        store.touch_list(list_id)
    return count, at_home


@router.get("/lists")
def lists(user=Depends(auth.current_user)):
    ensure_default_list(user["id"])
    rows = db.all_rows(
        "SELECT l.*, u.display_name AS owner_name, "
        "(SELECT COUNT(*) FROM grocery_items i WHERE i.list_id = l.id AND i.checked = 0) AS open_count, "
        "(SELECT COUNT(*) FROM grocery_items i WHERE i.list_id = l.id) AS item_count, "
        "(SELECT COUNT(*) FROM grocery_members m WHERE m.list_id = l.id) AS member_count "
        "FROM grocery_lists l JOIN users u ON u.id = l.owner_id "
        "WHERE l.owner_id = :uid OR EXISTS (SELECT 1 FROM grocery_members m WHERE m.list_id = l.id AND m.user_id = :uid) "
        "ORDER BY l.created_at",
        {"uid": user["id"]},
    )
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "is_owner": r["owner_id"] == user["id"],
            "owner_name": r["owner_name"],
            "open_count": r["open_count"],
            "item_count": r["item_count"],
            "shared": r["member_count"] > 0,
        }
        for r in rows
    ]


@router.post("/lists")
def create_list(body: ListBody, user=Depends(auth.current_user)):
    stamp = db.now()
    cursor = db.execute(
        f"INSERT INTO grocery_lists (id, owner_id, name, created_at, updated_at) VALUES ({db.next_id('grocery_lists')}, ?, ?, ?, ?)",
        (user["id"], _list_name(body.name), stamp, stamp),
    )
    activity.tell(f"called \"{_list_name(body.name)}\"")
    return {"id": cursor.lastrowid}


def _dishes(items, user_id: int) -> tuple[list[dict], dict[int, list[int]]]:
    """The dishes a list is for, in the order they were added, and for each thing on it which of them need it. A dish has its
    photo when this person can see the recipe."""
    dishes: list[dict] = []
    of_item: dict[int, list[int]] = {}
    for item in items:
        places = of_item[item["id"]] = []
        for dish in shopping.sure(shopping.dishes_of(item), item["created_at"]):
            place = next((n for n, d in enumerate(dishes) if shopping.same_dish(d, dish)), None)
            if place is None:
                place = len(dishes)
                dishes.append({"id": dish["id"], "title": dish["title"], "uid": dish.get("uid", ""), "image": None})
            if place not in places:
                places.append(place)
    numbers = {int(d["id"]) for d in dishes if d["id"]}
    rows = db.all_rows(f"SELECT r.uid, r.image, {store.visible_recipe_sql()} AS mine FROM recipes r "
                       f"WHERE r.id IN ({','.join(map(str, numbers))})", {"uid": user_id}) if numbers else []
    now = {row["uid"]: row for row in rows}
    for dish in dishes:
        row = now.get(dish.pop("uid"))
        if row is None:  # deleted
            dish["id"] = None
        elif row["mine"]:
            dish["image"] = store.image_url(row["image"])
    return dishes, of_item


@router.get("/lists/{list_id}")
def get_list(list_id: int, user=Depends(auth.current_user)):
    role = store.require_list(list_id, user["id"])
    row = db.one(
        "SELECT l.*, u.display_name AS owner_name, u.username AS owner_username FROM grocery_lists l "
        "JOIN users u ON u.id = l.owner_id WHERE l.id = ?",
        (list_id,),
    )
    members = db.all_rows(
        "SELECT u.id, u.display_name, u.username FROM grocery_members m JOIN users u ON u.id = m.user_id "
        "WHERE m.list_id = ? ORDER BY m.joined_at",
        (list_id,),
    )
    items = db.all_rows("SELECT * FROM grocery_items WHERE list_id = ? ORDER BY created_at, id", (list_id,))
    dishes, of_item = _dishes(items, user["id"])
    people = [{"id": row["owner_id"], "display_name": row["owner_name"], "username": row["owner_username"], "is_owner": True}]
    people += [{"id": m["id"], "display_name": m["display_name"], "username": m["username"], "is_owner": False} for m in members]
    shown = {
        "id": row["id"],
        "name": row["name"],
        "role": role,
        "updated_at": row["updated_at"],
        "members": people,
        "categories": CATEGORIES,
        "dishes": dishes,
        "items": [
            {
                "id": i["id"],
                "uid": i["uid"],
                "name": i["name"],
                "amount": i["amount"],
                "category": i["category"],
                "checked": bool(i["checked"]),
                "recipe_id": i["recipe_id"],
                "recipe_title": i["recipe_title"],
                "dishes": of_item[i["id"]],
            }
            for i in items
        ],
    }
    # changes whenever anything above does, which a time can't promise: two changes can be in one moment
    return {**shown, "version": hashlib.sha256(json.dumps(shown, ensure_ascii=False).encode()).hexdigest()[:16]}


@router.put("/lists/{list_id}")
def rename_list(list_id: int, body: ListBody, user=Depends(auth.current_user)):
    store.require_list(list_id, user["id"], owner_only=True)
    activity.tell(f"now called \"{_list_name(body.name)}\"")
    db.execute("UPDATE grocery_lists SET name = ? WHERE id = ?", (_list_name(body.name), list_id))
    return {"ok": True}


@router.delete("/lists/{list_id}")
def delete_list(list_id: int, user=Depends(auth.current_user)):
    store.require_list(list_id, user["id"], owner_only=True)
    db.execute("DELETE FROM grocery_lists WHERE id = ?", (list_id,))
    db.execute("DELETE FROM invites WHERE kind = 'list' AND target_id = ?", (list_id,))
    return {"ok": True}


@router.post("/lists/{list_id}/items")
def new_item(list_id: int, body: ItemBody, user=Depends(auth.current_user)):
    store.require_list(list_id, user["id"])
    lines = [line.strip(" -•*\t") for line in body.text.split("\n")]
    lines = [line for line in lines if line]
    if not lines:
        raise HTTPException(400, "Type an item first.")
    with db.transaction():  # reading what is there and adding to it is one thing: someone else can be adding the same
        for line in lines:
            add_item(list_id, user["id"], line, category=body.category)
        store.touch_list(list_id)
    activity.tell("added " + "; ".join(lines)[:500])
    return get_list(list_id, user)


@router.post("/lists/{list_id}/recipes")
def recipe_to_list(list_id: int, body: RecipeToList, user=Depends(auth.current_user)):
    store.require_list(list_id, user["id"])
    row = store.get_visible_recipe(body.recipe_id, user["id"])
    told = translate.saved(row, body.language) if body.language else None
    if told:
        row = {**dict(row), "title": told["title"], "ingredients": json.dumps(told["ingredients"])}
    factor = body.factor if 0 < body.factor <= 50 else 1.0
    count, at_home = add_recipe_to_list(list_id, user["id"], row, factor, body.indexes)
    log.info("Added %s item(s) from \"%s\" to grocery list %s%s", count, row["title"], list_id, f"\nalways at home: {', '.join(at_home)}" if at_home else "")
    return {"added": count, "at_home": at_home}


class PantryBody(BaseModel):
    foods: list[str]


@router.get("/me/pantry")
def get_pantry(user=Depends(auth.current_user)):
    """What this person always has at home."""
    return {"foods": pantry.get(user["id"])}


@router.put("/me/pantry")
def put_pantry(body: PantryBody, user=Depends(auth.current_user)):
    was, now = pantry.get(user["id"]), pantry.put(user["id"], body.foods[:300])
    activity.tell_list("always at home", was, now)
    return {"foods": now}


@router.put("/lists/{list_id}/items/{item_id}")
def update_item(list_id: int, item_id: int, body: ItemUpdate, user=Depends(auth.current_user)):
    store.require_list(list_id, user["id"])
    changes: dict = {}  # only what was sent: someone else can be changing the rest
    if body.name is not None and body.name.strip():
        changes["name"] = body.name.strip()[:200]
    if body.amount is not None:
        changes["amount"] = body.amount.strip()[:60]
    if body.category in CATEGORIES:
        changes["category"] = body.category
    if body.checked is not None:
        changes["checked"] = int(body.checked)
    with db.transaction():
        item = _the_item(list_id, item_id, body.uid)
        if (body.checked is not None or body.was is not None) and not body.uid:
            # nothing says it's the same item: its number can have gone to another one, which can even be called the same
            raise HTTPException(409, "This version of the app is too old to tick things off. Update it, then tick this again.")
        told = _place(user["id"], item, body) if body.checked is not None else {}
        if told:
            del changes["checked"]
        elif body.was is not None and body.was != item["name"]:  # from before, and it is called something else by now
            raise HTTPException(409, "That item was changed meanwhile.")
        if changes:
            db.execute(f"UPDATE grocery_items SET {', '.join(f'{name} = ?' for name in changes)} WHERE id = ?", (*changes.values(), item["id"]))
            store.touch_list(list_id)
    _tell_item(item, changes, told)
    return {"ok": True, **told}


def _tell_item(item, changes: dict, told: dict) -> None:
    if "checked" in changes:
        activity.tell(f"{'ticked off' if changes['checked'] else 'put back'} {item['name'][:80]}")
    elif told:
        activity.tell(f"{item['name'][:80]}: an older tick, not used")
    for name in ("name", "amount", "category"):
        if name in changes:
            activity.tell_change(f"{name} of {item['name'][:80]}", item[name], changes[name])


def _place(user_id: int, item, body: ItemUpdate) -> dict:
    """What there is to tell when this tick isn't to be used: this phone or browser has sent it already, or a newer one for this
    item. Only its own ticks have an order; between two shoppers the one that arrives last counts. A version before 1.35
    doesn't say. Empty when it's the newest."""
    if not body.device or body.seq is None:
        return {}
    seqs = {row["device"]: row["seq"] for row in db.all_rows("SELECT device, seq FROM ticks WHERE user_id = ? AND item = ?", (user_id, item["uid"]))}
    last = seqs.pop(body.device, 0)
    if body.seq <= last:  # with the number it has to be above: a browser that couldn't save how far it had counted finds out by this
        return {"newer": True, "seq": last, "checked": bool(item["checked"])}
    if body.old and body.seq in seqs.values():
        return {"newer": True}  # a browser that can't save has another name every time the page is opened: it's the very same tick
    if body.old and seqs and bool(item["checked"]) != body.checked:
        return {"unsure": True}  # ticked on something else too, and only the two clocks could tell what came first: the person looks
    db.execute("INSERT INTO ticks (user_id, device, item, seq) VALUES (?, ?, ?, ?) ON CONFLICT(user_id, device, item) DO UPDATE SET seq = excluded.seq",
               (user_id, body.device, item["uid"], body.seq))
    return {}


def _the_item(list_id: int, item_id: int, uid: str | None):
    item = db.one("SELECT * FROM grocery_items WHERE id = ? AND list_id = ?", (item_id, list_id))
    if item is None or (uid and uid != item["uid"]):
        raise HTTPException(404, "That item was removed.")
    return item


@router.delete("/lists/{list_id}/items/{item_id}")
def delete_item(list_id: int, item_id: int, uid: str = "", user=Depends(auth.current_user)):
    store.require_list(list_id, user["id"])
    item = db.one("SELECT name, amount FROM grocery_items WHERE id = ? AND list_id = ?", (item_id, list_id))
    if item:
        activity.tell(" ".join(part for part in (item["amount"], item["name"][:80]) if part))
    with db.transaction():
        db.execute("DELETE FROM grocery_items WHERE id = ? AND list_id = ? AND ? IN ('', uid)", (item_id, list_id, uid))
        store.touch_list(list_id)
    return {"ok": True}


@router.post("/lists/{list_id}/clear")
def clear(list_id: int, body: ClearBody, user=Depends(auth.current_user)):
    store.require_list(list_id, user["id"])
    gone = [row["name"] for row in db.all_rows("SELECT name FROM grocery_items WHERE list_id = ? AND (checked = 1 OR ? = 'all') ORDER BY id", (list_id, body.which))]
    activity.tell(f"{len(gone)} items{', the unticked ones too' if body.which == 'all' else ''}" + (f": {', '.join(gone)[:500]}" if gone else ""))
    if body.which == "all":
        db.execute("DELETE FROM grocery_items WHERE list_id = ?", (list_id,))
    else:
        db.execute("DELETE FROM grocery_items WHERE list_id = ? AND checked = 1", (list_id,))
    store.touch_list(list_id)
    return {"ok": True}


@router.post("/lists/{list_id}/invite")
def invite(list_id: int, request: Request, user=Depends(auth.current_user)):
    store.require_list(list_id, user["id"], owner_only=True)
    code = create_invite("list", list_id, user["id"])
    return {"code": code, "url": f"{public_base(request)}/join/{code}"}


@router.delete("/lists/{list_id}/members/{member_id}")
def remove_member(list_id: int, member_id: int, user=Depends(auth.current_user)):
    role = store.require_list(list_id, user["id"])
    if member_id != user["id"] and role != "owner":
        raise HTTPException(403, "Only the list's owner can remove people.")
    if role == "owner" and member_id == user["id"]:
        raise HTTPException(400, "You own this list. Delete it instead of leaving.")
    db.execute("DELETE FROM grocery_members WHERE list_id = ? AND user_id = ?", (list_id, member_id))
    if member_id != user["id"]:  # taken out: the invite links they may still have stop working too
        db.execute("DELETE FROM invites WHERE kind = 'list' AND target_id = ?", (list_id,))
    return {"ok": True}

