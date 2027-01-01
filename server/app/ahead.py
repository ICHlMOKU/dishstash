"""What has to be done the evening before a planned meal: soak, marinate overnight, take out of the freezer.

Found by rules in the recipe's own words, so it costs no AI and a reminder never says something the recipe doesn't.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta

from . import at_home, db, store
from .ingredients import to_grocery

_NIGHT = re.compile(
    r"\bover ?-?night\b|\b(?:night|evening|day) (?:before|ahead)\b|\bprevious (?:night|day)\b|über ?nacht|\bam (?:vortag|vorabend)\b|"
    r"\btoute (?:la|une) nuit\b|\bune nuit\b|\bla veille\b|\btoda la noche\b|\bla noche (?:anterior|antes)\b|\bel d[ií]a (?:anterior|antes)\b|"
    r"\btutta la notte\b|\bper una notte\b|\bla sera prima\b|\bdurante a noite\b|\bna v[eé]spera\b|\bbir gece\b|\bgece boyunca\b|\been nacht\b|"
    r"شب قبل|از شب|یک شب|یه شب|طول شب|روز قبل", re.I)
_WAITS = re.compile(
    r"\bmarinad|\bmarinat|\bsoak|\bchill|\brefrigerat|\bfridge\b|\brest\b|\bprov(?:e|ing)\b|\bproof|\brise\b|\bbrine|\bcure\b|\bferment|\bthaw|\bdefrost|"
    r"\bset\b|\bfreez|\bdrain|\bstrain|\binfuse|\bsteep|خیس|استراحت|یخچال|فریزر|مزه ?دار|بخواب|ور بیا", re.I)
_LONG = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:(?:-|–|—|to|or|تا)\s*\d+(?:[.,]\d+)?\s*)?-?\s*(hours?|hrs?|h|days?|ساعت|روز)\b", re.I)
# about what's left over, not about getting ready
_AFTER = re.compile(r"\bleft ?overs?\b|\bkeeps?\b|\bstore[sd]?\b|\bwill last\b|\breheat", re.I)
_KEEPING = re.compile(r"\bup to (?:\d+|\w+) (?:days|weeks|months)\b", re.I)  # "chill for up to 3 days", but "marinate for up to 2 days" is getting ready
_SOAKS = re.compile(r"\bmarin|\bsoak|\bbrine|\bcure\b|خیس", re.I)
_FROZEN = re.compile(r"\bfrozen\b|یخ ?زده|منجمد", re.I)
_THAW = re.compile(r"chicken|beef|lamb|pork|veal|turkey|duck|mince|meat|steak|fish|salmon|cod|tuna|prawn|shrimp|squid|seafood|sausage|pastry|phyllo|filo|dough|"
                   r"مرغ|گوشت|ماهی|میگو|خمیر", re.I)
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
# cooked straight from the freezer
_AS_FROZEN = re.compile(r"\b(?:no need to|don'?t|do not|without) (?:thaw|defrost)|\bfrom frozen\b|\bstill frozen\b", re.I)
_THAWS = re.compile(r"\bthaw|\bdefrost", re.I)
LONG_HOURS = 4  # shorter than this is done on the day itself


def _early(sentence: str) -> bool:
    if _AFTER.search(sentence) or (_KEEPING.search(sentence) and not _SOAKS.search(sentence)):
        return False
    if _NIGHT.search(sentence):
        return True
    if not _WAITS.search(sentence):
        return False
    for amount, unit in _LONG.findall(sentence.translate(_DIGITS)):
        hours = float(amount.replace(",", ".")) * (24 if unit.lower().startswith(("day", "روز")) else 1)
        if hours >= LONG_HOURS:
            return True
    return False


def _short(text: str, most: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def tasks(ingredients: list[dict], steps: list[dict]) -> list[str]:
    """What to do the evening before, in the recipe's own words; empty for most recipes."""
    found: list[str] = []
    said = [sentence for line in steps for sentence in re.split(r"(?<=[.!?؟。])\s+|\n+", line.get("text", ""))]
    as_frozen = any(_AS_FROZEN.search(s) for s in said) and not any(_THAWS.search(s) and not _AS_FROZEN.search(s) for s in said)
    for line in ingredients:
        text = line.get("text", "")
        if _FROZEN.search(text) and _THAW.search(text) and not as_frozen and not _AS_FROZEN.search(text):
            name = to_grocery(text).name or text
            found.append(f"Take out of the freezer: {_short(name, 60)}")
        elif _NIGHT.search(text) and not _AFTER.search(text):
            found.append(_short(text))
    for line in steps:
        for sentence in re.split(r"(?<=[.!?؟。])\s+|\n+", line.get("text", "")):
            if _early(sentence) and _short(sentence) not in found:
                found.append(_short(sentence))
    return found[:4]


def of(row) -> list[str]:
    try:
        return tasks(json.loads(row["ingredients"] or "[]"), json.loads(row["steps"] or "[]"))
    except (ValueError, AttributeError):
        return []


def evenings(user_id: int, first: date, days: int) -> list[dict]:
    """For each evening from [first] on which something has to be done for the next day's meals: what a reminder says."""
    rows = db.all_rows(
        f"SELECT p.day AS plan_day, r.title, r.ingredients, r.steps FROM meal_plan p JOIN recipes r ON r.id = p.recipe_id "
        f"WHERE p.user_id = :uid AND p.day BETWEEN :first AND :last AND {store.visible_recipe_sql()} ORDER BY p.day, p.id",
        {"uid": user_id, "first": (first + timedelta(days=1)).isoformat(), "last": (first + timedelta(days=days)).isoformat()})
    by_day: dict[str, dict[str, list[str]]] = {}
    for row in rows:
        todo = of(row)
        if todo:
            by_day.setdefault(row["plan_day"], {})[row["title"]] = todo
    going = at_home.evenings(user_id, first, days)
    evenings_of = {(date.fromisoformat(day) - timedelta(days=1)).isoformat(): meals for day, meals in by_day.items()}
    out = []
    for evening in sorted({*evenings_of, *going}):
        meals, names = evenings_of.get(evening, {}), list(evenings_of.get(evening, {}))
        title = f"Tonight, for tomorrow: {names[0]}" if len(names) == 1 else "Tonight, for tomorrow's meals"
        lines = [line for todo in meals.values() for line in todo] if len(names) == 1 else [f"{name}: {' '.join(todo)}" for name, todo in meals.items()]
        if evening in going:
            foods, dish = going[evening]
            use = f"{_and(foods)} {'goes' if len(foods) == 1 else 'go'} off tomorrow." + (f" {_short(dish, 80)} uses {'it' if len(foods) == 1 else 'them' if len(foods) == 2 else 'some of it'}." if dish else "")
            title = title if meals else "Use it before it goes off"
            lines.append(use[:1].upper() + use[1:])
        out.append({"day": evening, "title": title, "body": "\n".join(lines)[:600]})
    return out


def _and(names: list[str]) -> str:
    shown = names if len(names) <= 4 else [*names[:3], f"{len(names) - 3} more"]
    return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} and {shown[-1]}"
