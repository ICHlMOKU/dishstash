"""Weekly meal plan."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import auth, db, store
from .groceries import add_recipe_to_list

router = APIRouter(prefix="/api")

SLOTS = ["Breakfast", "Lunch", "Dinner", "Snack"]


class PlanBody(BaseModel):
    day: str
    slot: str
    recipe_id: int | None = None
    note: str = ""


class PlanMove(BaseModel):
    day: str | None = None
    slot: str | None = None


class PlanToList(BaseModel):
    start: str
    days: int = 7
    list_id: int


def _day(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise HTTPException(400, "That date isn't valid.") from exc


def _slot(value: str) -> str:
    for slot in SLOTS:
        if slot.lower() == (value or "").strip().lower():
            return slot
    raise HTTPException(400, "Pick breakfast, lunch, dinner or snack.")


@router.get("/plan")
def get_plan(start: str, days: int = 7, user=Depends(auth.current_user)):
    first = date.fromisoformat(_day(start))
    days = max(1, min(days, 31))
    last = first + timedelta(days=days - 1)
    rows = db.all_rows(
        "SELECT p.*, r.title, r.image, r.total_minutes, r.source_kind FROM meal_plan p "
        "LEFT JOIN recipes r ON r.id = p.recipe_id WHERE p.user_id = ? AND p.day BETWEEN ? AND ? ORDER BY p.day, p.created_at",
        (user["id"], first.isoformat(), last.isoformat()),
    )
    return {
        "slots": SLOTS,
        "start": first.isoformat(),
        "days": days,
        "entries": [
            {
                "id": r["id"],
                "day": r["day"],
                "slot": r["slot"],
                "note": r["note"],
                "recipe": {
                    "id": r["recipe_id"],
                    "title": r["title"],
                    "image": store.image_url(r["image"]),
                    "total_minutes": r["total_minutes"],
                    "source_kind": r["source_kind"],
                } if r["recipe_id"] else None,
            }
            for r in rows
        ],
    }


@router.post("/plan")
def add_entry(body: PlanBody, user=Depends(auth.current_user)):
    if body.recipe_id:
        store.get_visible_recipe(body.recipe_id, user["id"])
    elif not body.note.strip():
        raise HTTPException(400, "Pick a recipe or type a meal.")
    cursor = db.execute(
        "INSERT INTO meal_plan (user_id, day, slot, recipe_id, note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user["id"], _day(body.day), _slot(body.slot), body.recipe_id, body.note.strip()[:200], db.now()),
    )
    return {"id": cursor.lastrowid}


@router.put("/plan/{entry_id}")
def move_entry(entry_id: int, body: PlanMove, user=Depends(auth.current_user)):
    row = db.one("SELECT * FROM meal_plan WHERE id = ? AND user_id = ?", (entry_id, user["id"]))
    if row is None:
        raise HTTPException(404, "That meal isn't in your plan.")
    day = _day(body.day) if body.day else row["day"]
    slot = _slot(body.slot) if body.slot else row["slot"]
    db.execute("UPDATE meal_plan SET day = ?, slot = ? WHERE id = ?", (day, slot, entry_id))
    return {"ok": True}


@router.delete("/plan/{entry_id}")
def delete_entry(entry_id: int, user=Depends(auth.current_user)):
    db.execute("DELETE FROM meal_plan WHERE id = ? AND user_id = ?", (entry_id, user["id"]))
    return {"ok": True}


@router.post("/plan/to-list")
def plan_to_list(body: PlanToList, user=Depends(auth.current_user)):
    store.require_list(body.list_id, user["id"])
    first = date.fromisoformat(_day(body.start))
    last = first + timedelta(days=max(1, min(body.days, 31)) - 1)
    rows = db.all_rows(
        "SELECT recipe_id FROM meal_plan WHERE user_id = ? AND day BETWEEN ? AND ? AND recipe_id IS NOT NULL",
        (user["id"], first.isoformat(), last.isoformat()),
    )
    recipes = 0
    items = 0
    for r in rows:
        try:
            recipe = store.get_visible_recipe(r["recipe_id"], user["id"])
        except HTTPException:
            continue
        items += add_recipe_to_list(body.list_id, user["id"], recipe, 1.0, None)
        recipes += 1
    if recipes == 0:
        raise HTTPException(400, "There are no recipes planned for those days.")
    return {"recipes": recipes, "items": items}
