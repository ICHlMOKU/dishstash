"""Talks to the Ollama server on Unraid for smart imports and cheaper-ingredient ideas."""

from __future__ import annotations

import json
import logging

import httpx

from . import parts, settings

log = logging.getLogger("dishstash.ai")

# is_recipe comes last on purpose: Ollama writes the fields in this order, and a small model that has to decide
# "is this a recipe?" before reading it closely often says no and leaves everything empty (seen with qwen3:4b).
RECIPE_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "description": {"type": "string"},
        "servings": {"type": "integer"},
        "prep_minutes": {"type": "integer"},
        "cook_minutes": {"type": "integer"},
        "ingredients": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "section": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["section", "text"],
            },
        },
        "steps": {"type": "array", "items": {"type": "string"}},
        "notes": {"type": "string"},
        "is_recipe": {"type": "boolean"},
    },
    "required": ["title", "description", "servings", "prep_minutes", "cook_minutes", "ingredients", "steps", "notes", "is_recipe"],
}

SWAP_SCHEMA = {
    "type": "object",
    "properties": {
        "swaps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ingredient_number": {"type": "integer"},
                    "replacement": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["ingredient_number", "replacement", "reason"],
            },
        }
    },
    "required": ["swaps"],
}

META_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "description": {"type": "string"},
        "servings": {"type": "integer"},
        "prep_minutes": {"type": "integer"},
        "cook_minutes": {"type": "integer"},
        "is_recipe": {"type": "boolean"},
    },
    "required": ["title", "description", "servings", "prep_minutes", "cook_minutes", "is_recipe"],
}

PART_SCHEMA = {
    "type": "object",
    "properties": {
        "ingredients": {"type": "array", "items": {"type": "string"}},
        "steps": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["ingredients", "steps"],
}

TIPS_SCHEMA = {
    "type": "object",
    "properties": {
        "steps": {"type": "array", "items": {"type": "string"}},
        "notes": {"type": "string"},
    },
    "required": ["steps", "notes"],
}

META_PROMPT = """Here is a recipe post with several parts. Give:
- the title: the dish's name only, short, with no emoji, no person's name and no date;
- a one-sentence description of the dish;
- the servings, prep minutes and cook minutes only if the text states them as numbers; otherwise 0, never a guess;
- is_recipe: false only if the text has no recipe at all.
- {language}
{hint}
TEXT:
{text}
"""

PART_PROMPT = """This is one part of a recipe, called "{name}".

Rules:
- List every ingredient in this part, one per line, with its amount first. Spices listed together in one sentence \
become separate lines.
- A line that is only an amount and a food is always an ingredient.
- If it says to use the same spices or ingredients as another part, keep that as an ingredient line in its own words.
- List this part's cooking steps in order, only from what the text says. If it gives no steps, return no steps.
- Remove emoji, hashtags and @mentions.
- {language}

TEXT:
{text}
"""

TIPS_PROMPT = """These are the cooking instructions and tips of a recipe, under the heading "{name}".

Rules:
- Turn every instruction about how to cook (heat, timing, turning over, adding butter and so on) into a short step, \
in order.
- Put advice that is not a cooking step (where to watch a video, which meat to buy) in notes, one tip per line.
- Use only what the text says.
- Remove emoji, hashtags and @mentions.
- {language}

TEXT:
{text}
"""

RECIPE_PROMPT = """You turn messy text into a clean recipe. The text may be a social media caption, a web page, \
a spoken video transcript, or a scanned cookbook page.

Rules:
- Use only what the text says. Do not invent ingredients or amounts that are not in the text.
- Include every ingredient the text mentions. Spices listed together in one sentence become separate lines.
- A line that is only an amount and a food (for example "350g minced beef" or "1 onion, grated") is always an \
ingredient, never a step.
- If the text has more than one part or recipe (for example a chicken kebab and a beef kebab, or a dough and a \
filling), keep all of them: every ingredient line under each part's heading goes into ingredients with that part's \
name in the section field, and the steps cover every part.
- Use an empty section when there is only one part.
- If the text describes cooking steps in sentences, split them into short clear steps in order.
- Steps come only from what the text says. When the method is only given as tips (for example "cook on high \
heat, flip after five minutes"), turn those tips into steps in a sensible order. Never add steps the text does not mention.
- Keep each ingredient as one line with its amount first, for example "2 cups plain flour".
- Put the remaining tips and warnings in notes.
- Remove hashtags, emoji, @mentions, calls to follow or comment, and promo text.
- The title is the dish's name only: short, with no emoji, no person's name and no date.
- The description is one short sentence about the dish.
- Set is_recipe to false only if the text has no ingredients and no cooking method at all.
- Use 0 for numbers that the text does not give.
- {language}
{hint}
TEXT:
{text}
"""

SWAP_PROMPT = """Here is a recipe. Suggest ingredient swaps that make it cheaper to cook in Australia \
while keeping it tasty and similar. Only suggest swaps that clearly save money, for example a cheaper cut of meat, \
dried instead of fresh herbs, frozen instead of fresh, or a home-brand staple. Suggest at most 6 swaps, and none \
for ingredients that are already cheap (salt, water, onion, flour, oil).

For each swap give the ingredient number from the list, the full replacement ingredient line with an amount, \
and a short reason (under 15 words).

Recipe: {title}
Ingredients:
{ingredients}
"""


class AIUnavailable(Exception):
    pass


PERSIAN_LETTERS = set("پچژگکی")


def language_rule(text: str) -> str:
    """Small models drift into English unless they are told plainly which language to write in."""
    letters = [c for c in text if c.isalpha()]
    arabic_script = [c for c in letters if "\u0600" <= c <= "\u06ff" or "\ufb50" <= c <= "\ufeff"]
    if letters and len(arabic_script) > len(letters) * 0.4:
        language = "Persian (Farsi)" if PERSIAN_LETTERS & set(arabic_script) else "Arabic"
        return (f"The text is in {language}. Write the title, description, ingredients, steps and notes in {language}, "
                f"not in English.")
    return "Write everything in the language of the text."


def configured() -> bool:
    cfg = settings.ai_settings()
    return bool(cfg["ollama_url"] and cfg["ollama_model"])


# A whole recipe as JSON is well under this many tokens. Without a limit, a small model that starts repeating
# itself keeps writing until the request times out (seen 2026-12-17: 9,379 tokens and a 4-minute wait).
MAX_ANSWER_TOKENS = 4096

_thinking: dict[tuple[str, str], bool] = {}


def _can_think(url: str, model: str) -> bool:
    """Whether the model has a thinking mode, which has to be switched off for quick, direct answers."""
    key = (url, model)
    if key not in _thinking:
        try:
            response = httpx.post(url.rstrip("/") + "/api/show", json={"model": model}, timeout=15.0)
            capabilities = response.json().get("capabilities") or []
        except (httpx.HTTPError, ValueError, AttributeError):
            return False
        _thinking[key] = "thinking" in capabilities
    return _thinking[key]


def _chat(prompt: str, schema: dict, timeout: float = 240.0) -> dict:
    cfg = settings.ai_settings()
    if not cfg["ollama_url"] or not cfg["ollama_model"]:
        raise AIUnavailable("Smart import isn't set up. Add your Ollama address in Settings.")
    url = cfg["ollama_url"].rstrip("/") + "/api/chat"
    payload = {
        "model": cfg["ollama_model"],
        "messages": [{"role": "user", "content": prompt}],
        "format": schema,
        "stream": False,
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": MAX_ANSWER_TOKENS},
        "keep_alive": "10m",
    }
    if _can_think(cfg["ollama_url"], cfg["ollama_model"]):
        payload["think"] = False
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(url, json=payload)
    except httpx.HTTPError as exc:
        raise AIUnavailable(f"Couldn't reach Ollama at {cfg['ollama_url']}: {exc}") from exc
    if response.status_code != 200:
        raise AIUnavailable(f"Ollama answered with an error ({response.status_code}): {response.text[:200]}")
    try:
        answer = response.json()
        if answer.get("done_reason") == "length":
            log.warning("Ollama stopped at the %s-token limit; the answer may be cut short", MAX_ANSWER_TOKENS)
        content = answer["message"]["content"]
        return json.loads(content)
    except (KeyError, ValueError, TypeError) as exc:
        raise AIUnavailable("Ollama gave an answer that couldn't be read.") from exc


def _as_int(value):
    try:
        number = int(value)
        return number if number > 0 else None
    except (TypeError, ValueError):
        return None


def _lines(values) -> list[str]:
    return [str(v).strip() for v in values or [] if str(v).strip()]


def _shape(meta: dict, ingredients: list[dict], steps: list[dict], notes: str) -> dict:
    prep = _as_int(meta.get("prep_minutes"))
    cook = _as_int(meta.get("cook_minutes"))
    servings = _as_int(meta.get("servings"))
    return {
        "title": str(meta.get("title") or "").strip() or "Untitled recipe",
        "description": str(meta.get("description") or "").strip(),
        "servings": servings,
        "yields_text": f"Serves {servings}" if servings else "",
        "prep_minutes": prep,
        "cook_minutes": cook,
        "total_minutes": (prep or 0) + (cook or 0) or None,
        "ingredients": ingredients,
        "steps": steps,
        "notes": notes.strip(),
    }


def _structure_parts(text: str, found: list[parts.Part], hint_line: str, language: str) -> dict | None:
    """A post with several parts: each part is read on its own, so a small model can't leave one out."""
    meta = _chat(META_PROMPT.format(text=text, hint=hint_line, language=language), META_SCHEMA, timeout=120.0)
    ingredients: list[dict] = []
    steps: list[dict] = []
    notes: list[str] = []
    for part in found:
        if part.kind == "part":
            data = _chat(PART_PROMPT.format(name=part.name, text=part.text, language=language), PART_SCHEMA, timeout=120.0)
            ingredients += [{"text": line, "group": part.name} for line in _lines(data.get("ingredients"))]
            steps += [{"text": line, "group": part.name} for line in _lines(data.get("steps"))]
        else:
            data = _chat(TIPS_PROMPT.format(name=part.name, text=part.text, language=language), TIPS_SCHEMA, timeout=120.0)
            steps += [{"text": line, "group": None} for line in _lines(data.get("steps"))]
            if str(data.get("notes") or "").strip():
                notes.append(str(data["notes"]).strip())
    if not ingredients and not steps:
        return None
    if not meta.get("is_recipe", True) and not ingredients:
        return None
    return _shape(meta, ingredients, steps, "\n".join(notes))


def structure_recipe(text: str, hint: str = "") -> dict | None:
    """Return a recipe dict in the app's shape, or None when the text has no recipe."""
    text = text.strip()
    if len(text) > 24000:
        text = text[:24000]
    hint_line = f"- Extra context: {hint}\n" if hint else ""
    language = language_rule(text)
    found = parts.split_parts(text)
    if parts.has_several_parts(found):
        log.info("Reading %s parts one at a time: %s", len(found), ", ".join(p.name for p in found))
        return _structure_parts(text, found, hint_line, language)

    data = _chat(RECIPE_PROMPT.format(text=text, hint=hint_line, language=language), RECIPE_SCHEMA)
    if not data.get("is_recipe", True):
        return None
    ingredients = []
    for item in data.get("ingredients") or []:
        if isinstance(item, dict):
            line = str(item.get("text", "")).strip()
            section = str(item.get("section", "")).strip() or None
        else:
            line = str(item).strip()
            section = None
        if line:
            ingredients.append({"text": line, "group": section})
    steps = [{"text": s, "group": None} for s in _lines(data.get("steps"))]
    if not ingredients and not steps:
        return None
    return _shape(data, ingredients, steps, str(data.get("notes") or ""))


def cheaper_swaps(title: str, ingredients: list[dict]) -> list[dict]:
    numbered = "\n".join(f"{i + 1}. {item['text']}" for i, item in enumerate(ingredients))
    data = _chat(SWAP_PROMPT.format(title=title, ingredients=numbered), SWAP_SCHEMA, timeout=180.0)
    swaps = []
    seen = set()
    for swap in data.get("swaps") or []:
        try:
            index = int(swap.get("ingredient_number")) - 1
        except (TypeError, ValueError):
            continue
        if index < 0 or index >= len(ingredients) or index in seen:
            continue
        replacement = str(swap.get("replacement") or "").strip()
        if not replacement or replacement.lower() == ingredients[index]["text"].lower():
            continue
        seen.add(index)
        swaps.append({
            "index": index,
            "original": ingredients[index]["text"],
            "replacement": replacement,
            "reason": str(swap.get("reason") or "").strip(),
        })
    return swaps


def list_models(url: str) -> list[str]:
    with httpx.Client(timeout=10.0) as client:
        response = client.get(url.rstrip("/") + "/api/tags")
        response.raise_for_status()
        return [m.get("name", "") for m in response.json().get("models", []) if m.get("name")]
