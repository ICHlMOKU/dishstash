"""Reads posts from Instagram, TikTok, YouTube, Facebook and Pinterest."""

from __future__ import annotations

import html as html_lib
import http.cookiejar
import contextvars
import json
import logging
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx
from bs4 import BeautifulSoup

from .. import cancel, db, logbook, logins, net, settings
from ..images import BROWSER_UA
from . import ImportFailed

log = logging.getLogger("dishstash.social")

# Why the post couldn't be read, when it couldn't (yt-dlp's error, TikTok's answer): the import says it instead
# of only "has no caption", which is what a post nobody could read used to look like (2026-12-26, TikTok:
# "Video not available, status code 0", then "That TikTok post has no caption to read the recipe from.").
_read_problem: contextvars.ContextVar[str] = contextvars.ContextVar("read_problem", default="")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def read_problem() -> str:
    return _read_problem.get()


def short_error(exc: BaseException) -> str:
    """yt-dlp's error as one short line: 'ERROR: [TikTok] 7695…: Video not available, status code 0; please
    report this issue…' → 'Video not available, status code 0'."""
    text = _ANSI.sub("", str(exc)).strip()
    text = text.splitlines()[0] if text else type(exc).__name__
    text = re.sub(r"^ERROR:\s*", "", text)
    text = re.sub(r"^\[[^\]]+\]\s*[\w.-]+:\s*", "", text)  # the site and post id yt-dlp puts first
    text = re.split(r";\s*please report this issue|\.?\s*Use --list-formats", text)[0]
    return text.strip()[:200]


class YtdlpLog:
    """yt-dlp's warnings into the server's log. They were switched off, which hid the one that explains TikTok
    failing: no browser to impersonate (TikTok answers a plain request without the post).

    [skipped] is why it passed over a video without calling that an error, which it only says in passing."""

    def __init__(self) -> None:
        self.skipped = ""

    def debug(self, message: str) -> None:
        text = _ANSI.sub("", message)
        if "the video is longer than" in text:
            self.skipped = "long"
        elif "larger than max-filesize" in text:
            self.skipped = "big"

    def info(self, message: str) -> None:
        pass

    def warning(self, message: str) -> None:
        log.info("yt-dlp: %s", _ANSI.sub("", message)[:300])

    def error(self, message: str) -> None:
        pass  # the exception that follows carries it

PLATFORM_HOSTS = {
    "instagram": ("instagram.com", "instagr.am"),
    "tiktok": ("tiktok.com",),
    "youtube": ("youtube.com", "youtu.be"),
    "facebook": ("facebook.com", "fb.watch", "fb.com"),
    "pinterest": ("pinterest.com", "pinterest.com.au", "pin.it", "pinterest.co.uk", "pinterest.ca"),
}
SOCIAL = set(PLATFORM_HOSTS)

# yt-dlp reads only with the site's own readers, never its catch-all one that would open any address a page
# points to (on a home server, that could be the home network).
YTDLP_SITES = {
    "instagram": [r"instagram.*"],
    "tiktok": [r"tiktok.*", r"vm\.tiktok"],
    "youtube": [r"youtube.*"],
    "facebook": [r"facebook.*"],
    "pinterest": [r"pinterest.*"],
}


def ytdlp_safety(url: str, platform: str) -> dict:
    """yt-dlp options that keep it to the post's own site; refuses a link that points at a private address."""
    net.check_url(url)
    return {"allowed_extractors": YTDLP_SITES.get(platform, [r"(?!)"])}


def ytdlp_identity(platform: str) -> dict:
    """The browser yt-dlp says it is. For TikTok, nothing of ours: a phone's User-Agent gets TikTok's phone page,
    which carries no video data ("Video not available, status code 0"), and setting one also overrides the desktop
    browser yt-dlp impersonates. YouTube too: yt-dlp picks what to say it is for each of YouTube's players. The other
    sites keep the one they have always worked with."""
    return {} if platform in ("tiktok", "youtube") else {"http_headers": {"User-Agent": BROWSER_UA}}


def ytdlp_sign_ins(platform: str) -> list[Path | None]:
    """The sign-ins to try, in order. TikTok can refuse a public post to an old sign-in, or one made in another
    browser, that it shows to anyone signed out: so for TikTok, signed in first, then without."""
    cookies = logins.current(platform)
    return [cookies, None] if cookies is not None and platform == "tiktok" else [cookies]


@dataclass
class Post:
    url: str
    platform: str
    caption: str = ""
    title: str = ""
    author: str = ""
    image_url: str = ""
    is_video: bool = False
    linked_url: str = ""
    video_url: str = ""


def platform_of(url: str) -> str | None:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return None
    host = host[4:] if host.startswith("www.") else host
    for platform, hosts in PLATFORM_HOSTS.items():
        for h in hosts:
            if host == h or host.endswith("." + h):
                return platform
    if re.fullmatch(r"(?:[\w-]+\.)?pinterest\.(?:com|[a-z]{2}|com?\.[a-z]{2})", host):
        return "pinterest"
    return None


def instagram_shortcode(url: str) -> str | None:
    m = re.search(r"instagram\.com/(?:[\w.]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)", url)
    return m.group(1) if m else None


def _ytdlp_info(url: str, platform: str) -> dict | None:
    try:
        import yt_dlp
    except ImportError:
        return None
    options = {
        "quiet": True,
        "logger": YtdlpLog(),
        "skip_download": True,
        "ignore_no_formats_error": True,  # a post of pictures still has its caption
        "noplaylist": True,
        "socket_timeout": 20,
        **ytdlp_identity(platform),
    }
    try:
        options.update(ytdlp_safety(url, platform))
    except net.Blocked as exc:
        log.info("Not reading %s: %s", url, exc)
        return None
    info = None
    for cookies in ytdlp_sign_ins(platform):
        signed_in = {"cookiefile": str(cookies)} if cookies is not None else {}
        try:
            with yt_dlp.YoutubeDL({**options, **signed_in}) as ydl:
                info = ydl.extract_info(url, download=False)
            _read_problem.set("")
            break
        except Exception as exc:
            log.info("yt-dlp couldn't read %s (%s): %s", url, "signed in" if signed_in else "not signed in", str(exc)[:300])
            _read_problem.set(short_error(exc))
    if info and info.get("_type") == "playlist" and info.get("entries"):
        entries = [e for e in info["entries"] if e]
        # a post with several pictures and a video: the video is what to save, wherever it stands
        first = next((e for e in entries if e.get("formats") or e.get("duration")), entries[0] if entries else None)
        if first:
            first.setdefault("description", info.get("description"))
            info = first
    return info


def _from_ytdlp(info: dict, url: str, platform: str) -> Post:
    thumbnail = info.get("thumbnail") or ""
    if not thumbnail and info.get("thumbnails"):
        thumbs = [t for t in info["thumbnails"] if t.get("url")]
        if thumbs:
            thumbnail = thumbs[-1]["url"]
    return Post(
        url=info.get("webpage_url") or url,
        platform=platform,
        caption=(info.get("description") or "").strip(),
        title=(info.get("title") or "").strip(),
        author=(info.get("uploader") or info.get("channel") or info.get("creator") or "").strip(),
        image_url=thumbnail,
        is_video=bool(info.get("duration") or info.get("formats")),
    )


MAX_PAGE_BYTES = 8 * 1024 * 1024


def _get(client: httpx.Client, url: str, headers: dict | None = None) -> httpx.Response:
    """A page, read no further than any real one goes."""
    with client.stream("GET", url, headers=headers) as response:
        try:
            body = net.read_capped(response, MAX_PAGE_BYTES, max_seconds=60)
        except net.TooBig as exc:
            raise httpx.ReadError(f"that page is too big ({exc})", request=response.request) from exc
    # read already (unpacked too), so without the headers that say how it was packed
    told = {name: value for name, value in response.headers.items() if name.lower() in ("content-type", "location")}
    return httpx.Response(response.status_code, headers=told, content=body, request=response.request)


def _client() -> httpx.Client:
    return net.client(timeout=20.0, headers={"User-Agent": BROWSER_UA, "Accept-Language": "en-AU,en;q=0.9"})


# Instagram puts the post's data (caption, picture, video link) in the embed page only for requests that say how
# they were made, as a browser does. Measured from Tower on 2026-12-17 for the reel Dg2nCQqtf4L: without
# Sec-Fetch-Mode, 615-627 KB and no data, with either user agent; with it, 254 KB and the data.
EMBED_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Dest": "iframe",
    "Sec-Fetch-Site": "cross-site",
}


def instagram_media(page: str) -> dict | None:
    """The post's own data, which Instagram's embed page carries as JSON text inside a script ("contextJSON")."""
    m = re.search(r'"contextJSON"\s*:\s*"((?:[^"\\]|\\.)*)"', page)
    if not m:
        return None
    try:
        data = json.loads(json.loads('"' + m.group(1) + '"'))
    except ValueError:
        return None
    media = (data.get("gql_data") or {}).get("shortcode_media") if isinstance(data, dict) else None
    return media if isinstance(media, dict) else None


def _post_from_media(media: dict, code: str) -> Post:
    edges = ((media.get("edge_media_to_caption") or {}).get("edges")) or []
    caption = ""
    if edges and isinstance(edges[0], dict):
        caption = str((edges[0].get("node") or {}).get("text") or "").strip()
    is_video = bool(media.get("is_video"))
    video_url = str(media.get("video_url") or "") if is_video else ""
    if not is_video:  # a post with several pictures can have a video among them
        among = ((media.get("edge_sidecar_to_children") or {}).get("edges")) or []
        nodes = [edge.get("node") or {} for edge in among if isinstance(edge, dict)]
        video = next((node for node in nodes if node.get("is_video")), None)
        if video:
            is_video, video_url = True, str(video.get("video_url") or "")
    return Post(
        url=f"https://www.instagram.com/p/{code}/",
        platform="instagram",
        caption=caption,
        author=str((media.get("owner") or {}).get("username") or "").strip(),
        image_url=str(media.get("display_url") or ""),
        is_video=is_video,
        video_url=video_url,
    )


def _instagram_embed(url: str) -> Post | None:
    code = instagram_shortcode(url)
    if not code:
        return None
    embed_url = f"https://www.instagram.com/p/{code}/embed/captioned/"
    try:
        with _client() as client:
            response = _get(client, embed_url, EMBED_HEADERS)
    except (httpx.HTTPError, httpx.InvalidURL):
        return None
    if response.status_code != 200:
        log.info("Instagram embed page for %s answered %s", code, response.status_code)
        return None
    media = instagram_media(response.text)
    log.info(
        "Instagram embed page for %s: %s bytes, post data %s, video link %s",
        code, len(response.text), "found" if media else "missing", "found" if media and media.get("video_url") else "missing",
    )
    if media:
        post = _post_from_media(media, code)
        if post.caption or post.video_url:
            return post
    soup = BeautifulSoup(response.text, "html.parser")
    caption_div = soup.find("div", class_="Caption")
    author = ""
    caption = ""
    if caption_div:
        user = caption_div.find("a", class_="CaptionUsername")
        if user:
            author = user.get_text(strip=True)
            user.decompose()
        for br in caption_div.find_all("br"):
            br.replace_with("\n")
        comments = caption_div.find("div", class_="CaptionComments")
        if comments:
            comments.decompose()
        caption = caption_div.get_text().strip()
    if not caption:
        # newer embed pages keep the caption inside a JSON blob
        m = re.search(r'"edge_media_to_caption":\{"edges":\[\{"node":\{"text":"((?:[^"\\]|\\.)*)"', response.text)
        if m:
            caption = m.group(1).encode("utf-8").decode("unicode_escape", errors="ignore")
            try:
                caption = caption.encode("latin-1").decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                pass
    image = soup.find("img", class_="EmbeddedMediaImage")
    image_url = image.get("src", "") if image else ""
    if not author:
        user = soup.find("span", class_="UsernameText")
        author = user.get_text(strip=True) if user else ""
    if not caption and not image_url:
        return None
    return Post(
        url=f"https://www.instagram.com/p/{code}/",
        platform="instagram",
        caption=caption,
        author=author,
        image_url=html_lib.unescape(image_url),
        is_video="/reel" in url or "/tv/" in url,
    )


# Facebook answers a plain request for a share link (facebook.com/share/r/…) with 400. Asked the way a browser asks
# (the Sec-Fetch headers), it answers 200 with the reel's real address (og:url), its whole caption in og:title
# ("caption | Page | Facebook"; og:description is cut short), the picture, and a direct link to the video (og:video).
# Measured on Tower 2026-12-18 for /share/r/1CjRi8rC7c/ → /reel/2372125616952366/. yt-dlp on that reel without a
# sign-in: "No video found", so this page is read first and yt-dlp is only asked when a Facebook sign-in is saved.
BROWSER_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-AU,en;q=0.9",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}


def _facebook_page(url: str) -> Post | None:
    """A Facebook reel, video or share link read like a browser: real address, caption, page name, picture, video link."""
    try:
        with _client() as client:
            jar = _saved_login("facebook")
            if jar is not None:
                client.cookies = jar
            response = _get(client, url, BROWSER_HEADERS)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        log.info("Facebook page %s couldn't be read: %s", url, exc)
        return None
    if response.status_code != 200:
        log.info("Facebook page %s answered %s", url, response.status_code)
        return None
    soup = BeautifulSoup(response.text, "html.parser")

    def meta(name: str) -> str:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        return html_lib.unescape(tag["content"]).strip() if tag and tag.get("content") else ""

    canonical = soup.find("link", attrs={"rel": "canonical"})
    real = meta("og:url") or (canonical.get("href", "") if canonical else "") or str(response.url)
    if "facebook.com" not in real or "/login" in real:
        real = url
    pieces = [piece.strip() for piece in meta("og:title").split(" | ")]
    author = ""
    if len(pieces) >= 3 and pieces[-1].lower() == "facebook":
        author = pieces[-2]
        pieces = pieces[:-2]
    elif len(pieces) == 2 and pieces[-1].lower() == "facebook":
        pieces = pieces[:-1]
    from_title = " | ".join(pieces).strip()
    from_description = meta("og:description").removesuffix("...").rstrip()
    caption = max((from_title, from_description), key=len)
    video = meta("og:video:secure_url") or meta("og:video") or meta("og:video:url")
    log.info(
        "Facebook page %s: %s bytes, real address %s, caption %s characters, video link %s",
        url, len(response.text), real, len(caption), "found" if video else "missing",
    )
    if not caption and not video:
        return None
    return Post(
        url=real,
        platform="facebook",
        caption=caption,
        author=author,
        image_url=meta("og:image"),
        is_video=bool(video) or any(part in real for part in ("/reel", "/videos/", "/watch")),
        video_url=video,
    )


def _facebook_player_video(url: str) -> str:
    """The video's own link from the player Facebook gives other websites, or "".

    Now and then (2 times in 45, issue #1) Facebook's page has everything but og:video, and yt-dlp finds nothing without a
    sign-in. The player still has the link: sd_src is the size og:video gives, hd_src is four times as big."""
    player = f"https://www.facebook.com/plugins/video.php?href={quote(url, safe='')}&show_text=false"
    try:
        with _client() as client:
            response = _get(client, player, BROWSER_HEADERS)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        log.info("Facebook's player for %s couldn't be read: %s", url, exc)
        return ""
    video = ""
    for name in ("sd_src", "hd_src") if response.status_code == 200 else ():
        found = re.search(rf'\b{name}"?\s*:\s*("https:(?:[^"\\]|\\.)*")', response.text)
        try:
            video = json.loads(found.group(1)) if found else ""
        except ValueError:
            video = ""
        if video:
            break
    log.info("Facebook's player for %s answered %s, video link %s", url, response.status_code, "found" if video else "missing")
    return video


def _open_graph(url: str, platform: str) -> Post | None:
    headers = {"User-Agent": "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)"}
    try:
        with net.client(timeout=20.0, headers=headers) as client:
            response = _get(client, url)
    except (httpx.HTTPError, httpx.InvalidURL):
        return None
    if response.status_code != 200:
        return None
    soup = BeautifulSoup(response.text, "html.parser")

    def meta(name):
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        return html_lib.unescape(tag["content"]).strip() if tag and tag.get("content") else ""

    description = meta("og:description") or meta("description")
    title = meta("og:title")
    author = ""
    caption = description
    # Instagram: '1,234 likes, 5 comments - user on March 3, 2025: "caption"', or without the likes part
    m = re.match(r'^(?:.*?-\s*)?([\w.]+)\s+on\s+[^:"]+:\s*"(.*)"\s*\.?$', description, re.DOTALL)
    if m:
        author, caption = m.group(1), m.group(2)
    linked = ""
    if platform == "pinterest":
        link = soup.find("meta", attrs={"property": "og:see_also"})
        if link and link.get("content"):
            linked = link["content"]
        else:
            m2 = re.search(r'"link"\s*:\s*"(https?://(?!(?:www\.)?pinterest)[^"]+)"', response.text)
            if m2:
                linked = m2.group(1).replace("\\/", "/")
    if not caption and not title:
        return None
    return Post(
        url=str(response.url),
        platform=platform,
        caption=caption,
        title=title,
        author=author,
        image_url=meta("og:image"),
        is_video=bool(meta("og:video") or meta("og:video:url")),
        linked_url=linked,
    )


def _tiktok_oembed(url: str) -> Post | None:
    try:
        with _client() as client:
            response = _get(client, f"https://www.tiktok.com/oembed?url={quote(url, safe='')}")
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        log.info("TikTok's oEmbed couldn't be reached for %s: %s", url, net.blocked_reason(exc) or exc)
        return None
    if response.status_code != 200:
        log.info("TikTok's oEmbed answered %s for %s: %s", response.status_code, url, response.text[:200])
        return None
    try:
        data = response.json()
    except ValueError:
        return None
    caption = (data.get("title") or "").strip()
    if not caption and not data.get("thumbnail_url"):
        return None
    return Post(
        url=url,
        platform="tiktok",
        caption=caption,
        author=(data.get("author_name") or "").strip(),
        image_url=data.get("thumbnail_url") or "",
        is_video=True,
    )


def _is_short_link(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host in ("vm.tiktok.com", "vt.tiktok.com", "pin.it", "fb.watch", "youtu.be"):
        return True
    # Facebook's share links (facebook.com/share/r/…) are read by _facebook_page, which asks as a browser does.
    return host.endswith("tiktok.com") and "/t/" in url


def _saved_login(platform: str) -> http.cookiejar.MozillaCookieJar | None:
    """The sign-in saved from the app for this site, as cookies, or None."""
    path = logins.current(platform)
    if path is None:
        return None
    jar = http.cookiejar.MozillaCookieJar(str(path))
    try:
        jar.load(ignore_discard=True, ignore_expires=True)
    except (OSError, http.cookiejar.LoadError):
        return None
    return jar


def resolve_short_link(url: str) -> str:
    if not _is_short_link(url):
        return url
    try:
        with _client() as client:
            jar = _saved_login(platform_of(url) or "")
            if jar is not None:
                client.cookies = jar
            response = _get(client, url)
        resolved = str(response.url)
        # Signed out, Facebook sends share links to its login page; the share link itself is then the best to keep.
        if "/login" in urlparse(resolved).path:
            return url
        return resolved
    except (httpx.HTTPError, httpx.InvalidURL):
        return url


def fetch_post(url: str, platform: str) -> Post:
    _read_problem.set("")
    if platform != "facebook":
        url = resolve_short_link(url)
    best: Post | None = None

    def consider(candidate: Post | None) -> bool:
        nonlocal best
        if candidate is None:
            return False
        if best is None or len(candidate.caption) > len(best.caption):
            if best is not None:
                candidate.image_url = candidate.image_url or best.image_url
                candidate.video_url = candidate.video_url or best.video_url
            best = candidate
        elif best:
            best.image_url = best.image_url or candidate.image_url
            best.video_url = best.video_url or candidate.video_url
        return len(candidate.caption) > 40

    if platform == "instagram":
        # Instagram's embed page gives the whole caption, the picture and the video's own link
        # without signing in, so it goes first and its caption wins over shorter or prefixed copies.
        embed = _instagram_embed(url)
        if embed and embed.caption:
            if not embed.image_url:
                og = _open_graph(url, platform)
                embed.image_url = og.image_url if og else ""
            return embed
        consider(embed)
        info = _ytdlp_info(url, platform)  # works for private or blocked posts once you sign in from the app
        if info:
            consider(_from_ytdlp(info, url, platform))
        consider(_open_graph(url, platform))
    elif platform == "facebook":
        page = _facebook_page(url)
        if page:
            if page.is_video and not page.video_url:
                page.video_url = _facebook_player_video(page.url)
            consider(page)
            url = page.url
        if logins.current("facebook") is not None:
            info = _ytdlp_info(url, platform)  # signed in, yt-dlp can add the whole description
            if info:
                consider(_from_ytdlp(info, url, platform))
        if best is None:
            consider(_open_graph(url, platform))
    else:
        info = _ytdlp_info(url, platform)
        if info:
            post = _from_ytdlp(info, url, platform)
            if consider(post) and post.image_url:
                return best  # type: ignore[return-value]
        if platform == "tiktok":
            if consider(_tiktok_oembed(url)) and best and best.image_url:
                return best
        consider(_open_graph(url, platform))

    if best is None:
        raise ImportFailed(
            "Couldn't read that post. It may be private, deleted, or the site blocked the request. "
            "Signing in to Instagram, TikTok or Facebook in Settings → Smart import usually fixes this."
        )
    return best


_whisper_lock = threading.Lock()
_whisper_model = None
_whisper_name = None


def _get_whisper():
    global _whisper_model, _whisper_name
    name = settings.get("whisper_model") or "base"
    with _whisper_lock:
        if _whisper_model is None or _whisper_name != name:
            from faster_whisper import WhisperModel

            _whisper_model = WhisperModel(
                name, device="cpu", compute_type="int8", download_root=str(db.DATA_DIR / "whisper")
            )
            _whisper_name = name
        return _whisper_model


_heard: dict[str, list[tuple[float, float, str]]] = {}  # the last few videos' talk with its times, for moments.py


_heard_lock = threading.Lock()


def heard(name: str) -> list[tuple[float, float, str]] | None:
    """What was just heard in this video, as (from, to, words) in seconds, once."""
    with _heard_lock:
        return _heard.pop(name, None)


def _listen(media: Path) -> tuple[list[tuple[float, float, str]], str, str]:
    """What is said, as (from, to, words), the language, and who listened, for the log."""
    from .. import ai_providers, listening

    listening.begin()
    if listening.with_ai():
        try:
            return *listening.hear(media), "Google Gemini listened"
        except ai_providers.AIUnavailable as exc:
            log.warning("No AI listened to %s, so the server does: %s", media.name, exc)
    model = _get_whisper()
    segments, info = model.transcribe(str(media), vad_filter=True, beam_size=1)
    said = [(float(segment.start), float(segment.end), segment.text.strip()) for segment in segments if not cancel.check()]
    return said, str(getattr(info, "language", "") or ""), f"{getattr(info, 'duration', 0) or 0:.0f} s of video listened to"


def transcribe(media: Path) -> str:
    """Write down what is said in a saved video. Returns '' on any problem."""
    from .. import subtitles

    started = time.monotonic()
    try:
        said, language, who = _listen(media)
        text = " ".join(words for _, _, words in said)
        with _heard_lock:
            while len(_heard) >= 4:
                _heard.pop(next(iter(_heard)))
            _heard[media.name] = said
    except Exception as exc:
        log.warning("Couldn't transcribe %s: %s", media.name, exc)
        return ""
    try:
        subtitles.heard(media.name, said, language)
    except Exception as exc:  # the recipe is read all the same
        log.warning("Couldn't keep what was said in %s for its subtitles: %s", media.name, exc)
    log.info("Video speech: %s characters, language %s\n%s in %.1f s\n%s", len(text), language or "?", who, time.monotonic() - started,
             logbook.quoted(text) or "nobody says anything")
    return text.strip()
