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
LEADING_WORDS = re.compile(r"^(?:for\s+(?:the\s+)?|برای\s+|واسه\s+)", re.IGNORECASE)
HEADING_START = re.compile(
    r"^(?:for\s|برای\s|واسه\s|مواد\s+لازم|مواد\b|ingredients?\b|طرز\s+تهیه|دستور|method\b|instructions?\b|directions?\b"
    r"|steps?\b|sauce\b|dough\b|filling\b|marinade\b|سس\b|خمیر\b|مواد\s+داخل|نکات|نکته|tips?\b|notes?\b)",
    re.IGNORECASE,
)
TIP_WORDS = re.compile(r"(?:نکات|نکته|ترفند|\btips?\b|\bnotes?\b)", re.IGNORECASE)
METHOD_WORDS = re.compile(r"^(?:طرز\s+تهیه|دستور\s+پخت|method\b|instructions?\b|directions?\b|steps?\b)", re.IGNORECASE)
# The pipeline puts a video's spoken words after the caption under this line.
SPOKEN_HEADING = "What is said in the video:"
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
    if not words or len(words) > 6 or re.search(r"\d|[۰-۹]", plain):
        return None
    if POINTERS.search(line) or HEADING_START.match(plain):
        return plain
    return None


def split_parts(text: str) -> list[Part]:
    """The caption's parts in order. Text before the first heading is left out (it is the post's intro)."""
    lines = [line.strip() for line in text.splitlines()]
    parts: list[Part] = []
    name: str | None = None
    body: list[str] = []

    def close():
        if name is not None and any(body):
            if name == SPOKEN_HEADING:
                kind = "method"
            else:
                kind = "tips" if TIP_WORDS.search(name) else "method" if METHOD_WORDS.match(name) else "part"
            cleaned = "the video" if name == SPOKEN_HEADING else LEADING_WORDS.sub("", name).strip() or name
            parts.append(Part(cleaned, "\n".join(line for line in body if line), kind))

    for line in lines:
        if not line:
            continue
        found = SPOKEN_HEADING if line == SPOKEN_HEADING else heading(line)
        if found is not None:
            close()
            name, body = found, []
        elif name is not None:
            if line.startswith("#") or line.startswith("@"):
                continue
            body.append(line)
    close()
    return parts


def has_several_parts(parts: list[Part]) -> bool:
    return sum(1 for part in parts if part.kind == "part") >= 2
