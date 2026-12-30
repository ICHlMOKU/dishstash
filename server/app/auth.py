"""Accounts, passwords and sign-in sessions."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from . import db

COOKIE = "dishstash_session"
SESSION_DAYS = 60  # signed out after this long without using the app
MAX_SESSION_DAYS = 180  # and after this long whatever (sign in again, then it starts over)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    digest = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(digest.hex(), digest_hex)


_NOBODY = hash_password(secrets.token_hex(16))


def check_nobody(password: str) -> None:
    """As much work as checking a real password, so how long a sign-in takes doesn't tell which usernames exist."""
    check_password(password, _NOBODY)


def validate_new_account(username: str, password: str) -> tuple[str, str]:
    username = (username or "").strip()
    if not (2 <= len(username) <= 32) or not all(ch.isalnum() or ch in "._-" for ch in username):
        raise HTTPException(400, "Usernames are 2 to 32 letters or numbers (dots, dashes and underscores are fine).")
    if len(password or "") < 6:
        raise HTTPException(400, "Passwords need at least 6 characters.")
    return username, password


def create_user(username: str, password: str, display_name: str, is_admin: bool = False) -> int:
    username, password = validate_new_account(username, password)
    if db.one("SELECT id FROM users WHERE username = ?", (username,)):
        raise HTTPException(409, "That username is taken.")
    try:
        cursor = db.execute(
            f"INSERT INTO users (id, username, display_name, password_hash, is_admin, created_at) VALUES ({db.next_id('users')}, ?, ?, ?, ?, ?)",
            (username, (display_name or username).strip()[:60] or username, hash_password(password), int(is_admin), db.now()),
        )
    except sqlite3.IntegrityError as exc:  # someone else was a moment quicker
        raise HTTPException(409, "That username is taken.") from exc
    return int(cursor.lastrowid)


def stored(token: str) -> str:
    """What the database keeps of a session: its fingerprint, never the token itself, so the database (or a
    copy of it) can't be used to sign in."""
    return "h:" + hashlib.sha256(token.encode()).hexdigest()


def device_name(request: Request) -> str:
    """How a phone names itself when it signs in (shown under Signed-in phones)."""
    named = request.headers.get("x-dishstash-device", "").strip()
    agent = request.headers.get("user-agent", "").strip()
    return (named or agent or "Unknown")[:80]


def create_session(user_id: int, device: str = "") -> str:
    token = secrets.token_urlsafe(32)
    stamp = db.now()
    db.execute("INSERT INTO sessions (token, user_id, created_at, last_seen, device) VALUES (?, ?, ?, ?, ?)",
               (stored(token), user_id, stamp, stamp, device[:80]))
    return token


def migrate_sessions() -> None:
    """Sessions saved before fingerprints were kept: replace each token by its fingerprint (still signed in)."""
    for row in db.all_rows("SELECT token FROM sessions WHERE token NOT LIKE 'h:%'"):
        db.execute("UPDATE sessions SET token = ? WHERE token = ?", (stored(row["token"]), row["token"]))


def set_session_cookie(response, request: Request, token: str) -> None:
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/",
    )


def request_token(request: Request) -> str | None:
    """The phone app sends 'Authorization: Bearer <token>'; a browser sends the sign-in cookie."""
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        token = header[7:].strip()
        if token:
            return token
    return request.cookies.get(COOKIE)


def user_from_request(request: Request):
    token = request_token(request)
    if not token:
        return None
    key = stored(token)
    row = db.one(
        "SELECT u.id, u.username, u.display_name, u.is_admin, u.must_change_password, s.rowid AS session_id, "
        "s.created_at, s.last_seen FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?",
        (key,),
    )
    if row is None:
        return None
    now = datetime.now(timezone.utc)

    def when(text):
        try:
            return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):  # not a time: such a session is over
            return datetime.min.replace(tzinfo=timezone.utc)

    # unused for SESSION_DAYS, or older than MAX_SESSION_DAYS however much it is used: sign in again
    if now - when(row["last_seen"]) > timedelta(days=SESSION_DAYS) or now - when(row["created_at"]) > timedelta(days=MAX_SESSION_DAYS):
        db.execute("DELETE FROM sessions WHERE token = ?", (key,))
        return None
    if now - when(row["last_seen"]) > timedelta(hours=6):
        db.execute("UPDATE sessions SET last_seen = ? WHERE token = ?", (db.now(), key))
    return {
        "session_id": row["session_id"],
        "id": row["id"],
        "username": row["username"],
        "display_name": row["display_name"],
        "is_admin": bool(row["is_admin"]),
        "must_change_password": bool(row["must_change_password"]),
    }


# With a password the admin made (new account or reset), only these work until the person picks their own.
WHILE_PASSWORD_IS_TEMPORARY = {"/api/auth/status", "/api/me/password", "/api/auth/logout"}


def current_user(request: Request) -> dict:
    user = user_from_request(request)
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    if user["must_change_password"] and request.url.path not in WHILE_PASSWORD_IS_TEMPORARY:
        raise HTTPException(403, "Choose your own password first.")
    return user


def admin_user(request: Request) -> dict:
    user = current_user(request)
    if not user["is_admin"]:
        raise HTTPException(403, "Only the admin can do that.")
    return user
