"""Turn free text (a social caption, pasted text, scanned page) into a recipe without AI."""

from __future__ import annotations

import re
import unicodedata

from .ingredients import parse_ingredient
from .parts import LEADING_WORDS, METHOD_WORDS, TIP_WORDS, is_plain_ingredients_heading
from .parts import heading as part_heading, split_parts, titles as part_titles

INGREDIENT_HEADINGS = re.compile(
    r"^(?:the\s+)?(?:ingredients?|ingredient\s+list|what\s+you(?:'|’)?ll\s+need|you(?:'|’)?ll\s+need|"
    r"you\s+will\s+need|what\s+you\s+need|shopping\s+list|grocery\s+list"
    # Spanish/Portuguese, French, German, Italian, Turkish, Arabic
    r"|ingredientes|ingr[ée]dients|zutaten|ingredienti|malzemeler|المكونات|المقادير|مكونات|مقادير"
    r")\b\s*(?:\(.*\))?\s*[:\-–]?\s*(?P<rest>.*)$",
    re.IGNORECASE,
)
STEP_HEADINGS = re.compile(
    r"^(?:the\s+)?(?:method|instructions?|directions?|steps?|how\s+to\s+make(?:\s+it)?|how\s+to|"
    r"preparation|prep(?:aration)?\s+steps|to\s+make|recipe\s+steps|cooking\s+steps|process"
    r"|preparaci[oó]n|elaboraci[oó]n|modo\s+de\s+(?:preparaci[oó]n|preparo|fazer)|instrucciones|pasos"
    r"|pr[ée]paration|[ée]tapes|zubereitung|anleitung|preparazione|procedimento|preparo"
    r"|yap[ıi]l[ıi][şs][ıi]|haz[ıi]rlan[ıi][şs][ıi]|طريقة\s+التحضير|طريقة\s+العمل|الطريقة|التحضير"
    r")\b\s*[:\-–]?\s*(?P<rest>.*)$",
    re.IGNORECASE,
)
# "For the sauce", "Para la salsa", "Pour la pâte", "Für den Teig", "Per il sugo"
FOR_WORDS = (
    r"(?:for\s+(?:the\s+)?|para\s+(?:el\s+|la\s+|los\s+|las\s+|o\s+|a\s+)?|pour\s+(?:la\s+|le\s+|les\s+|l['’])?"
    r"|f[üu]r\s+(?:den\s+|die\s+|das\s+)?|per\s+(?:il\s+|la\s+|lo\s+|i\s+|le\s+|l['’])?)"
)
# a heading's name: letters of any Latin-script language, e.g. "Sauce", "Crème", "Füllung"
HEADING_NAME = r"(?P<name>[^\W\d_][^\W\d_ '&/-]{0,39}(?:[ '&/-]+[^\W\d_]+){0,5})"
GROUP_HEADING = re.compile(rf"^(?:{FOR_WORDS})?{HEADING_NAME}\s*:\s*$", re.IGNORECASE)
FOR_THE_HEADING = re.compile(rf"^{FOR_WORDS}{HEADING_NAME}\s*:?\s*$", re.IGNORECASE)
NOTE_HEADINGS = re.compile(
    r"^(?:notes?|tips?|storage|to\s+serve|serving\s+suggestions?"
    r"|consejos|notas|trucos|astuces|conseils|tipps|hinweise|consigli|dicas|[iİ]pu[çc]lar[ıi]|notlar|نصائح|ملاحظات"
    r")\b\s*[:\-–]?\s*(?P<rest>.*)$",
    re.IGNORECASE,
)
STEP_NUMBER = re.compile(r"^\s*(?:step\s*)?(\d{1,2})\s*[.):\-–]\s*|^\s*step\s*(\d{1,2})\s*", re.IGNORECASE)
BULLET = re.compile(r"^\s*(?:[-•*▪●◦‣–—+>~]|‣|⁃)\s*")
SERVES = re.compile(r"\b(?:serves|servings?|makes|yield(?:s)?|portions?|feeds)\s*[:\-]?\s*(?:about\s+)?(\d{1,3})(?:\s*[-–to]+\s*(\d{1,3}))?", re.IGNORECASE)
SERVES_AFTER = re.compile(
    r"\b(\d{1,3})\s*(?:servings|serves|portions|people|personas|porciones|raciones|personnes|portions|personen|portionen"
    r"|persone|porzioni|pessoas|porções|kişilik|أشخاص|حصص)\b",
    re.IGNORECASE,
)
# "pour 4 personnes :", "(4 personas)" after an ingredients heading are the servings, not an ingredient
SERVINGS_AFTER_HEADING = re.compile(
    r"^\(?\s*(?:for|pour|para|f[üu]r|per|لـ|ل)?\s*\d{1,3}\s*(?:people|persons?|servings?|personnes?|personas?|porciones"
    r"|personen|portionen|persone|porzioni|pessoas|porções|kişilik|أشخاص|حصص|portions?)?\s*\)?\s*[:\-–]?\s*$",
    re.IGNORECASE,
)
# "مواد لازم برای ۸ نفر" (ingredients for 8 people)
SERVES_PERSIAN = re.compile(r"برای\s+(\d{1,3})\s+نفر")
TIME_PATTERNS = {
    "prep": re.compile(r"\bprep(?:aration)?(?:\s+time)?\s*[:\-]?\s*(?P<v>[\d.,½¼¾\s]+)\s*(?P<u>h(?:ou)?rs?|hr|h|min(?:ute)?s?|m)\b", re.IGNORECASE),
    "cook": re.compile(r"\bcook(?:ing)?(?:\s+time)?\s*[:\-]?\s*(?P<v>[\d.,½¼¾\s]+)\s*(?P<u>h(?:ou)?rs?|hr|h|min(?:ute)?s?|m)\b", re.IGNORECASE),
    "total": re.compile(r"\btotal(?:\s+time)?\s*[:\-]?\s*(?P<v>[\d.,½¼¾\s]+)\s*(?P<u>h(?:ou)?rs?|hr|h|min(?:ute)?s?|m)\b", re.IGNORECASE),
}
COOKING_VERBS = re.compile(
    r"\b(add|bake|beat|blend|boil|bring|brown|chop|combine|cook|cool|cover|cut|dice|drain|drizzle|fold|fry|"
    r"garnish|grate|grill|heat|knead|marinate|mash|melt|mix|place|pour|preheat|reduce|remove|rest|roast|"
    r"roll|saute|sauté|season|serve|simmer|slice|spread|sprinkle|stir|strain|toss|transfer|whisk|let|leave|"
    r"top|bring|layer|blitz|pulse|massage|wrap|flip|turn|squeeze|toast|soak|rinse|chill|freeze|enjoy)\b",
    re.IGNORECASE,
)


PROMO = re.compile(
    r"\b(?:follow\s+(?:me|us|@|for)|link\s+in\s+(?:my\s+)?bio|save\s+(?:this|it|for\s+later)|tag\s+(?:a|your)\s+friend|"
    r"share\s+(?:this|with)|subscribe|turn\s+on\s+(?:post\s+)?notifications|like\s+for\s+more|dm\s+me|"
    r"comment\s+(?:below|[\"“']?\w+[\"”']?\s+(?:and|for|to))|full\s+recipe\s+(?:on|at)\s+(?:my\s+)?(?:website|blog))",
    re.IGNORECASE,
)


def _strip_emoji(text: str, marker: str = " ") -> str:
    out = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat in ("So", "Sk", "Cs") or ch in "‍️︎":
            out.append(marker)
        else:
            out.append(ch)
    return re.sub(r"[ \t]+", " ", "".join(out)).strip()


def _title_from(raw: str) -> str:
    """Take the name part of a caption's first line, e.g. 'Lemon Pasta 🍋 save this!' -> 'Lemon Pasta'."""
    marked = _strip_emoji(raw, "⁣")
    marked = BULLET.sub("", marked)
    chunks = re.split(r"⁣+|\s[|•–—-]\s|!+|\?+|(?<=[a-z])\.\s", marked)
    for chunk in chunks:
        chunk = chunk.strip(" .:-–,⁣")
        if len(chunk.split()) >= 2 and not PROMO.search(chunk):
            return chunk
    return _strip_emoji(raw).strip(" .!:-–")


def _clean_line(line: str) -> str:
    line = _strip_emoji(line)
    line = BULLET.sub("", line)
    line = re.sub(r"^\[\s?\]\s*|^☐\s*|^✓\s*|^✔\s*", "", line)
    return line.strip(" \t*_")


PERSIAN_LETTERS = re.compile(r"[\u0600-\u06FF]")



def _persian_heading(raw: str) -> tuple[str, str | None] | None:
    """A Persian part heading, e.g. "برای کوبیده مرغ ✅👇", "مواد لازم:", "طرز تهیه 👇" or "❌نکات مهم❌".

    Returns (section, group name): "ingredients" with the part's name, "steps", or "notes".
    English headings keep their own rules below; this only looks at lines with Persian or Arabic letters.
    """
    if not PERSIAN_LETTERS.search(raw):
        return None
    name = part_heading(raw)
    if name is None:
        return None
    if TIP_WORDS.search(name):
        return "notes", None
    if METHOD_WORDS.match(name):
        return "steps", None
    group = LEADING_WORDS.sub("", name).strip()
    # "مواد لازم برای ۸ نفر" is the one list, no group name; "مواد اولیه" names a group
    return "ingredients", (None if not group or is_plain_ingredients_heading(group) else group)


def _is_hashtag_line(line: str) -> bool:
    words = line.split()
    if not words:
        return False
    tags = sum(1 for w in words if w.startswith("#") or w.startswith("@"))
    return tags / len(words) >= 0.6


def _looks_like_ingredient(line: str) -> bool:
    if len(line) > 110:
        return False
    parsed = parse_ingredient(line)
    if parsed.low is not None and not STEP_NUMBER.match(line):
        return True
    lowered = line.lower()
    if re.match(r"^(?:a\s+)?(?:pinch|dash|handful|splash|drizzle|sprinkle|knob)\s+of\b", lowered):
        return True
    if re.search(r"\b(?:to taste|for garnish|for serving|optional)\b", lowered) and len(line) < 60:
        return True
    return False


def _looks_like_step(line: str) -> bool:
    if STEP_NUMBER.match(line):
        return True
    words = line.split()
    if len(words) >= 6 and COOKING_VERBS.search(line):
        return True
    return False


def _is_meta_line(line: str) -> bool:
    """Lines like 'Serves 4 | Prep 10 min | Cook 25 min' hold facts, not steps."""
    if len(line) > 90:
        return False
    if not (SERVES.search(line) or SERVES_AFTER.search(line) or any(p.search(line) for p in TIME_PATTERNS.values())):
        return False
    leftover = SERVES.sub(" ", line)
    leftover = SERVES_AFTER.sub(" ", leftover)
    for pattern in TIME_PATTERNS.values():
        leftover = pattern.sub(" ", leftover)
    leftover = re.sub(r"\b(?:time|mins?|minutes?|hours?|hrs?|people|persons?)\b", " ", leftover, flags=re.IGNORECASE)
    return len(re.sub(r"[^A-Za-z]", "", leftover)) < 10


def _minutes(value: str, unit: str) -> int | None:
    value = value.replace("½", ".5").replace("¼", ".25").replace("¾", ".75").replace(",", ".").strip()
    value = re.sub(r"\s+", "", value)
    try:
        number = float(value)
    except ValueError:
        return None
    if unit.lower().startswith("h"):
        return int(round(number * 60))
    return int(round(number))


def _split_inline_list(text: str) -> list[str]:
    parts = re.split(r"\s*(?:[,;•|]|\s-\s)\s*", text)
    return [p.strip() for p in parts if p.strip()]


def _sentences(paragraph: str) -> list[str]:
    pieces = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", paragraph.strip())
    return [p.strip() for p in pieces if p.strip()]


def parse_text(text: str, title_hint: str | None = None) -> dict:
    """Return a recipe dict with title, description, servings, times, ingredients and steps."""
    text = text.replace("\r", "\n")
    # one-line captions (common on TikTok) hide headings mid-line: break them out
    text = re.sub(
        r"(?<=\S)[ \t]+(?=(?:ingredients?|method|instructions?|directions?|steps?|how to make(?: it)?|you(?:'|’)?ll need)\s*:)",
        "\n",
        text,
        flags=re.IGNORECASE,
    )
    fixed_lines = []
    for line in text.split("\n"):
        if len(line) > 120:
            line = re.sub(r"\s+(?=(?:step\s*)?\d{1,2}[.)]\s+[A-Z])", "\n", line)
        fixed_lines.append(line)
    raw_lines = "\n".join(fixed_lines).split("\n")
    # some captions put the whole recipe on one line separated by bullets
    expanded: list[str] = []
    for raw in raw_lines:
        if raw.count("•") >= 3:
            expanded.extend(part for part in raw.split("•"))
        else:
            expanded.append(raw)

    # calories and protein go to the notes, wherever they are
    facts = [line for part in split_parts("\n".join(expanded)) if part.kind == "facts" for line in part.text.splitlines()]
    expanded = [raw for raw in expanded if raw.strip() not in facts]

    lines: list[str] = []
    raw_for: dict[str, str] = {}
    for raw in expanded:
        if _is_hashtag_line(raw.strip()):
            continue
        cleaned = _clean_line(raw)
        cleaned = re.sub(r"(?:\s#[\w؀-ۿ]+)+\s*$", "", cleaned).strip()
        is_first = not any(lines)
        if cleaned and not is_first and PROMO.search(cleaned) and not _looks_like_ingredient(cleaned) and len(cleaned) < 160:
            continue
        if cleaned:
            lines.append(cleaned)
            raw_for.setdefault(cleaned, raw)
        else:
            lines.append("")

    full = "\n".join(lines)
    servings = None
    yields_text = ""
    m = SERVES.search(full) or SERVES_AFTER.search(full) or SERVES_PERSIAN.search(full)
    if m:
        servings = int(m.group(1))
        yields_text = m.group(0).strip()

    times: dict[str, int | None] = {"prep": None, "cook": None, "total": None}
    for key, pattern in TIME_PATTERNS.items():
        tm = pattern.search(full)
        if tm:
            times[key] = _minutes(tm.group("v"), tm.group("u"))

    ingredients: list[dict] = []
    steps: list[dict] = []
    notes: list[str] = []
    intro: list[str] = []

    section = None  # None | "ingredients" | "steps" | "notes"
    group: str | None = None
    saw_heading = False

    strict = [raw.strip() for raw in expanded]
    named = {strict[at]: name for at, name in part_titles(strict).items()}

    for line in lines:
        if line and raw_for.get(line, line).strip() in named:
            section, group, saw_heading = "ingredients", named[raw_for.get(line, line).strip()], True
            continue
        # "Zutaten für 4 Personen:" holds the servings but is still the ingredients heading
        if not line or (_is_meta_line(line) and not INGREDIENT_HEADINGS.match(line)):
            continue
        ing_head = INGREDIENT_HEADINGS.match(line)
        step_head = STEP_HEADINGS.match(line)
        note_head = NOTE_HEADINGS.match(line)
        if ing_head and len(line) < 140:
            section = "ingredients"
            saw_heading = True
            group = None
            rest = ing_head.group("rest").strip()
            if rest and not SERVINGS_AFTER_HEADING.match(rest):
                for item in _split_inline_list(rest):
                    ingredients.append({"text": item, "group": group})
            continue
        if step_head and len(line) < 140 and not _looks_like_ingredient(line):
            rest = step_head.group("rest").strip()
            # "Steps to success" style sentences are not headings
            if rest and len(rest.split()) > 3 and not rest[:1].isdigit():
                pass
            else:
                section = "steps"
                saw_heading = True
                group = None
                if rest:
                    steps.append({"text": rest, "group": None})
                continue
        if note_head and len(line) < 140 and section in ("steps", "ingredients"):
            section = "notes"
            rest = note_head.group("rest").strip()
            if rest:
                notes.append(rest)
            continue

        persian_head = _persian_heading(raw_for.get(line, line))
        if persian_head is not None and section == "notes" and persian_head == ("ingredients", persian_head[1]) and persian_head[1]:
            # "سس قرمز:" under "نکته‌های امتحانی:" is a section of the tips, not a new part of the recipe
            notes.append(persian_head[1])
            continue
        if persian_head is not None:
            saw_heading = True
            section, name = persian_head
            group = name if section == "ingredients" else None
            continue

        if section == "ingredients":
            for_head = FOR_THE_HEADING.match(line)
            grp = GROUP_HEADING.match(line)
            if for_head and not _looks_like_ingredient(line):
                group = for_head.group("name").strip().capitalize()
                continue
            if grp and not _looks_like_ingredient(line) and len(line.split()) <= 5:
                group = grp.group("name").strip().capitalize()
                continue
            if _looks_like_step(line) and not _looks_like_ingredient(line) and len(line.split()) > 8:
                section = "steps"
                steps.append({"text": STEP_NUMBER.sub("", line).strip(), "group": None})
                continue
            ingredients.append({"text": line, "group": group})
            continue
        if section == "steps":
            body = STEP_NUMBER.sub("", line).strip()
            if not body:
                continue
            if steps and not STEP_NUMBER.match(line) and len(body.split()) <= 3 and not body.endswith("."):
                # short trailing words usually continue the previous step
                steps[-1]["text"] = f"{steps[-1]['text']} {body}".strip()
                continue
            steps.append({"text": body, "group": None})
            continue
        if section == "notes":
            notes.append(line)
            continue
        intro.append(line)

    if not saw_heading:
        # no headings at all: classify each line on its own
        intro = []
        group = None
        for line in lines:
            if not line or _is_meta_line(line):
                continue
            for_head = FOR_THE_HEADING.match(line)
            grp = GROUP_HEADING.match(line)
            if (for_head or (grp and len(line.split()) <= 4)) and not _looks_like_ingredient(line) and (ingredients or intro):
                group = (for_head or grp).group("name").strip().capitalize()
                continue
            if _looks_like_ingredient(line):
                ingredients.append({"text": line, "group": group})
            elif _looks_like_step(line):
                body = STEP_NUMBER.sub("", line).strip()
                steps.append({"text": body, "group": None})
            else:
                intro.append(line)

    # a single long paragraph of method gets split into sentences
    if len(steps) == 1 and (len(steps[0]["text"]) > 160 or len(_sentences(steps[0]["text"])) >= 3):
        steps = [{"text": s, "group": None} for s in _sentences(steps[0]["text"])]

    title = (title_hint or "").strip()
    description = ""
    title_line = ""
    if not title:
        for candidate in intro:
            if SERVES.search(candidate) and len(candidate) < 25:
                continue
            title_line = candidate
            title = _title_from(raw_for.get(candidate, candidate))
            break
    if title:
        title = re.split(r"(?<=[.!?])\s", title, maxsplit=1)[0].strip(" .!:-–")
        if len(title) > 90:
            title = title[:87].rsplit(" ", 1)[0] + "…"
    remaining_intro = [line for line in intro if line != title_line and line.strip(" .!:-–") != title]
    if remaining_intro:
        description = " ".join(remaining_intro[:3])
        if len(description) > 400:
            description = description[:397].rsplit(" ", 1)[0] + "…"

    return {
        "title": title or "Untitled recipe",
        "description": description,
        "servings": servings,
        "yields_text": yields_text,
        "prep_minutes": times["prep"],
        "cook_minutes": times["cook"],
        "total_minutes": times["total"],
        "ingredients": ingredients,
        "steps": steps,
        "notes": "\n".join([*notes, *facts]),
    }


def has_recipe(parsed: dict) -> bool:
    return len(parsed.get("ingredients") or []) >= 2


def find_urls(text: str) -> list[str]:
    return re.findall(r"https?://[^\s<>\"')\]]+", text or "")
