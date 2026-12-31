"""Starting and following recipe imports."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from .. import auth, db, jobs, store

router = APIRouter(prefix="/api")


class ImportBody(BaseModel):
    url: str = ""
    text: str = ""
    folder_id: int | None = None


def _folder(folder_id: int | None, user_id: int) -> int | None:
    if folder_id and store.folder_role(folder_id, user_id):
        return folder_id
    return None


PHOTO_LIMIT = 25 * 1024 * 1024


def _start(*args) -> str:
    try:
        return jobs.start(*args)
    except jobs.Busy as exc:
        raise HTTPException(429, str(exc)) from exc


@router.post("/imports")
def start_import(body: ImportBody, user=Depends(auth.current_user)):
    folder_id = _folder(body.folder_id, user["id"])
    if body.url.strip():
        job_id = _start(user["id"], "url", body.url.strip(), body.url.strip(), folder_id)
    elif body.text.strip():
        text = body.text.strip()[:30000]
        label = text.split("\n", 1)[0][:120]
        job_id = _start(user["id"], "text", label, text, folder_id)
    else:
        raise HTTPException(400, "Paste a link or some recipe text.")
    return jobs.job_dict(db.one("SELECT * FROM jobs WHERE id = ?", (job_id,)))


@router.post("/imports/photos")
async def start_photo_import(
    files: list[UploadFile] = File(...),
    folder_id: int | None = Form(None),
    user=Depends(auth.current_user),
):
    photos = []
    for upload in files[:6]:
        data = await upload.read(PHOTO_LIMIT + 1)  # never more than the limit in memory
        if len(data) > PHOTO_LIMIT:
            raise HTTPException(413, "One of the photos is too big (25 MB at most).")
        if data:
            photos.append(data)
    if not photos:
        raise HTTPException(400, "Add a photo of the recipe first.")
    label = f"{len(photos)} photo" + ("s" if len(photos) > 1 else "")
    job_id = _start(user["id"], "photo", label, photos, _folder(folder_id, user["id"]))
    return jobs.job_dict(db.one("SELECT * FROM jobs WHERE id = ?", (job_id,)))


@router.get("/imports")
def recent_imports(user=Depends(auth.current_user)):
    rows = db.all_rows(
        "SELECT * FROM jobs WHERE user_id = ? AND (status IN ('queued','working') OR updated_at >= strftime('%Y-%m-%dT%H:%M:%SZ','now','-1 day')) "
        "ORDER BY created_at DESC LIMIT 20",
        (user["id"],),
    )
    return [jobs.job_dict(r) for r in rows]


@router.get("/imports/{job_id}")
def get_import(job_id: str, user=Depends(auth.current_user)):
    row = db.one("SELECT * FROM jobs WHERE id = ? AND user_id = ?", (job_id, user["id"]))
    if row is None:
        raise HTTPException(404, "That import isn't here any more.")
    return jobs.job_dict(row)


@router.delete("/imports/{job_id}")
def dismiss_import(job_id: str, user=Depends(auth.current_user)):
    """Takes one that ended off the list, or cancels one that is waiting or going on."""
    cancelled = jobs.stop(job_id, user["id"])
    if not cancelled:
        db.execute("DELETE FROM jobs WHERE id = ? AND user_id = ? AND status IN ('done','failed')", (job_id, user["id"]))
    return {"ok": True, "cancelled": cancelled}
