"""Shared helpers for reading and saving recipes, folders and lists with the right access checks."""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

from fastapi import HTTPException

from . import categories, cloud, db, diets, images, language, media, moments, translate, videos


def _json(value, default):
    try:
        found = json.loads(value) if value else default
    except ValueError:
        return default
    # saved before such things were taken out: a recipe with half an emoji in it couldn't be opened any more
    return storable(found) if value and ("\\ud" in value or "NaN" in value or "Infinity" in value) else found


def web_link(raw) -> str:
    """A web address, or "" for anything else: a link that would run a script when it is tapped is never kept or shown."""
    link = str(raw or "").strip()[:1000]
    try:
        return link if urlsplit(link).scheme.lower() in ("http", "https") else ""
    except ValueError:
        return ""


# The names this server gives its photo and video files; anything else (a path, another folder) is never opened.
_FILE = re.compile(r"[A-Za-z0-9][\w-]*\.\w{2,5}")


def file_name(name) -> str | None:
    return name if isinstance(name, str) and _FILE.fullmatch(name) else None


def image_url(name: str | None) -> str | None:
    """The photo's address with a grant for whoever is shown this recipe (see media.py)."""
    return media.url("images", name)


def marks(user_id: int) -> dict[int, dict]:
    """This person's favourites, how often they cooked each recipe and the stars they gave it."""
    found: dict[int, dict] = {}
    for r in db.all_rows("SELECT recipe_id FROM recipe_marks WHERE user_id = ? AND favourite = 1", (user_id,)):
        found[r["recipe_id"]] = {"favourite": True, "cooked": 0, "stars": None}
    for r in db.all_rows("SELECT recipe_id, COUNT(*) AS n, AVG(stars) AS stars FROM recipe_cooked WHERE user_id = ? GROUP BY recipe_id", (user_id,)):
        found.setdefault(r["recipe_id"], {"favourite": False}).update(cooked=r["n"], stars=_average(r["stars"]))
    return found


def _average(stars) -> float | None:
    return None if stars is None else round(stars, 1)


COOKS = 60  # of the times somebody cooked a recipe, the newest are shown


def _cook(row) -> dict:
    return {"id": row["id"], "cooked_at": row["cooked_at"], "stars": row["stars"], "photo": image_url(row["photo"])}


def _with_cooks(mark: dict, rows) -> dict:
    """[rows]: the times it was cooked, the newest first."""
    given = [row["stars"] for row in rows if row["stars"]]
    return {**mark, "cooked": len(rows), "last_cooked": rows[0]["cooked_at"], "cooks": [_cook(row) for row in rows[:COOKS]],
            "stars": _average(sum(given) / len(given)) if given else None}


_ALL_COOKS = "SELECT id, recipe_id, cooked_at, stars, photo FROM recipe_cooked WHERE user_id = ?"


def my_marks(recipe_id: int, user_id: int) -> dict:
    mark = db.one("SELECT favourite, note FROM recipe_marks WHERE user_id = ? AND recipe_id = ?", (user_id, recipe_id))
    cooks = db.all_rows(f"{_ALL_COOKS} AND recipe_id = ? ORDER BY id DESC", (user_id, recipe_id))
    found = {**NO_MARKS, "favourite": bool(mark and mark["favourite"]), "my_note": mark["note"] if mark else ""}
    return _with_cooks(found, cooks) if cooks else found


def all_my_marks(user_id: int) -> dict[int, dict]:
    """my_marks for every recipe that has any, in two questions instead of two for each recipe."""
    found: dict[int, dict] = {}
    for r in db.all_rows("SELECT recipe_id, favourite, note FROM recipe_marks WHERE user_id = ?", (user_id,)):
        found[r["recipe_id"]] = {**NO_MARKS, "favourite": bool(r["favourite"]), "my_note": r["note"]}
    cooks: dict[int, list] = {}
    for r in db.all_rows(f"{_ALL_COOKS} ORDER BY id DESC", (user_id,)):
        cooks.setdefault(r["recipe_id"], []).append(r)
    for recipe_id, rows in cooks.items():
        found[recipe_id] = _with_cooks(found.get(recipe_id, NO_MARKS), rows)
    return found


NO_MARKS = {"favourite": False, "my_note": "", "cooked": 0, "last_cooked": None, "stars": None, "cooks": []}


def image_used(name: str) -> bool:
    """By a recipe, or as somebody's own photo of one they cooked."""
    return db.one("SELECT 1 FROM recipes WHERE image = :name UNION ALL SELECT 1 FROM recipe_cooked WHERE photo = :name", {"name": name}) is not None


def drop_images(names) -> int:
    """Photos that were taken off something: the ones nothing uses any more are deleted. How many were."""
    gone = [name for name in dict.fromkeys(names) if name and not image_used(name)]
    for name in gone:
        images.delete(name)
    return len(gone)


# what recipe_summary needs, so a list of thousands doesn't read every recipe's steps
SUMMARY = ", ".join(f"r.{column}" for column in (
    "id", "title", "image", "source_kind", "category", "diets", "total_minutes", "video", "owner_id", "created_at"))


def recipe_summary(row, mark: dict | None = None) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "image": image_url(row["image"]),
        "source_kind": row["source_kind"],
        "category": row["category"],
        "diets": diets.valid(row["diets"]),
        "total_minutes": row["total_minutes"],
        "has_video": bool(row["video"]),
        "owner_id": row["owner_id"],
        "created_at": row["created_at"],
        "favourite": bool(mark and mark["favourite"]),
        "cooked": mark["cooked"] if mark else 0,
        "stars": mark["stars"] if mark else None,
    }


def recipe_full(row, user_id: int) -> dict:
    owner = db.one("SELECT display_name FROM users WHERE id = ?", (row["owner_id"],))
    folders = db.all_rows(
        "SELECT f.id, f.name FROM folder_recipes fr JOIN folders f ON f.id = fr.folder_id "
        "WHERE fr.recipe_id = ? AND (f.owner_id = ? OR EXISTS (SELECT 1 FROM folder_members m WHERE m.folder_id = f.id AND m.user_id = ?)) "
        "ORDER BY f.name COLLATE NOCASE",
        (row["id"], user_id, user_id),
    )
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "image": image_url(row["image"]),
        "video": videos.url(row["video"]),
        "source_url": web_link(row["source_url"]),
        "source_kind": row["source_kind"],
        "category": row["category"],
        "category_from": row["category_from"],
        "diets": diets.valid(row["diets"]),
        "diets_from": row["diets_from"],
        "author": row["author"],
        "servings": row["servings"],
        "yields_text": row["yields_text"],
        "prep_minutes": row["prep_minutes"],
        "cook_minutes": row["cook_minutes"],
        "total_minutes": row["total_minutes"],
        "ingredients": _json(row["ingredients"], []),
        "steps": _json(row["steps"], []),
        "step_moments": moments.shown(row),
        "nutrition": _json(row["nutrition"], {}),
        "nutrition_estimate": _json(row["nutrition_estimate"], None),
        "notes": row["notes"],
        "share_token": row["share_token"],
        "owner_id": row["owner_id"],
        "owner_name": owner["display_name"] if owner else "",
        "can_edit": row["owner_id"] == user_id,
        "folders": [{"id": f["id"], "name": f["name"]} for f in folders],
        "language": language.of(row),
        "translations": list(told := translate.ready(row)),
        "told": told,
        **my_marks(row["id"], user_id),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def visible_recipe_sql(alias: str = "r") -> str:
    return (
        f"({alias}.owner_id = :uid OR EXISTS (SELECT 1 FROM folder_recipes fr JOIN folders f ON f.id = fr.folder_id "
        f"WHERE fr.recipe_id = {alias}.id AND (f.owner_id = :uid OR EXISTS (SELECT 1 FROM folder_members m "
        f"WHERE m.folder_id = f.id AND m.user_id = :uid))))"
    )


def get_visible_recipe(recipe_id: int, user_id: int):
    row = db.one(f"SELECT * FROM recipes r WHERE r.id = :rid AND {visible_recipe_sql()}", {"rid": recipe_id, "uid": user_id})
    if row is None:
        raise HTTPException(404, "That recipe isn't in your recipes.")
    return row


def get_own_recipe(recipe_id: int, user_id: int):
    row = get_visible_recipe(recipe_id, user_id)
    if row["owner_id"] != user_id:
        raise HTTPException(403, "Only the person who saved this recipe can change it. Save a copy to edit it.")
    return row


def storable(value):
    """What another program wrote (an export, a website, an AI), without what the database or an answer can't hold: half a
    letter (an emoji cut in two), and numbers without an end."""
    if isinstance(value, str):
        return value.encode("utf-16", "surrogatepass").decode("utf-16", "replace").replace("\x00", "")
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, int) and not isinstance(value, bool):
        return value if abs(value) < 2 ** 53 else None
    if isinstance(value, (list, tuple)):
        return [storable(item) for item in value]
    if isinstance(value, dict):
        return {storable(key) if isinstance(key, str) else key: storable(item) for key, item in value.items()}
    return value


def _clean_lines(items) -> list[dict]:
    out = []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, str):
            text, group = item, None
        elif isinstance(item, dict):
            text, group = item.get("text", ""), item.get("group")
        else:
            continue
        text = str(text).strip()
        if not text:
            continue
        group = str(group).strip() if group else None
        out.append({"text": text[:500], "group": group[:60] if group else None})
    return out[:200]


def _int_or_none(value):
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if 0 < number < 1_000_000 else None


def recipe_values(data: dict) -> dict:
    prep = _int_or_none(data.get("prep_minutes"))
    cook = _int_or_none(data.get("cook_minutes"))
    total = _int_or_none(data.get("total_minutes"))
    if total is None and (prep or cook):
        total = (prep or 0) + (cook or 0)
    nutrition = data.get("nutrition") or {}
    if not isinstance(nutrition, dict):
        nutrition = {}
    nutrition = {str(k)[:40]: str(v)[:40] for k, v in nutrition.items() if str(v).strip()}
    return {
        "title": (str(data.get("title") or "").strip() or "Untitled recipe")[:200],
        "description": str(data.get("description") or "").strip()[:2000],
        "source_url": web_link(data.get("source_url")),
        "source_kind": str(data.get("source_kind") or "manual")[:20],
        "author": str(data.get("author") or "").strip()[:120],
        "servings": _int_or_none(data.get("servings")),
        "yields_text": str(data.get("yields_text") or "").strip()[:80],
        "prep_minutes": prep,
        "cook_minutes": cook,
        "total_minutes": total,
        "ingredients": json.dumps(_clean_lines(data.get("ingredients"))),
        "steps": json.dumps(_clean_lines(data.get("steps"))),
        "nutrition": json.dumps(nutrition),
        "notes": str(data.get("notes") or "").strip()[:4000],
    }


def insert_recipe(user_id: int, data: dict, image: str | None = None) -> int:
    values = recipe_values(data)
    stamp = db.now()
    picked = data.get("diets_from") == "you"
    # a new import brings what the AI said as "diets"; a copy or an export says it apart
    said = data.get("diets_ai") if data.get("diets_from") else data.get("diets")
    video = file_name(data.get("video"))
    kind, how = data.get("category"), data.get("category_from")
    kind = kind if isinstance(kind, str) else ""
    if kind not in categories.NAMES or how not in ("you", "title", "guess"):
        kind, how = categories.work_out(values["title"], json.loads(values["ingredients"]), kind)
    with db.transaction():  # all of it, or nothing
        cursor = db.execute(
            "INSERT INTO recipes (id, owner_id, title, description, image, video, source_url, source_kind, author, servings, "
            "yields_text, prep_minutes, cook_minutes, total_minutes, ingredients, steps, nutrition, notes, category, category_from, diets, diets_from, diets_ai, diets_foods, created_at, updated_at) "
            f"VALUES ({db.next_id('recipes')}, :owner, :title, :description, :image, :video, :source_url, :source_kind, :author, :servings, :yields_text, "
            ":prep_minutes, :cook_minutes, :total_minutes, :ingredients, :steps, :nutrition, :notes, :category, :category_from, :diets, :diets_from, :diets_ai, :diets_foods, :stamp, :stamp)",
            {**values, "owner": user_id, "image": image, "video": video, "stamp": stamp,
             "category": kind, "category_from": how,
             "diets": json.dumps(diets.valid(data.get("diets")) if picked else []), "diets_from": "you" if picked else "",
             "diets_ai": None if said is None else json.dumps(diets.valid(said)),
             "diets_foods": foods if isinstance(foods := data.get("diets_foods"), str) else None},  # a copy keeps what its lines are
        )
        diets.refresh(int(cursor.lastrowid))
        cloud.queue("images", image, user_id)
        cloud.queue("videos", video, user_id)
    return int(cursor.lastrowid)


def update_recipe(recipe_id: int, data: dict) -> None:
    values = recipe_values(data)
    with db.transaction():  # all of it, or nothing
        before = db.one("SELECT title, ingredients FROM recipes WHERE id = ?", (recipe_id,)) or values
        db.execute(
            "UPDATE recipes SET title=:title, description=:description, source_url=:source_url, source_kind=:source_kind, "
            "author=:author, servings=:servings, yields_text=:yields_text, prep_minutes=:prep_minutes, cook_minutes=:cook_minutes, "
            "total_minutes=:total_minutes, ingredients=:ingredients, steps=:steps, nutrition=:nutrition, notes=:notes, "
            # nutrition worked out from the old ingredients or servings no longer fits
            "nutrition_estimate = CASE WHEN ingredients = :ingredients AND servings IS :servings THEN nutrition_estimate END, "
            "updated_at=:stamp WHERE id=:id",
            {**values, "stamp": db.now(), "id": recipe_id},
        )
        # a new title can make it another kind of dish, unless the person picked the category
        row = db.one("SELECT category_from FROM recipes WHERE id = ?", (recipe_id,))
        found = categories.from_title(values["title"])
        if row and row["category_from"] != "you" and found and values["title"] != before["title"]:
            db.execute("UPDATE recipes SET category = ?, category_from = 'title' WHERE id = ?", (found, recipe_id))
        diets.refresh(recipe_id, forget_ai=values["ingredients"] != before["ingredients"])


def delete_recipe(recipe_id: int) -> None:
    row = db.one("SELECT image, video FROM recipes WHERE id = ?", (recipe_id,))
    cooked = [r["photo"] for r in db.all_rows("SELECT photo FROM recipe_cooked WHERE recipe_id = ? AND photo IS NOT NULL", (recipe_id,))]
    db.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
    drop_images([row["image"] if row else None, *cooked])
    if row and row["video"]:
        # a copy saved by someone else from a shared folder keeps playing the same file
        if not db.one("SELECT 1 FROM recipes WHERE video = ?", (row["video"],)):
            videos.delete(row["video"])


def copy_recipe(row, user_id: int) -> int:
    data = dict(row)
    data["ingredients"] = _json(row["ingredients"], [])
    data["steps"] = _json(row["steps"], [])
    data["nutrition"] = _json(row["nutrition"], {})
    copied = insert_recipe(user_id, data, row["image"])
    db.execute("UPDATE recipes SET step_moments = ? WHERE id = ?", (row["step_moments"], copied))  # it keeps the same video
    return copied


def my_copy(row, user_id: int) -> int:
    """This person's own copy of someone's recipe: the one they saved before, or a new one."""
    if row["owner_id"] == user_id:
        return row["id"]
    link = web_link(row["source_url"])
    with db.transaction():  # two taps make one copy
        before = db.one("SELECT id FROM recipes WHERE owner_id = ? AND title = ? AND source_url = ?" + ("" if link else " AND ingredients = ?"),
                        (user_id, row["title"], link, *(() if link else (row["ingredients"],))))
        return before["id"] if before else copy_recipe(row, user_id)


# folders ------------------------------------------------------------------

def folder_role(folder_id: int, user_id: int) -> str | None:
    row = db.one("SELECT owner_id FROM folders WHERE id = ?", (folder_id,))
    if row is None:
        return None
    if row["owner_id"] == user_id:
        return "owner"
    if db.one("SELECT 1 FROM folder_members WHERE folder_id = ? AND user_id = ?", (folder_id, user_id)):
        return "member"
    return None


def require_folder(folder_id: int, user_id: int, owner_only: bool = False) -> str:
    role = folder_role(folder_id, user_id)
    if role is None:
        raise HTTPException(404, "That folder isn't one of yours.")
    if owner_only and role != "owner":
        raise HTTPException(403, "Only the folder's owner can do that.")
    return role


# grocery lists --------------------------------------------------------------

def list_role(list_id: int, user_id: int) -> str | None:
    row = db.one("SELECT owner_id FROM grocery_lists WHERE id = ?", (list_id,))
    if row is None:
        return None
    if row["owner_id"] == user_id:
        return "owner"
    if db.one("SELECT 1 FROM grocery_members WHERE list_id = ? AND user_id = ?", (list_id, user_id)):
        return "member"
    return None


def require_list(list_id: int, user_id: int, owner_only: bool = False) -> str:
    role = list_role(list_id, user_id)
    if role is None:
        raise HTTPException(404, "That list isn't one of yours.")
    if owner_only and role != "owner":
        raise HTTPException(403, "Only the list's owner can do that.")
    return role


def touch_list(list_id: int) -> None:
    # to the millisecond: a phone that has the list as it was a moment ago has to see that it changed again
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    db.execute("UPDATE grocery_lists SET updated_at = ? WHERE id = ?", (now, list_id))
