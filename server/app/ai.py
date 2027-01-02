"""Smart import: turns captions, pages and spoken videos into recipes, and suggests cheaper ingredients.

Which AI answers (Ollama, Gemini, Claude, ChatGPT) and in what order is up to ai_providers.
"""

from __future__ import annotations

import logging
import re

from . import adverts, ai_providers, categories, diets, parts
from .ai_providers import MAX_ANSWER_TOKENS, AIUnavailable  # noqa: F401  (used by other modules and tests)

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
        "category": categories.FIELD,
        "diets": diets.FIELD,
        "is_recipe": {"type": "boolean"},
    },
    "required": ["title", "description", "servings", "prep_minutes", "cook_minutes", "ingredients", "steps", "notes", "category", "diets", "is_recipe"],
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
        "category": categories.FIELD,
        "diets": diets.FIELD,
        "is_recipe": {"type": "boolean"},
    },
    "required": ["title", "description", "servings", "prep_minutes", "cook_minutes", "category", "diets", "is_recipe"],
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
{category}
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
- An advert is not the recipe: if this part only says what a cookbook, course or shop offers, return no ingredients \
and no steps.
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
a video (what is said in it, what is written on its screen, and what the cook does), or a scanned cookbook page.

Rules:
- Use only what the text says. Do not invent ingredients or amounts that are not in the text.
- The caption, the talk and the screen of a video are about the same recipe: list each ingredient once, with its \
amount if any of them gives one. When they give different amounts, the caption is right, then the screen.
- A video's talk was written down by a machine, and cooks joke with names. When a food's name is clearly another food \
misheard or said as a joke, write the real name in the ingredients and the steps: "wash your sister sauce" is \
Worcestershire sauce. When you aren't sure what is meant, keep the words.
- An ingredient without an amount in the text is listed without one. Never guess an amount.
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
- A section is the name of a part, such as "Meatballs" or "Sauce", never what something is cooked in ("in cream"). What is \
made in the recipe itself ("the sauce", "the meatballs") is not an ingredient.
- Put the remaining tips and warnings in notes, as whole sentences. Never lone words, subtitles, or where the recipe can be found.
- Remove hashtags, emoji, @mentions, calls to follow or comment, and promo text.
- An advert is not the recipe. What a cookbook, course, app or shop offers ("50 recipes made for two", "easy one-skillet \
meals", "simple desserts") is never an ingredient or a step, even as a list under a heading.
- The title is the dish's name only: short, with no emoji, no person's name and no date.
- The description is one short sentence about the dish.
- Set is_recipe to false only if the text has no ingredients and no cooking method at all.
- Use 0 for numbers that the text does not give.
{category}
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


PERSIAN_LETTERS = set("پچژگکی")


def language_rule(text: str) -> str:
    """Small models drift into English unless they are told plainly which language to write in."""
    letters = [c for c in text if c.isalpha()]
    arabic_script = [c for c in letters if "\u0600" <= c <= "\u06ff" or "\ufb50" <= c <= "\ufeff"]
    if letters and len(arabic_script) > len(letters) * 0.4:
        language = "Persian (Farsi)" if PERSIAN_LETTERS & set(arabic_script) else "Arabic"
        rule = (f"The text is in {language}. Write the title, description, ingredients, steps and notes in {language}, "
                f"not in English.")
        if language.startswith("Persian"):
            # Persian captions shorten the spoons; written out, the amounts read the same everywhere in the app.
            rule += (" In amounts, ق‌غ or ق غ means قاشق غذاخوری (tablespoon) and ق‌چ or ق چ means قاشق چای‌خوری "
                     "(teaspoon): write them out in full. Keep every ingredient with its amount, written amount first: "
                     "۱ قاشق چای‌خوری پاپریکا, not پاپریکا: ۱ قاشق چای‌خوری.")
        return rule
    return "Write everything in the language of the text."


def configured() -> bool:
    """At least one AI is switched on and set up."""
    return bool(ai_providers.active())


for _schema, _words in ((RECIPE_SCHEMA, "reading a recipe"), (META_SCHEMA, "reading a recipe: title and times"),
                        (PART_SCHEMA, "reading one part of a recipe"), (TIPS_SCHEMA, "reading a recipe's tips"),
                        (SWAP_SCHEMA, "finding cheaper ingredients")):
    ai_providers.purpose(_schema, _words)


def _chat(prompt: str, schema: dict, timeout: float = 240.0) -> dict:
    return ai_providers.chat(prompt, schema, timeout)


def _as_int(value):
    try:
        number = int(value)
        return number if number > 0 else None
    except (TypeError, ValueError):
        return None


def _lines(values) -> list[str]:
    return [_TO_TASTE.sub(r"\1, to taste", str(v).strip()) for v in values or [] if str(v).strip()]


_TO_TASTE = re.compile(r"^to taste[,:]? +(.+)$", re.I)  # as a page with its amounts in a column of their own is read


def _notes(notes: str) -> str:
    """Without a list of lone words, which is a video's subtitles and no advice."""
    lines = notes.strip().splitlines()
    lone = [line for line in lines if len(line.split()) == 1]
    return "\n".join(line for line in lines if line not in lone).strip() if len(lone) >= 5 else notes.strip()


def _shape(meta: dict, ingredients: list[dict], steps: list[dict], notes: str) -> dict:
    prep = _as_int(meta.get("prep_minutes"))
    cook = _as_int(meta.get("cook_minutes"))
    servings = _as_int(meta.get("servings"))
    return {
        "title": str(meta.get("title") or "").strip() or "Untitled recipe",
        "description": str(meta.get("description") or "").strip(),
        "category": meta.get("category"),
        "diets": meta.get("diets") if isinstance(meta.get("diets"), list) else None,
        "servings": servings,
        "yields_text": f"Serves {servings}" if servings else "",
        "prep_minutes": prep,
        "cook_minutes": cook,
        "total_minutes": (prep or 0) + (cook or 0) or None,
        "ingredients": ingredients,
        "steps": steps,
        "notes": _notes(notes),
    }


def _structure_parts(text: str, found: list[parts.Part], hint_line: str, language: str) -> dict | None:
    """A post with several parts: each part is read on its own, so a small model can't leave one out."""
    meta = _chat(META_PROMPT.format(text=text, hint=hint_line, language=language, category=f"{categories.RULE}\n{diets.RULE}"), META_SCHEMA, timeout=120.0)
    ingredients: list[dict] = []
    steps: list[dict] = []
    notes: list[str] = []
    for part in found:
        group = part.name or None
        if part.kind == "facts":
            notes.append(part.text)
        elif part.kind == "part":
            name = part.name or "the main ingredients"
            data = _chat(PART_PROMPT.format(name=name, text=part.text, language=language), PART_SCHEMA, timeout=120.0)
            lines, lost = parts.put_back(parts.written_list(part.text), _lines(data.get("ingredients")))
            if lost:
                log.warning("The AI left out %s of %s, and they were put back\n%s", "an ingredient" if len(lost) == 1 else f"{len(lost)} ingredients", name,
                            "\n".join(line for _, line in lost))
            ingredients += [{"text": line, "group": group} for line in lines]
            steps += [{"text": line, "group": group} for line in _lines(data.get("steps"))]
        else:
            data = _chat(TIPS_PROMPT.format(name=part.name, text=part.text, language=language), TIPS_SCHEMA, timeout=120.0)
            section = None if part.kind == "method" or parts.TIP_WORDS.search(part.name) else group
            steps += [{"text": line, "group": section} for line in _lines(data.get("steps"))]
            if str(data.get("notes") or "").strip():
                notes.append(str(data["notes"]).strip())
    ingredients = adverts.without(ingredients)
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
    # The video was looked at because the description has no whole recipe, so its headings can be anything, such as an
    # advert's. Read one by one, only the description's parts give ingredients: the screen's would be lost.
    watched = parts.WRITTEN_HEADING in text or parts.DONE_HEADING in text
    one_by_one = not watched or adverts.lists_food(
        [line for part in found if part.kind == "part" for line in part.text.splitlines()])
    if one_by_one and parts.has_several_parts(found):
        log.info("Reading %s parts one at a time: %s", len(found), ", ".join(p.name or "the main ingredients" for p in found))
        recipe = _structure_parts(text, found, hint_line, language)
        if recipe is None or recipe["ingredients"]:
            return recipe
        log.info("None of the parts had ingredients, so the text is read as a whole")

    data = _chat(RECIPE_PROMPT.format(text=text, hint=hint_line, language=language, category=f"{categories.RULE}\n{diets.RULE}"), RECIPE_SCHEMA)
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
    ingredients = adverts.without(ingredients)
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
    return ai_providers.list_models("ollama", url=url)
