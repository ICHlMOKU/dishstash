"""Imports recipes from ordinary recipe websites."""

from __future__ import annotations

import json
import logging
import re

import httpx
from bs4 import BeautifulSoup
from recipe_scrapers import scrape_html

from .. import net
from ..images import BROWSER_UA
from . import ImportFailed

log = logging.getLogger("dishstash.web")

MAX_PAGE_BYTES = 8 * 1024 * 1024  # recipe pages are well under this; a bigger "page" isn't one

NUTRITION_LABELS = {
    "calories": "Calories",
    "proteinContent": "Protein",
    "carbohydrateContent": "Carbs",
    "fatContent": "Fat",
    "saturatedFatContent": "Saturated fat",
    "unsaturatedFatContent": "Unsaturated fat",
    "transFatContent": "Trans fat",
    "sugarContent": "Sugar",
    "fiberContent": "Fibre",
    "sodiumContent": "Sodium",
    "cholesterolContent": "Cholesterol",
    "servingSize": "Serving size",
}


def fetch(url: str) -> tuple[str, str]:
    headers = {
        "User-Agent": BROWSER_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-AU,en;q=0.9",
    }
    try:
        net.check_url(url)
        with net.client(timeout=25.0, headers=headers) as client:
            with client.stream("GET", url) as response:
                if response.status_code >= 400:
                    raise ImportFailed(f"The website refused the request (error {response.status_code}).")
                content_type = response.headers.get("content-type", "").lower()
                if "html" not in content_type and "xml" not in content_type and content_type:
                    raise ImportFailed("That link isn't a web page.")
                body = net.read_capped(response, MAX_PAGE_BYTES, max_seconds=60)
                final_url = str(response.url)
                encoding = response.encoding or "utf-8"
    except net.Blocked as exc:
        raise ImportFailed(str(exc)) from exc
    except net.TooBig as exc:
        raise ImportFailed("That web page is too big to read.") from exc
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise ImportFailed(net.blocked_reason(exc) or f"Couldn't open that link: {exc}") from exc
    return final_url, body.decode(encoding, errors="replace")


def _safe(fn, default=None):
    try:
        value = fn()
    except Exception:
        return default
    return value if value not in (None, "", [], {}) else default


def _minutes(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _servings(yields_text: str) -> int | None:
    m = re.search(r"(\d{1,3})", yields_text or "")
    return int(m.group(1)) if m else None


def from_html(html: str, url: str) -> dict | None:
    """Read schema.org recipe data. Returns None when the page has no recipe data."""
    try:
        scraper = scrape_html(html, org_url=url, supported_only=False)
    except Exception as exc:
        log.info("No recipe data on %s: %s", url, exc)
        return None

    ingredients: list[dict] = []
    groups = _safe(scraper.ingredient_groups, [])
    if groups:
        multiple = len(groups) > 1
        for group in groups:
            purpose = (getattr(group, "purpose", None) or "").strip() or None
            for item in getattr(group, "ingredients", []) or []:
                text = str(item).strip()
                if text:
                    ingredients.append({"text": text, "group": purpose if multiple or purpose else None})
    if not ingredients:
        for item in _safe(scraper.ingredients, []) or []:
            text = str(item).strip()
            if text:
                ingredients.append({"text": text, "group": None})

    steps = [{"text": s.strip(), "group": None} for s in (_safe(scraper.instructions_list, []) or []) if s and s.strip()]
    if not steps:
        instructions = _safe(scraper.instructions, "") or ""
        steps = [{"text": s.strip(), "group": None} for s in instructions.split("\n") if s.strip()]

    if not ingredients and not steps:
        return None

    nutrition = {}
    for key, value in (_safe(scraper.nutrients, {}) or {}).items():
        label = NUTRITION_LABELS.get(key)
        if label and value:
            nutrition[label] = str(value).strip()

    yields_text = str(_safe(scraper.yields, "") or "")
    prep = _minutes(_safe(scraper.prep_time))
    cook = _minutes(_safe(scraper.cook_time))
    total = _minutes(_safe(scraper.total_time))
    description = str(_safe(scraper.description, "") or "").strip()
    if len(description) > 600:
        description = description[:597].rsplit(" ", 1)[0] + "…"

    return {
        "title": str(_safe(scraper.title, "") or "").strip() or "Untitled recipe",
        "description": BeautifulSoup(description, "html.parser").get_text(" ").strip() if description else "",
        "author": str(_safe(scraper.author, "") or "").strip(),
        "servings": _servings(yields_text),
        "yields_text": yields_text,
        "prep_minutes": prep,
        "cook_minutes": cook,
        "total_minutes": total or ((prep or 0) + (cook or 0)) or None,
        "ingredients": ingredients,
        "steps": steps,
        "nutrition": nutrition,
        "notes": "",
        "image_url": str(_safe(scraper.image, "") or ""),
    }


def page_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "header", "form", "iframe", "aside"]):
        tag.decompose()
    main = soup.find("article") or soup.find("main") or soup.body or soup
    text = main.get_text("\n")
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.split("\n")]
    lines = [line for line in lines if line]
    return "\n".join(lines)


def page_meta(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    def meta(*names):
        for name in names:
            tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
            if tag and tag.get("content"):
                return tag["content"].strip()
        return ""

    title = meta("og:title", "twitter:title")
    if not title and soup.title and soup.title.string:
        title = soup.title.string.strip()
    return {
        "title": title,
        "description": meta("og:description", "description", "twitter:description"),
        "image_url": meta("og:image", "twitter:image", "og:image:url"),
        "site": meta("og:site_name"),
    }


def json_ld_blocks(html: str) -> list:
    soup = BeautifulSoup(html, "html.parser")
    blocks = []
    for tag in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            blocks.append(json.loads(tag.string or ""))
        except (ValueError, TypeError):
            continue
    return blocks
