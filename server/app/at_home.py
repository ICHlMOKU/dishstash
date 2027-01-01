"""The food somebody has at home, with the day it goes off when they gave one: for "What can I cook?" and the evening reminder."""

from __future__ import annotations

from datetime import date, timedelta

from . import db, fridge, pantry, store

MOST = 200
SOON = 3  # days


def _day(value) -> str | None:
    try:
        return date.fromisoformat(str(value)).isoformat() if value else None
    except ValueError:
        return None


def of(user_id: int) -> list[dict]:
    return [{"name": r["name"], "goes_off": r["goes_off"]} for r in
            db.all_rows("SELECT name, goes_off FROM home_food WHERE user_id = ? ORDER BY id", (user_id,))]


def put(user_id: int, food: list[dict]) -> list[dict]:
    """All of it at once, in the order it was typed. Said twice, the last one counts."""
    kept: dict[str, tuple[str, str | None]] = {}
    for item in food:
        name = " ".join(str(item.get("name") or "").split())[:60]
        if name:
            kept[name.lower()] = (name, _day(item.get("goes_off")))
    with db.transaction():
        db.execute("DELETE FROM home_food WHERE user_id = ?", (user_id,))
        for name, goes_off in list(kept.values())[:MOST]:
            db.execute("INSERT INTO home_food (user_id, name, goes_off) VALUES (?, ?, ?)", (user_id, name, goes_off))
    return of(user_id)


def soon(user_id: int, today: date) -> list[str]:
    """What has to be used in the next days, the first to go off first. What went off already is included: it's the most urgent."""
    until = (today + timedelta(days=SOON)).isoformat()
    return [r["name"] for r in db.all_rows("SELECT name FROM home_food WHERE user_id = ? AND goes_off <= ? ORDER BY goes_off, id", (user_id, until))]


def evenings(user_id: int, first: date, days: int) -> dict[str, tuple[list[str], str]]:
    """For each evening from [first]: the food that goes off the day after, and a recipe that uses it."""
    rows = db.all_rows("SELECT name, goes_off FROM home_food WHERE user_id = ? AND goes_off BETWEEN ? AND ? ORDER BY goes_off, id",
                       (user_id, (first + timedelta(days=1)).isoformat(), (first + timedelta(days=days)).isoformat()))
    if not rows:
        return {}
    by_day: dict[str, list[str]] = {}
    for row in rows:
        by_day.setdefault((date.fromisoformat(row["goes_off"]) - timedelta(days=1)).isoformat(), []).append(row["name"])
    have = [item["name"] for item in of(user_id)]
    recipes = db.all_rows(f"SELECT r.id, r.title, r.ingredients, r.nutrition_estimate FROM recipes r WHERE {store.visible_recipe_sql()}", {"uid": user_id})
    always = pantry.of(user_id).has
    found = {}
    for day, names in by_day.items():
        uses = {f["row"]["id"] for f in fridge.cookable(recipes, names, always)}
        fitting = fridge.cookable([r for r in recipes if r["id"] in uses], have, always) if uses else []
        found[day] = (names, fitting[0]["row"]["title"] if fitting else "")
    return found
