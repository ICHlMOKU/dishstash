"""A recipe in another language, written by the AI and kept next to the original.

The original never changes. A translation is made once per language, shown to everyone who can see the recipe, and
made again when the recipe's words have changed since. Lines keep their order and number, so servings, units,
nutrition and grocery picks work on it exactly as on the original.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time

from . import ai, ai_providers, db, diets, logbook

log = logging.getLogger("dishstash.translate")

LANGUAGES = {
    "en": "English", "fa": "Persian (Farsi)", "ar": "Arabic", "tr": "Turkish", "es": "Spanish", "fr": "French",
    "de": "German", "it": "Italian", "pt": "Portuguese", "nl": "Dutch", "ru": "Russian", "hi": "Hindi", "ur": "Urdu",
    "zh": "Chinese (Simplified)", "ja": "Japanese", "ko": "Korean", "vi": "Vietnamese", "id": "Indonesian",
}

SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "description": {"type": "string"},
        "notes": {"type": "string"},
        "lines": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"number": {"type": "integer"}, "text": {"type": "string"}},
                "required": ["number", "text"],
            },
        },
    },
    "required": ["title", "description", "notes", "lines"],
}
ai_providers.purpose(SCHEMA, "translating a recipe")

PROMPT = """Translate this recipe into {language}, the way a home cook who speaks {language} would write it.

Rules:
- Translate every numbered line and give it back with its own number. Never join, split, skip or add lines.
- Keep every amount, temperature and time exactly as it is: don't convert cups to grams or °F to °C.
- Write each ingredient with its amount first.
- Use the usual {language} name of each food. Keep a dish's own name in the title when it has no translation.
- Leave the description or notes empty when they are empty here.
{extra}
Title: {title}
Description: {description}
Notes: {notes}

Lines:
{lines}
"""


class Incomplete(Exception):
    """The AI left lines out, twice."""


def _source(row) -> tuple[list[dict], list[dict], str]:
    ingredients = json.loads(row["ingredients"] or "[]")
    steps = json.loads(row["steps"] or "[]")
    words = json.dumps([row["title"], row["description"], row["notes"], ingredients, steps], ensure_ascii=False)
    return ingredients, steps, hashlib.sha256(words.encode("utf-8", "replace")).hexdigest()[:24]


def saved(row, language: str) -> dict | None:
    """The kept translation, when there is one and the recipe hasn't changed since."""
    kept = db.one("SELECT data, made_from FROM recipe_translations WHERE recipe_id = ? AND language = ?", (row["id"], language))
    if kept is None or kept["made_from"] != _source(row)[2]:
        return None
    return json.loads(kept["data"])


def ready(row) -> dict[str, dict]:
    """This recipe in every language it can be read in without asking the AI."""
    made_from = _source(row)[2]
    return {r["language"]: json.loads(r["data"]) for r in db.all_rows(
        "SELECT language, data FROM recipe_translations WHERE recipe_id = ? AND made_from = ? ORDER BY language", (row["id"], made_from))}


def _ask(row, language: str, prompt: str, lines: list[str]) -> tuple[dict, dict[int, str], int]:
    """What the AI said, each line by its number, and at which try."""
    for attempt in (1, 2):
        data = ai._chat(prompt, SCHEMA, timeout=240.0)
        said: dict[int, str] = {}
        for item in data.get("lines") or []:
            try:
                number, text = int(item.get("number")), str(item.get("text") or "").strip()
            except (TypeError, ValueError, AttributeError):
                continue
            if 1 <= number <= len(lines) and text:
                said.setdefault(number, text[:1000])
        if len(said) == len(lines) and str(data.get("title") or "").strip():
            return data, said, attempt
        log.warning("Translating recipe %s into %s: %s of %s lines came back (try %s)",
                    row["id"], LANGUAGES[language], len(said), len(lines), attempt)
    raise Incomplete()


def make(row, language: str, keep: bool = True, who: str = "") -> dict:
    """Ask the AI, check nothing was left out, and [keep] it with the recipe for everyone who reads it."""
    ingredients, steps, made_from = _source(row)
    headings = list(dict.fromkeys(line["group"] for line in [*ingredients, *steps] if line.get("group")))
    lines = [line["text"] for line in ingredients] + [line["text"] for line in steps] + headings
    # a line break inside a line would look like two lines to the AI
    numbered = "\n".join(f"{i + 1}. {' '.join(text.split())}" for i, text in enumerate(lines))
    extra = ""
    if language == "fa":
        extra = "- Write spoons out in full (قاشق غذاخوری, قاشق چای‌خوری) and use Persian digits.\n"
    prompt = PROMPT.format(language=LANGUAGES[language], extra=extra, title=row["title"], description=row["description"],
                           notes=row["notes"], lines=numbered)
    where = f"\"{row['title']}\" (recipe {row['id']})"
    with logbook.own_task("translate"):
        started = time.monotonic()
        log.info("Translating %s into %s%s: %s lines", where, LANGUAGES[language], f" for {who}" if who else "", len(lines))
        try:
            data, said, attempt = _ask(row, language, prompt, lines)
        except Incomplete:
            log.warning("%s wasn't translated into %s: the AI left lines out, twice\n%s", where, LANGUAGES[language],
                        logbook.how_long(time.monotonic() - started), extra=logbook.ended("failed"))
            raise
        except ai.AIUnavailable as exc:
            log.warning("%s wasn't translated into %s: %s\n%s", where, LANGUAGES[language], exc,
                        logbook.how_long(time.monotonic() - started), extra=logbook.ended("failed"))
            raise
        names = {heading: said[len(ingredients) + len(steps) + i + 1] for i, heading in enumerate(headings)}
        result = {
            "language": language,
            "title": str(data["title"]).strip()[:200],
            "description": str(data.get("description") or "").strip()[:2000] if row["description"] else "",
            "notes": str(data.get("notes") or "").strip()[:4000] if row["notes"] else "",
            "ingredients": [{"text": said[i + 1], "group": names.get(line.get("group"))} for i, line in enumerate(ingredients)],
            "steps": [{"text": said[len(ingredients) + i + 1], "group": names.get(line.get("group"))} for i, line in enumerate(steps)],
        }
        if keep:
            db.execute(
                "INSERT INTO recipe_translations (recipe_id, language, data, made_from, created_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(recipe_id, language) DO UPDATE SET data = excluded.data, made_from = excluded.made_from, "
                "created_at = excluded.created_at",
                (row["id"], language, json.dumps(result, ensure_ascii=False), made_from, db.now()),
            )
            if language == "en":
                diets.refresh(row["id"])  # its foods are known now
        log.info("Translated %s into %s%s\n\"%s\" · %s ingredients · %s steps · %s%s", where, LANGUAGES[language], f" for {who}" if who else "",
                 result["title"], len(ingredients), len(steps), logbook.how_long(time.monotonic() - started),
                 " · at the second try" if attempt > 1 else "", extra=logbook.ended("done"))
        return result
