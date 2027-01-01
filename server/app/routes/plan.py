"""Weekly meal plan."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import activity, ahead, eating, ai, ai_providers, auth, db, diets, quota, store, weekplan
from .groceries import add_recipe_to_list

router = APIRouter(prefix="/api")

SLOTS = ["Breakfast", "Lunch", "Dinner", "Snack"]
NOT_SHARED = "A recipe that isn't shared with you any more"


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
        "SELECT p.*, r.id AS shown, r.title, r.image, r.total_minutes, r.source_kind, r.ingredients, r.steps, r.nutrition, r.nutrition_estimate FROM meal_plan p "
        f"LEFT JOIN recipes r ON r.id = p.recipe_id AND {store.visible_recipe_sql()} "
        "WHERE p.user_id = :uid AND p.day BETWEEN :first AND :last ORDER BY p.day, p.created_at",
        {"uid": user["id"], "first": first.isoformat(), "last": last.isoformat()},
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
                "note": r["note"] if r["shown"] or not r["recipe_id"] else NOT_SHARED,
                "ahead": ahead.of(r) if r["shown"] else [],  # what to do the evening before
                "recipe": {
                    "id": r["recipe_id"],
                    "title": r["title"],
                    "image": store.image_url(r["image"]),
                    "total_minutes": r["total_minutes"],
                    "source_kind": r["source_kind"],
                    "serving": eating.serving(r),  # what one serving has in it, when that's known
                } if r["shown"] else None,
            }
            for r in rows
        ],
        "target": eating.target(user["id"]),
    }


class Target(BaseModel):
    """What this person wants to eat in a day; nothing for what they don't count."""
    kcal: int | None = Field(None, ge=500, le=10000)
    protein: int | None = Field(None, ge=1, le=1000)
    carbs: int | None = Field(None, ge=1, le=2000)


@router.put("/me/target")
def set_target(body: Target, user=Depends(auth.current_user)):
    was, now = eating.target(user["id"]), eating.set_target(user["id"], body.model_dump())
    for name, what in (("kcal", "calories"), ("protein", "protein, g"), ("carbs", "carbs, g")):
        activity.tell_change(what, was[name], now[name], private=True)
    return now


@router.get("/plan/evenings")
def plan_evenings(start: str, days: int = 14, user=Depends(auth.current_user)):
    """The evenings from [start] on which something has to be done for the next day's meals, for the phone to remind of."""
    return {"evenings": ahead.evenings(user["id"], date.fromisoformat(_day(start)), max(1, min(days, 31)))}


@router.post("/plan")
def add_entry(body: PlanBody, user=Depends(auth.current_user)):
    if body.recipe_id:
        store.get_visible_recipe(body.recipe_id, user["id"])
    elif not body.note.strip():
        raise HTTPException(400, "Pick a recipe or type a meal.")
    cursor = db.execute(
        f"INSERT INTO meal_plan (id, user_id, day, slot, recipe_id, note, created_at) VALUES ({db.next_id('meal_plan')}, ?, ?, ?, ?, ?, ?)",
        (user["id"], _day(body.day), _slot(body.slot), body.recipe_id or None, body.note.strip()[:200], db.now()),
    )
    activity.tell(f"{_meal(body.recipe_id, body.note)} for {_slot(body.slot).lower()} on {_day(body.day)}")
    return {"id": cursor.lastrowid}


def _meal(recipe_id: int | None, note: str) -> str:
    row = db.one("SELECT title FROM recipes WHERE id = ?", (recipe_id,)) if recipe_id else None
    return f"\"{(row['title'] if row else note.strip() or 'a recipe')[:80]}\""


class Shown(BaseModel):
    day: str
    recipe_id: int


class IdeasBody(BaseModel):
    days: list[str] = Field(min_length=1, max_length=14)
    slots: list[str] = Field(["Dinner"], min_length=1, max_length=4)
    diets: list[str] = []
    max_minutes: int = Field(0, ge=0, le=1440)
    wish: str = Field("", max_length=400)
    # one other idea for one meal: what else is on the screen, and what was already turned down
    others: list[Shown] = Field([], max_length=60)
    avoid: list[int] = Field([], max_length=300)
    quick: bool = False


def _ideas_for(user_id: int, body: IdeasBody, meals, with_ai: bool) -> dict:
    rows = db.all_rows(f"SELECT r.* FROM recipes r WHERE {store.visible_recipe_sql()}", {"uid": user_id})
    marks = store.marks(user_id)
    with ai_providers.acting_for(user_id):
        found = weekplan.ideas(user_id, meals, diets.valid(body.diets), body.max_minutes, " ".join(body.wish.split()),
                               [(_day(o.day), o.recipe_id) for o in body.others], set(body.avoid), with_ai and ai.configured(), rows, marks, strict=body.quick)
    return {"by_ai": found["by_ai"], "notes": found["notes"], "ideas": [
        {"day": m["day"], "slot": m["slot"], "why": m["why"], "recipe": store.recipe_summary(m["dish"].row, marks.get(m["dish"].id)) if m["dish"] else None}
        for m in found["meals"]]}


@router.post("/plan/ideas")
def plan_ideas(body: IdeasBody, user=Depends(auth.current_user)):
    """Meals for the open places of a week, from this person's own recipes. Nothing is planned yet."""
    meals = [(day, slot) for day in sorted({_day(d) for d in body.days}) for slot in SLOTS if slot in {_slot(s) for s in body.slots}]
    day = quota.today()
    refusal = None if body.quick else quota.take_ai(user["id"], day, "week")
    found = None
    try:
        found = _ideas_for(user["id"], body, meals, not body.quick and refusal is None)
    finally:
        if not body.quick and refusal is None and not (found and found["by_ai"]):
            quota.give_back_ai(user["id"], day, "week")
    if refusal and not body.quick:
        found["notes"].append(f"Planned without AI. {refusal}")
    activity.tell(" · ".join(part for part in (
        f"{len(meals)} meals", f"diets {diets.words(body.diets)}" if diets.valid(body.diets) else "", f"{body.max_minutes} minutes at most" if body.max_minutes else "",
        f"wish: {' '.join(body.wish.split())[:200]}" if body.wish.strip() else "", "picked by the AI" if found["by_ai"] else "picked without AI") if part))
    activity.tell("\n".join(f"{idea['day']} {idea['slot'].lower()}: {idea['recipe']['title'][:80] if idea['recipe'] else 'nothing that fits'}" for idea in found["ideas"]))
    return found


class ManyBody(BaseModel):
    meals: list[PlanBody] = Field(min_length=1, max_length=60)


@router.post("/plan/many")
def add_many(body: ManyBody, user=Depends(auth.current_user)):
    """The whole week at once: every meal, or none when one of them can't be planned."""
    rows = []
    for meal in body.meals:
        if not meal.recipe_id:
            raise HTTPException(400, "Pick a recipe for every meal.")
        store.get_visible_recipe(meal.recipe_id, user["id"])
        rows.append((user["id"], _day(meal.day), _slot(meal.slot), meal.recipe_id, "", db.now()))
    with db.transaction():
        ids = [db.execute(f"INSERT INTO meal_plan (id, user_id, day, slot, recipe_id, note, created_at) VALUES ({db.next_id('meal_plan')}, ?, ?, ?, ?, ?, ?)", row).lastrowid for row in rows]
    activity.tell("\n".join(f"{day} {slot.lower()}: {_meal(recipe_id, '')}" for _, day, slot, recipe_id, *_ in rows))
    return {"ids": ids}


@router.put("/plan/{entry_id}")
def move_entry(entry_id: int, body: PlanMove, user=Depends(auth.current_user)):
    row = db.one("SELECT * FROM meal_plan WHERE id = ? AND user_id = ?", (entry_id, user["id"]))
    if row is None:
        raise HTTPException(404, "That meal isn't in your plan.")
    day = _day(body.day) if body.day else row["day"]
    slot = _slot(body.slot) if body.slot else row["slot"]
    db.execute("UPDATE meal_plan SET day = ?, slot = ? WHERE id = ?", (day, slot, entry_id))
    activity.tell_change(_meal(row["recipe_id"], row["note"]), f"{row['slot'].lower()} on {row['day']}", f"{slot.lower()} on {day}")
    return {"ok": True}


@router.delete("/plan/{entry_id}")
def delete_entry(entry_id: int, user=Depends(auth.current_user)):
    row = db.one("SELECT * FROM meal_plan WHERE id = ? AND user_id = ?", (entry_id, user["id"]))
    db.execute("DELETE FROM meal_plan WHERE id = ? AND user_id = ?", (entry_id, user["id"]))
    if row:
        activity.tell(f"{_meal(row['recipe_id'], row['note'])}, {row['slot'].lower()} on {row['day']}")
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
    at_home: list[str] = []
    with db.transaction():  # the whole week at once
        for r in rows:
            try:
                recipe = store.get_visible_recipe(r["recipe_id"], user["id"])
            except HTTPException:
                continue
            added, always = add_recipe_to_list(body.list_id, user["id"], recipe, 1.0, None)
            items += added
            at_home += [name for name in always if name not in at_home]
            recipes += 1
    if recipes == 0:
        raise HTTPException(400, "There are no recipes planned for those days.")
    activity.tell(f"{items} items from {recipes} recipes, {first} to {last}" + (f"; always at home: {', '.join(at_home)[:300]}" if at_home else ""))
    return {"recipes": recipes, "items": items, "at_home": at_home}
