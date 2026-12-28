"""Saves recipe photos into the data folder, resized so the app stays quick."""

from __future__ import annotations

import io
import logging
import secrets

import httpx
from PIL import Image, ImageOps

from . import cloud, db, net

log = logging.getLogger("dishstash.images")

BROWSER_UA = (
    "Mozilla/5.0 (Linux; Android 15; Pixel 9 Pro) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Mobile Safari/537.36"
)
MAX_BYTES = 20 * 1024 * 1024
MAX_SIDE = 1400


MAX_PIXELS = 120_000_000  # above any phone's camera setting people use; more would take gigabytes to open


def opened(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    if image.width * image.height > MAX_PIXELS:
        raise ValueError(f"{image.width} × {image.height} is too big a picture")
    # a JPEG can be read at half, a quarter or an eighth of its size, which is all a recipe's photo needs
    image.draft(None, (2 * MAX_SIDE, 2 * MAX_SIDE))
    return image


def save_bytes(data: bytes) -> str | None:
    try:
        image = opened(data)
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
        with net.client(timeout=20.0, headers=headers) as client:
            with client.stream("GET", url) as response:
                if response.status_code != 200:
                    return None
                data = net.read_capped(response, MAX_BYTES, max_seconds=60)
        return save_bytes(data)
    except net.TooBig:
        log.info("Image at %s is too big", url)
        return None
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        log.info("Image download failed for %s: %s", url, net.blocked_reason(exc) or exc)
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
