"""Recipes: list, view, write, edit, photos, sharing and cheaper swaps."""

from __future__ import annotations

import logging

import json
import secrets

from fastapi import APIRouter, Body, Depends, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from .. import ai, ai_providers, auth, cloud, db, images, nutrition, quota, store, videos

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
        "quick": "CASE WHEN r.total_minutes IS NULL THEN 1 ELSE 0 END, r.total_minutes ASC",
    }.get(sort, "r.created_at DESC")
    rows = db.all_rows(f"SELECT r.* FROM recipes r WHERE {' AND '.join(where)} ORDER BY {order} LIMIT 2000", params)
    return [store.recipe_summary(r) for r in rows]


@router.post("/recipes")
def create_recipe(data: dict = Body(...), user=Depends(auth.current_user)):
    data = {**data, "source_kind": data.get("source_kind") or "manual"}
    recipe_id = store.insert_recipe(user["id"], data)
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
