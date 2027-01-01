"""Finds the parts of a caption that holds more than one recipe part, such as "For the chicken 👇 … For the beef 👇 …".

Small models (the 4 GB graphics card on Unraid holds about 4B parameters) reliably read one part at a time, but
drop whole parts when given several at once (seen 2026-12-17: a chicken-and-beef kebab came back with only the
chicken). Each part found here is read on its own, so no part can be left out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Marks people put after or around a heading: "For the sauce 👇", "برای کوبیده ✅👇", "❌نکات مهم❌", "Dough:"
POINTERS = re.compile(r"[👇⬇↓✅✔☑❌⭐✨🔸🔹▪•:：]")
LEADING_WORDS = re.compile(
    r"^(?:for\s+(?:the\s+)?|برای\s+|واسه\s+|para\s+(?:el\s+|la\s+|los\s+|las\s+|o\s+|a\s+)?|pour\s+(?:la\s+|le\s+|les\s+)?"
    r"|f[üu]r\s+(?:den\s+|die\s+|das\s+)?|per\s+(?:il\s+|la\s+|lo\s+|i\s+|le\s+)?)",
    re.IGNORECASE,
)
HEADING_START = re.compile(
    r"^(?:for\s|برای\s|واسه\s|مواد\s+لازم|مواد\b|ingredients?\b|طرز\s+تهیه|دستور|method\b|instructions?\b|directions?\b"
    r"|steps?\b|sauce\b|dough\b|filling\b|marinade\b|سس\b|خمیر\b|مواد\s+داخل|نکات|نکته|tips?\b|notes?\b"
    r"|ingredientes\b|ingr[ée]dients\b|zutaten\b|ingredienti\b|malzemeler\b|المكونات|المقادير|مكونات|مقادير"
    r"|para\s|pour\s|f[üu]r\s|per\s|طريقة|preparaci[oó]n|pr[ée]paration|zubereitung|preparazione|modo\s+de|yap[ıi]l[ıi][şs][ıi])",
    re.IGNORECASE,
)
TIP_WORDS = re.compile(
    r"(?:نکات|نکته|ترفند|\btips?\b|\bnotes?\b|\bconsejos\b|\bnotas\b|\btrucos\b|\bastuces\b|\bconseils\b|\btipps\b"
    r"|\bhinweise\b|\bconsigli\b|\bdicas\b|\b[iİ]pu[çc]lar[ıi]\b|\bnotlar\b|نصائح|ملاحظات)",
    re.IGNORECASE,
)
METHOD_WORDS = re.compile(
    # "زمان پخت و درجه" (cooking time and temperature) and the like hold the method, not ingredients
    r"^(?:طرز\s+تهیه|دستور\s+پخت|دستور\s+تهیه|زمان\s+پخت|روش\s+پخت|طرز\s+پخت|نحوه\s+پخت|مراحل|method\b|instructions?\b|directions?\b|steps?\b|preparaci[oó]n\b|elaboraci[oó]n\b"
    r"|modo\s+de\s+(?:preparaci[oó]n|preparo|fazer)\b|instrucciones\b|pasos\b|pr[ée]paration\b|[ée]tapes\b|zubereitung\b"
    r"|anleitung\b|preparazione\b|procedimento\b|preparo\b|yap[ıi]l[ıi][şs][ıi]\b|haz[ıi]rlan[ıi][şs][ıi]\b|طريقة|التحضير)",
    re.IGNORECASE,
)
# The heading of the main ingredient list. It may carry a number: "مواد لازم برای ۸ نفر:", "Ingredients (serves 4):".
MAIN_INGREDIENTS = re.compile(
    r"^(?:مواد\s+لازم|مواد\b|ingredients?\b|ingredientes\b|ingr[ée]dients\b|zutaten\b|ingredienti\b|malzemeler\b"
    r"|المكونات|المقادير|مكونات|مقادير)",
    re.IGNORECASE,
)
# A line with a number in it: an amount, in Persian or Western digits.
HAS_NUMBER = re.compile(r"\d|[۰-۹½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞]")


# and a number that isn't one: "Prep time 15 minutes", "Serves 4", "4.8 (120 reviews)", or a 15 on a line of its own
_NO_AMOUNT = re.compile(
    r"^[\W\d_]*$|^\W*[\d\W]+\s*(?:mins?|minutes?|hours?|hrs?|h|days?|people|persons?|portions?|servings?)\b\W*$|\b(?:serves|servings?:?\s*\d|yields?|makes \d|prep|(?:cook(?:ing)?|total|active|rest(?:ing)?|bak(?:e|ing)) time"
    r"|comments?|reviews?|ratings?|votes?|likes?|views?|followers?|k?cal(?:ories)?\b|\d stars?(?! anise)|(?:jan|febr)uary|march \d|april|june|july|august|(?:septem|octo|novem|decem)ber|(?:19|20)\d\d)\b",
    re.IGNORECASE)


def is_amount(line: str) -> bool:
    return bool(HAS_NUMBER.search(line)) and not _NO_AMOUNT.search(line)


def is_plain_ingredients_heading(name: str) -> bool:
    """ "مواد لازم", "Ingredients", "مواد لازم برای ۸ نفر", "Zutaten für 4 Personen": the recipe's one ingredient
    list, which needs no group name. "مواد اولیه" (the main ingredients) or "Ingredients for the sauce" name a
    group and keep it (seen 2026-12-18: a chicken ham lost its "مواد اولیه" heading)."""
    found = MAIN_INGREDIENTS.match(name)
    if not found:
        return False
    rest = name[found.end():].strip(" :-–()")
    return not rest or (bool(HAS_NUMBER.search(rest)) and len(rest.split()) <= 4)
# The pipeline puts a video's spoken words after the caption under this line.
SPOKEN_HEADING = "What is said in the video:"
# And what an AI saw in it (screen.py).
WRITTEN_HEADING = "What is written on the screen in the video:"
DONE_HEADING = "What is done in the video:"
VIDEO_HEADINGS = (SPOKEN_HEADING, WRITTEN_HEADING, DONE_HEADING)
NOT_LETTERS = re.compile(r"[^\w\s'’&/\-\u0600-\u06FF\u200c]", re.UNICODE)


@dataclass
class Part:
    name: str
    text: str
    kind: str  # "part" (its own ingredients), "tips", or "method"


def _plain(line: str) -> str:
    return re.sub(r"\s+", " ", NOT_LETTERS.sub(" ", line)).strip(" -–")


def heading(line: str) -> str | None:
    """The heading's words if this line is a short part heading, else None."""
    plain = _plain(line)
    words = plain.split()
    if not words or len(words) > 6 or (HAS_NUMBER.search(plain) and not MAIN_INGREDIENTS.match(plain)):
        return None
    if POINTERS.search(line) or HEADING_START.match(plain):
        return plain
    return None


_MARK = re.compile(r"^[^\w\s#@\"'(]")


def _in_a_list(lines: list[str]) -> set[int]:
    """Which lines are points of a list: the line before or after starts with the same mark. "•Salt & pepper" between
    "•1 tsp honey" and "•1 egg" is something to put in, and not the heading of a part."""
    marks = [(at, line[0]) for at, line in enumerate(lines) if line and _MARK.match(line)]
    filled = [at for at, line in enumerate(lines) if line]
    place = {at: n for n, at in enumerate(filled)}
    return {at for one, other in zip(marks, marks[1:]) if one[1] == other[1] and place[other[0]] - place[one[0]] == 1 for at in (one[0], other[0])}


def split_parts(text: str) -> list[Part]:
    """The caption's parts in order.

    Text before the first heading is the post's intro and is left out, unless it holds amounts: then it is the
    ingredient list and becomes a part with no name. Headings after a tips heading ("نکته‌های امتحانی:", "Tips:")
    are sections of the tips, not parts with their own ingredients (seen 2026-12-18: a lasagne whose tips had
    "سس قرمز:", "گوشت:" and "سس بشامل:" was read as three parts and its real ingredient list was dropped).
    """
    lines = [line.strip() for line in text.splitlines()]
    parts: list[Part] = []
    intro: list[str] = []
    name: str | None = None
    body: list[str] = []
    in_tips = False

    def close():
        if name is not None and any(body):
            if name in VIDEO_HEADINGS:
                kind = "method"
            elif TIP_WORDS.search(name) or (in_tips and not MAIN_INGREDIENTS.match(name)):
                kind = "tips"
            else:
                kind = "method" if METHOD_WORDS.match(name) else "part"
            if name in VIDEO_HEADINGS:
                cleaned = "the video"
            elif is_plain_ingredients_heading(name):
                cleaned = ""
            else:
                cleaned = LEADING_WORDS.sub("", name).strip() or name
            parts.append(Part(cleaned, "\n".join(line for line in body if line), kind))

    listed = _in_a_list(lines)
    for at, line in enumerate(lines):
        if not line:
            continue
        # a point of a list can still be a heading, when it ends like one: "• For the sauce:"
        point = at in listed and not re.search(r"[:：👇⬇↓]\W*$", line)
        found = line if line in VIDEO_HEADINGS else None if point else heading(line)
        if found is not None:
            close()
            if found in VIDEO_HEADINGS or MAIN_INGREDIENTS.match(found) or METHOD_WORDS.match(found):
                in_tips = False
            elif TIP_WORDS.search(found):
                in_tips = True
            name, body = found, []
        elif name is not None:
            if line.startswith("#") or line.startswith("@"):
                continue
            body.append(line)
        else:
            intro.append(line)
    close()
    if sum(1 for line in intro if is_amount(line)) >= 2:
        parts.insert(0, Part("", "\n".join(intro), "part"))
    return parts


def has_several_parts(parts: list[Part]) -> bool:
    return sum(1 for part in parts if part.kind == "part") >= 2
