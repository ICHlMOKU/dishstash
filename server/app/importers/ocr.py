"""Reads the text off photos of recipes (cookbook pages, cards, screenshots)."""

from __future__ import annotations

import logging

from PIL import Image, ImageOps

from .. import images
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
