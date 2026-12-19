"""Dishstash server: the back end for the Dishstash phone app."""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from starlette.datastructures import Headers
from starlette.exceptions import HTTPException as StarletteHTTPException

from starlette.concurrency import run_in_threadpool

from . import activity, auth, cloud, db, drives, first_setup, limits, logbook, logins, media
from . import backup
from .routes import admin, auth_routes, backups, folders, groceries, imports, invites, plan, recipes, share, storage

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
logbook.setup()
VERSION = os.environ.get("DISHSTASH_VERSION", "dev")
_app_log.info("Dishstash server %s started; data in %s, videos in %s", VERSION, db.DATA_DIR, db.VIDEO_DIR)
auth.migrate_sessions()
first_setup.ensure()
logins.migrate()
backup.start_nightly()

app = FastAPI(title="Dishstash", docs_url=None, redoc_url=None, openapi_url=None)


def _who(request: Request) -> str | None:
    user = auth.user_from_request(request)
    return user["display_name"] if user else None


app.add_middleware(limits.BodyLimit)


@app.middleware("http")
async def no_cache_api(request: Request, call_next):
    path = request.url.path
    changes = path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS")
    # who it is, read before the request runs (a sign-out or a deleted account is gone afterwards)
    who = await run_in_threadpool(_who, request) if changes else None
    response = await call_next(request)
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if changes:
        activity.record(request.method, path, response.status_code, who)
    return response


for module in (auth_routes, invites, recipes, imports, folders, groceries, plan, admin, share, storage, backups):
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
                found = await run_in_threadpool(cloud.serve, self.kind, path)
                if found is None:
                    raise exc
                if found[0] == "link":
                    response = RedirectResponse(found[1], status_code=302)
                else:  # Google Drive: passed through, the part the player asked for
                    status, headers, body = await run_in_threadpool(
                        drives.open_stream, found[1], f"{self.kind}/{path}", found[2], Headers(scope=scope).get("range"))
                    response = StreamingResponse(body, status_code=status, headers=headers)
            except cloud.CloudError as problem:
                _app_log.warning("Couldn't send %s from cloud storage: %s", path, problem)
                raise StarletteHTTPException(502) from problem
        response.headers.update(media.SAFE_HEADERS)
        response.headers["Cache-Control"] = "private, max-age=604800"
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


@app.get("/", response_class=HTMLResponse)
def home():
    return share.simple_page(
        "Dishstash server",
        "<h1>Dishstash is running</h1><p>Open the Dishstash app on your phone and enter this page's address to connect.</p>",
    )
