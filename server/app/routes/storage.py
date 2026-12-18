"""Settings → Storage (admin): where recipe photos and videos are kept — on the server, or in cloud storage
(Backblaze B2, Cloudflare R2 or another S3 service) up to a limit the admin sets."""

from __future__ import annotations

import logging
import os

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from .. import auth, cloud, db, settings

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
        "connected": cfg.complete,
        "on": cloud.is_on(),
        "limit_gb": cloud.limit_bytes() / 1024 ** 3,
        "cloud_bytes": cloud.used_bytes(),
        "cloud_files": cloud.file_count(),
        "server_bytes": _server_bytes(),
        "note": cloud.note(),
        "moving": cloud.progress(),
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
    endpoint = cloud.clean_endpoint(body.endpoint)
    cfg = cloud.Config(
        provider=body.provider if body.provider in cloud.PROVIDERS else "s3",
        endpoint=endpoint,
        bucket=body.bucket.strip().strip("/"),
        key_id=body.key_id.strip(),
        secret=body.secret.strip() or saved.secret,
        region=cloud.region_for(endpoint, body.region),
    )
    if saved.complete and cloud.file_count() and (cfg.endpoint, cfg.bucket) != (saved.endpoint, saved.bucket):
        raise HTTPException(400, "Files are still in the old bucket. Bring them back to the server first, then change it.")
    try:
        await run_in_threadpool(cloud.test, cfg)
    except cloud.CloudError as exc:
        log.warning("Testing cloud storage at %s failed: %s", cfg.host or "?", exc)
        raise HTTPException(400, str(exc)) from exc
    cloud.save_config(cfg)
    log.info("Cloud storage connected: %s, bucket %s", cloud.PROVIDERS[cfg.provider], cfg.bucket)
    return _state()


class Choices(BaseModel):
    on: bool | None = None
    limit_gb: float | None = None


@router.put("/storage")
def change_storage(body: Choices, user=Depends(auth.admin_user)):
    if body.limit_gb is not None:
        if body.limit_gb <= 0 or body.limit_gb > 100000:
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
    for key in ("cloud_endpoint", "cloud_bucket", "cloud_key_id", "cloud_secret", "cloud_region"):
        settings.put(key, "")
    settings.put("cloud_on", "false")
    log.info("Cloud storage disconnected")
    return _state()
