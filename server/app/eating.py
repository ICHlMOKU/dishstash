"""What a serving of a planned meal has in it, and the person's own target for a day."""

from __future__ import annotations

import json
import re

from . import db, nutrition

# what can be aimed at. kcal and carbs are at most, protein is at least
TARGETS = ("kcal", "protein", "carbs")
_WRITTEN = {"kcal": "calories", "protein": "protein", "carbs": "carbs", "fiber": "fibre", "fat": "fat"}
_NUMBER = re.compile(r"(\d[\d,.]*)\s*(kj|kilojoules?)?", re.I)


def _number(text) -> float | None:
    found = _NUMBER.search(str(text or ""))
    if not found:
        return None
    digits = found.group(1).strip(".,")
    digits = digits.replace(",", "") if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", digits) else digits.replace(",", ".")
    try:
        value = float(digits)
    except ValueError:
        return None
    return value / 4.184 if found.group(2) else value


def serving(row) -> dict | None:
    """Of one serving, from the estimate or else as the recipe's page wrote it. Carbs are without the fiber, as on a keto diet.
    None when nothing is known, or the estimate missed a big part of the recipe."""
    try:
        estimate = json.loads(row["nutrition_estimate"]) if row["nutrition_estimate"] else None
        written = json.loads(row["nutrition"] or "{}")
    except ValueError:
        return None
    if isinstance(estimate, dict) and isinstance(estimate.get("per_serving"), dict) and not nutrition.left_out(estimate):
        each = {name: _number(estimate["per_serving"].get(name)) for name in _WRITTEN}
    elif isinstance(written, dict):
        said = {str(name).strip().lower(): value for name, value in written.items()}
        each = {name: _number(said.get(word)) for name, word in _WRITTEN.items()}
    else:
        return None
    if each["kcal"] is None:
        return None
    carbs = None if each["carbs"] is None else max(0.0, each["carbs"] - (each["fiber"] or 0))
    return {"kcal": round(each["kcal"]), "protein": _rounded(each["protein"]), "carbs": _rounded(carbs), "fat": _rounded(each["fat"])}


def _rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 1)


def target(user_id: int) -> dict:
    row = db.one("SELECT value FROM user_settings WHERE user_id = ? AND key = 'app:day_target'", (user_id,))
    try:
        kept = json.loads(row["value"]) if row else {}
    except ValueError:
        kept = {}
    return {name: kept.get(name) if isinstance(kept.get(name), int) else None for name in TARGETS} if isinstance(kept, dict) else dict.fromkeys(TARGETS)


def set_target(user_id: int, wanted: dict) -> dict:
    kept = {name: wanted[name] for name in TARGETS if wanted.get(name)}
    db.execute("INSERT INTO user_settings (user_id, key, value) VALUES (?, 'app:day_target', ?) "
               "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value", (user_id, json.dumps(kept)))
    return target(user_id)
