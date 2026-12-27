"""Recipes: list, view, write, edit, photos, sharing and cheaper swaps."""

from __future__ import annotations

import logging

import hashlib
import json
import secrets

from fastapi import APIRouter, Body, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .. import ai, ai_providers, auth, categories, cloud, db, diets, fridge, helper, images, moments, nutrition, pantry, quota, speech, store, translate, videos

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
        "quick": "CASE WHEN r.total_minutes IS NULL THEN 1 ELSE 0 END, r.total_minutes ASC",
    }.get(sort, "r.created_at DESC")
    rows = db.all_rows(f"SELECT r.* FROM recipes r WHERE {' AND '.join(where)} ORDER BY {order} LIMIT 2000", params)
    marks = store.marks(user["id"])
    return [store.recipe_summary(r, marks.get(r["id"])) for r in rows]


# the phone's own copy, for when there is no internet --------------------------------------------------------------

def _tag(row, mark: dict) -> str:
    """Changes whenever what the phone keeps of this recipe would."""
    parts = [row["updated_at"], row["image"], row["video"], row["nutrition_estimate"], row["step_moments"], row["share_token"], row["category"], row["diets"], sorted(mark.items(), key=str)]
    return hashlib.sha256(json.dumps(parts, default=str).encode()).hexdigest()[:16]


def _kept_rows(user_id: int):
    return db.all_rows(f"SELECT r.* FROM recipes r WHERE {store.visible_recipe_sql()} ORDER BY r.created_at DESC LIMIT 2000",
                       {"uid": user_id})


@router.get("/offline")
def offline_index(user=Depends(auth.current_user)):
    """Every recipe this person can open, with a tag that changes when it does: the phone asks only for those."""
    return {"recipes": [{"id": r["id"], "tag": _tag(r, store.my_marks(r["id"], user["id"]))} for r in _kept_rows(user["id"])]}


class OfflineWants(BaseModel):
    ids: list[int]


@router.post("/offline")
def offline_recipes(body: OfflineWants, user=Depends(auth.current_user)):
    wanted = set(body.ids[:100])
    return {"recipes": [{**store.recipe_full(r, user["id"]), "tag": _tag(r, store.my_marks(r["id"], user["id"]))}
                        for r in _kept_rows(user["id"]) if r["id"] in wanted]}


# what can I cook? --------------------------------------------------------------------------------------------------

class AtHome(BaseModel):
    have: list[str]


@router.post("/recipes/cookable")
def cookable(body: AtHome, user=Depends(auth.current_user)):
    """The recipes that use what's at home, fewest missing ingredients first."""
    if not fridge.split(body.have):
        raise HTTPException(400, "Type what you have at home first, like chicken, rice and onions.")
    marks = store.marks(user["id"])
    found = fridge.cookable(_kept_rows(user["id"]), body.have, pantry.of(user["id"]).has)
    return {"recipes": [
        {**store.recipe_summary(f["row"], marks.get(f["row"]["id"])), "have": f["have"], "total": f["total"],
         "missing": f["missing"], "missing_indexes": f["missing_indexes"]}
        for f in found[:100]
    ]}


@router.post("/recipes")
def create_recipe(data: dict = Body(...), user=Depends(auth.current_user)):
    data = {**data, "source_kind": data.get("source_kind") or "manual",
            "category_from": "you" if data.get("category") in categories.NAMES else "",
            "diets": None, "diets_from": "", "diets_ai": None}
    recipe_id = store.insert_recipe(user["id"], data)
    categories.start(user["id"])
    folder_id = data.get("folder_id")
    if folder_id and store.folder_role(int(folder_id), user["id"]):
        db.execute(
            "INSERT OR IGNORE INTO folder_recipes (folder_id, recipe_id, added_by, added_at) VALUES (?, ?, ?, ?)",
            (int(folder_id), recipe_id, user["id"], db.now()),
        )
    return store.recipe_full(db.one("SELECT * FROM recipes WHERE id = ?", (recipe_id,)), user["id"])


@router.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: int, user=Depends(auth.current_user)):
    return store.recipe_full(store.get_visible_recipe(recipe_id, user["id"]), user["id"])


@router.put("/recipes/{recipe_id}")
def edit_recipe(recipe_id: int, data: dict = Body(...), user=Depends(auth.current_user)):
    row = store.get_own_recipe(recipe_id, user["id"])
    merged = {key: row[key] for key in row.keys()}
    merged["ingredients"] = json.loads(row["ingredients"] or "[]")
    merged["steps"] = json.loads(row["steps"] or "[]")
    merged["nutrition"] = json.loads(row["nutrition"] or "{}")
    merged.update({k: v for k, v in data.items() if k in merged})
    if "total_minutes" not in data and ("prep_minutes" in data or "cook_minutes" in data):
        merged["total_minutes"] = None
    store.update_recipe(recipe_id, merged)
    categories.start(user["id"])
    return store.recipe_full(db.one("SELECT * FROM recipes WHERE id = ?", (recipe_id,)), user["id"])


@router.delete("/recipes/{recipe_id}")
def remove_recipe(recipe_id: int, user=Depends(auth.current_user)):
    store.get_own_recipe(recipe_id, user["id"])
    store.delete_recipe(recipe_id)
    return {"ok": True}


@router.post("/recipes/{recipe_id}/image")
async def upload_image(recipe_id: int, file: UploadFile = File(...), user=Depends(auth.current_user)):
    row = store.get_own_recipe(recipe_id, user["id"])
    data = await file.read()
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, "That photo is too big (25 MB at most).")
    name = await run_in_threadpool(images.save_bytes, data)
    if not name:
        raise HTTPException(400, "That file isn't a photo the app can read.")
    old = row["image"]
    db.execute("UPDATE recipes SET image = ?, updated_at = ? WHERE id = ?", (name, db.now(), recipe_id))
    if old and not db.one("SELECT 1 FROM recipes WHERE image = ?", (old,)):
        images.delete(old)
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


@router.delete("/recipes/{recipe_id}/image")
def remove_image(recipe_id: int, user=Depends(auth.current_user)):
    row = store.get_own_recipe(recipe_id, user["id"])
    db.execute("UPDATE recipes SET image = NULL, updated_at = ? WHERE id = ?", (db.now(), recipe_id))
    if row["image"] and not db.one("SELECT 1 FROM recipes WHERE image = ?", (row["image"],)):
        images.delete(row["image"])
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
    """Takes back the last "I cooked this"."""
    store.get_visible_recipe(recipe_id, user["id"])
    db.execute("DELETE FROM recipe_cooked WHERE id = (SELECT MAX(id) FROM recipe_cooked WHERE user_id = ? AND recipe_id = ?)",
               (user["id"], recipe_id))
    return store.my_marks(recipe_id, user["id"])


@router.get("/languages")
def languages(user=Depends(auth.current_user)):
    return {"languages": translate.LANGUAGES}


class Into(BaseModel):
    language: str


def _translate_for(user_id: int, row, language: str) -> dict:
    with ai_providers.acting_for(user_id):
        if not ai.configured():
            raise ai.AIUnavailable(ai_providers.missing_message())
        return translate.make(row, language)


@router.post("/recipes/{recipe_id}/translate")
async def translate_recipe(recipe_id: int, body: Into, user=Depends(auth.current_user)):
    """The recipe in another language: the kept translation, or a new one (one AI use)."""
    if body.language not in translate.LANGUAGES:
        raise HTTPException(400, "Dishstash can't translate into that language yet.")
    row = store.get_visible_recipe(recipe_id, user["id"])
    kept = translate.saved(row, body.language)
    if kept:
        return kept
    refusal = quota.ai_refusal(user["id"])
    if refusal:
        log.warning("Translating for %s refused: %s", user["display_name"], refusal)
        raise HTTPException(429, refusal)
    try:
        result = await run_in_threadpool(_translate_for, user["id"], row, body.language)
    except ai.AIUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except translate.Incomplete as exc:
        raise HTTPException(422, "The AI left some of the recipe out, so the translation wasn't kept. Try again.") from exc
    quota.count_ai(user["id"])
    return result


class Aloud(BaseModel):
    text: str
    language: str = "en"


_read_today: set[tuple[int, int, str]] = set()  # (person, recipe, day): one recipe read aloud is one AI use a day


def _say_for(user_id: int, text: str, language: str, about: str) -> bytes:
    with ai_providers.acting_for(user_id):
        return speech.say(text, language, about)


@router.post("/recipes/{recipe_id}/speech")
async def read_aloud(recipe_id: int, body: Aloud, user=Depends(auth.current_user)):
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
        counted = (user["id"], recipe_id, quota.today())
        if counted not in _read_today:
            refusal = quota.ai_refusal(user["id"])
            if refusal:
                raise HTTPException(429, refusal)
        try:
            sound = await run_in_threadpool(_say_for, user["id"], text, body.language, about)
        except ai.AIUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        if counted not in _read_today:
            _read_today.add(counted)
            quota.count_ai(user["id"])
    else:
        log.info("Step read aloud from the copy kept on the server (%s KB)\n%s", len(sound) // 1024, about)
    return Response(sound, media_type="audio/mpeg")


@router.post("/recipes/{recipe_id}/copy")
def copy(recipe_id: int, user=Depends(auth.current_user)):
    row = store.get_visible_recipe(recipe_id, user["id"])
    new_id = store.copy_recipe(row, user["id"])
    return {"id": new_id}


def share_url(request: Request, token: str) -> str:
    base = str(request.base_url).rstrip("/")
    proto = request.headers.get("x-forwarded-proto")
    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    if proto and host:
        base = f"{proto}://{host}"
    return f"{base}/s/{token}"


@router.post("/recipes/{recipe_id}/share")
def share(recipe_id: int, request: Request, user=Depends(auth.current_user)):
    row = store.get_visible_recipe(recipe_id, user["id"])
    token = row["share_token"]
    if not token:
        token = secrets.token_urlsafe(10)
        db.execute("UPDATE recipes SET share_token = ? WHERE id = ?", (token, recipe_id))
    return {"token": token, "url": share_url(request, token)}


@router.delete("/recipes/{recipe_id}/share")
def unshare(recipe_id: int, user=Depends(auth.current_user)):
    store.get_own_recipe(recipe_id, user["id"])
    db.execute("UPDATE recipes SET share_token = NULL WHERE id = ?", (recipe_id,))
    return {"ok": True}


def _cheaper_for(user_id: int, title: str, ingredients: list) -> list:
    with ai_providers.acting_for(user_id):
        return ai.cheaper_swaps(title, ingredients)


@router.post("/recipes/{recipe_id}/cheaper")
async def cheaper(recipe_id: int, user=Depends(auth.current_user)):
    row = store.get_visible_recipe(recipe_id, user["id"])
    ingredients = json.loads(row["ingredients"] or "[]")
    if not ingredients:
        raise HTTPException(400, "This recipe has no ingredients to look at.")
    refusal = quota.ai_refusal(user["id"])
    if refusal:
        log.warning("Make it cheaper for %s refused: %s", user["display_name"], refusal)
        raise HTTPException(429, refusal)
    try:
        swaps = await run_in_threadpool(_cheaper_for, user["id"], row["title"], ingredients)
        quota.count_ai(user["id"])
    except ai.AIUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"swaps": swaps}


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


@router.post("/recipes/{recipe_id}/nutrition")
def start_nutrition(recipe_id: int, user=Depends(auth.current_user)):
    """Start working out calories, protein, carbs and fat per serving; the app then asks for the status."""
    row = store.get_visible_recipe(recipe_id, user["id"])
    with ai_providers.acting_for(user["id"]):
        if not ai.configured():
            log.warning("Nutrition for %s: no AI. %s", user["display_name"], ai_providers.missing_message())
            raise HTTPException(503, ai_providers.missing_message())
    refusal = quota.ai_refusal(user["id"])
    if refusal:
        log.warning("Nutrition for %s refused: %s", user["display_name"], refusal)
        raise HTTPException(429, refusal)
    recipe = {
        "title": row["title"],
        "servings": row["servings"],
        "ingredients": json.loads(row["ingredients"] or "[]"),
    }
    if not recipe["ingredients"]:
        raise HTTPException(400, "This recipe has no ingredients to work out nutrition from.")
    # one estimate is one AI use; asking again while it is still working isn't another
    already = nutrition.status(recipe_id).get("status") == "working"
    started = nutrition.start(recipe_id, recipe, user["id"])
    if not already:
        quota.count_ai(user["id"])
    return started


@router.get("/recipes/{recipe_id}/nutrition")
def nutrition_status(recipe_id: int, user=Depends(auth.current_user)):
    row = store.get_visible_recipe(recipe_id, user["id"])
    state = nutrition.status(recipe_id)
    try:
        state["estimate"] = json.loads(row["nutrition_estimate"]) if row["nutrition_estimate"] else None
    except ValueError:
        state["estimate"] = None
    return state


@router.post("/recipes/{recipe_id}/moments")
def find_moments(recipe_id: int, user=Depends(auth.current_user)):
    """Start looking for each step in the recipe's video; the app then asks for the status."""
    row = store.get_visible_recipe(recipe_id, user["id"])
    if not row["video"] or not json.loads(row["steps"] or "[]"):
        raise HTTPException(400, "This recipe has no video or no steps.")
    with ai_providers.acting_for(user["id"]):
        if not ai.configured():
            raise HTTPException(503, ai_providers.missing_message())
    refusal = quota.ai_refusal(user["id"])
    if refusal:
        raise HTTPException(429, refusal)
    already = moments.status(recipe_id).get("status") == "working"
    started = moments.start(recipe_id, user["id"])
    if not already:
        quota.count_ai(user["id"])
    return {**started, "moments": moments.shown(row)}


@router.get("/recipes/{recipe_id}/moments")
def moments_status(recipe_id: int, user=Depends(auth.current_user)):
    row = store.get_visible_recipe(recipe_id, user["id"])
    return {**moments.status(recipe_id), "moments": moments.shown(row)}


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
async def ask(recipe_id: int, body: Question, user=Depends(auth.current_user)):
    """A question while cooking, answered with the recipe at hand."""
    row = store.get_visible_recipe(recipe_id, user["id"])
    question = " ".join(body.question.split())
    if not question:
        raise HTTPException(400, "Type a question first.")
    if len(question) > helper.MOST_QUESTION:
        raise HTTPException(400, "That's a long one. Ask it in a sentence or two.")
    refusal = quota.ai_refusal(user["id"])
    if refusal:
        raise HTTPException(429, refusal)
    ingredients = body.ingredients or [line["text"] for line in json.loads(row["ingredients"] or "[]")]
    steps = body.steps or [line["text"] for line in json.loads(row["steps"] or "[]")]
    try:
        answer = await run_in_threadpool(_answer_for, user["id"], row["title"], body, ingredients, steps, question)
    except ai.AIUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except helper.NoAnswer as exc:
        raise HTTPException(503, "The AI had no answer. Ask it another way.") from exc
    quota.count_ai(user["id"])
    log.info("Answered a question about recipe %s for %s (%s characters)", recipe_id, user["display_name"], len(answer))
    return {"answer": answer}
