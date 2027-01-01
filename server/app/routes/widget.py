"""What the phone's Home Screen widget shows: tonight's dinner, and what's still on a grocery list."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends

from .. import auth, db, store
from .plan import _day

router = APIRouter(prefix="/api")

LINES = 30
log = logging.getLogger("dishstash.widget")
_shown: dict[int, str] = {}  # what each person's widget said last: a line in the log only when that changed


@router.get("/widget")
def widget(day: str, list_id: int = 0, user=Depends(auth.current_user)):
    day = _day(day)
    meals = db.all_rows(
        "SELECT p.slot, p.note, r.id, r.title, r.image, r.total_minutes FROM meal_plan p "
        f"LEFT JOIN recipes r ON r.id = p.recipe_id AND {store.visible_recipe_sql()} "
        "WHERE p.user_id = :uid AND p.day = :day AND p.slot = 'Dinner' AND (r.id IS NOT NULL OR p.recipe_id IS NULL) ORDER BY p.created_at, p.id",
        {"uid": user["id"], "day": day})
    # the list the phone had open last, or else the oldest one this person has
    lists = db.all_rows("SELECT l.id, l.name FROM grocery_lists l WHERE l.owner_id = :uid OR EXISTS "
                        "(SELECT 1 FROM grocery_members m WHERE m.list_id = l.id AND m.user_id = :uid) ORDER BY l.id = :wanted DESC, l.id LIMIT 1",
                        {"uid": user["id"], "wanted": list_id})
    groceries = None
    if lists:
        left = db.all_rows("SELECT name, amount FROM grocery_items WHERE list_id = ? AND checked = 0 ORDER BY id", (lists[0]["id"],))
        groceries = {"id": lists[0]["id"], "name": lists[0]["name"], "left": len(left),
                     "items": [{"name": item["name"], "amount": item["amount"]} for item in left[:LINES]]}
    says = (f"tonight {', '.join((meal['title'] or meal['note'])[:60] for meal in meals) or 'nothing planned'}; "
            + (f"{groceries['left']} things to buy on \"{groceries['name'][:60]}\"" if groceries else "no grocery list"))
    if _shown.get(user["id"]) != f"{day} {says}":
        _shown[user["id"]] = f"{day} {says}"
        log.info("The Home Screen widget of %s was brought up to date\n%s", user["display_name"], says)
    return {"day": day, "groceries": groceries, "dinner": [
        {"id": meal["id"], "title": meal["title"] or meal["note"], "image": store.image_url(meal["image"]), "total_minutes": meal["total_minutes"]} for meal in meals]}
