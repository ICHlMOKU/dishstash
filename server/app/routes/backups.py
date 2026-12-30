"""Backups: anyone can export their recipes to one file and import it back; the admin has the server's database
backups (nightly, on demand, restore, download, restore from a file).

Big files go through the phone's browser, which downloads and uploads them well: the app asks for a one-time
link (15 minutes), opens it, and the page does the rest. The link is the only key, so it is long and random.
"""

from __future__ import annotations

import html
import logging
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel

from .. import auth, backup
from ..webpage import V
from .share import simple_page

router = APIRouter()
log = logging.getLogger("dishstash.backup")

UPLOAD_LIMIT = 8 * 1024 ** 3  # an export with videos can be big


class ExportBody(BaseModel):
    videos: bool = False


@router.post("/api/me/export")
def export_link(body: ExportBody, user=Depends(auth.current_user)):
    token = backup.make_link(user["id"], "export", {"videos": body.videos})
    return {"url": f"/export/{token}"}


@router.post("/api/me/import")
def import_link(user=Depends(auth.current_user)):
    return {"url": f"/import/{backup.make_link(user['id'], 'import')}"}


def _gone() -> HTMLResponse:
    return HTMLResponse(simple_page("Link expired", "<h1>This link has expired</h1><p>Go back to the Dishstash app and "
                                    "tap the button again: each link works for 15 minutes.</p>"), status_code=410)


@router.get("/export/{token}")
def download_export(token: str):
    backup.cleanup_temp()
    path = backup.exported(token)
    if path is None:
        return _gone()
    return FileResponse(path, media_type="application/zip", filename=f"dishstash-recipes-{date.today():%Y-%m-%d}.zip")


def _wants_data(request: Request) -> bool:
    """The web page sends the file itself and shows the answer in its own words."""
    return request.headers.get("accept", "").startswith("application/json")


def _upload_page(title: str, lead: str, accept: str, action: str, button: str) -> str:
    e = html.escape
    return simple_page(title, f"""<h1>{e(title)}</h1><p>{e(lead)}</p>
<form method="post" action="{e(action)}" enctype="multipart/form-data" data-working="Working… keep this page open">
<p><input type="file" name="file"{f' accept="{e(accept)}"' if accept else ''} required></p>
<p><button class="save" type="submit" style="border:0;font-size:1rem">{e(button)}</button></p>
</form><script src="/web/{V}/sending.js"></script>""")


def _keep_upload(file: UploadFile, suffix: str):
    target = backup.temp_file(suffix)
    size = 0
    try:
        with target.open("wb") as out:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > UPLOAD_LIMIT:
                    raise HTTPException(413, "That file is too big.")
                out.write(chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return target


@router.get("/import/{token}", response_class=HTMLResponse)
def import_page(token: str):
    if backup.use_link(token, "import") is None:
        return _gone()
    return _upload_page("Import recipes into Dishstash",
                        "Pick the file you exported from Dishstash, Paprika (.paprikarecipes), Mealie (a backup) or Tandoor. "
                        "Recipes you already have are skipped, so nothing doubles up.",
                        "",  # phones don't know what a .paprikarecipes is, and would grey it out
                        f"/import/{token}", "Import")


@router.post("/import/{token}", response_class=HTMLResponse)
def import_upload(token: str, request: Request, file: UploadFile = File(...)):
    link = backup.use_link(token, "import", once=True)
    if link is None:
        return _gone()
    path = _keep_upload(file, ".zip")
    try:
        result = backup.import_file(link["user_id"], path)
    except backup.ImportProblem as exc:
        log.warning("Import of a recipe file failed: %s", exc)
        if _wants_data(request):
            return JSONResponse({"detail": str(exc)}, 400)
        return HTMLResponse(simple_page("Couldn't import", f"<h1>Couldn't import</h1><p>{html.escape(str(exc))}</p>"), status_code=400)
    finally:
        backup.clear_up(path)
    lines = [f"{result['recipes']} recipe{'' if result['recipes'] == 1 else 's'} added" + (f" from {result['from']}" if result.get("from") else ""), f"{result['skipped']} you already had"]
    if result.get("unreadable"):
        lines.append(f"{result['unreadable']} couldn't be read")
    if result["videos"] or result["videos_skipped"]:
        lines.append(f"{result['videos']} videos" + (f" ({result['videos_skipped']} left out: your storage is full, or not a video)" if result["videos_skipped"] else ""))
    if result["folders"]:
        lines.append(f"{result['folders']} folder{'' if result['folders'] == 1 else 's'}")
    if result["lists"]:
        lines.append(f"{result['lists']} grocery lists")
    if _wants_data(request):
        return JSONResponse({"lines": lines})
    items = "".join(f"<li>{html.escape(line)}</li>" for line in lines)
    return simple_page("Imported", f"<h1>Done</h1><ul>{items}</ul><p>Go back to the Dishstash app: they're in your recipes.</p>")


# --- the admin's server backups ---------------------------------------------------------------------------------

def _state() -> dict:
    return {"backups": backup.list_backups(), "next": backup.next_backup(), "last": backup.last_backup()}


@router.get("/api/backups")
def get_backups(user=Depends(auth.admin_user)):
    return _state()


@router.post("/api/backups")
async def back_up_now(user=Depends(auth.admin_user)):
    await run_in_threadpool(backup.make_backup, "manual")
    return _state()


@router.post("/api/backups/{name}/restore")
async def restore(name: str, user=Depends(auth.admin_user)):
    try:
        path = await run_in_threadpool(backup.local_copy, name)
        reconnect = await run_in_threadpool(backup.restore, path)
    except backup.ImportProblem as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "reconnect": reconnect}


@router.post("/api/backups/{name}/download")
async def backup_download_link(name: str, user=Depends(auth.admin_user)):
    try:
        await run_in_threadpool(backup.local_copy, name)
    except backup.ImportProblem as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"url": f"/backup/{backup.make_link(user['id'], 'backup', {'name': name})}"}


@router.get("/backup/{token}")
def download_backup(token: str):
    link = backup.use_link(token, "backup")  # not once: a browser may look first, or start again where it stopped
    if link is None:
        return _gone()
    path = backup.backup_dir() / link["data"]["name"]
    if not path.is_file():
        return _gone()
    return FileResponse(path, media_type="application/octet-stream", filename=path.name)


@router.post("/api/backups/upload")
def restore_upload_link(user=Depends(auth.admin_user)):
    return {"url": f"/restore/{backup.make_link(user['id'], 'restore')}"}


@router.get("/restore/{token}", response_class=HTMLResponse)
def restore_page(token: str):
    if backup.use_link(token, "restore") is None:
        return _gone()
    return _upload_page("Restore a Dishstash backup",
                        "Pick a backup file (dishstash-….db). Everything on this server is replaced by it: every account, "
                        "recipe, folder and list. The server's database as it is now is backed up first.",
                        ".db,application/octet-stream", f"/restore/{token}", "Restore")


@router.post("/restore/{token}", response_class=HTMLResponse)
def restore_upload(token: str, request: Request, file: UploadFile = File(...)):
    link = backup.use_link(token, "restore", once=True)
    if link is None:
        return _gone()
    path = _keep_upload(file, ".db")
    try:
        reconnect, kept = backup.restore(path), True
        try:
            backup.save_upload(path)
        except Exception:  # it is restored, and that's what was asked for
            log.exception("The uploaded backup was restored, but couldn't be kept on the server")
            kept = False
    except backup.ImportProblem as exc:
        log.warning("Restoring an uploaded backup failed: %s", exc)
        if _wants_data(request):
            return JSONResponse({"detail": str(exc)}, 400)
        return HTMLResponse(simple_page("Couldn't restore", f"<h1>Couldn't restore</h1><p>{html.escape(str(exc))}</p>"), status_code=400)
    finally:
        backup.clear_up(path)
    if _wants_data(request):
        return JSONResponse({"ok": True, "reconnect": reconnect, "kept": kept})
    again = f"<p>Their own AI, storage or Instagram sign-in has to be connected again: {html.escape(', '.join(reconnect))}.</p>" if reconnect else ""
    if not kept:
        again += "<p>The server couldn't keep the file among its backups, so keep it yourself. Settings → Logs says why.</p>"
    return simple_page("Restored", "<h1>Restored</h1><p>The server now has everything from that backup. Go back to the "
                       f"Dishstash app; you may need to sign in again.</p>{again}")

