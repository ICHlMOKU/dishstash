"""Sign in, sign out, first-time setup and account changes."""

from __future__ import annotations

import logging

import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from .. import ai, ai_providers, auth, cloud, db
from .invites import accept_invite, load_invite

router = APIRouter(prefix="/api")
log = logging.getLogger("dishstash.accounts")

_failures: dict[str, list[float]] = defaultdict(list)
WINDOW = 15 * 60
MAX_FAILURES = 10


def _client_ip(request: Request) -> str:
    return (
        request.headers.get("cf-connecting-ip")
        or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or (request.client.host if request.client else "unknown")
    )


def _check_rate(key: str) -> None:
    now = time.time()
    _failures[key] = [t for t in _failures[key] if now - t < WINDOW]
    if len(_failures[key]) >= MAX_FAILURES:
        raise HTTPException(429, "Too many wrong passwords. Wait 15 minutes and try again.")


class SetupBody(BaseModel):
    username: str
    password: str
    display_name: str = ""


class LoginBody(BaseModel):
    username: str
    password: str


class RegisterBody(BaseModel):
    username: str
    password: str
    display_name: str = ""
    invite: str


class ProfileBody(BaseModel):
    display_name: str


class PasswordBody(BaseModel):
    current_password: str
    new_password: str


def _ai_for(user: dict | None) -> bool:
    with ai_providers.acting_for(user["id"] if user else None):
        return ai.configured()


# The app's own choices kept with the account, so a new phone or a reinstall gets them back.
APP_SETTINGS = {"units": ("asWritten", "metric", "us")}


def app_settings(user_id: int) -> dict:
    rows = db.all_rows("SELECT key, value FROM user_settings WHERE user_id = ? AND key LIKE 'app:%'", (user_id,))
    return {row["key"][4:]: row["value"] for row in rows if row["key"][4:] in APP_SETTINGS}


class AppSettings(BaseModel):
    units: str | None = None


@router.put("/me/settings")
def save_app_settings(body: AppSettings, user=Depends(auth.current_user)):
    for key, allowed in APP_SETTINGS.items():
        value = getattr(body, key)
        if value is None:
            continue
        if value not in allowed:
            raise HTTPException(400, f"{key} can't be {value}.")
        db.execute(
            "INSERT INTO user_settings (user_id, key, value) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value",
            (user["id"], f"app:{key}", value),
        )
    return app_settings(user["id"])


@router.get("/auth/status")
def status(request: Request):
    user = auth.user_from_request(request)
    has_users = db.one("SELECT 1 FROM users LIMIT 1") is not None
    return {
        "setup_needed": not has_users,
        "user": user,
        "ai_enabled": _ai_for(user),
        "storage_note": cloud.note() if user and user["is_admin"] else "",
        "settings": app_settings(user["id"]) if user else {},
    }


@router.post("/auth/setup")
def setup(body: SetupBody, request: Request, response: Response):
    if db.one("SELECT 1 FROM users LIMIT 1"):
        raise HTTPException(400, "This server is already set up. Sign in instead.")
    user_id = auth.create_user(body.username, body.password, body.display_name, is_admin=True)
    token = auth.create_session(user_id)
    auth.set_session_cookie(response, request, token)
    return {"ok": True, "token": token}


@router.post("/auth/login")
def login(body: LoginBody, request: Request, response: Response):
    key = f"{_client_ip(request)}:{body.username.strip().lower()}"
    _check_rate(key)
    row = db.one("SELECT id, password_hash FROM users WHERE username = ?", (body.username.strip(),))
    if row is None or not auth.check_password(body.password, row["password_hash"]):
        _failures[key].append(time.time())
        log.warning("Sign-in failed for username %r from %s (%s)", body.username.strip()[:60], _client_ip(request),
                    "no such username" if row is None else "wrong password")
        raise HTTPException(401, "That username and password don't match.")
    _failures.pop(key, None)
    log.info("%s signed in from %s", body.username.strip(), _client_ip(request))
    token = auth.create_session(row["id"])
    auth.set_session_cookie(response, request, token)
    return {"ok": True, "token": token}


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    token = auth.request_token(request)
    if token:
        db.execute("DELETE FROM sessions WHERE token = ?", (token,))
    response.delete_cookie(auth.COOKIE, path="/")
    return {"ok": True}


@router.post("/auth/register")
def register(body: RegisterBody, request: Request, response: Response):
    _check_rate(f"register:{_client_ip(request)}")
    invite = load_invite(body.invite)
    if invite is None:
        _failures[f"register:{_client_ip(request)}"].append(time.time())
        raise HTTPException(400, "That invite link has expired. Ask for a new one.")
    user_id = auth.create_user(body.username, body.password, body.display_name)
    accept_invite(invite, user_id)
    token = auth.create_session(user_id)
    auth.set_session_cookie(response, request, token)
    return {"ok": True, "token": token, "kind": invite["kind"], "target_id": invite["target_id"]}


@router.put("/me")
def update_profile(body: ProfileBody, user=Depends(auth.current_user)):
    name = body.display_name.strip()[:60]
    if not name:
        raise HTTPException(400, "Enter a name.")
    db.execute("UPDATE users SET display_name = ? WHERE id = ?", (name, user["id"]))
    return {"ok": True}


@router.put("/me/password")
def change_password(body: PasswordBody, request: Request, user=Depends(auth.current_user)):
    row = db.one("SELECT password_hash FROM users WHERE id = ?", (user["id"],))
    if row is None or not auth.check_password(body.current_password, row["password_hash"]):
        raise HTTPException(400, "Your current password isn't right.")
    if len(body.new_password) < 6:
        raise HTTPException(400, "Passwords need at least 6 characters.")
    if body.new_password == body.current_password:
        raise HTTPException(400, "Choose a password that's different from the one you were given.")
    db.execute("UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
               (auth.hash_password(body.new_password), user["id"]))
    log.info("%s changed their password", user["display_name"])
    token = auth.request_token(request)
    db.execute("DELETE FROM sessions WHERE user_id = ? AND token != ?", (user["id"], token or ""))
    return {"ok": True}
