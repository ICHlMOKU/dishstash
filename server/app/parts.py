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
    if re.match(r"^(?:توضیحات|کپشن)\b", plain):  # "the description is here 👇"
        return None
    if not words or len(words) > 6 or (HAS_NUMBER.search(plain) and not MAIN_INGREDIENTS.match(plain)):
        return None
    if POINTERS.search(line) or HEADING_START.match(plain):
        return plain
    return None


# what a serving has in it: for the notes, and no part with ingredients of its own
FACTS = re.compile(
    r"^(?:ارزش\s+(?:غذایی|تغذیه)|کالری|nutrition(?:al)?\b|macros?\b|calories\b|n[äa]hrwerte?\b|valeurs?\s+nutri|valor(?:es)?\s+nutri|valori\s+nutri|besin\s+de[ğg]er)", re.IGNORECASE)
_COUNTED = re.compile(r"کالری|پروتئین|چربی|کربوهیدرات|فیبر|\bfat\b|\bfib(?:re|er)\b|\bk?cal(?:ories)?\b|\bprotein|\bcarbs?\b|\bprot[ée]ines?\b|\bprote[ií]nas?\b|\beiwei[sß]", re.IGNORECASE)
# "1. Classic chicken sandwich (2 pieces)", "۲. …", "3️⃣ …"
_NUMBERED = re.compile(r"^\W*[\d۰-۹٠-٩]{1,2}\s*(?:[.)\-–:]|\ufe0f?\u20e3)\s*(?=[^\d۰-۹٠-٩\s])")
_STARTS_WITH_AMOUNT = re.compile(
    r"^[^\w(]*(?:[\d۰-۹½⅓⅔¼¾][\d۰-۹½⅓⅔¼¾.,٫/ \-–]*(?![\d۰-۹½⅓⅔¼¾.,٫/ \-–]|\s*(?:min|sec|hour|hr|h\b|°|degree|c\b|f\b|times|دقیقه|ساعت|درجه|بار))|[^:：.]{2,40}[:：]\s*[\d۰-۹½⅓⅔¼¾])", re.IGNORECASE)
_FOR_HOW_MANY = re.compile(r"نفر|دقیقه|ساعت|درجه")


def _title(line: str) -> str:
    """The words of a line that could be the name of a dish above its list, or ""."""
    words = re.sub(r"\s+", " ", re.sub(r"[^\w\s'’&/()\-\u0600-\u06FF\u200c]", " ", _NUMBERED.sub("", line), flags=re.UNICODE)).strip(" -–")
    bare = re.sub(r"\([^)]*\)?", " ", words)
    if (not bare.strip() or len(bare.split()) > 8 or HAS_NUMBER.search(bare) or line.rstrip().endswith((".", "!", "?", "؟"))
            or _NO_AMOUNT.search(bare) or _FOR_HOW_MANY.search(words) or METHOD_WORDS.match(words) or TIP_WORDS.search(words) or FACTS.match(words)):
        return ""
    return words


def titles(lines: list[str]) -> dict[int, str]:
    """Several dishes in one post, each with its name above its own list: which lines are those names.

    A name has a number in front of it, or there are two or more such lists (seen 2027-01-02: three chicken sandwiches, "1. Classic
    (2 pieces)", were read as one long list of which the AI gave back the first four lines)."""
    found: dict[int, tuple[str, bool, bool]] = {}
    in_method, listed = False, _in_a_list(lines)
    for at, line in enumerate(lines):
        above = heading(line) if line else None
        if above and not _MARK.match(line):
            in_method = bool(METHOD_WORDS.match(above) or TIP_WORDS.search(above))
        if not line or line in VIDEO_HEADINGS or line[0] in "#@":
            continue
        numbered = bool(_NUMBERED.match(line))
        name = _title(line)
        if not name or (not numbered and (at in listed or (at and lines[at - 1]))):
            continue
        below = []
        start = at + 1
        while start < len(lines) - 1 and not lines[start] and _MARK.match(lines[start + 1] or lines[start]):
            start += 1  # an empty line between the name and its list
        for here, other in enumerate(lines[start:], start):
            if not other and below and here + 1 < len(lines) and lines[here + 1][:1] == below[-1][0] and _MARK.match(below[-1]):
                continue  # one between two points of the same list
            if not other or _NUMBERED.match(other):
                break
            below.append(other)
        marked = sum(1 for other in below if _MARK.match(other)) * 2 > len(below)
        # among the steps, "2. Bake" with "- 20 minutes at 220°" under it is no dish; a next dish with its amounts is
        if sum(1 for other in below if is_amount(other) and (not in_method or _STARTS_WITH_AMOUNT.match(other))) >= 2:
            found[at] = (name, numbered, marked)
    return {at: name for at, (name, numbered, marked) in found.items() if len(found) > 1 or (numbered and marked)}


_TIMES = "cup cups tbsp tsp tablespoon tablespoons teaspoon teaspoons gram grams ml kg lb lbs oz small medium large taste fresh the and for with plus"
_NOT_A_FOOD = set((_TIMES + " قاشق غذاخوری چای خوری سوپخوری گرم عدد پیمانه لیوان مقدار لازم خرد شده رنده سهم خام برای").split())


def _letters(line: str) -> set[str]:
    return {word[:4] for word in re.findall(r"[^\W\d_]{3,}", line.lower()) if word not in _NOT_A_FOOD}  # "mayo" is "mayonnaise"


def put_back(written: list[str], read: list[str]) -> tuple[list[str], list[tuple[int, str]]]:
    """The ingredients an AI read, with those it left out of the written list put back in their places; and where and which those
    are. Every line it read answers for one written line, so olive oil doesn't answer for the olives too."""
    there = [_letters(line) for line in read]
    words = [_letters(line) for line in written]
    pairs = sorted(((len(one & other) * 2 / (len(one) + len(other)), -at, -n) for at, one in enumerate(words) for n, other in enumerate(there)
                    if len(one & other) * 2 > min(len(one), len(other))), reverse=True)
    place: dict[int, int] = {}
    for _, at, n in pairs:
        if -at not in place and -n not in place.values():
            place[-at] = -n
    if read and not place:  # it's in other words altogether, such as another language
        return list(read), []
    missing: dict[int, list[str]] = {}  # behind which line that was read (-1: in front of them all)
    after = -1
    for at, line in enumerate(written):
        if at in place:
            after = place[at]
        elif words[at]:
            missing.setdefault(after, []).append(_amount_first(line))
    result, lost = [], []
    for n in range(-1, len(read)):
        result += read[n:n + 1] if n >= 0 else []
        for line in missing.get(n, []):
            lost.append((len(result), line))
            result.append(line)
    return result, lost


def _amount_first(line: str) -> str:
    """"Salt: 1 tsp" as "1 tsp Salt", the way the AI writes them and the app counts with them."""
    found = re.match(r"^([^:：\d۰-۹٠-٩]{2,}?)\s*[:：]\s*(\D{0,2}[\d۰-۹٠-٩½⅓⅔¼¾].{0,40})$", line)
    return f"{found.group(2).strip()} {found.group(1).strip()}" if found else line


def same_line(written: str, line: str) -> bool:
    return line in (written, _amount_first(written))


def unwrap(text: str) -> str:
    """Copied from a narrow screen, "* 300 g low-moisture" and "mozzarella" are two lines. Only behind a mark or a number, and only
    when it goes on with a small letter: "salt" can be a line of its own in a list without marks."""
    out: list[str] = []
    going = False
    for line in text.splitlines():
        bare = line.strip()
        if going and bare and (bare[0].islower() or bare[0] in "&+(") and not out[-1].endswith((".", ":", "!", "?")):
            out[-1] = f"{out[-1]} {bare}"
            continue
        going = bool(bare) and bool(_MARK.match(bare) or _NUMBERED.match(bare))
        out.append(line)
    return "\n".join(out)


def written_list(text: str) -> list[str]:
    """The lines of a part that are written out as a list with marks, and a short one right under it that lost its mark."""
    lines: list[str] = []
    for line in filter(None, map(str.strip, text.splitlines())):
        # "* 300 g low-moisture" and, on the next line of a narrow screen, "mozzarella"
        if lines and _MARK.match(lines[-1]) and line[0].islower() and len(line.split()) <= 2:
            lines[-1] = f"{lines[-1]} {line}"
        else:
            lines.append(line)
    listed = _in_a_list(lines)
    return [re.sub(r"^\W+(?=\w)", "", line) if at in listed else line for at, line in enumerate(lines)
            if at in listed or (at - 1 in listed and len(line.split()) <= 12 and not line.endswith((".", ":", "!")) and not _NUMBERED.match(line))]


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
    before_facts: str | None = None
    in_facts = False

    def close():
        if name is not None and any(body):
            if name in VIDEO_HEADINGS:
                kind = "method"
            elif in_facts:
                kind = "facts"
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
    named = titles(lines)
    for at, line in enumerate(lines):
        if not line:
            continue
        if name in VIDEO_HEADINGS:  # what was seen and said has no headings: "the chicken is put on the bread:" isn't a part
            body.append(line)
            continue
        if at in named:
            close()
            name, body, in_tips, in_facts = named[at], [], False, False
            continue
        if FACTS.match(_plain(line)) and not in_facts:
            close()
            before_facts, in_facts = name, True
            name, body = _plain(line), [line]
            continue
        if in_facts:
            under = next((other for other in lines[at + 1:] if other), "")
            if (HAS_NUMBER.search(line) and _COUNTED.search(line)) or (len(line.split()) <= 4 and not HAS_NUMBER.search(line) and _COUNTED.search(under)):
                body.append(line)
                continue
            if line[0] in "#@":
                continue
            close()
            in_facts, name, body = False, before_facts, []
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
