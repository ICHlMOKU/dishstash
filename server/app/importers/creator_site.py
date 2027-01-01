"""The recipe on the creator's own website, for a post that only says "recipe on my website" or "link in bio".

The website comes from the caption, or from the link on the creator's profile (also through a page of links such as
Linktree). There the dish is looked for by name, with the site's own search. It only counts when the names really match:
somebody else's dish would be worse than none."""

from __future__ import annotations

import html as html_lib
import json
import logging
import re
import threading
import time
import unicodedata
from http.cookiejar import LoadError, MozillaCookieJar
from urllib.parse import quote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from .. import cancel, logbook, logins, net
from . import ImportFailed, social, web

log = logging.getLogger("dishstash.creator_site")

MAX_BYTES = 6 * 1024 * 1024
LONGEST = 45  # seconds, for all of it: then the video is read as usual
_looking = threading.local()
# "full recipe on my website", "link in bio", "recipe is on the blog", "grab it at the link in my profile"
_POINTS = re.compile(
    r"\b(?:link|recipe|details|ingredients|measurements)\b[^.!?\n]{0,60}\b(?:in|on|at|from|via)\b[^.!?\n]{0,20}\b(?:bio|profile|website|web ?site|blog|site|page|link ?tree)\b"
    r"|\b(?:on|to|visit|check(?: out)?|see)\s+(?:my|our|the)\s+(?:website|web ?site|blog|site)\b|\blink\s*(?:in|⬆|👆)", re.I)
_DOMAIN = re.compile(r"(?<![@\w.-])(?:https?://)?((?:[a-z0-9-]{2,40}\.){1,3}(?:com|net|org|co|blog|recipes|kitchen|cooking|food|io|tv|ca|eu|de|fr|nl|dk|ie|nz|au|uk|app|shop|club))(?![\w@-]|\.\w)", re.I)
_HUBS = ("linktr.ee", "beacons.ai", "bio.link", "bio.site", "linkin.bio", "lnk.bio", "campsite.bio", "hoo.be", "msha.ke", "stan.store", "linkpop.com", "solo.to", "tap.bio",
         "liinks.co", "allmylinks.com", "direct.me", "snipfeed.co", "komi.io", "shor.by", "milkshake.app", "carrd.co")
# never where a recipe is
_ELSEWHERE = ("amazon.", "amzn.", "spotify.", "apple.", "google.", "patreon.", "substack.com", "whatsapp.", "wa.me", "t.me", "telegram.", "threads.", "twitter.", "x.com", "snapchat.",
              "discord.", "paypal.", "shopmy.us", "ltk.", "liketk.it", "bit.ly", "gofundme.", "barnesandnoble.", "target.com", "walmart.", "etsy.", "eventbrite.", "twitch.")
_SMALL = set("a an the and or of with for to in on my our your this that these is it its how make made making recipe recipes best easy quick simple homemade perfect ultimate delicious viral "
             "favorite favourite ever new full get part day style".split())


def points(text: str) -> bool:
    """The words say the recipe is somewhere else of theirs."""
    return bool(text) and (bool(_POINTS.search(text)) or bool(sites_in(text)))


def _of(host: str, names) -> bool:
    return any(host == name or host.endswith("." + name) or (name.endswith(".") and (host.startswith(name) or f".{name}" in host)) for name in names)


def _usable(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return "." in host and not social.platform_of(url) and not _of(host, _ELSEWHERE)


def sites_in(text: str) -> list[str]:
    # "…in the pan.Co…" is a sentence without its space, not an address
    found = [f"https://{m.group(1).lower()}/" for m in _DOMAIN.finditer(text or "") if m.group(1).rsplit(".", 1)[1].islower()]
    return [url for url in dict.fromkeys(found) if _usable(url)][:3]


def _words(name: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", html_lib.unescape(name or "")).encode("ascii", "ignore").decode().lower().replace("'", "")
    words = [w for w in re.findall(r"[a-z]{2,}", plain) if w not in _SMALL]
    return list(dict.fromkeys(re.sub(r"(?<=[a-z]{3})(?:es|s)$", "", w) if not w.endswith("ss") else w for w in words))


def alike(wanted: str, title: str) -> float:
    """How much two names of a dish are the same: 0 when they aren't the same dish."""
    a, b = set(_words(wanted)), set(_words(title))
    same = len(a & b)
    if not same or (same == 1 and a != b):
        return 0.0
    close, whole = same / min(len(a), len(b)), same / max(len(a), len(b))
    return (close + whole) / 2 if close >= 0.75 and whole >= 0.4 else 0.0


def dish_in(caption: str) -> str:
    """The first line that could be a dish's name, without tags and little pictures."""
    for line in (caption or "").splitlines():
        line = re.sub(r"[#@]\S+", " ", line)
        line = re.split(r"[.!?:|(–—]|\s-\s|\brecipe\b", line, maxsplit=1, flags=re.I)[0]
        if 1 <= len(_words(line)) <= 9:
            return " ".join(line.split())
    return ""


def _get(client: httpx.Client, url: str, headers: dict | None = None) -> tuple[str, str]:
    """The address it ended up at and its text; empty when there's none, or no time left for it."""
    cancel.check()
    if time.monotonic() > getattr(_looking, "until", float("inf")):
        return url, ""
    try:
        net.check_url(url)
        with client.stream("GET", url, headers=headers) as response:
            if response.status_code != 200:
                log.info("%s answered %s", urlparse(url).hostname, response.status_code)
                return str(response.url), ""
            return str(response.url), net.read_capped(response, MAX_BYTES, max_seconds=30).decode(response.encoding or "utf-8", errors="replace")
    except (httpx.HTTPError, httpx.InvalidURL, net.TooBig, net.Blocked) as exc:
        log.info("%s couldn't be read: %s", urlparse(url).hostname, net.blocked_reason(exc) or exc.__class__.__name__)
        return url, ""


def _cookies(platform: str) -> dict:
    file = logins.current(platform)
    if file is None:
        return {}
    jar = MozillaCookieJar(str(file))
    try:
        jar.load(ignore_discard=True, ignore_expires=True)
    except (OSError, LoadError):
        return {}
    return {cookie.name: cookie.value or "" for cookie in jar if platform in cookie.domain}


def profile_links(platform: str, name: str) -> list[str]:
    """The website on somebody's Instagram or TikTok profile."""
    name = name.strip().lstrip("@")
    if not re.fullmatch(r"[\w.]{2,40}", name):
        return []
    with net.client(timeout=20.0, headers={"User-Agent": web.BROWSER_UA, "Accept-Language": "en"}, follow_redirects=False) as client:
        if platform == "instagram":
            address = f"https://www.instagram.com/api/v1/users/web_profile_info/?username={quote(name)}"
            asks = {"x-ig-app-id": "936619743392459", "Referer": f"https://www.instagram.com/{name}/", "Accept": "*/*"}
            cookies = _cookies(platform)
            for extra in ({}, {"Cookie": "; ".join(f"{k}={v}" for k, v in cookies.items())}) if cookies else ({},):
                try:
                    user = (json.loads(_get(client, address, {**asks, **extra})[1] or "{}").get("data") or {}).get("user") or {}
                except (ValueError, AttributeError):
                    continue
                if user:
                    links = [user.get("external_url"), *(link.get("url") for link in user.get("bio_links") or [] if isinstance(link, dict))]
                    return [str(url) for url in dict.fromkeys([*filter(None, links), *sites_in(str(user.get("biography") or ""))]) if _usable(str(url))][:4]
        elif platform == "tiktok":
            found = re.search(r'"bioLink":\{"link":"((?:[^"\\]|\\.)*)"', _get(client, f"https://www.tiktok.com/@{quote(name)}")[1])
            if found:
                url = json.loads(f'"{found.group(1)}"')
                url = url if url.startswith("http") else f"https://{url}"
                return [url] if _usable(url) else []
    return []


def _links(page: str, base: str) -> list[tuple[str, str]]:
    """Every link of a page with its words."""
    found: dict[str, str] = {}
    for a in BeautifulSoup(page, "html.parser").find_all("a", href=True):
        url = urljoin(base, a["href"].strip()).split("#")[0]
        words = " ".join(a.get_text(" ", strip=True).split()) or str(a.get("title") or a.get("aria-label") or "")
        if url.startswith("http") and len(words) > len(found.get(url, "")):
            found[url] = words[:200]
        elif url.startswith("http"):
            found.setdefault(url, "")
    return list(found.items())


def _best(pairs, wanted: list[str]) -> str:
    score, url = max(((max(alike(name, title) for name in wanted), url) for url, title in pairs if title), default=(0.0, ""))
    return url if score else ""


def _search(client: httpx.Client, site: str, wanted: list[str]) -> str:
    """The page of this dish on a website: asked the way WordPress answers, which most food blogs run on, then its search page."""
    parts = urlparse(site)
    root = f"{parts.scheme}://{parts.netloc}"
    asked = []
    for name in wanted:
        words = _words(name)
        asked += [" ".join(words[:6]), " ".join(words[-3:]), " ".join(words[:2])]
    asked = [words for words in dict.fromkeys(asked) if words][:4]
    for words in asked:
        try:
            told = json.loads(_get(client, f"{root}/wp-json/wp/v2/search?per_page=20&search={quote(words)}")[1] or "null")
        except ValueError:
            told = None
        if not isinstance(told, list):
            break  # not WordPress, or it doesn't say
        url = _best([(str(one.get("url")), str(one.get("title") or "")) for one in told if isinstance(one, dict)], wanted)
        if url:
            return url
    for path in ("/?s=", "/search?q="):
        for words in asked[:2]:
            base, page = _get(client, f"{root}{path}{quote(words)}")
            own = [(url, title) for url, title in _links(page, base) if urlparse(url).netloc == urlparse(base).netloc and len(urlparse(url).path) > 2] if page else []
            url = _best(own, wanted)
            if url:
                return url
    return ""


def find(post: social.Post, wanted: list[str], text: str = "") -> dict | None:
    """The recipe of this post on its creator's website, as read off its page; None when it isn't found."""
    wanted = [name for name in dict.fromkeys(wanted) if _words(name)][:3]
    if not wanted:
        return None
    _looking.until = time.monotonic() + LONGEST
    with logbook.timed("looking on the creator's website"):
        sites = sites_in(text or post.caption) or profile_links(post.platform, post.author)
        log.info("The recipe may be on the creator's website: %s", ", ".join(urlparse(site).hostname or "" for site in sites) or "none found in the caption or on their profile")
        with net.client(timeout=20.0, headers={"User-Agent": web.BROWSER_UA, "Accept-Language": "en"}) as client:
            tried = 0
            while sites and tried < 4:
                site, tried = sites.pop(0), tried + 1
                url = ""
                if _of((urlparse(site).hostname or "").lower(), _HUBS):
                    base, page = _get(client, site)
                    links = [(u, t) for u, t in _links(page, base) if _usable(u) and not _of((urlparse(u).hostname or "").lower(), _HUBS)]
                    url = _best(links, wanted)
                    if not url:
                        homes = dict.fromkeys(f"https://{urlparse(u).netloc}/" for u, _ in links)
                        sites = [*list(homes)[:3], *sites]
                        continue
                elif len(urlparse(site).path) > 2:  # right to a page: perhaps to this very recipe
                    base, page = _get(client, site)
                    about = web.from_html(page, base) if page else None
                    if about and about.get("ingredients") and max(alike(name, about.get("title") or "") for name in wanted):
                        url = base
                url = url or _search(client, site, wanted)
                if not url:
                    log.info("%s has no \"%s\"", urlparse(site).hostname, wanted[0])
                    continue
                try:
                    final, page = web.fetch(url)
                except ImportFailed as exc:
                    log.info("%s couldn't be opened: %s", url, exc)
                    continue
                recipe = web.from_html(page, final)
                if recipe and recipe.get("ingredients") and max(alike(name, recipe.get("title") or "") for name in wanted):
                    log.info("Found it on their website: %s", final)
                    return {**recipe, "page": final}
                log.info("%s has no recipe that can be read", final)
    return None
