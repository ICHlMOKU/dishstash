"""Saves recipe photos into the data folder, resized so the app stays quick."""

from __future__ import annotations

import io
import logging
import secrets

import httpx
from PIL import Image, ImageOps

from . import cloud, db

log = logging.getLogger("dishstash.images")

BROWSER_UA = (
    "Mozilla/5.0 (Linux; Android 15; Pixel 9 Pro) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Mobile Safari/537.36"
)
MAX_BYTES = 20 * 1024 * 1024
MAX_SIDE = 1400


def save_bytes(data: bytes) -> str | None:
    try:
        image = Image.open(io.BytesIO(data))
        image = ImageOps.exif_transpose(image)
        if image.mode not in ("RGB", "L"):
            background = Image.new("RGB", image.size, (255, 255, 255))
            if image.mode in ("RGBA", "LA", "P"):
                image = image.convert("RGBA")
                background.paste(image, mask=image.split()[-1])
                image = background
            else:
                image = image.convert("RGB")
        elif image.mode == "L":
            image = image.convert("RGB")
        image.thumbnail((MAX_SIDE, MAX_SIDE))
        name = f"{secrets.token_hex(12)}.jpg"
        image.save(db.IMAGE_DIR / name, "JPEG", quality=85, optimize=True)
        return name
    except Exception as exc:  # broken or unsupported image files
        log.warning("Couldn't save image: %s", exc)
        return None


def download(url: str, referer: str | None = None) -> str | None:
    if not url or not url.startswith(("http://", "https://")):
        return None
    headers = {"User-Agent": BROWSER_UA, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"}
    if referer:
        headers["Referer"] = referer
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True, headers=headers) as client:
            with client.stream("GET", url) as response:
                if response.status_code != 200:
                    return None
                chunks = []
                size = 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        return None
                    chunks.append(chunk)
        return save_bytes(b"".join(chunks))
    except httpx.HTTPError as exc:
        log.info("Image download failed for %s: %s", url, exc)
        return None


def delete(name: str | None) -> None:
    if not name or "/" in name or ".." in name:
        return
    path = db.IMAGE_DIR / name
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass
    cloud.remove("images", name)
