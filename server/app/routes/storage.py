"""Storage for recipe photos and videos.

Settings → Storage (admin): where everyone's photos and videos are kept — on the server, or in cloud storage
(Backblaze B2, Cloudflare R2, another S3 service, Google Drive, Dropbox or OneDrive) up to a limit the admin sets —
and the sign-in apps for Google Drive, Dropbox and OneDrive, which this server needs before anyone can connect them.

Settings → My storage (everyone): a person's own Google Drive, Dropbox or OneDrive for their own recipes' photos
and videos.
"""

from __future__ import annotations

import html
import logging
import os

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from .. import auth, cloud, db, drives, settings
from .share import simple_page

router = APIRouter(prefix="/api")
log = logging.getLogger("dishstash.storage")


def _server_bytes() -> int:
    total = 0
    for folder in (db.IMAGE_DIR, db.VIDEO_DIR):
        try:
            with os.scandir(folder) as entries:
                total += sum(e.stat().st_size for e in entries if e.is_file())
        except OSError:
            pass
    return total


def _apps() -> dict:
    """The sign-in apps the admin made for Google Drive, Dropbox and OneDrive (never their secrets)."""
    found = {}
    for service, info in drives.SERVICES.items():
        client_id, secret = drives.app_of(service)
        found[service] = {"name": info.name, "ready": drives.ready(service), "client_id": client_id,
                          "secret_hint": f"…{secret[-4:]}" if len(secret) >= 8 else ""}
    return found


def _state() -> dict:
    cfg = cloud.config()
    return {
        "provider": cfg.provider,
        "providers": cloud.PROVIDERS,
        "endpoint": cfg.endpoint,
        "bucket": cfg.bucket,
        "key_id": cfg.key_id,
        "secret_hint": f"…{cfg.secret[-4:]}" if len(cfg.secret) >= 8 else "",
        "region": cfg.region,
        "account": cfg.account,
        "label": cfg.label,
        "connected": cfg.complete,
        "on": cloud.is_on(),
        "limit_gb": cloud.limit_bytes() / 1024 ** 3,
        "cloud_bytes": cloud.used_bytes(),
        "cloud_files": cloud.file_count(),
        "server_bytes": _server_bytes(),
        "note": cloud.note(),
        "moving": cloud.progress(),
        "apps": _apps(),
        "redirect": drives.redirect(),
    }


@router.get("/storage")
def get_storage(user=Depends(auth.admin_user)):
    return _state()


class Connection(BaseModel):
    provider: str = "b2"
    endpoint: str
    bucket: str
    key_id: str
    secret: str = ""  # empty: keep the saved one
    region: str = ""


@router.post("/storage/test")
async def connect(body: Connection, user=Depends(auth.admin_user)):
    """Check the bucket really takes a file (write, read back, delete); when it does, save the connection."""
    saved = cloud.config()
    try:
        endpoint = cloud.clean_endpoint(body.endpoint)
    except cloud.CloudError as exc:
        raise HTTPException(400, str(exc)) from exc
    cfg = cloud.Config(
        provider=body.provider if body.provider in cloud.S3_PROVIDERS else "s3",
        endpoint=endpoint,
        bucket=body.bucket.strip().strip("/"),
        key_id=body.key_id.strip(),
        secret=body.secret.strip() or (saved.secret if not saved.drive else ""),
        region=cloud.region_for(endpoint, body.region),
    )
    if saved.complete and cloud.file_count() and (saved.drive or (cfg.endpoint, cfg.bucket) != (saved.endpoint, saved.bucket)):
        raise HTTPException(400, "Files are still in the old storage. Bring them back to the server first, then change it.")
    try:
        await run_in_threadpool(cloud.test, cfg)
    except cloud.CloudError as exc:
        log.warning("Testing cloud storage at %s failed: %s", cfg.host or "?", exc)
        raise HTTPException(400, str(exc)) from exc
    cloud.save_config(cfg)
    drives.forget("server")
    log.info("Cloud storage connected: %s, bucket %s", cloud.PROVIDERS[cfg.provider], cfg.bucket)
    return _state()


class Choices(BaseModel):
    on: bool | None = None
    limit_gb: float | None = None


@router.put("/storage")
def change_storage(body: Choices, user=Depends(auth.admin_user)):
    if body.limit_gb is not None:
        if not 0 < body.limit_gb <= 100000:
            raise HTTPException(400, "Type the limit in GB, for example 10.")
        settings.put("cloud_limit_gb", f"{body.limit_gb:g}")
        settings.put("cloud_full", "false")
        log.info("Cloud storage limit: %s GB", f"{body.limit_gb:g}")
    if body.on is not None:
        if body.on and not cloud.config().complete:
            raise HTTPException(400, "Connect the cloud storage first.")
        settings.put("cloud_on", "true" if body.on else "false")
        log.info("New videos and photos go %s", "to the cloud" if body.on else "on the server")
    return _state()


class Move(BaseModel):
    to: str  # "cloud" or "server"


@router.post("/storage/move")
def move(body: Move, user=Depends(auth.admin_user)):
    if body.to not in ("cloud", "server"):
        raise HTTPException(400, "Move to the cloud or back to the server.")
    if not cloud.config().complete:
        raise HTTPException(400, "Connect the cloud storage first.")
    cloud.move_all(body.to)
    return _state()


@router.delete("/storage")
def disconnect(user=Depends(auth.admin_user)):
    if cloud.file_count():
        raise HTTPException(400, "Some videos and photos are still in the cloud. Bring them back to the server first.")
    cloud.clear_config("server")
    log.info("Cloud storage disconnected")
    return _state()


# --- sign-in apps (admin) ------------------------------------------------------------------------------------------

class SignInApp(BaseModel):
    client_id: str
    client_secret: str = ""  # empty: keep the saved one
    address: str  # this server's https address, as the app connects to it


@router.put("/storage/apps/{service}")
def save_app(service: str, body: SignInApp, user=Depends(auth.admin_user)):
    if service not in drives.SERVICES:
        raise HTTPException(404, "That isn't a service Dishstash can use.")
    try:
        redirect = drives.redirect_for(body.address)
    except drives.DriveError as exc:
        raise HTTPException(400, str(exc)) from exc
    client_id = body.client_id.strip()
    secret = body.client_secret.strip() or drives.app_of(service)[1]
    if not client_id or not secret:
        raise HTTPException(400, "Paste the client ID and the client secret.")
    settings.put(f"oauth_{service}_id", client_id)
    settings.put(f"oauth_{service}_secret", secret)
    settings.put("oauth_redirect", redirect)
    log.info("Sign-in app for %s saved (people come back to %s)", drives.SERVICES[service].name, redirect)
    return _state()


@router.delete("/storage/apps/{service}")
def forget_app(service: str, user=Depends(auth.admin_user)):
    if service not in drives.SERVICES:
        raise HTTPException(404, "That isn't a service Dishstash can use.")
    in_use = _stores_using(service)
    if in_use:
        raise HTTPException(400, f"{drives.SERVICES[service].name} is still connected ({len(in_use)}). Disconnect it "
                                 "there first.")
    settings.put(f"oauth_{service}_id", "")
    settings.put(f"oauth_{service}_secret", "")
    log.info("Sign-in app for %s removed", drives.SERVICES[service].name)
    return _state()


def _stores_using(service: str) -> list[str]:
    stores = ["server"] if cloud.config("server").provider == service and cloud.config("server").complete else []
    for row in db.all_rows("SELECT user_id FROM user_settings WHERE key = 'cloud:provider' AND value = ?", (service,)):
        if cloud.config(f"user:{row['user_id']}").complete:
            stores.append(f"user:{row['user_id']}")
    return stores


# --- signing in to Google Drive, Dropbox or OneDrive ---------------------------------------------------------------

class SignIn(BaseModel):
    provider: str
    to: str = "me"  # "me": the person's own storage; "server": the server's (admin)
    web: bool = False  # started on the web page: it leads back there


@router.post("/storage/connect")
def start_sign_in(body: SignIn, user=Depends(auth.current_user)):
    """The address of the service's sign-in page. The app opens it in the browser; the service sends the person
    back to /api/storage/callback, which finishes connecting."""
    if body.to == "server":
        if not user["is_admin"]:
            raise HTTPException(403, "Only the admin can change the server's storage.")
        store = "server"
    else:
        store = f"user:{user['id']}"
    saved = cloud.config(store)
    if saved.complete and cloud.file_count(store) and saved.provider != body.provider:
        raise HTTPException(400, "Files are still in the old storage. Bring them back to the server first, then change it.")
    try:
        url = drives.start(body.provider, store, user["id"], body.web)
    except drives.DriveError as exc:
        raise HTTPException(400, str(exc)) from exc
    log.info("%s is signing in to %s for %s", user["display_name"], drives.SERVICES[body.provider].name,
             "the server's storage" if store == "server" else "their own storage")
    return {"url": url}


def _finish(pending: dict, code: str) -> cloud.Config:
    store = pending["store"]
    saved = cloud.config(store)
    cfg = cloud.Config(provider=pending["service"], token=drives.finish(pending, code), store=store)
    drives.forget(store)
    cfg.account = drives.account(cfg)
    if saved.complete and cloud.file_count(store) and (saved.provider, saved.account) != (cfg.provider, cfg.account):
        raise drives.DriveError("Files are still in the account that was connected before. Bring them back to the "
                                "server first, then connect another account.")
    if cfg.provider == "gdrive":
        cfg.folder = drives.google_folder(cfg)
    cloud.test(cfg)
    cloud.save_config(cfg)
    if store != "server":
        cloud.set_on(store, True)  # a person connects their own storage to use it
    return cfg


@router.get("/storage/callback", response_class=HTMLResponse)
def back_from_sign_in(request: Request, state: str = "", code: str = "", error: str = "", error_description: str = ""):
    """Where Google, Dropbox or Microsoft send the browser back after signing in. Someone could send another person
    their own link to sign in with, so it is only finished straight away in the browser of the one who started it; in
    any other (the app opens the phone's browser) the page says whose Dishstash it is for, and asks."""
    pending = drives.look(state)
    here = auth.user_from_request(request)
    if pending is not None and code and not error and (here is None or here["id"] != pending["user_id"]):
        person = db.one("SELECT display_name, username FROM users WHERE id = ?", (pending["user_id"],))
        if person is not None:
            return _ask_first(drives.SERVICES[pending["service"]].name, person, pending["store"] == "server", state, code)
    return _finish_sign_in(state, code, error, error_description)


@router.post("/storage/callback", response_class=HTMLResponse)
def finish_sign_in(state: str = Form(""), code: str = Form("")):
    return _finish_sign_in(state, code)


def _ask_first(name: str, person, server: bool, state: str, code: str) -> HTMLResponse:
    e = html.escape
    whose = "this server's storage" if server else f"the recipes of {e(person['display_name'])} ({e(person['username'])})"
    return HTMLResponse(simple_page(f"Connect {name}", f"<h1>Connect {e(name)}?</h1>"
        f"<p>Your {e(name)} will keep the photos and videos of <b>{whose}</b>.</p>"
        "<p>Only go on if you started this in Dishstash yourself. If someone sent you a link, close this page.</p>"
        "<form method='post' action='/api/storage/callback'>"
        f"<input type='hidden' name='state' value='{e(state)}'><input type='hidden' name='code' value='{e(code)}'>"
        "<button type='submit'>Connect</button></form>"))


def _finish_sign_in(state: str, code: str, error: str = "", error_description: str = "") -> HTMLResponse:
    pending = drives.take(state)
    if pending is None:
        return _page("That sign-in has run out", "Go back to Dishstash and tap Connect again.", 400)
    name = drives.SERVICES[pending["service"]].name
    to = ("/settings/server-storage" if pending["store"] == "server" else "/settings/my-storage") if pending.get("web") else ""
    if error or not code:
        log.warning("Signing in to %s didn't finish: %s %s", name, error, error_description[:120])
        reason = "You didn't allow access." if error == "access_denied" else f"{name} said: {error_description or error}."
        return _page(f"{name} isn't connected", f"{reason} Go back to Dishstash and try again.", 400, to)
    try:
        cfg = _finish(pending, code)
    except drives.DriveError as exc:
        log.warning("Connecting %s failed: %s", name, exc)
        return _page(f"{name} isn't connected", f"{exc} Go back to Dishstash and try again.", 400, to)
    whose = "the server's storage" if cfg.store == "server" else "your recipes' videos and photos"
    log.info("%s connected (%s) for %s", name, cfg.account or "account", "the server" if cfg.store == "server" else cfg.store)
    return _page(f"{name} is connected", f"Dishstash will keep {whose} in {cfg.label}." + ("" if to else " You can go back to the app now."), to=to)


def _page(title: str, text: str, status: int = 200, to: str = "") -> HTMLResponse:
    body = f"<h1>{html.escape(title)}</h1><p>{html.escape(text)}</p>" + (f"<a class='save' href='{to}'>Back to Dishstash</a>" if to else "")
    return HTMLResponse(simple_page(title, body), status_code=status)


# --- my storage (everyone) -----------------------------------------------------------------------------------------

def _mine(user: dict, with_usage: bool = True) -> dict:
    store = f"user:{user['id']}"
    cfg = cloud.config(store)
    usage = drives.usage(cfg) if with_usage and cfg.complete and cfg.drive else None
    server = cloud.config("server")
    return {
        "provider": cfg.provider if cfg.complete else "",
        "name": cloud.PROVIDERS.get(cfg.provider, "") if cfg.complete else "",
        "account": cfg.account,
        "connected": cfg.complete,
        "on": cloud.is_on(store),
        "files": cloud.file_count(store),
        "bytes": cloud.used_bytes(store),
        "usage": {"used": usage[0], "total": usage[1]} if usage else None,
        "available": [{"id": s, "name": info.name} for s, info in drives.SERVICES.items() if drives.ready(s)],
        "server_cloud": server.label if cloud.is_on("server") else "",
        "moving": cloud.progress(store),
        "limit_gb": float(cloud.limit_text(store) or 0) or None,
        "note": cloud.own_note(store),
    }


@router.get("/me/storage")
async def my_storage(user=Depends(auth.current_user)):
    return await run_in_threadpool(_mine, user)


class MyChoices(BaseModel):
    on: bool | None = None
    limit_gb: float | None = None  # 0: no limit of their own (their account's space is the limit)


@router.put("/me/storage")
async def change_my_storage(body: MyChoices, user=Depends(auth.current_user)):
    store = f"user:{user['id']}"
    if body.limit_gb is not None:
        if not 0 <= body.limit_gb <= 100000:
            raise HTTPException(400, "Type the limit in GB, for example 5, or 0 for no limit.")
        cloud.set_limit(store, body.limit_gb)
        log.info("%s's own storage limit: %s", user["display_name"], f"{body.limit_gb:g} GB" if body.limit_gb else "none")
    if body.on is not None:
        if body.on and not cloud.config(store).complete:
            raise HTTPException(400, "Connect Google Drive, Dropbox or OneDrive first.")
        cloud.set_on(store, body.on)
        log.info("%s keeps new videos and photos %s", user["display_name"],
                 f"in their {cloud.PROVIDERS.get(cloud.config(store).provider, 'storage')}" if body.on else "on the server")
    return await run_in_threadpool(_mine, user, False)


@router.post("/me/storage/move")
async def move_mine(body: Move, user=Depends(auth.current_user)):
    store = f"user:{user['id']}"
    if body.to not in ("cloud", "server"):
        raise HTTPException(400, "Move to your storage or back to the server.")
    if not cloud.config(store).complete:
        raise HTTPException(400, "Connect Google Drive, Dropbox or OneDrive first.")
    cloud.move_all(body.to, store)
    return await run_in_threadpool(_mine, user, False)


@router.delete("/me/storage")
async def disconnect_mine(user=Depends(auth.current_user)):
    store = f"user:{user['id']}"
    if cloud.file_count(store):
        raise HTTPException(400, "Some of your videos and photos are still there. Bring them back to the server first.")
    cloud.clear_config(store)
    log.info("%s disconnected their own storage", user["display_name"])
    return await run_in_threadpool(_mine, user, False)
