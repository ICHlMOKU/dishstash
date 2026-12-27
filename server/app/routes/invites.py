"""Invite links for sharing folders and grocery lists with other people."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException

from .. import auth, db

router = APIRouter(prefix="/api")

INVITE_DAYS = 14


def create_invite(kind: str, target_id: int, user_id: int) -> str:
    code = secrets.token_urlsafe(12)
    expires = (datetime.now(timezone.utc) + timedelta(days=INVITE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.execute(
        "INSERT INTO invites (code, kind, target_id, created_by, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
        (code, kind, target_id, user_id, db.now(), expires),
    )
    return code


def load_invite(code: str):
    row = db.one("SELECT * FROM invites WHERE code = ?", ((code or "").strip(),))
    if row is None:
        return None
    if row["expires_at"] < db.now():
        return None
    table = "folders" if row["kind"] == "folder" else "grocery_lists"
    # only the owner invites: links other people made before 1.28.1 have stopped working
    if db.one(f"SELECT 1 FROM {table} WHERE id = ? AND owner_id = ?", (row["target_id"], row["created_by"])) is None:
        return None
    return row


def accept_invite(invite, user_id: int) -> None:
    if invite["kind"] == "folder":
        owner = db.one("SELECT owner_id FROM folders WHERE id = ?", (invite["target_id"],))
        if owner and owner["owner_id"] != user_id:
            db.execute(
                "INSERT OR IGNORE INTO folder_members (folder_id, user_id, joined_at) VALUES (?, ?, ?)",
                (invite["target_id"], user_id, db.now()),
            )
    else:
        owner = db.one("SELECT owner_id FROM grocery_lists WHERE id = ?", (invite["target_id"],))
        if owner and owner["owner_id"] != user_id:
            db.execute(
                "INSERT OR IGNORE INTO grocery_members (list_id, user_id, joined_at) VALUES (?, ?, ?)",
                (invite["target_id"], user_id, db.now()),
            )


@router.get("/invites/{code}")
def invite_info(code: str):
    invite = load_invite(code)
    if invite is None:
        raise HTTPException(404, "That invite link has expired. Ask for a new one.")
    if invite["kind"] == "folder":
        target = db.one("SELECT name FROM folders WHERE id = ?", (invite["target_id"],))
    else:
        target = db.one("SELECT name FROM grocery_lists WHERE id = ?", (invite["target_id"],))
    inviter = db.one("SELECT display_name FROM users WHERE id = ?", (invite["created_by"],))
    return {
        "kind": invite["kind"],
        "target_id": invite["target_id"],
        "name": target["name"] if target else "",
        "inviter": inviter["display_name"] if inviter else "",
    }


@router.post("/invites/{code}/accept")
def accept(code: str, user=Depends(auth.current_user)):
    invite = load_invite(code)
    if invite is None:
        raise HTTPException(404, "That invite link has expired. Ask for a new one.")
    accept_invite(invite, user["id"])
    return {"kind": invite["kind"], "target_id": invite["target_id"]}
