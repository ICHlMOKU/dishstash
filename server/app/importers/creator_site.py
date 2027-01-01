"""The recipe on the creator's own website, for a post that only says "recipe on my website" or "link in bio".

The website comes from the caption, or from the link on the creator's profile (also through a page of links such as
Linktree). There the dish is looked for by name, with the site's own search. It only counts when the names really match:
somebody else's dish would be worse than none."""

from __future__ import annotations

import difflib
import html as html_lib
import json
import logging
import re
import threading
import time
import unicodedata
from collections.abc import Callable, Iterator
from http.cookiejar import LoadError, MozillaCookieJar
from urllib.parse import quote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from .. import cancel, logbook, logins, net, parts
from . import social, web

log = logging.getLogger("dishstash.creator_site")

MAX_BYTES = 6 * 1024 * 1024
LONGEST = 45  # seconds, for all of it: then the video is read as usual
_looking = threading.local()
# "full recipe on my website", "link in bio", "recipe is on the blog", "grab it at the link in my profile"
_POINTS = re.compile(
    r"\b(?:link|recipes?|details|ingredients|measurements)\b[^.!?\n]{0,60}\b(?:in|on|at|from|via)\b[^.!?\n]{0,20}\b(?:bio|profile|website|web ?site|blog|site|page|link ?tree)\b"
    r"|\b(?:on|to|visit|check(?: out)?|see)\s+(?:my|our|the)\s+(?:website|web ?site|blog|site)\b|\blink\s*(?:in|⬆|👆)", re.I)
_DOMAIN = re.compile(r"(?<![@\w.-])(?:https?://)?((?:[a-z0-9-]{2,40}\.){1,3}(?:com|net|org|co|blog|recipes|kitchen|cooking|food|io|tv|ca|eu|de|fr|nl|dk|ie|nz|au|uk|app|shop|club))(?![\w@-]|\.\w)", re.I)
_HUBS = ("linktr.ee", "beacons.ai", "bio.link", "bio.site", "linkin.bio", "lnk.bio", "campsite.bio", "hoo.be", "msha.ke", "stan.store", "linkpop.com", "solo.to", "tap.bio",
         "liinks.co", "allmylinks.com", "direct.me", "snipfeed.co", "komi.io", "shor.by", "milkshake.app", "carrd.co")
# where many creators keep their recipes, each on a page of their own that lists them all
_SHELVES = ("provecho.co", "provecho.bio")
# a page that shows the dish's name and keeps the recipe for who pays
_LOCKED = re.compile(r"\b(?:recipe|post|content) is locked\b|\bsubscribe to (?:unlock|read|view|see)\b|\b(?:for|only) (?:paid|paying) (?:subscribers|members)\b|\bmembers[- ]only\b|\bunlock this recipe\b", re.I)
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
    found = []
    for m in _DOMAIN.finditer(text or ""):
        name = m.group(1)
        if not name.rsplit(".", 1)[1].islower():
            continue
        # "Pearl's Kitchen Co.com", as talk is written down: all of it is the address, not "co.com"
        said = re.search(r"((?:\b[A-Z][\w'’]*[ ]+){1,4})$", text[:m.start()]) if name[0].isupper() and "//" not in m.group(0) else None
        found.append(f"https://{(re.sub(r'[^A-Za-z0-9]', '', said.group(1)) if said else '') + name}/".lower())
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


def _tagged(tags: list[str], title: str) -> bool:
    """One of the post's tags is made of this title's words: #marrymemeatballs and "Tuscan-Style (Marry Me) Meatballs"."""
    words = re.findall(r"[a-z]+", html_lib.unescape(title).lower().replace("'", "").replace("’", ""))
    for tag in tags:
        for start in range(len(words)):
            for end in range(start + 2, len(words) + 1):
                if "".join(words[start:end]) == tag and len(_words(" ".join(words[start:end]))) >= 2:
                    return True
    return False


def same_food(known: list[str], page: str) -> float | None:
    """How much of what the video is known to have in it is on the page too. None when too little is known to tell."""
    foods = [words for line in known if (words := _words(re.sub(r"^[\d\s/.,½¼¾⅓⅔-]+(?:g|kg|ml|l|tbsp|tsp|cups?|cloves?)?\b", "", line))) and len(words) <= 5]
    if len(foods) < 4:
        return None
    there = set(_words(page))
    return sum(1 for words in foods if words[-1] in there or sum(w in there for w in words) * 2 > len(words)) / len(foods)


# "Want the full recipe?", "Comment KEBAB": said to whoever reads it, and no dish
_ASKS = re.compile(r"\b(?:do you want|want (?:the|this|my|a|to)|full recipe|comment|follow (?:me|us|for)|save this|link in|dm me|tag (?:a|someone)|e-?book|cookbook|subscribe)\b", re.I)


def dish_in(caption: str) -> str:
    """The first line that could be a dish's name, without tags and little pictures."""
    for line in (caption or "").splitlines():
        if _ASKS.search(line):
            continue
        line = re.sub(r"[#@]\S+", " ", line)
        line = re.split(r"[.!?:|(–—]|\s-\s|\brecipe\b", line, maxsplit=1, flags=re.I)[0]
        if 1 <= len(_words(line)) <= 9:
            return " ".join(line.split())
    return ""


_CODES = {401: ", it wants a sign-in", 403: ", it doesn't let the server in", 404: ", there's no such page", 429: ", it was asked too often and wants a break"}


def _get(client: httpx.Client, url: str, headers: dict | None = None) -> tuple[str, str]:
    """The address it ended up at and its text; empty when there's none, or no time left for it."""
    cancel.check()
    if time.monotonic() > getattr(_looking, "until", float("inf")):
        return url, ""
    host = urlparse(url).hostname or ""
    if host in getattr(_looking, "gone", ()):
        return url, ""
    try:
        net.check_url(url)
        with client.stream("GET", url, headers=headers) as response:
            if response.status_code != 200:
                log.info("%s answered %s%s\n%s", host, response.status_code, _CODES.get(response.status_code, ""), url)
                return str(response.url), ""
            return str(response.url), net.read_capped(response, MAX_BYTES, max_seconds=30).decode(response.encoding or "utf-8", errors="replace")
    except (httpx.HTTPError, httpx.InvalidURL, net.TooBig, net.Blocked) as exc:
        gone = isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, net.Blocked))  # nothing there: no need to ask it three times more
        if gone and hasattr(_looking, "gone"):
            _looking.gone.add(host)
        log.info("%s couldn't be read: %s\n%s", host, net.blocked_reason(exc) or ("there is no such website, or it's off" if gone else exc.__class__.__name__), url)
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


def _fitting(pairs, wanted: list[str], tags: list[str]) -> list[str]:
    """The pages whose title is this dish's, the best first; then those that only share a word with it, which have to
    prove themselves by what is in them."""
    scored: dict[str, float] = {}
    mine = {word for name in wanted for word in _words(name)}
    for url, title in pairs:
        if not title:
            continue
        score = max((alike(name, title) for name in wanted), default=0.0)
        score = 1.5 if _tagged(tags, title) else score or (0.01 * len(mine & set(_words(title))))
        if score:
            scored[url] = max(score, scored.get(url, 0.0))
    return sorted(scored, key=lambda url: -scored[url])


SURE = 0.05  # anything above is a title that fits; below it only shares a word


def _shelf(client: httpx.Client, site: str) -> list[tuple[str, str]]:
    """Every recipe of a creator on Provecho with its name. The page has the list in its data."""
    base, page = _get(client, site)
    data = BeautifulSoup(page, "html.parser").find("script", id="__NEXT_DATA__") if page else None
    try:
        recipes = json.loads(data.string or "")["props"]["pageProps"]["creatorRecipes"]["all"] if data else []
        return [(f"https://www.provecho.co/platform/recipe/{one['id']}", str(one["name"])) for one in recipes if re.fullmatch(r"\w{5,40}", str(one.get("id"))) and one.get("name")]
    except (ValueError, KeyError, TypeError, AttributeError):
        return []


def _search(client: httpx.Client, site: str, wanted: list[str], tags: list[str]) -> list[tuple[str, str]]:
    """The pages of a website about this dish with their titles: asked the way WordPress answers, which most food blogs run on, then
    its search page."""
    at = urlparse(site)
    root = f"{at.scheme}://{at.netloc}"
    asked = []
    for name in wanted:
        words = _words(name)
        asked += [" ".join(words[:6]), " ".join(words[-2:]), words[-1]]
    asked = [words for words in dict.fromkeys(asked) if words][:5]
    found: dict[str, str] = {}
    for words in asked:
        try:
            told = json.loads(_get(client, f"{root}/wp-json/wp/v2/search?per_page=20&search={quote(words)}")[1] or "null")
        except ValueError:
            told = None
        if not isinstance(told, list):
            break  # not WordPress, or it doesn't say
        found.update({str(one.get("url")): str(one.get("title") or "") for one in told if isinstance(one, dict)})
        if any(max(alike(name, title) for name in wanted) or _tagged(tags, title) for title in found.values()):
            return list(found.items())
    for path in ("/?s=", "/search?q="):
        for words in asked[-2:] if not found else ():
            base, page = _get(client, f"{root}{path}{quote(words)}")
            found.update({url: title for url, title in _links(page, base) if urlparse(url).netloc == urlparse(base).netloc and len(urlparse(url).path) > 2} if page else {})
    return list(found.items())


def heard(text: str, author: str) -> list[str]:
    """Addresses as they may have been meant, where a machine wrote down what it heard: "Perl's Kitchen Code.com" by @pearl.cooks,
    with "Co.com" on the screen, is pearlskitchenco.com."""
    ends = list(dict.fromkeys(m.group(0).lower() for m in re.finditer(r"\b[A-Za-z]{2,12}\.(?:com|net|org|co\.uk|com\.au)\b", text)))
    names = [re.sub(r"[^a-z]", "", part) for part in re.split(r"[\s._-]+", author.lower())]
    out = []
    for m in re.finditer(r"((?:\b[A-Z][\w'’]*[ ]+){1,4})[A-Za-z]{2,12}\.[a-z]", text):
        said = [re.sub(r"[^a-z]", "", word) for word in m.group(1).lower().split()]
        firsts = [said[0]]
        for name in names:
            for size in range(4, len(name) + 1):  # a start of their name that sounds the same: "pearl" for "perl"
                own = name[:size] + ("s" if said[0].endswith("s") and not name[:size].endswith("s") else "")
                if own[:1] == said[0][:1] and own != said[0] and sorted(set(own) ^ set(said[0])) and difflib.SequenceMatcher(None, own, said[0]).ratio() > 0.87:
                    firsts.append(own)
        out += [f"https://{first}{''.join(said[1:])}{end}/" for first in firsts for end in ends]
    return [url for url in dict.fromkeys(out) if _usable(url)][:6]


def locked(text: str) -> bool:
    """A page says who may read it, and has no amounts on it. A page that only asks to subscribe has the recipe as well."""
    return bool(_LOCKED.search(text)) and sum(1 for line in text.splitlines() if parts.is_amount(line) and not _LOCKED.search(line)) < 4


def _shelved(url: str) -> bool:
    return _of((urlparse(url).hostname or "").lower(), _SHELVES)


def _sites(post: social.Post, text: str) -> Iterator[str]:
    """Where the recipe may be: an address in the caption or the talk, the one on their profile, or their name with .com."""
    yield from sites_in(post.caption)
    yield from sites_in(text)
    links = profile_links(post.platform, post.author)
    if links:
        log.info("The links on the profile of %s\n%s", post.author, "\n".join(links))
    yield from links
    yield from heard(text, post.author)
    name = re.sub(r"[^a-z0-9]", "", post.author.lower())
    if post.platform in ("instagram", "tiktok") and len(name) >= 6 and re.fullmatch(r"[\w.]+", post.author.strip().lstrip("@")):
        yield f"https://{name}.com/"
        if not links:
            # the profile couldn't be seen, and most people have the same name everywhere
            log.info("No link could be read from %s's profile, so it's looked for under the same name elsewhere%s", post.author,
                     "\nSigning in to Instagram in the settings lets the server see profiles" if post.platform == "instagram" and not _cookies("instagram") else "")
            handle = quote(post.author.strip().lstrip("@").lower())
            if post.platform == "instagram":
                yield from profile_links("tiktok", post.author)
            yield from (f"https://{place}/{handle}" for place in ("www.provecho.co", "linktr.ee", "beacons.ai", "stan.store"))


def find(post: social.Post, wanted: list[str], text: str = "", known: list[str] | None = None,
         read: Callable[[str, str], dict | None] | None = None) -> dict | None:
    """The recipe of this post on its creator's website; None when it isn't found. Only {"locked": address} when it's there for
    paying readers.

    [text] is what is said and shown in the video, [known] the ingredients that came out of it. A page without recipe data of
    its own is read with [read] (the AI)."""
    wanted = [name for name in dict.fromkeys(wanted) if _words(name)][:3]
    if not wanted:
        return None
    tags = [tag.lower() for tag in re.findall(r"#(\w{6,40})", post.caption)]
    _looking.until, _looking.gone = time.monotonic() + LONGEST, set()
    seen: set[str] = set()
    with logbook.timed("looking on the creator's website"), net.client(timeout=20.0, headers={"User-Agent": web.BROWSER_UA, "Accept-Language": "en"}) as client:
        waiting = list(dict.fromkeys(_sites(post, text)))
        log.info("The recipe may be on the creator's website. Looking for \"%s\" on: %s\n%s", wanted[0], ", ".join(urlparse(site).hostname or "" for site in waiting) or "none found",
                 "\n".join(part for part in (f"also as: {', '.join(wanted[1:])}" if wanted[1:] else "", f"tags of the post: {', '.join(tags)}" if tags else "",
                                             f"known to be in it: {', '.join(known)[:400]}" if known else "nothing known yet of what is in it") if part))
        while waiting and len(seen) < 10:
            site = waiting.pop(0)
            if site in seen:
                continue
            seen.add(site)
            if _of((urlparse(site).hostname or "").lower(), _HUBS):
                base, page = _get(client, site)
                # what a page shows once its script ran is in the script
                inside = [(json.loads(f'"{u}"'), "") for u in re.findall(r'"(?:url|href|link)"\s*:\s*"(https?:[^"\s\\]*(?:\\u002[fF][^"\s\\]*)*)"', page)]
                pairs = [(u, t) for u, t in [*_links(page, base), *inside] if _usable(u) and not _of((urlparse(u).hostname or "").lower(), _HUBS)]
                homes = dict.fromkeys(u if _shelved(u) else f"https://{urlparse(u).netloc}/" for u, _ in sorted(pairs, key=lambda one: not _shelved(one[0])))
                waiting = [*list(homes)[:3], *waiting]
                pairs = [(u, t) for u, t in pairs if max(alike(name, t) for name in wanted)]
            elif _shelved(site) and "/recipe/" not in site:
                pairs = _shelf(client, site)
            else:
                # right to a page: perhaps to this very recipe
                pairs = ([(site, wanted[0])] if len(urlparse(site).path) > 2 else []) + _search(client, site, wanted, tags)
            titles = dict(pairs)
            host = urlparse(site).hostname
            fitting = _fitting(pairs, wanted, tags)
            if pairs:
                log.info("%s has %s, %s with a name like it\n%s", host, _pages(len(pairs)), len(fitting) or "none",
                         "\n".join(titles[url][:100] for url in fitting[:12]) or "such as " + ", ".join(title[:60] for _, title in pairs[:8] if title))
            close: list[tuple[float, dict]] = []  # not sure by their names, but much of what's in the video is in them
            for url in fitting[:6]:
                recipe = _take(client, url, titles[url], wanted, tags, known or [], read, close)
                if recipe:
                    return recipe
            # the one that has far more of it than any other
            close.sort(key=lambda one: -one[0])
            if close and close[0][0] >= 0.6 and (len(close) == 1 or close[0][0] - close[1][0] >= 0.2):
                log.info("\"%s\" has the most of what's in the video: %.0f%%", close[0][1]["title"][:100], close[0][0] * 100)
                recipe = _read_it(close[0][1], read)
                if recipe:
                    return recipe
            log.info("%s has no page that fits (%s looked at)", host, min(len(fitting), 6))
    return None


def _pages(n: int) -> str:
    return f"{n} page{'' if n == 1 else 's'} about it"


def _take(client, url: str, title: str, wanted: list[str], tags: list[str], known: list[str], read, close: list) -> dict | None:
    final, page = _get(client, url)
    if not page:
        return None
    recipe = web.from_html(page, final)
    named = title if url == final or not recipe else recipe.get("title") or title
    sure = _tagged(tags, title) or max(alike(name, each) for name in wanted for each in (named, (recipe or {}).get("title") or ""))
    words = web.page_text(page)
    if sure and not (recipe and recipe.get("ingredients")) and locked(words):
        log.info("\"%s\" is there, but only for who pays for it. It's read from the post instead\n%s", title[:100], final)
        return {"locked": final}
    same = same_food(known, " ".join(line["text"] for line in recipe["ingredients"]) if recipe and recipe.get("ingredients") else words)
    # the title fits, and what's in it doesn't say otherwise; or only what's in it fits, and then nearly all of it
    how = "too little is known of what's in the video to compare" if same is None else f"{same * 100:.0f}% of what's in the video is in it"
    one = {"recipe": recipe, "page": page, "final": final, "title": title}
    if not (sure and (same is None or same >= 0.5)) and not (same is not None and same >= 0.8):
        log.info("Not \"%s\": %s, %s\n%s", title[:100], "the name fits" if sure else "only a word of the name is the same", how, final)
        if same is not None and not sure:
            close.append((same, one))
        return None
    log.info("\"%s\" it is: %s, %s\n%s", title[:100], "the name fits" if sure else "only a word of the name is the same", how, final)
    return _read_it(one, read)


def _read_it(one: dict, read) -> dict | None:
    recipe, page, final = one["recipe"], one["page"], one["final"]
    if not (recipe and recipe.get("ingredients")) and read:
        recipe = read(final, page)
    if recipe and recipe.get("ingredients"):
        log.info("Found it on their website: %s", final)
        return {**recipe, "page": final}
    log.info("%s has no recipe that can be read", final)
    return None
