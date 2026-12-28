"""Recipes from other recipe apps: the export files of Paprika, Mealie, Tandoor, and of apps that write schema.org recipes
(Nextcloud Cookbook). Turned into the same shape as Dishstash's own export (backup.py), one recipe at a time.

Written from what those files hold. A recipe that can't be read is skipped and counted, never the whole file.
"""

from __future__ import annotations

import base64
import binascii
import gzip
import io
import json
import logging
import re
import zipfile
from collections.abc import Iterator

log = logging.getLogger("dishstash.backup")

MB = 1024 * 1024
MOST_RECIPES = 10000
MOST_TEXT = 100 * MB  # one JSON file, with a photo in it at most (Paprika), or a whole database (Mealie)
MOST_PHOTO = 25 * MB

NUTRITION = {"calories": "Calories", "protein": "Protein", "carbohydrate": "Carbs", "fat": "Fat", "saturated_fat": "Saturated fat",
             "fiber": "Fibre", "sugar": "Sugar", "sodium": "Sodium", "cholesterol": "Cholesterol"}


class Unreadable(Exception):
    pass


class TooMuch(Exception):
    """The file unpacks to far more than its size: the whole import stops, not one recipe."""


class Budget:
    """How much one import may unpack in all. Each part has its own limit, and thousands of parts just under it would keep
    the server busy for hours. Real recipes unpack to ten times their size or so, and small files get plenty."""

    def __init__(self, size: int, times: int = 30):
        self.left = max(500 * MB, size * times)

    def take(self, size: int) -> None:
        self.left -= size
        if self.left < 0:
            raise TooMuch


# --- small things they all need -------------------------------------------------------------------------------------

def _text(value) -> str:
    return str(value).strip() if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""


def _number(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def minutes(value) -> int | None:
    """"PT1H30M", "1 hr 30 min", "1 1/2 hours", "1:30", "45" → minutes."""
    text = _text(value).lower().replace("½", " 1/2").replace("¼", " 1/4").replace("¾", " 3/4")
    if not text:
        return None
    iso = re.fullmatch(r"p(?:(\d+)d)?(?:t(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m)?(?:[\d.]+s)?)?", text)
    if iso:
        total = float(iso[1] or 0) * 1440 + float(iso[2] or 0) * 60 + float(iso[3] or 0)
        return round(total) or None
    clock = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", text)
    if clock:
        return int(clock[1]) * 60 + int(clock[2]) or None
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        return round(float(text)) or None
    total = 0.0
    for whole, top, bottom, unit in re.findall(r"(\d+(?:[.,]\d+)?)?\s*(?:(\d)/(\d))?\s*(d(?:ays?|ías?|ias?)?|tage?|jours?|h(?:(?:ou)?rs?|eures?|oras?)?|std\w*|stunden?|ore|uur|m(?:in\w*|ins)?)\b", text):
        amount = float((whole or "0").replace(",", ".")) + (int(top) / int(bottom) if top and int(bottom) else 0)
        size = 1440 if unit[0] in "dj" or unit.startswith("tag") else 1 if unit[0] == "m" else 60
        total += amount * size
    return round(total) or None


def _servings(value) -> int | None:
    found = re.search(r"\d+", _text(value))
    return int(found[0]) if found and 0 < int(found[0]) < 1000 else None


def _unmarked(text: str) -> str:
    """Without the marks some apps keep in their text: **bold**, # headings, links, pictures."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)|\[photo:[^\]]*\]", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[a-zA-Z/][^>]{0,200}>", " ", text)
    text = re.sub(r"(\*\*|__|\*)(\S(?:.*?\S)?)\1", r"\2", text)
    return re.sub(r"[ \t]+", " ", re.sub(r"^\s*#{1,6}\s*", "", text, flags=re.M)).strip()


def _heading(line: str) -> str | None:
    """"For the sauce:" or "## Sauce" on a line of its own."""
    marked = re.match(r"^\s*#{1,6}\s*(.+)$", line)
    name = _unmarked(line)
    if marked or (name.endswith(":") and len(name) <= 60 and not re.search(r"\d", name)):
        return name.rstrip(":").strip() or None
    return None


def _lines(text, group: str | None = None) -> list[dict]:
    """Lines of text, those that are headings turned into groups, "1." in front of a step taken off."""
    out = []
    for raw in _text(text).replace("\r", "\n").split("\n"):
        if not raw.strip():
            continue
        heading = _heading(raw)
        if heading:
            group = heading
            continue
        line = re.sub(r"^(?:step\s+)?\d{1,2}[.)]\s+|^[-•*]\s+", "", _unmarked(raw), flags=re.I)
        if line:
            out.append({"text": line, "group": group})
    return out


_PARTS = {0.125: "⅛", 0.25: "¼", 0.333: "⅓", 0.5: "½", 0.667: "⅔", 0.75: "¾"}


def _amount(value) -> str:
    number = _number(value)
    if not number or number < 0:
        return ""
    whole, rest = int(number), number - int(number)
    if rest < 0.01:
        return str(whole)
    part = next((sign for size, sign in _PARTS.items() if abs(rest - size) < 0.01), None)
    return (f"{whole} {part}" if whole else part) if part else f"{number:.2f}".rstrip("0").rstrip(".")


def _name(thing, amount: float | None = None) -> str:
    """A unit or a food, that may be a name or a small table with one."""
    if not isinstance(thing, dict):
        return _text(thing)
    if thing.get("use_abbreviation") or thing.get("useAbbreviation"):
        if _text(thing.get("abbreviation")):
            return _text(thing["abbreviation"])
    many = _text(thing.get("plural_name") or thing.get("pluralName"))
    return many if many and amount and amount > 1 else _text(thing.get("name"))


def _ingredient(amount, unit, food, note) -> str:
    number, note = _number(amount), _unmarked(_text(note))
    text = " ".join(part for part in (_amount(amount), _name(unit, number), _name(food, None if _name(unit) else number)) if part)
    return f"{text}, {note}" if text and note else text or note


def _names(value) -> list[str]:
    if isinstance(value, str):
        value = value.split(",")
    return [name for name in (_name(v) for v in value) if name] if isinstance(value, list) else []


# --- the files ------------------------------------------------------------------------------------------------------

class Files:
    """A zip's files, never more of one than a sane size."""

    def __init__(self, archive: zipfile.ZipFile, budget: Budget):
        self.archive = archive
        self.budget = budget
        self.all = {i.filename: i for i in archive.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX/") and "/._" not in i.filename}

    def read(self, name: str, most: int = MOST_TEXT) -> bytes:
        info = self.all[name]
        if info.file_size > most or (info.file_size > 50 * MB and info.compress_size and info.file_size / info.compress_size > 200):
            raise Unreadable(f"{name} is too big")
        self.budget.take(info.file_size)
        with self.archive.open(name) as source:
            data = source.read(most + 1)
        if len(data) > most:
            raise Unreadable(f"{name} is bigger than it says")
        return data

    def json(self, name: str):
        try:
            return json.loads(self.read(name).decode("utf-8-sig"))
        except ValueError as exc:
            raise Unreadable(f"{name} isn't readable") from exc

    def photo(self, folder: str, *names: str) -> bytes | None:
        """The first of these pictures that is in [folder]."""
        for wanted in names:
            for name in self.all:
                if name.startswith(folder) and re.fullmatch(wanted, name[len(folder):], re.I):
                    try:
                        return self.read(name, MOST_PHOTO)
                    except Unreadable:
                        return None
        return None


Found = Iterator[tuple[dict, bytes | None] | None]  # None for a recipe that couldn't be read


def _each(items, read) -> Found:
    for number, item in enumerate(items):
        if number >= MOST_RECIPES:
            log.warning("Import: only the first %s recipes were read", MOST_RECIPES)
            return
        try:
            yield read(item)
        except TooMuch:
            raise
        except Exception as exc:  # whatever is wrong with one recipe, the others still come
            log.warning("Import: one recipe couldn't be read: %s: %s", exc.__class__.__name__, str(exc)[:200])
            yield None


# Paprika: a zip with one gzipped JSON per recipe; the ingredients and the directions are plain text, the photo is in it.

def _gunzip(data: bytes, budget: Budget) -> bytes:
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as source:
        out = source.read(MOST_TEXT + 1)
    if len(out) > MOST_TEXT:
        raise Unreadable("a recipe unpacks to far too much")
    budget.take(len(out))
    return out


def _paprika(data: bytes, budget: Budget) -> tuple[dict, bytes | None]:
    recipe = json.loads(_gunzip(data, budget).decode("utf-8"))
    if not _text(recipe.get("name")):
        raise Unreadable("a recipe without a name")
    pictures = [recipe.get("photo_data")] + [p.get("data") for p in recipe.get("photos") or [] if isinstance(p, dict)]
    photo = None
    for picture in pictures:
        if isinstance(picture, str) and picture:
            if len(picture) > MOST_PHOTO // 3 * 4 + 1024:
                log.info("Import: a photo was too big and was left out")
                continue
            try:
                photo = base64.b64decode(picture)
                break
            except (binascii.Error, ValueError):
                continue
    link = _text(recipe.get("source_url"))
    return {
        "title": recipe["name"], "description": _unmarked(_text(recipe.get("description"))), "source_url": link if link.startswith(("http://", "https://")) else "",
        "source_kind": "web" if link else "manual", "author": _text(recipe.get("source")),
        "servings": _servings(recipe.get("servings")), "yields_text": _text(recipe.get("servings")),
        "prep_minutes": minutes(recipe.get("prep_time")), "cook_minutes": minutes(recipe.get("cook_time")), "total_minutes": minutes(recipe.get("total_time")),
        "ingredients": _lines(recipe.get("ingredients")), "steps": _lines(recipe.get("directions")),
        "notes": "\n\n".join(p for p in (_unmarked(_text(recipe.get("notes"))), _unmarked(_text(recipe.get("nutritional_info")))) if p),
        "folders": _names(recipe.get("categories")), "mine": {"favourite": bool(recipe.get("on_favorites"))},
    }, photo


# Mealie: a backup is its whole database as tables, with each recipe's photo in a folder named after its id.

def _id(value) -> str:
    return _text(value).replace("-", "").lower()


def _nutrition(table: dict | None) -> dict:
    out = {}
    for key, label in NUTRITION.items():
        for name in (f"{key}_content", f"{re.sub(r'_(.)', lambda m: m[1].upper(), key)}Content", key):
            if table and _text(table.get(name)):
                out[label] = _text(table[name])
                break
    return out


def _mealie(files: Files, name: str) -> Found:
    tables = files.json(name)
    base = name[: -len("database.json")]
    rows = lambda table: [row for row in tables.get(table) or [] if isinstance(row, dict)]  # noqa: E731

    def by_recipe(table: str) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for row in rows(table):
            out.setdefault(_id(row.get("recipe_id")), []).append(row)
        for found in out.values():
            found.sort(key=lambda row: row.get("position") or 0)
        return out

    units, foods = ({_id(row.get("id")): row for row in rows(table)} for table in ("ingredient_units", "ingredient_foods"))
    categories = {_id(row.get("id")): _text(row.get("name")) for row in rows("categories")}
    titles = {_id(row.get("id")): _text(row.get("name")) for row in rows("recipes")}
    ingredients, steps, notes, nutrition = (by_recipe(table) for table in ("recipes_ingredients", "recipe_instructions", "notes", "recipe_nutrition"))
    in_categories = by_recipe("recipes_to_categories")

    def read(row: dict) -> tuple[dict, bytes | None]:
        key = _id(row["id"])
        lines, group = [], None
        for line in ingredients.get(key, []):
            group = _text(line.get("title")) or group
            text = _ingredient(line.get("quantity"), units.get(_id(line.get("unit_id"))),
                               foods.get(_id(line.get("food_id"))) or titles.get(_id(line.get("referenced_recipe_id"))), line.get("note"))
            lines.append({"text": text or _text(line.get("original_text")), "group": group})
        return _mealie_recipe(row, lines, steps.get(key, []), notes.get(key, []), (nutrition.get(key) or [None])[0],
                              [categories.get(_id(c.get("category_id")), "") for c in in_categories.get(key, [])]), files.photo(
            f"{base}data/recipes/{_text(row['id'])}/images/", r"original\..+", r"min-original\..+")

    return _each(rows("recipes"), read)


def _mealie_recipe(row: dict, ingredients: list[dict], steps: list, notes: list, nutrition: dict | None, folders: list[str]) -> dict:
    if not _text(row.get("name")):
        raise Unreadable("a recipe without a name")
    lines, group = [], None
    for step in steps:
        step = step if isinstance(step, dict) else {"text": step}
        group = _text(step.get("title")) or group
        lines += [{"text": line["text"], "group": line["group"] or group} for line in _lines(step.get("text"), group)]
    get = lambda *names: next((row[n] for n in names if row.get(n) not in (None, "", [])), None)  # noqa: E731
    link = _text(get("org_url", "orgURL", "url"))
    count = _number(get("recipe_servings", "recipeServings")) or _number(get("recipe_yield_quantity", "recipeYieldQuantity"))
    made = _text(get("recipe_yield", "recipeYield"))
    seconds = lambda name: round(_number(row.get(name)) / 60) if _number(row.get(name)) else None  # noqa: E731
    return {
        "title": row["name"], "description": _unmarked(_text(row.get("description"))), "source_url": link if link.startswith(("http://", "https://")) else "",
        "source_kind": "web" if link else "manual",
        "servings": round(count) if count and count >= 1 else _servings(made), "yields_text": made,
        "prep_minutes": seconds("prep_time_seconds") or minutes(get("prep_time", "prepTime")),
        "cook_minutes": seconds("perform_time_seconds") or minutes(get("perform_time", "performTime", "cook_time", "cookTime")),
        "total_minutes": seconds("total_time_seconds") or minutes(get("total_time", "totalTime")),
        "ingredients": ingredients, "steps": lines, "nutrition": _nutrition(nutrition),
        "notes": "\n\n".join(": ".join(p for p in (_text(n.get("title")), _unmarked(_text(n.get("text")))) if p) for n in notes if isinstance(n, dict)),
        "folders": [name for name in folders if name], "mine": {},
    }


# One JSON per recipe: Mealie's own export of single recipes (its field names in either style), and the schema.org recipes
# Nextcloud Cookbook and others write.

def _loose(files: Files, name: str) -> tuple[dict, bytes | None]:
    row = files.json(name)
    ingredients, group = [], None
    for line in row.get("recipe_ingredient") or row.get("recipeIngredient") or []:
        if isinstance(line, dict):
            group = _text(line.get("title")) or group
            text = _ingredient(line.get("quantity"), line.get("unit"), line.get("food"), line.get("note"))
            ingredients.append({"text": text or _text(line.get("original_text") or line.get("originalText") or line.get("display")), "group": group})
        elif _heading(_text(line)):
            group = _heading(_text(line))
        else:
            ingredients.append({"text": _unmarked(_text(line)), "group": group})
    steps = row.get("recipe_instructions") or row.get("recipeInstructions") or []
    if isinstance(steps, str):
        steps = [steps]
    flat = []
    for step in steps:  # schema.org may put steps in sections
        inner = step.get("itemListElement") if isinstance(step, dict) else None
        flat += [{"title": step.get("name"), "text": s.get("text") if isinstance(s, dict) else s} for s in inner] if isinstance(inner, list) else [step]
    folder = name.rsplit("/", 1)[0] + "/" if "/" in name else ""
    recipe = _mealie_recipe(row, ingredients, flat, row.get("notes") if isinstance(row.get("notes"), list) else [],
                            row.get("nutrition") if isinstance(row.get("nutrition"), dict) else None, _names(row.get("recipe_category") or row.get("recipeCategory")))
    return recipe, files.photo(folder, r"images/original\..+", r"full\.(?:jpe?g|png|webp)", r"image\.(?:jpe?g|png|webp)")


# Tandoor: a zip with one zip per recipe, that holds recipe.json and its picture. Ingredients belong to steps there.

def _tandoor(files: Files, name: str | None = None) -> tuple[dict, bytes | None]:
    name = name or next((n for n in files.all if n.rsplit("/", 1)[-1] == "recipe.json"), None)
    if name is None:
        raise Unreadable("a recipe without its recipe.json")
    row = files.json(name)
    if not _text(row.get("name")):
        raise Unreadable("a recipe without a name")
    parts = sorted((s for s in row.get("steps") or [] if isinstance(s, dict)), key=lambda s: s.get("order") or 0)
    ingredients, steps = [], []
    several = sum(bool(part.get("ingredients")) for part in parts) > 1
    for part in parts:
        title = _text(part.get("name")) or None
        group, own = title if several else None, []
        for line in sorted((i for i in part.get("ingredients") or [] if isinstance(i, dict)), key=lambda i: i.get("order") or 0):
            if line.get("is_header"):
                group = _text(line.get("note")).rstrip(":") or group
                continue
            text = _ingredient(None if line.get("no_amount") else line.get("amount"), None if line.get("no_amount") else line.get("unit"), line.get("food"), line.get("note"))
            own.append((line, text))
            if text:
                ingredients.append({"text": text, "group": group})

        def named(found: re.Match, own=own) -> str:  # "{{ ingredients[0] }}" in a step stands for that ingredient
            at = int(found[1])
            if at >= len(own):
                return ""
            line, text = own[at]
            return {"food": _name(line.get("food")), "unit": _name(line.get("unit")), "amount": _amount(line.get("amount")), "note": _text(line.get("note"))}.get(found[2] or "", text)

        said = re.sub(r"\{\{\s*ingredients\[(\d+)\](?:\.(\w+))?\s*\}\}", named, _text(part.get("instruction")))
        steps += _lines(re.sub(r"\{\{.*?\}\}|\{%.*?%\}", "", said), title)
    link = _text(row.get("source_url"))
    prep, wait = minutes(row.get("working_time")), minutes(row.get("waiting_time"))
    nutrition = row.get("nutrition") if isinstance(row.get("nutrition"), dict) else {}
    return {
        "title": row["name"], "description": _unmarked(_text(row.get("description"))), "source_url": link if link.startswith(("http://", "https://")) else "",
        "source_kind": "web" if link else "manual", "servings": _servings(row.get("servings")),
        "yields_text": f"{_text(row.get('servings'))} {_text(row.get('servings_text'))}".strip() if _text(row.get("servings_text")) else "",
        "prep_minutes": prep, "cook_minutes": wait, "total_minutes": (prep or 0) + (wait or 0) or None, "ingredients": ingredients, "steps": steps,
        "nutrition": {label: _amount(nutrition.get(key)) for key, label in (("calories", "Calories"), ("proteins", "Protein"), ("carbohydrates", "Carbs"), ("fats", "Fat")) if _amount(nutrition.get(key))},
        "notes": "", "folders": [], "mine": {},
    }, files.photo("", r"image.*")


def _tandoor_inside(files: Files, name: str) -> tuple[dict, bytes | None]:
    with zipfile.ZipFile(io.BytesIO(files.read(name))) as inner:
        return _tandoor(Files(inner, files.budget))


def _is_tandoor(files: Files, name: str) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(files.read(name))) as inner:
            return any(n.rsplit("/", 1)[-1] == "recipe.json" for n in inner.namelist())
    except (Unreadable, zipfile.BadZipFile):
        return False


def single(data: bytes) -> tuple[str, Found] | None:
    """One recipe shared from Paprika, which isn't a zip."""
    return ("Paprika", _each([data], lambda one: _paprika(one, Budget(len(data))))) if data[:2] == b"\x1f\x8b" else None


def read(archive: zipfile.ZipFile, size: int) -> tuple[str, Found] | None:
    """Which app this file is from, and its recipes; None when it's from none of them."""
    files = Files(archive, Budget(size))
    names = list(files.all)
    paprika = [name for name in names if name.lower().endswith(".paprikarecipe")]
    if paprika:
        return "Paprika", _each(paprika, lambda name: _paprika(files.read(name), files.budget))
    database = [name for name in names if name.rsplit("/", 1)[-1] == "database.json"]
    if database:
        try:
            return "Mealie", _mealie(files, min(database, key=len))
        except (Unreadable, AttributeError, TypeError) as exc:
            log.warning("Import: a Mealie backup couldn't be read: %s", exc)
            return None
    zips = [name for name in names if name.lower().endswith(".zip")]
    if zips and _is_tandoor(files, zips[0]):
        return "Tandoor", _each(zips, lambda name: _tandoor_inside(files, name))
    loose = [name for name in names if name.lower().endswith(".json")]
    for name in loose[:20]:
        try:
            row = files.json(name)
        except Unreadable:
            continue
        if isinstance(row, dict) and isinstance(row.get("steps"), list) and "working_time" in row:
            return "Tandoor", _each(loose, lambda name: _tandoor(files, name))
        if isinstance(row, dict) and ("recipe_ingredient" in row or "recipeIngredient" in row):
            app = "Mealie" if "recipe_ingredient" in row or "orgURL" in row else "another app"
            return app, _each(loose, lambda name: _loose(files, name))
    return None
