"""Dishstash server: the back end for the Dishstash phone app."""

from __future__ import annotations

import asyncio
import logging
import os
import tempfile
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from starlette.background import BackgroundTask
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException as StarletteHTTPException

from starlette.concurrency import run_in_threadpool

from . import about, activity, auth, categories, cloud, db, drives, first_setup, limits, logbook, logins, media
from . import backup, push, shopping, webpage
from .routes import admin, auth_routes, backups, folders, groceries, imports, invites, plan, printing, recipes, share, storage, widget
from .routes import push as push_routes

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# uvicorn sets up logging before this file loads, which leaves basicConfig without effect and hid every
# INFO line about imports; the app's own logger gets its own handler so the container log shows them.
_app_log = logging.getLogger("dishstash")
if not _app_log.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    _app_log.addHandler(_handler)
_app_log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))
_app_log.propagate = False

db.init()
# big uploads wait on the data disk, not inside the container, whose own disk is small and shared with every other one
tempfile.tempdir = str(backup.work_dir())
logbook.setup()
VERSION = os.environ.get("DISHSTASH_VERSION", "dev")
auth.migrate_sessions()
first_setup.ensure()
logins.migrate()
backup.start_hourly()
push.start()
categories.start()
shopping.tidy_lists()
_app_log.info("Dishstash server %s started; data in %s, videos in %s\n%s", VERSION, db.DATA_DIR, db.VIDEO_DIR,
              "\n".join(f"{name}: {value}" for name, value in about.facts(VERSION).items() if name != "Server"))

app = FastAPI(title="Dishstash", docs_url=None, redoc_url=None, openapi_url=None)


def _who(request: Request) -> str | None:
    user = auth.user_from_request(request)
    return user["display_name"] if user else None


def _before(request: Request) -> tuple[str | None, bool, dict[str, str]]:
    user = auth.user_from_request(request)
    return user["display_name"] if user else None, bool(user and user["is_admin"]), activity.names(request.url.path)


@app.exception_handler(StarletteHTTPException)
async def refused(request: Request, exc: StarletteHTTPException):
    request.state.reason = str(exc.detail)  # for the log
    if exc.status_code == 404 and webpage.wants_page(request):
        return webpage.page_response(404)
    return await http_exception_handler(request, exc)


@app.exception_handler(RequestValidationError)
async def not_understood(request: Request, exc: RequestValidationError):
    # which field and what's wrong with it, never what was sent: it can be a password
    request.state.reason = "; ".join(f"{'.'.join(str(part) for part in e['loc'])}: {e['msg']}" for e in exc.errors()[:4])
    # what was sent isn't said back either: it can be a password, or a number JSON has no word for
    return JSONResponse({"detail": [{"type": e["type"], "loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]}, 422)


@app.exception_handler(OverflowError)
@app.exception_handler(UnicodeEncodeError)
async def not_storable(request: Request, exc: Exception):
    """A number too big for the database, or half a letter: a mistake in what was asked, wherever it turns up."""
    request.state.reason = f"something in it can't be kept ({exc.__class__.__name__}: {str(exc)[:80]})".encode("utf-8", "replace").decode()
    return JSONResponse({"detail": "There's a number or a letter in that Dishstash can't keep."}, 400)


def _try_again(problem: db.Restored) -> JSONResponse:
    return JSONResponse({"detail": str(problem)}, 503, headers={"Retry-After": "3", "Cache-Control": "no-store"})


@app.exception_handler(db.Restored)
async def a_backup_came(request: Request, exc: db.Restored):
    request.state.reason = str(exc)
    return _try_again(exc)


app.add_middleware(limits.BodyLimit)


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    """Browsers ask for it on every page that doesn't say where its icon is, such as one that's being printed."""
    return FileResponse(Path(__file__).parent / "web" / "icons" / "icon-192.png", media_type="image/png", headers={"Cache-Control": "max-age=604800"})


@app.middleware("http")
async def no_cache_api(request: Request, call_next):
    path = request.url.path
    if not path.startswith("/api/"):
        response = await call_next(request)
        for name in ("X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy"):  # no other site may put these in a frame
            response.headers.setdefault(name, webpage.HEADERS[name])
        if response.headers.get("content-type", "").startswith("text/html"):  # the pages for people without the app
            response.headers.setdefault("Content-Security-Policy", webpage.SIMPLE_POLICY)
        return response
    if webpage.from_elsewhere(request):
        _app_log.warning("Refused %s %s: it came from another website (%s)", request.method, path, request.headers.get("origin", "")[:80])
        return JSONResponse({"detail": "That request came from another website."}, 403)
    began = time.monotonic()
    request.state.reason = ""
    changes = request.method not in ("GET", "HEAD", "OPTIONS")
    # who it is and what it's about, read before the request runs (a signed-out person or a deleted recipe is gone
    # afterwards)
    who, admin, known = await run_in_threadpool(_before, request) if changes else (None, False, {})
    told = activity.listen()
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    took = time.monotonic() - began
    failed = response.status_code >= 400
    if changes or failed or took > activity.SLOW:
        if not changes:
            try:
                who = await run_in_threadpool(_who, request)
            except db.Restored:  # who it was isn't known any more
                pass
        # only the app's own name for the phone: a browser's is long and says little
        activity.record(request.method, path, response.status_code, who, known=known, took=took,
                        device=" ".join(request.headers.get("x-dishstash-device", "").split())[:80], reason=request.state.reason, told=told, own=admin)
    if changes and not failed and (said := activity.said(request.method, path, known, told)):
        response.headers["X-Dishstash-Said"] = said
    return response


class OneDatabase:
    """The first thing every request goes through. While a backup is put back a new request waits for a moment, and then has
    all of the new database. One that had begun before is refused with "try again" when it still wants something: who and
    what it was about can be somebody and something else by now."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        until = time.monotonic() + 20
        while (work := db.begin()) is None:
            if time.monotonic() > until:
                return await _try_again(db.Restored())(scope, receive, send)
            await asyncio.sleep(0.05)
        started = False

        async def sent(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, sent)
        except db.Restored as problem:
            if started:
                raise
            await _try_again(problem)(scope, receive, send)
        finally:
            db.finish(work)


app.add_middleware(OneDatabase)


for module in (auth_routes, push_routes, invites, recipes, imports, folders, groceries, plan, printing, widget, admin, share, storage, backups):
    app.include_router(module.router)


@app.get("/api/health")
def health():
    return {"ok": True, "app": "dishstash", "version": VERSION}


class ServerOrCloud(StaticFiles):
    """A photo or video still on the server is sent from here; one in cloud storage gets a short-lived signed
    link to it, so it streams straight from the cloud."""

    def __init__(self, directory, kind: str):
        super().__init__(directory=directory)
        self.kind = kind

    async def _through(self, name: str):
        """A photo that is in the cloud, sent by this server itself."""
        copy = backup.temp_file(".jpg")
        try:
            there = await run_in_threadpool(cloud.fetch_to, self.kind, name, copy)
        except BaseException:
            copy.unlink(missing_ok=True)
            raise
        if not there:
            copy.unlink(missing_ok=True)
            raise StarletteHTTPException(404)
        return FileResponse(copy, media_type=media.content_type(name) or "application/octet-stream", background=BackgroundTask(copy.unlink, missing_ok=True),
                            headers={**media.SAFE_HEADERS, "Cache-Control": "private, max-age=604800"})

    async def get_response(self, path, scope):
        # only with a grant from the server or a live share link (see media.py); otherwise as if it didn't exist
        if "/" in path or not media.allowed(self.kind, path, scope.get("query_string", b"")):
            raise StarletteHTTPException(404)
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            try:
                headers = Headers(scope=scope)
                if self.kind == "images" and headers.get("x-dishstash-keep") and scope["method"] == "GET":
                    return await self._through(path)  # the web page keeps it for use without internet
                found = await run_in_threadpool(cloud.serve, self.kind, path)
                if found is None:
                    raise exc
                if scope["method"] == "HEAD" and found[0] != "link":
                    response = Response(status_code=200, headers={"Accept-Ranges": "bytes", "Content-Length": str(cloud.size_of(self.kind, path) or 0)})
                elif found[0] == "link":
                    response = RedirectResponse(found[1], status_code=302)
                else:  # Google Drive: passed through, the part the player asked for
                    status, headers, body = await run_in_threadpool(
                        drives.open_stream, found[1], f"{self.kind}/{path}", found[2], headers.get("range"))
                    response = StreamingResponse(body, status_code=status, headers=headers)
            except cloud.CloudError as problem:
                _app_log.warning("Couldn't send %s from cloud storage: %s", path, problem)
                raise StarletteHTTPException(502) from problem
        response.headers.update(media.SAFE_HEADERS)
        # a link to the cloud works for hours, the address of the photo here for a week
        response.headers["Cache-Control"] = "no-store" if response.status_code == 302 else "private, max-age=604800"
        if response.status_code in (200, 206):
            kind = media.content_type(path)
            if kind and kind.split("/")[0] == ("image" if self.kind == "images" else "video"):
                response.headers["Content-Type"] = kind
            else:  # not a type this server makes: never shown in a page
                response.headers["Content-Type"] = "application/octet-stream"
                response.headers["Content-Disposition"] = "attachment"
        return response


app.mount("/images", ServerOrCloud(db.IMAGE_DIR, "images"), name="images")
app.mount("/videos", ServerOrCloud(db.VIDEO_DIR, "videos"), name="videos")


app.include_router(webpage.routes())


@app.get("/privacy", response_class=HTMLResponse)
def privacy():
    """The privacy policy of a Dishstash server, as Google, Dropbox and Microsoft ask for one."""
    return share.simple_page(
        "Dishstash privacy policy",
        "<h1>Privacy policy</h1>"
        "<p>This Dishstash server is run by its admin, for the people they add to it. Nobody else, including the "
        "people who make Dishstash, runs it or receives anything from it.</p>"
        "<h2>What the server keeps</h2>"
        "<p>Each person's account (a name, a username and a scrambled password), their recipes, folders, grocery "
        "lists, meal plans and settings, and the photos and videos of their recipes, on this server or in the cloud "
        "storage chosen for them. A log of what was done and what went wrong, with passwords, keys and sign-ins "
        "always hidden.</p>"
        "<h2>What it sends elsewhere</h2>"
        "<ul>"
        "<li>The web pages and posts people save recipes from are fetched from those sites.</li>"
        "<li>When an AI is switched on, a recipe's text (and, to read a video, its sound and stills from it) goes to the AI service the "
        "admin or the person chose, to be read, translated or read aloud, or to answer a question about it.</li>"
        "<li>When cloud storage is connected, recipe photos and videos (and, for the server's storage, its backups) "
        "go to that storage.</li>"
        "<li>To see whether there is a newer Dishstash, this server asks GitHub for the newest version when its admin's app or page wants "
        "to know (the admin can switch that off), and the Android app downloads its update from GitHub. Nothing about you is sent along.</li>"
        "</ul>"
        "<p>Hands-free cooking uses the microphone only while it is switched on. The phone's or browser's own speech "
        "recognition does the listening (a browser may send the sound to its maker for that); Dishstash records nothing "
        "and sends no sound to this server.</p>"
        "<p>When someone allows notifications on the web page, the message of a timer or an evening reminder goes through the browser maker's message "
        "service (Apple, Google, Mozilla or Microsoft), encrypted so that only that browser can read it.</p>"
        "<p>Nothing is sold, shared for advertising, or used for anything but running this recipe app.</p>"
        "<h2>Google Drive, Dropbox and OneDrive</h2>"
        "<p>When a person connects their own account, Dishstash only uses its own folder in it (Google Drive: only "
        "the files Dishstash made), to keep, show and delete their recipes' photos and videos and, for the server's "
        "storage, its backups. The server keeps a lasting sign-in for the account, never the password, and never puts "
        "it in backups. Dishstash's use and transfer of information received from Google APIs adheres to the "
        '<a href="https://developers.google.com/terms/api-services-user-data-policy">Google API Services User Data '
        "Policy</a>, including the Limited Use requirements.</p>"
        "<h2>Removing it</h2>"
        "<p>Disconnect a storage in the app (Settings → My storage, or Storage for the admin), or remove Dishstash's "
        "access in the account's own settings. A person can export or delete their recipes at any time, and the admin "
        "can delete their account, which deletes their recipes and the files only they used.</p>"
        "<h2>Questions</h2>"
        "<p>Ask the admin of this server, who decides what it keeps and for how long.</p>",
    )
