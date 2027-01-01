"""Sign in, sign out, first-time setup and account changes."""

from __future__ import annotations

import logging

import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from .. import activity, ai, ai_providers, auth, cloud, db, first_setup
from .invites import accept_invite, load_invite

router = APIRouter(prefix="/api")
log = logging.getLogger("dishstash.accounts")

_failures: dict[str, list[float]] = defaultdict(list)
WINDOW = 15 * 60
# wrong tries allowed in 15 minutes: for one username from one address, for one username from anywhere,
# and from one address for any usernames
LIMITS = {"pair": 10, "account": 30, "address": 50, "everyone": 300}
MAX_KEYS = 20000  # the memory this may use is bounded, whatever is thrown at it


def _client_ip(request: Request) -> str:
    """The address the request came from. Forwarded addresses count only from a proxy the server trusts
    (uvicorn's --forwarded-allow-ips: the server itself and local networks, unless configured otherwise);
    a header sent by anyone else is ignored."""
    return request.client.host if request.client else "unknown"


def _keys(request: Request, username: str) -> dict:
    address, name = _client_ip(request), username.strip().lower()[:80]
    return {"pair": f"p:{address}:{name}", "account": f"a:{name}", "address": f"i:{address}"}


def _check_rate(keys: dict) -> None:
    now = time.time()
    for kind, key in keys.items():
        _failures[key] = [t for t in _failures.get(key, []) if now - t < WINDOW]
        if not _failures[key]:
            _failures.pop(key, None)
        elif len(_failures[key]) >= LIMITS[kind]:
            raise HTTPException(429, "Too many wrong passwords. Wait 15 minutes and try again.")


def _failed(keys: dict) -> None:
    if len(_failures) > MAX_KEYS:  # drop the oldest, but not what protects an account
        for key in sorted((k for k in _failures if not k.startswith(("a:", "w:", "everyone"))) if len(_failures) < 2 * MAX_KEYS else list(_failures), key=lambda k: _failures[k][-1] if _failures[k] else 0)[: MAX_KEYS // 2]:
            _failures.pop(key, None)
    now = time.time()
    for key in keys.values():
        _failures[key].append(now)


class SetupBody(BaseModel):
    username: str
    password: str
    display_name: str = ""
    setup_code: str = ""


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
_SETTING_WORDS = {"asWritten": "as written", "metric": "grams and ml", "us": "cups and ounces"}


def app_settings(user_id: int) -> dict:
    rows = db.all_rows("SELECT key, value FROM user_settings WHERE user_id = ? AND key LIKE 'app:%'", (user_id,))
    return {row["key"][4:]: row["value"] for row in rows if row["key"][4:] in APP_SETTINGS}


class AppSettings(BaseModel):
    units: str | None = None


@router.put("/me/settings")
def save_app_settings(body: AppSettings, user=Depends(auth.current_user)):
    before = app_settings(user["id"])
    for key, allowed in APP_SETTINGS.items():
        value = getattr(body, key)
        if value is None:
            continue
        if value not in allowed:
            raise HTTPException(400, f"{key} can't be {value}.")
        activity.tell_change(key, _SETTING_WORDS.get(before.get(key), "not chosen yet"), _SETTING_WORDS[value])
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
    """The first account, made with the setup code the server printed in its log at its first start.
    Checking that there is no account yet and making this one happen in one step, so two can't both win."""
    if db.one("SELECT 1 FROM users LIMIT 1"):
        raise HTTPException(400, "This server is already set up. Sign in instead.")
    keys = {"address": f"i:{_client_ip(request)}", "everyone": "everyone:setup"}
    _check_rate(keys)
    if not first_setup.matches(body.setup_code):
        _failed(keys)
        log.warning("First setup refused from %s: wrong setup code", _client_ip(request))
        raise HTTPException(403, "That setup code isn't right. It's in the server's log (on Unraid: the dishstash "
                                 "container's log icon), or in setup-code.txt in its data folder.")
    with db.transaction():
        if db.one("SELECT 1 FROM users LIMIT 1"):
            raise HTTPException(400, "This server is already set up. Sign in instead.")
        user_id = auth.create_user(body.username, body.password, body.display_name, is_admin=True)
    first_setup.used()
    log.info("%s made the first account (the admin) from %s", body.display_name.strip() or body.username.strip(), _client_ip(request))
    token = auth.create_session(user_id, auth.device_name(request))
    auth.set_session_cookie(response, request, token)
    return {"ok": True, "token": token}


@router.post("/auth/login")
def login(body: LoginBody, request: Request, response: Response):
    keys = _keys(request, body.username)
    _check_rate(keys)
    row = db.one("SELECT id, password_hash FROM users WHERE username = ?", (body.username.strip(),))
    if row is None:
        auth.check_nobody(body.password)
    if row is None or not auth.check_password(body.password, row["password_hash"]):
        _failed(keys)
        log.warning("Sign-in failed for username %r from %s (%s)", body.username.strip()[:60], _client_ip(request),
                    "no such username" if row is None else "wrong password")
        raise HTTPException(401, "That username and password don't match.")
    _failures.pop(keys["pair"], None)
    log.info("%s signed in from %s", body.username.strip(), _client_ip(request))
    token = auth.create_session(row["id"], auth.device_name(request))
    auth.set_session_cookie(response, request, token)
    return {"ok": True, "token": token}


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    token = auth.request_token(request)
    if token:
        db.execute("DELETE FROM sessions WHERE token = ?", (auth.stored(token),))
    response.delete_cookie(auth.COOKIE, path="/")
    return {"ok": True}


@router.post("/auth/register")
def register(body: RegisterBody, request: Request, response: Response):
    keys = {"address": f"r:{_client_ip(request)}"}
    _check_rate(keys)
    invite = load_invite(body.invite)
    if invite is None:
        _failed(keys)
        raise HTTPException(400, "That invite link has expired. Ask for a new one.")
    with db.transaction():
        user_id = auth.create_user(body.username, body.password, body.display_name)
        accept_invite(invite, user_id)
    token = auth.create_session(user_id, auth.device_name(request))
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
    keys = {"pair": f"w:{user['id']}"}
    _check_rate(keys)
    if row is None or not auth.check_password(body.current_password, row["password_hash"]):
        _failed(keys)
        raise HTTPException(400, "Your current password isn't right.")
    if len(body.new_password) < 6:
        raise HTTPException(400, "Passwords need at least 6 characters.")
    if body.new_password == body.current_password:
        raise HTTPException(400, "Choose a password that's different from the one you were given.")
    db.execute("UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
               (auth.hash_password(body.new_password), user["id"]))
    _failures.pop(keys["pair"], None)
    log.info("%s changed their password", user["display_name"])
    token = auth.request_token(request)
    db.execute("DELETE FROM sessions WHERE user_id = ? AND token != ?", (user["id"], auth.stored(token) if token else ""))
    return {"ok": True}


@router.get("/me/sessions")
def my_sessions(user=Depends(auth.current_user)):
    """The phones (and browsers) signed in to this account."""
    rows = db.all_rows("SELECT rowid AS id, device, created_at, last_seen FROM sessions WHERE user_id = ? ORDER BY last_seen DESC",
                       (user["id"],))
    return [{"id": r["id"], "device": r["device"] or "Unknown", "signed_in": r["created_at"], "last_used": r["last_seen"],
             "this_one": r["id"] == user["session_id"]} for r in rows]


@router.delete("/me/sessions/{session_id}")
def sign_out_one(session_id: int, user=Depends(auth.current_user)):
    db.execute("DELETE FROM sessions WHERE rowid = ? AND user_id = ?", (session_id, user["id"]))
    log.info("%s signed out one of their phones", user["display_name"])
    return my_sessions(user)


@router.delete("/me/sessions")
def sign_out_others(user=Depends(auth.current_user)):
    db.execute("DELETE FROM sessions WHERE user_id = ? AND rowid != ?", (user["id"], user["session_id"]))
    log.info("%s signed out all their other phones", user["display_name"])
    return my_sessions(user)
