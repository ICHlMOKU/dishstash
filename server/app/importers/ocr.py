"""Reads the text off photos of recipes (cookbook pages, cards, screenshots)."""

from __future__ import annotations

import difflib
import io
import logging
import re

from PIL import Image, ImageOps

from .. import ai_providers, images, parts
from . import ImportFailed

log = logging.getLogger("dishstash.ocr")


def image_to_text(data: bytes) -> str:
    try:
        import pytesseract
    except ImportError as exc:
        raise ImportFailed("Photo scanning isn't installed on the server.") from exc
    try:
        image = images.opened(data)
        image = ImageOps.exif_transpose(image)
    except Exception as exc:
        raise ImportFailed("That photo couldn't be opened.") from exc
    image = image.convert("L")
    width, height = image.size
    if max(width, height) < 1600:
        scale = 1600 / max(width, height)
        image = image.resize((int(width * scale), int(height * scale)), Image.LANCZOS)
    image = ImageOps.autocontrast(image)
    try:
        text = pytesseract.image_to_string(image, config="--psm 3", timeout=60)
    except Exception as exc:
        log.warning("OCR failed: %s", exc)
        raise ImportFailed("Couldn't read the text in that photo.") from exc
    return text.strip()


SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}
ai_providers.purpose(SCHEMA, "reading the photos")
SIDE = 1800  # of a picture an AI reads: the letters of a phone's screenshot stay sharp

PROMPT = """These {count} pictures show one recipe: pages of a book, a card, or screenshots of a message or a website.

Copy out all the text of the recipe, word for word, in its own language.
- Put the pictures in the order the text runs. Screenshots of a long message overlap: write what is on two of them once.
- Keep headings, and every ingredient and every step on a line of its own. A line that is only broken because the screen or page is \
narrow is one line.
- Keep every amount exactly as it is written, also fractions such as 1/3.
- Leave out what belongs to the phone or the app and not to the recipe: the time, names of people, buttons, menus, adverts.
- Don't add, translate or correct anything. When there is no recipe to read, answer with an empty text.
"""


def read_with_ai(photos: list[bytes]) -> str:
    """The recipe's text, read by an AI that can look at pictures. Raises AIUnavailable when none of them can."""
    shown = []
    for data in photos:
        try:
            image = ImageOps.exif_transpose(images.opened(data)).convert("RGB")
        except Exception as exc:
            raise ImportFailed("That photo couldn't be opened.") from exc
        image.thumbnail((SIDE, SIDE), Image.LANCZOS)
        out = io.BytesIO()
        image.save(out, "JPEG", quality=88)
        shown.append(out.getvalue())
    answer = ai_providers.chat(PROMPT.format(count=len(shown)), SCHEMA, 240.0, pictures=shown)
    return str(answer.get("text") or "").strip()


_POINT = re.compile(r"^[*•·▪‣◦-]\s+|^[*•]\s*(?=\w)")
_EMOJI = re.compile(r"^[^\w\s*•-]{1,2},?\s+(?=[A-Z][A-Z &]{2,}$)")  # what is left of "🧄 RANCH SAUCE": "@ RANCH SAUCE"
_NUMBER = re.compile(r"^\d{1,2}[.)]\s+")
_MISREAD = re.compile(r"^[x×¢«»°©®@+e]\s+(?=[\d½⅓¼¾A-Z])")  # what a "*" or "•" is now and then taken for


def put_together(pages: list[str]) -> str:
    """Screenshots of one long message as one text. Where two overlap it's written once, and the phone's own words above the one
    and below the other go with it. They can be in any order."""
    read = [[line.strip() for line in page.splitlines() if line.strip()] for page in pages]
    if sum(1 for lines in read for line in lines if _POINT.match(line)) >= 2:
        read = [[_POINT.sub("* ", _MISREAD.sub("* ", _EMOJI.sub("", line))) for line in lines] for lines in read]
    else:  # a page without a list: its empty lines say what belongs together
        return "\n\n".join(page.strip() for page in pages)
    whole: list[str] = []
    for lines in read:
        if not whole:
            whole = lines
            continue
        one = [re.sub(r"\W+", "", line).lower() or str(n) for n, line in enumerate(whole)]
        other = [re.sub(r"\W+", "", line).lower() or f"-{n}" for n, line in enumerate(lines)]
        other = [(difflib.get_close_matches(line, one, 1, 0.85) or [line])[0] for line in other]  # a letter read in two ways
        same = difflib.SequenceMatcher(None, one, other, autojunk=False).find_longest_match()
        if same.size < 2 or sum(len(line) for line in one[same.a:same.a + same.size]) < 16:
            whole = whole + lines
        elif same.a + same.size / 2 >= len(one) / 2 or same.b + same.size / 2 <= len(other) / 2:
            whole = whole[:same.a + same.size] + lines[same.b + same.size:]
        else:  # this one comes before it
            whole = lines[:same.b + same.size] + whole[same.a + same.size:]
    return _spaced(parts.unwrap("\n".join(whole)).splitlines())


def _spaced(lines: list[str]) -> str:
    """An empty line where a list ends and above the name of the next: the ones in a picture come and go."""
    out: list[str] = []
    for at, line in enumerate(lines):
        item, before = (bool(_POINT.match(one) or _NUMBER.match(one)) for one in (line, lines[at - 1] if at else ""))
        name = not item and at + 1 < len(lines) and bool(_POINT.match(lines[at + 1]) or _NUMBER.match(lines[at + 1]))
        if out and not item and (before or name):
            out.append("")
        out.append(line)
    return "\n".join(out)
