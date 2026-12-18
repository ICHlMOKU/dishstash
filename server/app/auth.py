"""Accounts, passwords and sign-in sessions."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from . import db

COOKIE = "dishstash_session"
SESSION_DAYS = 365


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
    cursor = db.execute(
        "INSERT INTO users (username, display_name, password_hash, is_admin, created_at) VALUES (?, ?, ?, ?, ?)",
        (username, (display_name or username).strip()[:60] or username, hash_password(password), int(is_admin), db.now()),
    )
    return int(cursor.lastrowid)


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    stamp = db.now()
    db.execute("INSERT INTO sessions (token, user_id, created_at, last_seen) VALUES (?, ?, ?, ?)", (token, user_id, stamp, stamp))
    return token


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
    row = db.one(
        "SELECT u.id, u.username, u.display_name, u.is_admin, u.must_change_password, s.last_seen FROM sessions s "
        "JOIN users u ON u.id = s.user_id WHERE s.token = ?",
        (token,),
    )
    if row is None:
        return None
    try:
        last_seen = datetime.strptime(row["last_seen"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        last_seen = datetime.now(timezone.utc)
    if datetime.now(timezone.utc) - last_seen > timedelta(days=SESSION_DAYS):
        db.execute("DELETE FROM sessions WHERE token = ?", (token,))
        return None
    if datetime.now(timezone.utc) - last_seen > timedelta(hours=6):
        db.execute("UPDATE sessions SET last_seen = ? WHERE token = ?", (db.now(), token))
    return {
        "id": row["id"],
        "username": row["username"],
        "display_name": row["display_name"],
        "is_admin": bool(row["is_admin"]),
        "must_change_password": bool(row["must_change_password"]),
    }


def current_user(request: Request) -> dict:
    user = user_from_request(request)
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


def admin_user(request: Request) -> dict:
    user = current_user(request)
    if not user["is_admin"]:
        raise HTTPException(403, "Only the admin can do that.")
    return user
