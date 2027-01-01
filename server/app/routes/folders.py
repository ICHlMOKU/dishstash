"""Folders of recipes, which can be shared with other people."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from .. import activity, auth, db, store
from .invites import create_invite
from .share import public_base

router = APIRouter(prefix="/api")


class FolderBody(BaseModel):
    name: str


class AddRecipe(BaseModel):
    recipe_id: int


def _name(value: str) -> str:
    name = value.strip()[:80]
    if not name:
        raise HTTPException(400, "Give the folder a name.")
    return name


@router.get("/folders")
def list_folders(user=Depends(auth.current_user)):
    rows = db.all_rows(
        "SELECT f.*, u.display_name AS owner_name, "
        "(SELECT COUNT(*) FROM folder_recipes fr WHERE fr.folder_id = f.id) AS recipe_count, "
        "(SELECT COUNT(*) FROM folder_members m WHERE m.folder_id = f.id) AS member_count "
        "FROM folders f JOIN users u ON u.id = f.owner_id "
        "WHERE f.owner_id = :uid OR EXISTS (SELECT 1 FROM folder_members m WHERE m.folder_id = f.id AND m.user_id = :uid) "
        "ORDER BY f.name COLLATE NOCASE",
        {"uid": user["id"]},
    )
    out = []
    for row in rows:
        covers = db.all_rows(
            "SELECT r.image FROM folder_recipes fr JOIN recipes r ON r.id = fr.recipe_id "
            "WHERE fr.folder_id = ? AND r.image IS NOT NULL ORDER BY fr.added_at DESC LIMIT 4",
            (row["id"],),
        )
        out.append({
            "id": row["id"],
            "name": row["name"],
            "is_owner": row["owner_id"] == user["id"],
            "owner_name": row["owner_name"],
            "recipe_count": row["recipe_count"],
            "shared": row["member_count"] > 0,
            "covers": [store.image_url(c["image"]) for c in covers],
        })
    return out


@router.post("/folders")
def create_folder(body: FolderBody, user=Depends(auth.current_user)):
    cursor = db.execute(
        f"INSERT INTO folders (id, owner_id, name, created_at) VALUES ({db.next_id('folders')}, ?, ?, ?)", (user["id"], _name(body.name), db.now())
    )
    activity.tell(f"called \"{_name(body.name)}\"")
    return {"id": cursor.lastrowid, "name": _name(body.name)}


@router.get("/folders/{folder_id}")
def get_folder(folder_id: int, user=Depends(auth.current_user)):
    role = store.require_folder(folder_id, user["id"])
    folder = db.one(
        "SELECT f.*, u.display_name AS owner_name, u.username AS owner_username FROM folders f "
        "JOIN users u ON u.id = f.owner_id WHERE f.id = ?",
        (folder_id,),
    )
    members = db.all_rows(
        "SELECT u.id, u.display_name, u.username FROM folder_members m JOIN users u ON u.id = m.user_id "
        "WHERE m.folder_id = ? ORDER BY m.joined_at",
        (folder_id,),
    )
    recipes = db.all_rows(
        "SELECT r.*, fr.added_by, ab.display_name AS added_by_name FROM folder_recipes fr "
        "JOIN recipes r ON r.id = fr.recipe_id LEFT JOIN users ab ON ab.id = fr.added_by "
        "WHERE fr.folder_id = ? ORDER BY fr.added_at DESC",
        (folder_id,),
    )
    people = [{"id": folder["owner_id"], "display_name": folder["owner_name"], "username": folder["owner_username"], "is_owner": True}]
    people += [{"id": m["id"], "display_name": m["display_name"], "username": m["username"], "is_owner": False} for m in members]
    items = []
    marks = store.marks(user["id"])
    for r in recipes:
        summary = store.recipe_summary(r, marks.get(r["id"]))
        summary["added_by_name"] = r["added_by_name"] or ""
        summary["can_remove"] = role == "owner" or r["added_by"] == user["id"] or r["owner_id"] == user["id"]
        items.append(summary)
    return {
        "id": folder["id"],
        "name": folder["name"],
        "role": role,
        "members": people,
        "recipes": items,
    }


@router.put("/folders/{folder_id}")
def rename_folder(folder_id: int, body: FolderBody, user=Depends(auth.current_user)):
    store.require_folder(folder_id, user["id"], owner_only=True)
    activity.tell(f"now called \"{_name(body.name)}\"")
    db.execute("UPDATE folders SET name = ? WHERE id = ?", (_name(body.name), folder_id))
    return {"ok": True}


@router.delete("/folders/{folder_id}")
def delete_folder(folder_id: int, user=Depends(auth.current_user)):
    store.require_folder(folder_id, user["id"], owner_only=True)
    db.execute("DELETE FROM folders WHERE id = ?", (folder_id,))
    db.execute("DELETE FROM invites WHERE kind = 'folder' AND target_id = ?", (folder_id,))
    return {"ok": True}


@router.post("/folders/{folder_id}/recipes")
def add_recipe(folder_id: int, body: AddRecipe, user=Depends(auth.current_user)):
    """Someone else's recipe goes in as a copy: the original stays only where its owner put it."""
    store.require_folder(folder_id, user["id"])
    row = store.get_visible_recipe(body.recipe_id, user["id"])
    recipe_id = row["id"]
    activity.tell(f"\"{row['title'][:80]}\" (recipe {recipe_id})" + ("" if row["owner_id"] == user["id"] else ", as a copy of somebody else's"))
    if db.one("SELECT 1 FROM folder_recipes WHERE folder_id = ? AND recipe_id = ?", (folder_id, recipe_id)):
        return {"ok": True, "recipe_id": recipe_id, "copied": False}
    if row["owner_id"] != user["id"]:
        recipe_id = store.my_copy(row, user["id"])
    db.execute(
        "INSERT OR IGNORE INTO folder_recipes (folder_id, recipe_id, added_by, added_at) VALUES (?, ?, ?, ?)",
        (folder_id, recipe_id, user["id"], db.now()),
    )
    return {"ok": True, "recipe_id": recipe_id, "copied": recipe_id != row["id"]}


@router.delete("/folders/{folder_id}/recipes/{recipe_id}")
def remove_recipe(folder_id: int, recipe_id: int, user=Depends(auth.current_user)):
    role = store.require_folder(folder_id, user["id"])
    row = db.one(
        "SELECT fr.added_by, r.owner_id FROM folder_recipes fr JOIN recipes r ON r.id = fr.recipe_id "
        "WHERE fr.folder_id = ? AND fr.recipe_id = ?",
        (folder_id, recipe_id),
    )
    if row is None:
        return {"ok": True}
    if role != "owner" and row["added_by"] != user["id"] and row["owner_id"] != user["id"]:
        raise HTTPException(403, "Only the folder's owner or whoever added this recipe can take it out.")
    db.execute("DELETE FROM folder_recipes WHERE folder_id = ? AND recipe_id = ?", (folder_id, recipe_id))
    return {"ok": True}


@router.post("/folders/{folder_id}/invite")
def invite(folder_id: int, request: Request, user=Depends(auth.current_user)):
    store.require_folder(folder_id, user["id"], owner_only=True)
    code = create_invite("folder", folder_id, user["id"])
    return {"code": code, "url": f"{public_base(request)}/join/{code}"}


@router.delete("/folders/{folder_id}/members/{member_id}")
def remove_member(folder_id: int, member_id: int, user=Depends(auth.current_user)):
    role = store.require_folder(folder_id, user["id"])
    if member_id != user["id"] and role != "owner":
        raise HTTPException(403, "Only the folder's owner can remove people.")
    if role == "owner" and member_id == user["id"]:
        raise HTTPException(400, "You own this folder. Delete it instead of leaving.")
    with db.transaction():
        # recipes of this folder that they put in folders of their own too (possible before 1.28) would stay open to them
        db.execute(
            "DELETE FROM folder_recipes WHERE added_by = :member AND folder_id IN (SELECT id FROM folders WHERE owner_id = :member) "
            "AND recipe_id IN (SELECT fr.recipe_id FROM folder_recipes fr JOIN recipes r ON r.id = fr.recipe_id "
            "WHERE fr.folder_id = :folder AND r.owner_id != :member)", {"member": member_id, "folder": folder_id})
        db.execute("DELETE FROM folder_members WHERE folder_id = ? AND user_id = ?", (folder_id, member_id))
        if member_id != user["id"]:  # taken out: the invite links they may still have stop working too
            db.execute("DELETE FROM invites WHERE kind = 'folder' AND target_id = ?", (folder_id,))
    return {"ok": True}
