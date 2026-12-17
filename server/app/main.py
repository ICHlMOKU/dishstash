"""Dishstash server: the back end for the Dishstash phone app."""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import db, logbook
from .routes import admin, auth_routes, folders, groceries, imports, invites, plan, recipes, share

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

app = FastAPI(title="Dishstash", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def no_cache_api(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


for module in (auth_routes, invites, recipes, imports, folders, groceries, plan, admin, share):
    app.include_router(module.router)


@app.get("/api/health")
def health():
    return {"ok": True, "app": "dishstash", "version": VERSION}


app.mount("/images", StaticFiles(directory=db.IMAGE_DIR), name="images")
app.mount("/videos", StaticFiles(directory=db.VIDEO_DIR), name="videos")


@app.get("/", response_class=HTMLResponse)
def home():
    return share.simple_page(
        "Dishstash server",
        "<h1>Dishstash is running</h1><p>Open the Dishstash app on your phone and enter this page's address to connect.</p>",
    )
