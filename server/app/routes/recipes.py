"""Recipes: list, view, write, edit, photos, sharing and cheaper swaps."""

from __future__ import annotations

import logging

import hashlib
import json
import re
import secrets
import threading
from contextlib import contextmanager

from fastapi import APIRouter, Body, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field

from .. import activity, at_home, ai, ai_providers, auth, categories, cloud, db, diets, fridge, helper, images, logbook, logins, moments, nutrition, pantry, quota, speech, store, subtitles, translate, videos
from ..importers import ImportFailed, pipeline
from .share import public_base

router = APIRouter(prefix="/api")
log = logging.getLogger("dishstash.recipes")


@router.get("/recipes")
def list_recipes(q: str = "", sort: str = "new", scope: str = "mine", user=Depends(auth.current_user)):
    params: dict = {"uid": user["id"]}
    where = ["r.owner_id = :uid"] if scope == "mine" else [store.visible_recipe_sql()]
    if q.strip():
        terms = [t for t in q.strip().split() if t][:6]
        for i, term in enumerate(terms):
            key = f"q{i}"
            params[key] = f"%{term}%"
            where.append(f"(r.title LIKE :{key} OR r.ingredients LIKE :{key} OR r.description LIKE :{key} OR r.author LIKE :{key})")
    order = {
        "new": "r.created_at DESC",
        "old": "r.created_at ASC",
        "az": "r.title COLLATE NOCASE ASC",
        "cooked": "(SELECT COUNT(*) FROM recipe_cooked c WHERE c.recipe_id = r.id AND c.user_id = :uid) DESC, r.created_at DESC",
        "stars": "COALESCE((SELECT AVG(c.stars) FROM recipe_cooked c WHERE c.recipe_id = r.id AND c.user_id = :uid), 0) DESC, r.created_at DESC",
        "quick": "CASE WHEN r.total_minutes IS NULL THEN 1 ELSE 0 END, r.total_minutes ASC",
    }.get(sort, "r.created_at DESC")
    rows = db.all_rows(f"SELECT {store.SUMMARY} FROM recipes r WHERE {' AND '.join(where)} ORDER BY {order}", params)
    marks = store.marks(user["id"])
    return [store.recipe_summary(r, marks.get(r["id"])) for r in rows]


# the phone's own copy, for when there is no internet --------------------------------------------------------------

def _tag(row, mark: dict) -> str:
    """Changes whenever what the phone keeps of this recipe would."""
    # all of it, not only the time it was changed: that is to the second, and two changes can be in one
    parts = [dict(row), sorted(mark.items(), key=str)]
    return hashlib.sha256(json.dumps(parts, default=str).encode()).hexdigest()[:16]


def _kept_rows(user_id: int, only: list[int] | None = None):
    picked = "" if only is None else f"r.id IN ({','.join(str(int(i)) for i in only)}) AND "
    return db.all_rows(f"SELECT r.* FROM recipes r WHERE {picked}{store.visible_recipe_sql()} ORDER BY r.created_at DESC", {"uid": user_id})


@router.get("/offline")
def offline_index(user=Depends(auth.current_user)):
    """Every recipe this person can open, with a tag that changes when it does: the phone asks only for those."""
    marks = store.all_my_marks(user["id"])
    return {"recipes": [{"id": r["id"], "tag": _tag(r, marks.get(r["id"], store.NO_MARKS))} for r in _kept_rows(user["id"])]}


class OfflineWants(BaseModel):
    ids: list[int]


@router.post("/offline")
def offline_recipes(body: OfflineWants, user=Depends(auth.current_user)):
    marks = store.all_my_marks(user["id"])
    return {"recipes": [{**store.recipe_full(r, user["id"]), "tag": _tag(r, marks.get(r["id"], store.NO_MARKS))}
                        for r in _kept_rows(user["id"], body.ids[:100])]}


# what can I cook? --------------------------------------------------------------------------------------------------

class AtHome(BaseModel):
    have: list[str]
    soon: list[str] = []  # of these, what has to be used first


class Food(BaseModel):
    name: str
    goes_off: str | None = None  # a day, or nothing


class HomeFood(BaseModel):
    food: list[Food]


@router.get("/me/food")
def my_food(user=Depends(auth.current_user)):
    return {"food": at_home.of(user["id"])}


@router.put("/me/food")
def save_my_food(body: HomeFood, user=Depends(auth.current_user)):
    was = at_home.of(user["id"])
    now = at_home.put(user["id"], [item.model_dump() for item in body.food[:at_home.MOST]])
    activity.tell_list("at home", *([f"{food['name']}{' (goes off ' + food['goes_off'] + ')' if food['goes_off'] else ''}" for food in foods] for foods in (was, now)))
    return {"food": now}


@router.post("/recipes/cookable")
def cookable(body: AtHome, user=Depends(auth.current_user)):
    """The recipes that use what's at home, fewest missing ingredients first."""
    if not fridge.split(body.have):
        raise HTTPException(400, "Type what you have at home first, like chicken, rice and onions.")
    marks = store.marks(user["id"])
    rows, always = _kept_rows(user["id"]), pantry.of(user["id"]).has
    found = fridge.cookable(rows, body.have, always)
    # what goes off comes first: the recipes that use the most of it, then as always the fewest missing
    uses: dict[int, list[str]] = {}
    for food in fridge.split(body.soon):
        for f in fridge.cookable([f["row"] for f in found], [food], always):
            uses.setdefault(f["row"]["id"], []).append(food)
    found.sort(key=lambda f: -len(uses.get(f["row"]["id"], [])))
    activity.tell(f"has {', '.join(fridge.split(body.have))[:300]}" + (f"; to use up first: {', '.join(fridge.split(body.soon))[:200]}" if body.soon else ""))
    activity.tell(f"{len(found)} recipes found" + (": " + ", ".join(f'"{f["row"]["title"][:50]}" ({f["have"]} of {f["total"]})' for f in found[:5]) if found else ""))
    return {"recipes": [
        {**store.recipe_summary(f["row"], marks.get(f["row"]["id"])), "have": f["have"], "total": f["total"],
         "missing": f["missing"], "missing_indexes": f["missing_indexes"], "uses_soon": uses.get(f["row"]["id"], [])}
        for f in found[:100]
    ]}


def _checked(data: dict) -> dict:
    """What a recipe is written with, in the shapes it is kept in: a mistake is said, and nothing is lost by it."""
    for key in ("ingredients", "steps"):
        lines = data.get(key)
        if lines is not None and not (isinstance(lines, list) and all(isinstance(line, (str, dict)) for line in lines)):
            raise HTTPException(400, f"The {key} should be a list of lines.")
    for key in ("title", "description", "source_url", "source_kind", "author", "yields_text", "notes"):
        if isinstance(data.get(key), (list, dict, bool)):
            raise HTTPException(400, f"The {key.replace('_', ' ')} should be text.")
    if data.get("nutrition") is not None and not isinstance(data["nutrition"], dict):
        raise HTTPException(400, "The nutrition should be names and values.")
    return store.storable(data)


@router.post("/recipes")
def create_recipe(data: dict = Body(...), user=Depends(auth.current_user)):
    kind, folder_id = data.get("category"), data.get("folder_id")
    # looked at before anything is saved: a refused request must leave nothing behind
    if folder_id is not None and (isinstance(folder_id, bool) or not re.fullmatch(r"[0-9]{0,18}", str(folder_id))):
        raise HTTPException(400, "That folder isn't one of yours.")
    data = _checked(data)
    # its photo and video are this server's own files, which only an upload or an import adds
    data = {**{key: value for key, value in data.items() if key not in ("video", "image")}, "source_kind": data.get("source_kind") or "manual",
            "category_from": "you" if isinstance(kind, str) and kind in categories.NAMES else "",
            "diets": None, "diets_from": "", "diets_ai": None, "diets_foods": None}
    recipe_id = store.insert_recipe(user["id"], data)
    row = db.one("SELECT title, ingredients, steps FROM recipes WHERE id = ?", (recipe_id,))
    log.info("%s wrote a new recipe: \"%s\" (recipe %s)\n%s ingredients · %s steps", user["display_name"], row["title"], recipe_id,
             len(json.loads(row["ingredients"] or "[]")), len(json.loads(row["steps"] or "[]")))
    categories.start(user["id"])
    if folder_id and store.folder_role(int(folder_id), user["id"]):
        db.execute(
            "INSERT OR IGNORE INTO folder_recipes (folder_id, recipe_id, added_by, added_at) VALUES (?, ?, ?, ?)",
            (int(folder_id), recipe_id, user["id"], db.now()),
        )
    return store.recipe_full(db.one("SELECT * FROM recipes WHERE id = ?", (recipe_id,)), user["id"])


@router.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: int, user=Depends(auth.current_user)):
    return store.recipe_full(store.get_visible_recipe(recipe_id, user["id"]), user["id"])


def _tell_edit(before, after) -> None:
    for name in ("title", "description", "author", "servings", "prep_minutes", "cook_minutes", "total_minutes", "notes"):
        activity.tell_change(name.replace("_", " "), before[name], after[name])
    for name in ("ingredients", "steps"):
        activity.tell_list(name, *([str(line.get("text") or "") if isinstance(line, dict) else str(line) for line in lines]
                                   for lines in (json.loads(row[name] or "[]") for row in (before, after))))


@router.put("/recipes/{recipe_id}")
def edit_recipe(recipe_id: int, data: dict = Body(...), user=Depends(auth.current_user)):
    row = store.get_own_recipe(recipe_id, user["id"])
    merged = {key: row[key] for key in row.keys()}
    merged["ingredients"] = json.loads(row["ingredients"] or "[]")
    merged["steps"] = json.loads(row["steps"] or "[]")
    merged["nutrition"] = json.loads(row["nutrition"] or "{}")
    merged.update({k: v for k, v in _checked(data).items() if k in merged})
    if "total_minutes" not in data and ("prep_minutes" in data or "cook_minutes" in data):
        merged["total_minutes"] = None
    store.update_recipe(recipe_id, merged)
    _tell_edit(row, db.one("SELECT * FROM recipes WHERE id = ?", (recipe_id,)) or row)
    categories.start(user["id"])
    return store.recipe_full(db.one("SELECT * FROM recipes WHERE id = ?", (recipe_id,)), user["id"])


class Sent(BaseModel):
    text: str


@router.post("/recipes/{recipe_id}/fill")
def fill_recipe(recipe_id: int, body: Sent, user=Depends(auth.current_user)):
    """Puts a pasted recipe (or the link to one) into this recipe, such as the one a creator sends to who comments. Its video, photo,
    link, folders, stars and notes stay."""
    store.get_own_recipe(recipe_id, user["id"])
    text = body.text.strip()[:30000]
    if not text:
        raise HTTPException(400, "Paste the recipe, or the link to it, first.")
    with logbook.task(f"save-{secrets.token_hex(8)}"), ai_providers.acting_for(user["id"]), logins.acting_for(user["id"]):
        return _fill(recipe_id, lambda: pipeline.import_sent(text), user, f"the recipe {user['display_name']} pasted into", logbook.quoted(text))


@router.post("/recipes/{recipe_id}/fill/photos")
def fill_from_photos(recipe_id: int, files: list[UploadFile] = File(...), user=Depends(auth.current_user)):
    """The same from screenshots, for a message that can't be copied."""
    store.get_own_recipe(recipe_id, user["id"])
    photos = []
    for upload in files[:6]:
        data = upload.file.read(PHOTO_LIMIT + 1)
        if len(data) > PHOTO_LIMIT:
            raise HTTPException(413, "One of the photos is too big (25 MB at most).")
        if data:
            photos.append(data)
    if not photos:
        raise HTTPException(400, "Pick a screenshot of the recipe first.")
    with logbook.task(f"save-{secrets.token_hex(8)}"), ai_providers.acting_for(user["id"]), logins.acting_for(user["id"]):
        return _fill(recipe_id, lambda: pipeline.import_photos(photos), user,
                     f"the {len(photos)} screenshot{'s' if len(photos) > 1 else ''} {user['display_name']} put into", "")


PHOTO_LIMIT = 25 * 1024 * 1024


def _fill(recipe_id: int, read, user, what: str, shown: str) -> dict:
    title, used = db.one("SELECT title FROM recipes WHERE id = ?", (recipe_id,))["title"], False
    log.info("Reading %s \"%s\" (recipe %s)\n%s", what, title, recipe_id, shown)
    quota.begin_import(user["id"])
    try:
        found = store.storable(read())
        videos.delete(found.get("video"))  # the recipe has its own
        row = store.get_own_recipe(recipe_id, user["id"])  # it can have been changed or deleted meanwhile
        merged = {key: row[key] for key in row.keys()}
        merged["nutrition"] = json.loads(row["nutrition"] or "{}")
        for name in ("ingredients", "steps"):
            merged[name] = found.get(name) or json.loads(row[name] or "[]")
        for name in ("servings", "yields_text", "prep_minutes", "cook_minutes", "total_minutes"):
            merged[name] = found.get(name) or row[name]
        merged["description"] = row["description"] or found.get("description") or ""
        # a name that was only made up waits for the real one; "Hey, here it is!" above a list read without an AI isn't one
        if pipeline.MADE_UP.match(row["title"]) and found.get("title", "Untitled recipe") != "Untitled recipe" and (quota.ai_was_used() or found.get("source_kind") == "web"):
            merged["title"] = found["title"]
        kept = pipeline.WAITING.sub("", row["notes"] or "").strip()
        merged["notes"] = "\n".join(part for part in (kept, found.get("notes") if (found.get("notes") or "") not in kept else "") if part)
        store.update_recipe(recipe_id, merged)
        now = db.one("SELECT * FROM recipes WHERE id = ?", (recipe_id,))
        _tell_edit(row, now)
        used = quota.ai_was_used()
        if now["video"] and merged["steps"] and ai.configured() and quota.ai_ok():
            moments.start(recipe_id, user["id"], *(() if used else (quota.refund(),)))
            used = True
        log.info("Used %s \"%s\" (recipe %s)\nR%s\n%s ingredients · %s steps", what, now["title"], recipe_id,
                 quota.how_read()[1:], len(merged["ingredients"]), len(merged["steps"]), extra={"result": "saved"})
    except ImportFailed as exc:
        log.warning("Couldn't read %s \"%s\" (recipe %s)\n%s", what, title, recipe_id, exc, extra={"result": "failed"})
        raise HTTPException(422, str(exc)) from exc
    finally:
        quota.end_import(used)
    categories.start(user["id"])
    return store.recipe_full(now, user["id"])


@router.delete("/recipes/{recipe_id}")
def remove_recipe(recipe_id: int, user=Depends(auth.current_user)):
    store.get_own_recipe(recipe_id, user["id"])
    store.delete_recipe(recipe_id)
    return {"ok": True}


def _photo(file: UploadFile) -> str:
    data = file.file.read()
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, "That photo is too big (25 MB at most).")
    name = images.save_bytes(data)
    if not name:
        raise HTTPException(400, "That file isn't a photo the app can read.")
    return name


@router.post("/recipes/{recipe_id}/image")
def upload_image(recipe_id: int, file: UploadFile = File(...), user=Depends(auth.current_user)):
    row = store.get_own_recipe(recipe_id, user["id"])
    name = _photo(file)
    old = row["image"]
    db.execute("UPDATE recipes SET image = ?, updated_at = ? WHERE id = ?", (name, db.now(), recipe_id))
    store.drop_images([old])
    cloud.queue("images", name, row["owner_id"])
    return {"image": store.image_url(name)}


@router.delete("/recipes/{recipe_id}/video")
def remove_video(recipe_id: int, user=Depends(auth.current_user)):
    """Free up space: the recipe stays, its saved video goes (from the server or the cloud)."""
    row = store.get_own_recipe(recipe_id, user["id"])
    db.execute("UPDATE recipes SET video = NULL, updated_at = ? WHERE id = ?", (db.now(), recipe_id))
    if row["video"] and not db.one("SELECT 1 FROM recipes WHERE video = ?", (row["video"],)):
        videos.delete(row["video"])
    return {"ok": True}


class Played(BaseModel):
    """How it went on somebody's screen, in seconds."""
    played: float = Field(0, ge=0, le=100_000)  # of the video
    took: float = Field(0, ge=0, le=100_000)  # by the clock, without the pauses and the waits
    waits: int = Field(0, ge=0, le=10_000)
    waited: float = Field(0, ge=0, le=100_000)
    began: float = Field(0, ge=0, le=100_000)  # from opening it until there was a picture
    pictures: int = Field(0, ge=0)  # that should have been shown, and that weren't; a browser knows, a phone doesn't
    skipped: int = Field(0, ge=0)
    problem: str = Field("", max_length=500)


@router.post("/recipes/{recipe_id}/video/played")
def video_played(recipe_id: int, body: Played, request: Request, user=Depends(auth.current_user)):
    """After somebody watched a recipe's video: how it went, for the log. The answer says what kind of video it is."""
    row = store.get_visible_recipe(recipe_id, user["id"])
    it = videos.facts(row["video"]) if row["video"] else {}
    about = videos.in_words(it)
    videos.log_played(user["display_name"], row, body.model_dump(), it, auth.device_name(request))
    return {"video": about}


@router.delete("/recipes/{recipe_id}/image")
def remove_image(recipe_id: int, user=Depends(auth.current_user)):
    row = store.get_own_recipe(recipe_id, user["id"])
    db.execute("UPDATE recipes SET image = NULL, updated_at = ? WHERE id = ?", (db.now(), recipe_id))
    store.drop_images([row["image"]])
    return {"ok": True}


class Kind(BaseModel):
    category: str  # empty: worked out again


@router.put("/recipes/{recipe_id}/category")
def set_category(recipe_id: int, body: Kind, user=Depends(auth.current_user)):
    """The kind of dish the person says it is, which nothing changes afterwards; empty gives it back to the server."""
    row = store.get_own_recipe(recipe_id, user["id"])
    kind, how = body.category, "you"
    if not kind:
        kind, how = categories.work_out(row["title"], json.loads(row["ingredients"] or "[]"))
    if kind not in categories.NAMES:
        raise HTTPException(400, "Dishstash doesn't have that category.")
    db.execute("UPDATE recipes SET category = ?, category_from = ? WHERE id = ?", (kind, how, recipe_id))
    diets.refresh(recipe_id)
    log.info("%s put recipe %s \"%s\" in %s (it was in %s)", user["display_name"], recipe_id, row["title"],
             categories.NAMES[kind], categories.NAMES.get(row["category"], "none"))
    return {"category": kind, "category_from": how}


class Fits(BaseModel):
    diets: list[str] | None  # none: worked out again


@router.put("/recipes/{recipe_id}/diets")
def set_diets(recipe_id: int, body: Fits, user=Depends(auth.current_user)):
    """The diets the person says it fits, which nothing changes afterwards; none gives it back to the server."""
    row = store.get_own_recipe(recipe_id, user["id"])
    picked = body.diets is not None
    if picked and set(body.diets) - set(diets.NAMES):
        raise HTTPException(400, "Dishstash doesn't have that diet.")
    db.execute("UPDATE recipes SET diets = ?, diets_from = ? WHERE id = ?",
               (json.dumps(diets.valid(body.diets) if picked else []), "you" if picked else "", recipe_id))
    diets.refresh(recipe_id)
    now = db.one("SELECT diets, diets_from FROM recipes WHERE id = ?", (recipe_id,))
    log.info("%s %s recipe %s \"%s\": %s\nit was: %s", user["display_name"], "picked the diets of" if picked else "let the server pick the diets of",
             recipe_id, row["title"], diets.words(now["diets"]) or "none", diets.words(row["diets"]) or "none")
    return {"diets": diets.valid(now["diets"]), "diets_from": now["diets_from"]}


class Mark(BaseModel):
    favourite: bool | None = None
    note: str | None = None


@router.put("/recipes/{recipe_id}/mark")
def mark(recipe_id: int, body: Mark, user=Depends(auth.current_user)):
    """A favourite, and this person's own note. Nobody else sees either."""
    store.get_visible_recipe(recipe_id, user["id"])
    db.execute("INSERT OR IGNORE INTO recipe_marks (user_id, recipe_id) VALUES (?, ?)", (user["id"], recipe_id))
    before = db.one("SELECT favourite, note FROM recipe_marks WHERE user_id = ? AND recipe_id = ?", (user["id"], recipe_id))
    if before and body.favourite is not None:
        activity.tell_change("favourite", bool(before["favourite"]), body.favourite)
    if before and body.note is not None:
        activity.tell_change("note", before["note"], body.note.strip()[:4000], private=True)
    if body.favourite is not None:
        db.execute("UPDATE recipe_marks SET favourite = ? WHERE user_id = ? AND recipe_id = ?",
                   (int(body.favourite), user["id"], recipe_id))
    if body.note is not None:
        db.execute("UPDATE recipe_marks SET note = ? WHERE user_id = ? AND recipe_id = ?",
                   (body.note.strip()[:4000], user["id"], recipe_id))
    return store.my_marks(recipe_id, user["id"])


@router.post("/recipes/{recipe_id}/cooked")
def cooked(recipe_id: int, user=Depends(auth.current_user)):
    store.get_visible_recipe(recipe_id, user["id"])
    db.execute("INSERT INTO recipe_cooked (user_id, recipe_id, cooked_at) VALUES (?, ?, ?)", (user["id"], recipe_id, db.now()))
    return store.my_marks(recipe_id, user["id"])


@router.delete("/recipes/{recipe_id}/cooked")
def not_cooked(recipe_id: int, user=Depends(auth.current_user)):
    """Takes back the last "I cooked this", with its stars and photo."""
    store.get_visible_recipe(recipe_id, user["id"])
    last = db.one("SELECT id, photo FROM recipe_cooked WHERE user_id = ? AND recipe_id = ? ORDER BY id DESC LIMIT 1", (user["id"], recipe_id))
    if last:
        db.execute("DELETE FROM recipe_cooked WHERE id = ?", (last["id"],))
        store.drop_images([last["photo"]])
    return store.my_marks(recipe_id, user["id"])


def _my_cook(recipe_id: int, cook_id: int, user_id: int):
    store.get_visible_recipe(recipe_id, user_id)
    row = db.one("SELECT id, photo, stars FROM recipe_cooked WHERE id = ? AND user_id = ? AND recipe_id = ?", (cook_id, user_id, recipe_id))
    if row is None:
        raise HTTPException(404, "That time isn't there any more.")
    return row


class Stars(BaseModel):
    stars: int | None = Field(None, ge=1, le=5)


@router.put("/recipes/{recipe_id}/cooked/{cook_id}")
def rate_cook(recipe_id: int, cook_id: int, body: Stars, user=Depends(auth.current_user)):
    """How it turned out that time: one to five stars, or none. Only this person sees them."""
    before = _my_cook(recipe_id, cook_id, user["id"])
    activity.tell_change("stars", before["stars"], body.stars, private=True)
    db.execute("UPDATE recipe_cooked SET stars = ? WHERE id = ?", (body.stars, cook_id))
    return store.my_marks(recipe_id, user["id"])


@router.delete("/recipes/{recipe_id}/cooked/{cook_id}")
def forget_cook(recipe_id: int, cook_id: int, user=Depends(auth.current_user)):
    row = _my_cook(recipe_id, cook_id, user["id"])
    db.execute("DELETE FROM recipe_cooked WHERE id = ?", (cook_id,))
    store.drop_images([row["photo"]])
    return store.my_marks(recipe_id, user["id"])


@router.post("/recipes/{recipe_id}/cooked/{cook_id}/image")
def photo_of_cook(recipe_id: int, cook_id: int, file: UploadFile = File(...), user=Depends(auth.current_user)):
    """A photo of how it turned out that time. Only this person sees it."""
    row = _my_cook(recipe_id, cook_id, user["id"])
    name = _photo(file)
    if db.execute("UPDATE recipe_cooked SET photo = ? WHERE id = ?", (name, cook_id)).rowcount == 0:  # deleted while it was sent
        images.delete(name)
        raise HTTPException(404, "That time isn't there any more.")
    store.drop_images([row["photo"]])
    cloud.queue("images", name, user["id"])
    return store.my_marks(recipe_id, user["id"])


@router.delete("/recipes/{recipe_id}/cooked/{cook_id}/image")
def no_photo_of_cook(recipe_id: int, cook_id: int, user=Depends(auth.current_user)):
    row = _my_cook(recipe_id, cook_id, user["id"])
    db.execute("UPDATE recipe_cooked SET photo = NULL WHERE id = ?", (cook_id,))
    store.drop_images([row["photo"]])
    return store.my_marks(recipe_id, user["id"])


@router.get("/languages")
def languages(user=Depends(auth.current_user)):
    return {"languages": translate.LANGUAGES}


@contextmanager
def _one_ai_use(user: dict, what: str, kind: str):
    """Counts one AI use (of this [kind], see usage.py), and gives it back when the work inside fails. 429 when today's limit is used up. For work that
    goes on in the background it gives the way to give it back."""
    day = quota.today()
    refusal = quota.take_ai(user["id"], day, kind)
    if refusal:
        log.warning("%s for %s refused: %s", what, user["display_name"], refusal)
        raise HTTPException(429, refusal)
    try:
        yield lambda: quota.give_back_ai(user["id"], day, kind)
    except BaseException:
        quota.give_back_ai(user["id"], day, kind)
        raise


class Into(BaseModel):
    language: str


def _translate_for(user, row, language: str) -> dict:
    user_id = user["id"]
    with ai_providers.acting_for(user_id):
        if not ai.configured():
            raise ai.AIUnavailable(ai_providers.missing_message())
        return translate.make(row, language, keep=row["owner_id"] == user_id or not ai_providers.own_keys(), who=user["display_name"])


@router.post("/recipes/{recipe_id}/translate")
def translate_recipe(recipe_id: int, body: Into, user=Depends(auth.current_user)):
    """The recipe in another language: the kept translation, or a new one (one AI use)."""
    if body.language not in translate.LANGUAGES:
        raise HTTPException(400, "Dishstash can't translate into that language yet.")
    row = store.get_visible_recipe(recipe_id, user["id"])
    kept = translate.saved(row, body.language)
    if kept:
        return kept
    with _one_ai_use(user, "Translating", "translate"):
        try:
            return _translate_for(user, row, body.language)
        except ai.AIUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except translate.Incomplete as exc:
            raise HTTPException(422, "The AI left some of the recipe out, so the translation wasn't kept. Try again.") from exc


class Aloud(BaseModel):
    text: str
    language: str = "en"


class _Reading:
    """One recipe read aloud to one person on one day. It is one AI use, with room for the recipe's steps in other amounts,
    in another language, and the answers to questions; what is read past that many characters is one more."""

    def __init__(self, day: str):
        self.day, self.left, self.uses, self.asked, self.heard = day, 0, 0, 0, False


_reading: dict[tuple[int, int], _Reading] = {}  # (person, recipe)
_reading_lock = threading.Lock()
db.on_replaced(_reading.clear)


def _reading_room(row) -> int:
    return max(12000, 4 * len(row["steps"] or "") + 4 * len(row["ingredients"] or ""))


def _pay_for_reading(user_id: int, row, text: str) -> tuple[str | None, _Reading]:
    """Takes [text] off what this person may still have read of this recipe today. Why not, when the AI limit is used up."""
    today, key = quota.today(), (user_id, row["id"])
    with _reading_lock:
        for old in [k for k, reading in _reading.items() if reading.day != today]:
            del _reading[old]
        reading = _reading.get(key) or _Reading(today)
        if reading.left < len(text):
            refusal = quota.take_ai(user_id, today, "aloud")
            if refusal:
                return refusal, reading
            reading.uses += 1
            reading.left += _reading_room(row)
        reading.left -= len(text)
        reading.asked += 1
        _reading[key] = reading
    return None, reading


def _was_read(user_id: int, row, text: str, reading: _Reading, heard: bool) -> None:
    """The AI answered, or it didn't: then those characters can be asked for again, and when it never said a word of this
    recipe today, it wasn't an AI use either."""
    with _reading_lock:
        reading.asked -= 1
        reading.heard = reading.heard or heard
        if not heard:
            reading.left += len(text)
        if reading.heard or reading.asked:
            return
        for _ in range(reading.uses):
            quota.give_back_ai(user_id, reading.day, "aloud")
        reading.uses = reading.left = 0
        if _reading.get((user_id, row["id"])) is reading:
            del _reading[(user_id, row["id"])]


def _say_for(user_id: int, text: str, language: str, about: str) -> bytes:
    with ai_providers.acting_for(user_id):
        return speech.say(text, language, about)


@router.post("/recipes/{recipe_id}/speech")
def read_aloud(recipe_id: int, body: Aloud, user=Depends(auth.current_user)):
    """A step in a natural voice, as an MP3. 503 when no AI with a voice is on: the phone then uses its own."""
    row = store.get_visible_recipe(recipe_id, user["id"])
    about = f"for {user['display_name']}, recipe {recipe_id} \"{row['title']}\", in {body.language}"
    text = " ".join(body.text.split())
    if not text or len(text) > speech.MAX_TEXT:
        raise HTTPException(400, "There's nothing to read, or too much at once.")
    with ai_providers.acting_for(user["id"]):
        sound = speech.kept(text, body.language)
        if sound is None and not speech.available():
            raise HTTPException(503, "No AI with a voice is switched on. ChatGPT and Google Gemini have one.")
    if sound is None:
        refusal, reading = _pay_for_reading(user["id"], row, text)
        if refusal:
            raise HTTPException(429, refusal)
        try:
            sound = _say_for(user["id"], text, body.language, about)
        except ai.AIUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        finally:
            _was_read(user["id"], row, text, reading, sound is not None)
    else:
        log.info("Step read aloud from the copy kept on the server (%s KB)\n%s", len(sound) // 1024, about)
    return Response(sound, media_type="audio/mpeg")


@router.post("/recipes/{recipe_id}/copy")
def copy(recipe_id: int, user=Depends(auth.current_user)):
    row = store.get_visible_recipe(recipe_id, user["id"])
    new_id = store.copy_recipe(row, user["id"])
    return {"id": new_id}


@router.post("/recipes/{recipe_id}/share")
def share(recipe_id: int, request: Request, user=Depends(auth.current_user)):
    """A link anyone can open. Only the owner makes one, as only they can turn it off; the others can pass on theirs."""
    row = store.get_visible_recipe(recipe_id, user["id"])
    token = row["share_token"]
    if not token:
        if row["owner_id"] != user["id"]:
            raise HTTPException(403, "Only the person who saved this recipe can make a link to it. Save a copy, and share that.")
        token = secrets.token_urlsafe(10)
        db.execute("UPDATE recipes SET share_token = ? WHERE id = ?", (token, recipe_id))
    return {"token": token, "url": f"{public_base(request)}/s/{token}"}


@router.delete("/recipes/{recipe_id}/share")
def unshare(recipe_id: int, user=Depends(auth.current_user)):
    store.get_own_recipe(recipe_id, user["id"])
    db.execute("UPDATE recipes SET share_token = NULL WHERE id = ?", (recipe_id,))
    return {"ok": True}


def _cheaper_for(user_id: int, title: str, ingredients: list) -> list:
    with ai_providers.acting_for(user_id):
        return ai.cheaper_swaps(title, ingredients)


@router.post("/recipes/{recipe_id}/cheaper")
def cheaper(recipe_id: int, user=Depends(auth.current_user)):
    row = store.get_visible_recipe(recipe_id, user["id"])
    ingredients = json.loads(row["ingredients"] or "[]")
    if not ingredients:
        raise HTTPException(400, "This recipe has no ingredients to look at.")
    with _one_ai_use(user, "Make it cheaper", "cheaper"):
        try:
            return {"swaps": _cheaper_for(user["id"], row["title"], ingredients)}
        except ai.AIUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc


class Swap(BaseModel):
    index: int
    replacement: str
    original: str = ""


class ApplySwaps(BaseModel):
    swaps: list[Swap]


@router.post("/recipes/{recipe_id}/cheaper/apply")
def apply_cheaper(recipe_id: int, body: ApplySwaps, user=Depends(auth.current_user)):
    row = store.get_own_recipe(recipe_id, user["id"])
    ingredients = json.loads(row["ingredients"] or "[]")
    changed = []
    for swap in body.swaps:
        if 0 <= swap.index < len(ingredients) and swap.replacement.strip():
            before = ingredients[swap.index]["text"]
            ingredients[swap.index]["text"] = swap.replacement.strip()[:500]
            changed.append(f"{before} → {swap.replacement.strip()}")
    if not changed:
        raise HTTPException(400, "Pick at least one swap.")
    notes = row["notes"] or ""
    addition = "Cheaper swaps:\n" + "\n".join(changed)
    notes = f"{notes}\n\n{addition}".strip()
    db.execute(
        "UPDATE recipes SET ingredients = ?, notes = ?, nutrition_estimate = NULL, updated_at = ? WHERE id = ?",
        (json.dumps(ingredients), notes[:4000], db.now(), recipe_id),
    )
    diets.refresh(recipe_id, forget_ai=True)
    categories.start(user["id"])
    return store.recipe_full(db.one("SELECT * FROM recipes WHERE id = ?", (recipe_id,)), user["id"])


def _asked(user: dict, row, refusal: str) -> tuple[str, str]:
    """Who asks and with whose AI, which the work then has to go by. Someone else's recipe and this person's own AI is refused:
    what that says isn't kept with the recipe for everybody."""
    asked = ai_providers.asked_by(user["id"])
    if row["owner_id"] != user["id"] and asked[1] == "own":
        raise HTTPException(403, refusal)
    return asked


@router.post("/recipes/{recipe_id}/nutrition")
def start_nutrition(recipe_id: int, user=Depends(auth.current_user)):
    """Start working out calories, protein, carbs and fat per serving; the app then asks for the status."""
    row = store.get_visible_recipe(recipe_id, user["id"])
    if row["nutrition_estimate"] and row["owner_id"] != user["id"]:  # the first time is for everyone; again is the owner's choice
        raise HTTPException(403, "Only the person who saved this recipe can work its nutrition out again.")
    asked = _asked(user, row, "This is someone else's recipe. Save a copy to work this out with your own AI.")
    with ai_providers.acting_for(user["id"]):
        if not ai.configured():
            log.warning("Nutrition for %s: no AI. %s", user["display_name"], ai_providers.missing_message())
            raise HTTPException(503, ai_providers.missing_message())
    recipe = {
        "title": row["title"],
        "servings": row["servings"],
        "ingredients": json.loads(row["ingredients"] or "[]"),
    }
    if not recipe["ingredients"]:
        raise HTTPException(400, "This recipe has no ingredients to work out nutrition from.")
    # one estimate is one AI use; asking again while it is still working isn't another
    if nutrition.status(recipe_id, row["uid"]).get("status") == "working":
        return nutrition.status(recipe_id, row["uid"])
    with _one_ai_use(user, "Nutrition", "nutrition") as refund:
        return nutrition.start(recipe_id, recipe, user["id"], refund, asked, row["uid"])


@router.get("/recipes/{recipe_id}/nutrition")
def nutrition_status(recipe_id: int, user=Depends(auth.current_user)):
    row = store.get_visible_recipe(recipe_id, user["id"])
    state = nutrition.status(recipe_id, row["uid"])
    state["estimate"] = store._json(row["nutrition_estimate"], None)
    return state


@router.post("/recipes/{recipe_id}/moments")
def find_moments(recipe_id: int, user=Depends(auth.current_user)):
    """Start looking for each step in the recipe's video; the app then asks for the status."""
    row = store.get_visible_recipe(recipe_id, user["id"])
    if not row["video"] or not json.loads(row["steps"] or "[]"):
        raise HTTPException(400, "This recipe has no video or no steps.")
    if row["owner_id"] != user["id"] and moments.shown(row):
        raise HTTPException(403, "Only the person who saved this recipe can look through its video again.")
    asked = _asked(user, row, "This is someone else's recipe. Save a copy to look through its video with your own AI.")
    with ai_providers.acting_for(user["id"]):
        if not ai.configured():
            raise HTTPException(503, ai_providers.missing_message())
    if moments.status(recipe_id, row["uid"]).get("status") == "working":
        return {**moments.status(recipe_id, row["uid"]), "moments": moments.shown(row)}
    with _one_ai_use(user, "Finding the steps in a video", "moments") as refund:
        return {**moments.start(recipe_id, user["id"], refund, asked, row["uid"]), "moments": moments.shown(row)}


@router.get("/recipes/{recipe_id}/moments")
def moments_status(recipe_id: int, user=Depends(auth.current_user)):
    row = store.get_visible_recipe(recipe_id, user["id"])
    return {**moments.status(recipe_id, row["uid"]), "moments": moments.shown(row)}


def _with_video(recipe_id: int, user: dict, language: str):
    if language != subtitles.SPOKEN and language not in translate.LANGUAGES:
        raise HTTPException(400, "Dishstash can't make subtitles in that language yet.")
    return store.get_visible_recipe(recipe_id, user["id"])


@router.post("/recipes/{recipe_id}/subtitles")
def make_subtitles(recipe_id: int, body: Into, user=Depends(auth.current_user)):
    """Start making subtitles for the recipe's video, as spoken or in another language (one AI use); the player then asks for
    the state. Subtitles that are there already come at once."""
    row = _with_video(recipe_id, user, body.language)
    if not row["video"]:
        raise HTTPException(400, "This recipe has no video.")
    now = subtitles.state(row["video"], body.language, user["id"])
    if now["status"] in ("working", "done") or now["message"] == subtitles.SILENT:
        return now
    if body.language in (subtitles.SPOKEN, now["spoken_in"]):
        subtitles.start(row, body.language, user["id"])
    else:
        with ai_providers.acting_for(user["id"]):
            if not ai.configured():
                raise HTTPException(503, ai_providers.missing_message())
        with _one_ai_use(user, "Making subtitles", "subtitles") as refund:
            subtitles.start(row, body.language, user["id"], refund=refund)
    return subtitles.state(row["video"], body.language, user["id"])


@router.get("/recipes/{recipe_id}/subtitles")
def subtitles_state(recipe_id: int, language: str = subtitles.SPOKEN, user=Depends(auth.current_user)):
    row = _with_video(recipe_id, user, language)
    return subtitles.state(row["video"] or "", language, user["id"])


class Asked(BaseModel):
    question: str = Field(max_length=2000)
    answer: str = Field(max_length=4000)


class Question(BaseModel):
    question: str = Field(max_length=2000)
    step: int | None = None  # from 0
    # what is on the screen: the amounts for the servings and units picked, or a translation
    ingredients: list[str] = Field([], max_length=300)
    steps: list[str] = Field([], max_length=300)
    servings: str = Field("", max_length=80)
    before: list[Asked] = Field([], max_length=20)


def _answer_for(user_id: int, title: str, body: Question, ingredients: list[str], steps: list[str], question: str) -> str:
    with ai_providers.acting_for(user_id):
        return helper.ask(title, " ".join(body.servings.split()), ingredients, steps, body.step, [(b.question, b.answer) for b in body.before], question)


@router.post("/recipes/{recipe_id}/ask")
def ask(recipe_id: int, body: Question, user=Depends(auth.current_user)):
    """A question while cooking, answered with the recipe at hand."""
    row = store.get_visible_recipe(recipe_id, user["id"])
    question = " ".join(body.question.split())
    if not question:
        raise HTTPException(400, "Type a question first.")
    if len(question) > helper.MOST_QUESTION:
        raise HTTPException(400, "That's a long one. Ask it in a sentence or two.")
    ingredients = body.ingredients or [line["text"] for line in json.loads(row["ingredients"] or "[]")]
    steps = body.steps or [line["text"] for line in json.loads(row["steps"] or "[]")]
    with _one_ai_use(user, "A question", "question"):
        try:
            answer = _answer_for(user["id"], row["title"], body, ingredients, steps, question)
        except ai.AIUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except helper.NoAnswer as exc:
            raise HTTPException(503, "The AI had no answer. Ask it another way.") from exc
    log.info("Answered a question about recipe %s for %s (%s characters)", recipe_id, user["display_name"], len(answer))
    return {"answer": answer}
