"""Works out a recipe's calories, protein, carbs and fat per serving.

The AI never guesses the numbers. It does two things it is good at:
1. turns each ingredient line (in any language) into an English food name and its weight in grams;
2. picks, for each one, the matching food from a short list found in the USDA food table.
The nutrients then come from USDA FoodData Central (SR Legacy, public domain), per 100 g, times the grams.
"""

from __future__ import annotations

import gzip
import json
import logging
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from . import ai, ai_providers, db, diets, logbook

log = logging.getLogger("dishstash.nutrition")

FOODS_PATH = Path(os.environ.get("DISHSTASH_FOODS") or Path(__file__).resolve().parent.parent / "data" / "foods.json.gz")
SOURCE = "USDA FoodData Central (SR Legacy)"
NUTRIENTS = ("kcal", "protein", "fat", "carbs", "fiber", "sugar", "sodium")
DAILY_KCAL = 2000

WEIGH_SCHEMA = {
    "type": "object",
    "properties": {
        "servings": {"type": "integer"},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "number": {"type": "integer"},
                    "food": {"type": "string"},
                    "grams": {"type": "number"},
                },
                "required": ["number", "food", "grams"],
            },
        },
    },
    "required": ["servings", "items"],
}

PICK_SCHEMA = {
    "type": "object",
    "properties": {
        "picks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"number": {"type": "integer"}, "choice": {"type": "integer"}},
                "required": ["number", "choice"],
            },
        }
    },
    "required": ["picks"],
}
ai_providers.purpose(WEIGH_SCHEMA, "weighing the ingredients for nutrition")
ai_providers.purpose(PICK_SCHEMA, "matching the ingredients to the food table")

WEIGH_PROMPT = """Here are the ingredients of the recipe "{title}"{servings_line}, numbered. They may be in any language.
For every numbered line give:
- food: the plain English name of the food as a nutrition database would list it, with "raw" or "cooked" when it
  matters, e.g. "chicken breast raw", "onion raw", "plain flour", "olive oil", "greek yogurt plain", "parsley fresh";
- grams: the weight in grams of the amount in the line. Estimate household measures (a cup of flour is about 125 g,
  a tablespoon of oil about 14 g, a medium onion about 150 g). Use a small amount for "to taste" or "a pinch"
  (about 1 g), and 0 for water or when the line is not a food.
Also give servings: how many servings the recipe makes{servings_hint}.

Ingredients:
{lines}
"""

PICK_PROMPT = """For each numbered food below, pick the database entry that is the same food in the same state
(raw or cooked, fresh or dried). Of a herb, a spice or a seasoning mix that isn't listed itself, the one most like it will do. Answer
with the entry's number as choice, or 0 when none of them is that food.

{blocks}
"""


NEAREST_PROMPT = """These foods are a big part of a recipe, and the exact food isn't in the database. For each one pick the
entry that is nearest to it for calories, protein and fat: another cut of the same meat with about as much fat, another
kind of the same cheese, bread or vegetable. Answer with the entry's number as choice, or 0 when nothing listed is
like it.

{blocks}
"""
HEAVY = 0.15  # a food that is this much of the recipe's weight can't just be left out


@dataclass
class Food:
    fdc_id: int
    description: str
    per_100g: dict[str, float]
    words: frozenset[str]


_foods: list[Food] | None = None
_index: dict[str, list[int]] = {}
_lock = threading.Lock()


def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("oes", "ches", "shes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _words(text: str) -> list[str]:
    return [_stem(w) for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 1]


def foods() -> list[Food]:
    global _foods
    with _lock:
        if _foods is None:
            if not FOODS_PATH.exists():
                raise ai.AIUnavailable("The food table is missing from this server. Update the server image.")
            with gzip.open(FOODS_PATH, "rt", encoding="utf-8") as handle:
                rows = json.load(handle)
            loaded = []
            index: dict[str, list[int]] = {}
            for row in rows:
                food = Food(int(row[0]), row[1], dict(zip(NUTRIENTS, (float(v or 0) for v in row[2:9]))), frozenset(_words(row[1])))
                for word in food.words:
                    index.setdefault(word, []).append(len(loaded))
                loaded.append(food)
            _index.clear()
            _index.update(index)
            _foods = loaded
            log.info("Loaded %s foods from %s", len(loaded), FOODS_PATH.name)
        return _foods


# what people call it, and what the table does
_ALSO = [(re.compile(pattern, re.I), words) for pattern, words in (
    (r"\b(?:bread ?crumbs?|panko)\b", "bread crumbs dry grated plain"),
    (r"\bmayo\b", "mayonnaise salad dressing regular"),
    (r"\b(?:beef|bone) (?:stock|broth|bouillon)\b", "soup beef broth canned ready to serve"),
    (r"\bchicken (?:stock|broth|bouillon)\b", "soup chicken broth ready to serve"),
    (r"\bvegetable (?:stock|broth|bouillon)\b", "soup vegetable broth ready to serve"),
    (r"\b(?:aleppo|cayenne|ch?ill?i(?:es)? (?:flakes?|pepper flakes?)|red pepper flakes?|pul biber|gochugaru)\b", "spices pepper red cayenne"),
    (r"\bcoriander(?: seeds?)?(?: ground)? powder\b|\bground coriander\b|\bcoriander ground\b", "spices coriander seed"),
    (r"\b(?:italian|mixed|herb|dried) (?:style )?(?:herbs?|seasoning)\b", "spices oregano dried"),
    (r"\bmint\b", "spearmint fresh"),
    (r"\b(?:gochujang|sriracha|sambal|harissa|ch?ill?i (?:paste|sauce)|hot sauce)\b", "sauce hot chile sriracha"),
    (r"\b(?:powdered|icing|confectioner'?s) sugar\b", "sugars powdered"),
    (r"\b(?:corn ?flour|corn ?starch)\b", "cornstarch"),
    (r"\b(?:double|heavy|whipping|thickened) cream\b", "cream fluid heavy whipping"),
    (r"\b(?:plain|all.purpose|white) flour\b", "wheat flour white all purpose enriched bleached"),
    (r"\b(?:bell pepper|capsicum)\b", "peppers sweet red raw"),
    (r"\b(?:spring onions?|scallions?|green onions?)\b", "onions spring or scallions raw"),
    (r"\baubergine\b", "eggplant raw"), (r"\bcourgettes?\b", "squash summer zucchini raw"), (r"\bprawns?\b", "crustaceans shrimp raw"),
    (r"\b(?:minced?|ground) beef\b|\bbeef mince\b", "beef ground raw"),
)]
# how a food is, and not which one it is
_STATE = {"raw", "cooked", "fresh", "dried", "dry", "plain", "ground", "whole", "canned", "frozen", "powder", "style"}
COOKED = {"cooked", "boiled", "fried", "roasted", "baked", "grilled", "steamed", "braised", "stewed"}


def search(name: str, limit: int = 6) -> list[Food]:
    """Foods in the table most like the name: sharing the most words, the main food named first, raw unless cooked."""
    also = next((words for pattern, words in _ALSO if pattern.search(name)), "")
    found = _search(also, 3) if also else []
    return (found + [food for food in _search(name, limit) if food not in found])[:max(limit, len(found))]


def _search(name: str, limit: int) -> list[Food]:
    table = foods()
    wanted = _words(name)
    if not wanted:
        return []
    # "beef broth" is the soup with both words in it, before the forty cuts of beef that start with one of them
    counts: dict[int, float] = {}
    for word in set(wanted):
        for i in _index.get(word, []):
            counts[i] = counts.get(i, 0) + (1 if word in _STATE else 2)
    cooked = bool(COOKED & set(wanted))

    def score(i: int) -> float:
        food = table[i]
        first = _words(food.description.split(",")[0])
        value = counts[i] * 10.0
        value += 6.0 if first and first[0] in wanted else 0.0  # "Onions, raw" for "onion raw"
        value += 3.0 if wanted[0] in first else 0.0
        if not cooked and "raw" in food.words:
            value += 2.0
        if cooked and COOKED & food.words:
            value += 2.0
        value -= len(food.words) * 0.3  # plainer entries over long, specific ones
        return value

    best = sorted(counts, key=score, reverse=True)[:limit]
    return [table[i] for i in best]


def _servings(recipe: dict, answer: dict) -> int:
    if recipe.get("servings"):
        return int(recipe["servings"])
    try:
        guessed = int(answer.get("servings") or 0)
    except (TypeError, ValueError):
        guessed = 0
    return guessed if 0 < guessed <= 50 else 1


def _pick(prompt: str, asked: dict[int, dict]) -> dict[int, int]:
    """Which of its options the AI says each food is."""
    if not asked:
        return {}
    blocks = []
    for number, item in asked.items():
        options = "\n".join(f"   {k + 1}. {food.description}" for k, food in enumerate(item["options"]))
        blocks.append(f"{number}. {item['food']}\n{options}")
    answer = ai._chat(prompt.format(blocks="\n\n".join(blocks)), PICK_SCHEMA, timeout=180.0)
    picks: dict[int, int] = {}
    for pick in answer.get("picks") or []:
        try:
            number, choice = int(pick.get("number")), int(pick.get("choice"))
        except (TypeError, ValueError, AttributeError):
            continue
        if number in asked:
            picks[number] = choice
    return picks


def left_out(estimate: dict) -> list[dict]:
    """The foods that are missing from the numbers although they are a big part of the recipe."""
    items = estimate.get("items") or []
    whole = sum(item.get("grams") or 0 for item in items)
    return [item for item in items if not item.get("food") and (item.get("grams") or 0) >= max(1, whole * HEAVY)]


def work_out(recipe: dict) -> dict:
    """The nutrition estimate for a recipe dict with title, servings and ingredients ({"text"})."""
    lines = [str(item.get("text", "")).strip() for item in recipe.get("ingredients") or []]
    lines = [line for line in lines if line]
    if not lines:
        raise ai.AIUnavailable("This recipe has no ingredients to work out nutrition from.")
    numbered = "\n".join(f"{i + 1}. {line}" for i, line in enumerate(lines))
    servings = recipe.get("servings")
    weighed = ai._chat(
        WEIGH_PROMPT.format(
            title=recipe.get("title") or "",
            servings_line=f" (serves {servings})" if servings else "",
            servings_hint=f"; the recipe says {servings}" if servings else "",
            lines=numbered,
        ),
        WEIGH_SCHEMA,
        timeout=180.0,
    )
    items: dict[int, dict] = {}
    for entry in weighed.get("items") or []:
        try:
            number = int(entry.get("number"))
            grams = float(entry.get("grams") or 0)
        except (TypeError, ValueError):
            continue
        food = str(entry.get("food") or "").strip()
        if 1 <= number <= len(lines) and food and 0 < grams <= 5000:
            items[number] = {"food": food, "grams": grams, "options": search(food)}

    asked = {n: item for n, item in items.items() if item["options"]}
    picks = _pick(PICK_PROMPT, asked)
    # 1.3 kg of meat that matched nothing made 72 kcal of a whole kebab (31 Dec): the big ones get the nearest food instead
    whole = sum(item["grams"] for item in items.values())
    heavy = {n: item for n, item in items.items()
             if item["grams"] >= whole * HEAVY and not 1 <= picks.get(n, 0) <= len(item["options"])}
    wider = {n: options for n, item in heavy.items() if (options := search(item["food"], 30))}
    if wider:
        for number, options in wider.items():
            items[number]["options"] = options
            picks.pop(number, None)
        picks.update(_pick(NEAREST_PROMPT, {n: items[n] for n in wider}))

    totals = dict.fromkeys(NUTRIENTS, 0.0)
    breakdown = []
    for number, line in enumerate(lines, start=1):
        item = items.get(number)
        choice = picks.get(number, 0)
        if item is None or not (1 <= choice <= len(item["options"])):
            breakdown.append({"text": line, "name": item["food"][:200] if item else "", "food": "", "grams": round(item["grams"]) if item else 0, "kcal": 0})
            continue
        food = item["options"][choice - 1]
        share = item["grams"] / 100.0
        for nutrient in NUTRIENTS:
            totals[nutrient] += food.per_100g.get(nutrient, 0.0) * share
        breakdown.append({
            "text": line,
            "name": item["food"][:200],
            "food": food.description,
            "grams": round(item["grams"]),
            "kcal": round(food.per_100g.get("kcal", 0.0) * share),
        })

    count = _servings(recipe, weighed)
    matched = sum(1 for row in breakdown if row["food"])
    if not matched:
        raise ai.AIUnavailable("None of the ingredients could be matched to the food table.")
    per_serving = {
        "kcal": round(totals["kcal"] / count),
        "protein": round(totals["protein"] / count, 1),
        "fat": round(totals["fat"] / count, 1),
        "carbs": round(totals["carbs"] / count, 1),
        "fiber": round(totals["fiber"] / count, 1),
        "sugar": round(totals["sugar"] / count, 1),
        "sodium": round(totals["sodium"] / count),
    }
    return {
        "per_serving": per_serving,
        "servings": count,
        "daily_percent": round(per_serving["kcal"] * 100 / DAILY_KCAL),
        "matched": matched,
        "total": len(lines),
        "items": breakdown,
        "source": SOURCE,
        "made_at": db.now(),
    }


def from_file(estimate) -> dict | None:
    """An estimate that came in an export file: only what an estimate has, or none when it isn't one."""
    def number(value) -> float:
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 10_000_000 else 0

    if not isinstance(estimate, dict) or not isinstance(estimate.get("per_serving"), dict):
        return None
    items = estimate.get("items") if isinstance(estimate.get("items"), list) else []
    items = [{"text": str(item.get("text") or "")[:500], "name": str(item.get("name") or "")[:200], "food": str(item.get("food") or "")[:200], "grams": number(item.get("grams")), "kcal": number(item.get("kcal"))}
             for item in items[:200] if isinstance(item, dict)]
    return {
        "per_serving": {name: number(estimate["per_serving"].get(name)) for name in ("kcal", "protein", "fat", "carbs", "fiber", "sugar", "sodium")},
        "servings": max(1, int(number(estimate.get("servings")))),
        "daily_percent": round(number(estimate["per_serving"].get("kcal")) * 100 / DAILY_KCAL),
        "matched": int(number(estimate.get("matched"))), "total": int(number(estimate.get("total"))),
        "items": items, "source": str(estimate.get("source") or SOURCE)[:120], "made_at": str(estimate.get("made_at") or "")[:20],
    }


# --- running it in the background, so a slow AI doesn't hold up the app's request ---------------------------

_workers = ThreadPoolExecutor(max_workers=3, thread_name_prefix="nutrition")
_jobs: dict[str, dict] = {}  # by the recipe's uid
_jobs_lock = threading.Lock()
db.on_replaced(_jobs.clear)


def status(recipe_id: int, uid: str | None = None) -> dict:
    uid = uid or _uid(recipe_id)
    with _jobs_lock:
        return dict(_jobs.get(uid) or {"status": "idle", "message": ""})


def _uid(recipe_id: int) -> str:
    row = db.one("SELECT uid FROM recipes WHERE id = ?", (recipe_id,))
    return row["uid"] if row is not None else ""


def start(recipe_id: int, recipe: dict, user_id: int | None = None, refund=lambda: None, asked: tuple | None = None, uid: str | None = None) -> dict:
    """[refund] is called when nothing comes of it, or somebody else's is already on its way. [asked] and [uid]: with whose AI, and
    for which recipe exactly; what is under its number when the work's turn comes can be another one."""
    uid = uid or _uid(recipe_id)
    if asked is None and user_id is not None:
        asked = ai_providers.asked_by(user_id)
    with _jobs_lock:
        going = dict(_jobs.get(uid) or {})
        if going.get("status") != "working":
            _jobs[uid] = {"status": "working", "message": ""}
    if going.get("status") == "working":
        refund()
        return going
    _workers.submit(db.belonging(_run_for), recipe_id, recipe, user_id, refund, asked, uid)
    return status(recipe_id, uid)


def _run_for(recipe_id: int, recipe: dict, user_id: int | None, refund, asked: tuple | None, uid: str) -> None:
    """Work it out with the AI of the person who asked (theirs or the server's)."""
    with logbook.own_task("nutrition"):
        _run_asked(recipe_id, recipe, user_id, refund, asked, uid)


def _run_asked(recipe_id: int, recipe: dict, user_id: int | None, refund, asked: tuple | None, uid: str) -> None:
    where = f"\"{recipe.get('title') or ''}\" (recipe {recipe_id})"
    log.info("Working out nutrition for %s: %s ingredients", where, len(recipe["ingredients"]))
    try:
        with ai_providers.acting_for(user_id, asked):
            _run(recipe_id, recipe, uid, refund)
    except ai.AIUnavailable as exc:
        log.warning("Nutrition for %s wasn't worked out: %s", where, exc, extra=logbook.ended("failed"))
        refund()
        _done(uid, "failed", str(exc))
    except db.Restored as exc:
        _done(uid, "failed", str(exc))
        raise
    except Exception as exc:  # the app is waiting for an answer, whatever went wrong
        log.exception("Nutrition for %s failed", where, extra=logbook.ended("failed"))
        refund()
        _done(uid, "failed", f"Couldn't work out nutrition ({exc.__class__.__name__}).")
    finally:
        db.reset_connection()


def _done(uid: str, state: str, message: str = "") -> None:
    with _jobs_lock:
        for old in [key for key, job in _jobs.items() if job["status"] != "working"][:-200]:
            del _jobs[old]  # only the last ones are asked about
        _jobs[uid] = {"status": state, "message": message}


def _counted(item: dict) -> str:
    """"1 lb beef mince = Beef, ground, raw · 454 g · 1152 kcal", as a step in the log."""
    weight = f"{item.get('grams') or 0} g"
    if item.get("food"):
        return f"{item['text']} = {item['food']} · {weight} · {item.get('kcal') or 0} kcal"
    if not item.get("grams"):
        return f"{item['text']} = nothing to count"
    return f"{item['text']} = not found in the food table ({item.get('name') or 'no name'}, {weight})"


def _as_asked(recipe_id: int, uid: str, recipe: dict):
    """The recipe, when it's still the one that was asked about, with the same ingredients and servings."""
    row = db.one("SELECT ingredients, servings FROM recipes WHERE id = ? AND uid = ?", (recipe_id, uid))
    same = row is not None and json.loads(row["ingredients"] or "[]") == recipe["ingredients"] and row["servings"] == recipe["servings"]
    return row if same else None


def _run(recipe_id: int, recipe: dict, uid: str, refund=lambda: None) -> None:
    started = time.monotonic()
    estimate = work_out(recipe) if _as_asked(recipe_id, uid, recipe) is not None else None
    kept = _as_asked(recipe_id, uid, recipe)
    if estimate is None or kept is None or not db.execute(
            "UPDATE recipes SET nutrition_estimate = ? WHERE id = ? AND uid = ? AND ingredients = ? AND servings IS ?",
            (json.dumps(estimate), recipe_id, uid, kept["ingredients"], kept["servings"])).rowcount:
        log.warning("Nutrition for recipe %s isn't kept: the recipe was changed or deleted meanwhile", recipe_id, extra=logbook.ended("failed"))
        refund()
        _done(uid, "failed", "The recipe was changed meanwhile. Work it out again.")
        return
    log.info("What each ingredient was counted as\n%s", "\n".join(_counted(item) for item in estimate["items"][:80]))
    diets.refresh(recipe_id)  # its carbs and protein tell keto and high protein better than the ingredients do
    each = estimate["per_serving"]
    unknown = [item["text"] for item in estimate["items"] if not item["food"]]
    missing = left_out(estimate)
    log.log(logging.WARNING if missing else logging.INFO,
            "Nutrition for \"%s\" (recipe %s): %s kcal per serving, %s of %s ingredients matched\n%s%s",
            recipe.get("title") or "", recipe_id, each["kcal"], estimate["matched"], estimate["total"],
            f"Too low: {', '.join(item['text'] for item in missing)[:200]} isn't counted\n" if missing else "",
            f"serves {estimate.get('servings', 1)} · protein {each['protein']} g, carbs {each['carbs']} g, fat {each['fat']} g · "
            f"{logbook.how_long(time.monotonic() - started)}" + (f"\nnot matched: {', '.join(unknown)[:300]}" if unknown else ""),
            extra=logbook.ended("check" if missing else "done"))
    _done(uid, "done")
