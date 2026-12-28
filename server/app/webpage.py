"""Dishstash in a web browser: sends the page (app/web) and keeps other websites from using someone's sign-in."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

HERE = Path(__file__).resolve().parent / "web"
# The food pictures are the phone app's own; the image has a copy (see the Dockerfile), a checkout has the app beside it.
PICTURES = next((folder for folder in (HERE / "pictures", HERE.parents[2] / "app" / "assets") if folder.is_dir()), HERE / "pictures")
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".png": "image/png",
         ".webp": "image/webp", ".txt": "text/plain; charset=utf-8", ".md": "text/plain; charset=utf-8"}
CHANGES = next((file for file in (HERE / "CHANGELOG.md", HERE.parents[2] / "CHANGELOG.md") if file.is_file()), HERE / "CHANGELOG.md")
# The guide is the wiki's own text: the image has a copy, a checkout has the folder.
GUIDE = next((folder for folder in (HERE / "guide", HERE.parents[2] / "wiki") if folder.is_dir()), HERE / "guide")
_NAME = re.compile(r"[\w-]+(?:/[\w-]+)*\.(?:js|css|woff2|png|webp|txt|md)")

# Only this server's own scripts run. Photos and videos can come from the cloud storage they're kept in.
POLICY = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data: https:; "
          "media-src 'self' blob: https:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; "
          "form-action 'self'; frame-ancestors 'none'")
# The plain pages (a shared recipe, an invite, sending a file): the same, with nothing of the app in them. A shared
# recipe's photo can be sent on from here to the storage it is in.
SIMPLE_POLICY = ("default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; font-src 'self'; img-src 'self' data: https: http:; "
                 "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
HEADERS = {"Content-Security-Policy": POLICY, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
           "Referrer-Policy": "same-origin", "Permissions-Policy": "camera=(), microphone=(self), geolocation=()"}

# Every address the page has (app/web/app.js). Anything else is "not found", as before.
PLACES = ("/", "/recipes", "/recipes/{id:int}", "/recipes/{id:int}/edit", "/recipes/{id:int}/cook", "/new", "/at-home", "/folders",
          "/folders/{id:int}", "/dish/{name}", "/diet/{name}", "/plan", "/groceries", "/settings", "/settings/{section}", "/guide", "/guide/{page}", "/save", "/shared/{token}", "/invite/{code}")


V = re.sub(r"[^\w.-]", "", os.environ.get("DISHSTASH_VERSION", "")) or "dev"
if V == "dev":  # a build of one's own: its files have another address when they change, or browsers would keep the old ones
    V += hashlib.sha256("".join(f"{f}{f.stat().st_mtime_ns}" for f in sorted([*HERE.rglob("*"), *GUIDE.glob("*.md")]) if f.is_file()).encode()).hexdigest()[:8]


def filled(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8").replace("{{v}}", V)


def own_files() -> list[str]:
    """What the page needs to open without a connection: its scripts, look, letters, icons and the guide."""
    own = [file.relative_to(HERE).as_posix() for file in HERE.rglob("*")
           if file.suffix in (".js", ".css", ".woff2") and file.name not in ("sw.js", "sending.js") or file.parent.name == "icons"]
    return sorted(f"/web/{V}/{name}" for name in own + [f"guide/{file.name}" for file in GUIDE.glob("[!_]*.md")])


def page_response(status: int = 200) -> HTMLResponse:
    return HTMLResponse(filled("index.html"), status, headers={**HEADERS, "Cache-Control": "no-cache"})


def wants_page(request: Request) -> bool:
    """Someone typed an address that doesn't exist: they get the page, which says so and leads back."""
    return (request.method == "GET" and "text/html" in request.headers.get("accept", "")
            and not request.url.path.startswith(("/api/", "/web/", "/images/", "/videos/")))


def routes() -> APIRouter:
    router = APIRouter()
    v = V

    def page():
        return page_response()

    for place in PLACES:
        router.add_api_route(place, page, methods=["GET", "HEAD"], include_in_schema=False)

    @router.get("/web/{asked}/{name:path}")
    def file(asked: str, name: str):
        if not _NAME.fullmatch(name):
            raise HTTPException(404)
        if name == "CHANGELOG.md":
            found = CHANGES
        elif name.startswith("pictures/"):
            found = PICTURES / name.removeprefix("pictures/")
        else:
            found = GUIDE / name.removeprefix("guide/") if name.startswith("guide/") else HERE / name
        if not found.is_file():
            raise HTTPException(404)
        # the version is in the address, so a browser may keep a file until the next update
        keep = "public, max-age=31536000, immutable" if asked == v and not v.startswith("dev") else "no-cache"
        return FileResponse(found, media_type=TYPES.get(found.suffix) or mimetypes.guess_type(found.name)[0],
                            headers={"Cache-Control": keep, "X-Content-Type-Options": "nosniff"})

    @router.get("/sw.js")
    def worker():
        return Response(filled("sw.js").replace("[/* files */]", json.dumps(own_files())), media_type="text/javascript", headers={"Cache-Control": "no-cache"})

    @router.get("/manifest.webmanifest")
    def manifest():
        icon = f"/web/{v}/icons/icon-"
        return JSONResponse(json.loads(json.dumps({
            "name": "Dishstash", "short_name": "Dishstash", "id": "/", "start_url": "/", "scope": "/", "display": "standalone",
            "background_color": "#F4F6F0", "theme_color": "#F4F6F0", "description": "Your recipes, meal plan and grocery lists.",
            "icons": [{"src": f"{icon}{size}.png", "sizes": f"{size}x{size}", "type": "image/png", "purpose": "any"} for size in (192, 512)],
            "share_target": {"action": "/save", "method": "GET", "params": {"title": "title", "text": "text", "url": "url"}},
        })), media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})

    @router.get("/robots.txt")
    def robots():
        return Response("User-agent: *\nDisallow: /\n", media_type="text/plain")

    return router


def from_elsewhere(request: Request) -> bool:
    """A change asked for by another website in the browser of someone signed in here. The phone app sends its own key
    and no origin; this page's own requests come from the address the server is opened at."""
    if request.method in ("GET", "HEAD", "OPTIONS") or request.headers.get("authorization"):
        return False
    # browsers say it themselves on https; at a plain http address in the house the names are compared
    if request.headers.get("sec-fetch-site"):
        return request.headers["sec-fetch-site"] in ("cross-site", "same-site")
    origin = request.headers.get("origin") or request.headers.get("referer")
    if not origin:
        return False
    hosts = {request.headers.get("host", "").lower(), request.headers.get("x-forwarded-host", "").lower()} - {""}
    try:
        asked = urlsplit(origin.lower())
        named = [urlsplit(f"//{host}") for host in hosts]
        # another app on the same machine has the same name and another port; behind a proxy the port can be missing on
        # one side, and then the names are what can be compared
        return asked.hostname is None or not any(
            here.hostname == asked.hostname and (here.port is None or asked.port is None or here.port == asked.port) for here in named)
    except ValueError:  # no address at all
        return True
