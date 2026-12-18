"""Cloud storage for recipe photos and videos: any service that speaks Amazon S3's language, such as Backblaze B2
or Cloudflare R2. The admin connects it in Settings → Storage; the database always stays on the server.

How a file lives:
- It is saved on the server first, as always. When cloud storage is on, it is then copied to the cloud in the
  background and the server's copy is removed. A file in the cloud is listed in the cloud_files table.
- The app asks the server for /images/<name> or /videos/<name> as before. A file still on the server is sent
  from there; a file in the cloud is answered with a short-lived signed link to it (a redirect), so videos
  stream straight from the cloud and the phone never sees the keys.
- Nothing goes up past the limit the admin set (10 GB, the free amount of both services, unless changed):
  a file that would go over it stays on the server. At 80% the app warns the admin.

Requests are signed with AWS Signature Version 4, written out here (no SDK): the same signing Backblaze and
Cloudflare document for their S3 endpoints.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx

from . import db, settings

log = logging.getLogger("dishstash.storage")

KINDS = ("images", "videos")
LINK_SECONDS = 6 * 3600  # how long a link to a cloud file works: long enough to watch a video, then it expires
WARN_AT = 0.8
DEFAULT_LIMIT_GB = 10.0

PROVIDERS = {
    "b2": "Backblaze B2",
    "r2": "Cloudflare R2",
    "s3": "Other S3 storage",
}


class CloudError(Exception):
    """Something the admin can act on, in plain words."""


# --- settings ---------------------------------------------------------------------------------------------------

@dataclass
class Config:
    provider: str
    endpoint: str
    bucket: str
    key_id: str
    secret: str
    region: str

    @property
    def complete(self) -> bool:
        return bool(self.endpoint and self.bucket and self.key_id and self.secret)

    @property
    def host(self) -> str:
        return urlparse(self.endpoint).netloc


def region_for(endpoint: str, typed: str = "") -> str:
    """Backblaze puts the region in its address (s3.us-west-004.backblazeb2.com); R2 always uses 'auto'."""
    host = urlparse(endpoint).hostname or ""
    found = re.match(r"s3\.([a-z0-9-]+)\.backblazeb2\.com$", host)
    if found:
        return found.group(1)
    if host.endswith(".r2.cloudflarestorage.com"):
        return "auto"
    return typed.strip() or "us-east-1"


def clean_endpoint(endpoint: str) -> str:
    endpoint = endpoint.strip().rstrip("/")
    if endpoint and not endpoint.startswith(("http://", "https://")):
        endpoint = "https://" + endpoint
    return endpoint


def config() -> Config:
    endpoint = settings.get("cloud_endpoint").strip()
    return Config(
        provider=settings.get("cloud_provider") or "b2",
        endpoint=endpoint,
        bucket=settings.get("cloud_bucket").strip(),
        key_id=settings.get("cloud_key_id").strip(),
        secret=settings.get("cloud_secret").strip(),
        region=region_for(endpoint, settings.get("cloud_region")),
    )


def save_config(cfg: Config) -> None:
    settings.put("cloud_provider", cfg.provider)
    settings.put("cloud_endpoint", cfg.endpoint)
    settings.put("cloud_bucket", cfg.bucket)
    settings.put("cloud_key_id", cfg.key_id)
    settings.put("cloud_secret", cfg.secret)
    settings.put("cloud_region", cfg.region)


def is_on() -> bool:
    """New photos and videos go to the cloud."""
    return settings.get("cloud_on") == "true" and config().complete


def limit_bytes() -> int:
    try:
        gb = float(settings.get("cloud_limit_gb") or DEFAULT_LIMIT_GB)
    except ValueError:
        gb = DEFAULT_LIMIT_GB
    return int(gb * 1024 ** 3)


def used_bytes() -> int:
    """Photos and videos in the cloud, plus the server backups kept there."""
    row = db.one("SELECT COALESCE(SUM(size), 0) AS total FROM cloud_files")
    files = int(row["total"]) if row else 0
    try:
        backups = int(settings.get("cloud_backup_bytes") or 0)
    except ValueError:
        backups = 0
    return files + backups


def file_count() -> int:
    row = db.one("SELECT COUNT(*) AS n FROM cloud_files")
    return int(row["n"]) if row else 0


def size_of(kind: str, name: str) -> int | None:
    row = db.one("SELECT size FROM cloud_files WHERE kind = ? AND name = ?", (kind, name))
    return int(row["size"]) if row else None


def note() -> str:
    """A warning for the admin, or nothing."""
    if not file_count() and not is_on():
        return ""
    used, limit = used_bytes(), limit_bytes()
    if settings.get("cloud_full") == "true" or (limit and used >= limit):
        # the last file that came along didn't fit
        return f"Cloud storage is full ({_gb(used)} of {_gb(limit)}). New videos and photos stay on the server."
    if limit and used >= limit * WARN_AT:
        return f"Cloud storage is {round(used / limit * 100)}% full ({_gb(used)} of {_gb(limit)})."
    return ""


def _gb(n: int) -> str:
    value = n / 1024 ** 3
    return f"{value:.1f} GB" if value >= 1 else f"{round(n / 1024 ** 2)} MB"


# --- signing (AWS Signature Version 4) ----------------------------------------------------------------------------

EMPTY_HASH = hashlib.sha256(b"").hexdigest()


def _hmac(key: bytes, text: str) -> bytes:
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


def _signing_key(secret: str, day: str, region: str) -> bytes:
    key = _hmac(("AWS4" + secret).encode(), day)
    key = _hmac(key, region)
    key = _hmac(key, "s3")
    return _hmac(key, "aws4_request")


def _query(params: dict[str, str]) -> str:
    return "&".join(f"{quote(k, safe='-_.~')}={quote(v, safe='-_.~')}" for k, v in sorted(params.items()))


def sign_headers(method: str, host: str, path: str, region: str, key_id: str, secret: str,
                 payload_hash: str, when: datetime, headers: dict[str, str] | None = None,
                 params: dict[str, str] | None = None) -> dict[str, str]:
    """The headers to send, Authorization included."""
    stamp = when.strftime("%Y%m%dT%H%M%SZ")
    day = stamp[:8]
    signed = {"host": host, "x-amz-content-sha256": payload_hash, "x-amz-date": stamp}
    signed.update({k.lower(): v for k, v in (headers or {}).items()})
    names = sorted(signed)
    canonical = "\n".join([
        method,
        quote(path, safe="/-_.~"),
        _query(params or {}),
        "".join(f"{name}:{signed[name].strip()}\n" for name in names),
        ";".join(names),
        payload_hash,
    ])
    scope = f"{day}/{region}/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    signature = hmac.new(_signing_key(secret, day, region), to_sign.encode(), hashlib.sha256).hexdigest()
    signed["authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, SignedHeaders={';'.join(names)}, Signature={signature}"
    )
    return signed


def presign(host: str, path: str, region: str, key_id: str, secret: str, when: datetime, seconds: int,
            scheme: str = "https") -> str:
    """A link anyone holding it can GET until it expires."""
    stamp = when.strftime("%Y%m%dT%H%M%SZ")
    day = stamp[:8]
    scope = f"{day}/{region}/s3/aws4_request"
    params = {
        "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
        "X-Amz-Credential": f"{key_id}/{scope}",
        "X-Amz-Date": stamp,
        "X-Amz-Expires": str(seconds),
        "X-Amz-SignedHeaders": "host",
    }
    canonical = "\n".join(["GET", quote(path, safe="/-_.~"), _query(params), f"host:{host}\n", "host", "UNSIGNED-PAYLOAD"])
    to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    signature = hmac.new(_signing_key(secret, day, region), to_sign.encode(), hashlib.sha256).hexdigest()
    return f"{scheme}://{host}{quote(path, safe='/-_.~')}?{_query(params)}&X-Amz-Signature={signature}"


# --- talking to the bucket ----------------------------------------------------------------------------------------

def _path(cfg: Config, key: str) -> str:
    # path-style (endpoint/bucket/key): Backblaze, R2 and other S3 services all accept it
    return f"/{cfg.bucket}/{key}"


def _url(cfg: Config, key: str) -> str:
    return f"{urlparse(cfg.endpoint).scheme or 'https'}://{cfg.host}{quote(_path(cfg, key), safe='/-_.~')}"


def _explain(cfg: Config, response: httpx.Response) -> CloudError:
    text = response.text[:400]
    code = re.search(r"<Code>([^<]+)</Code>", text)
    reason = code.group(1) if code else str(response.status_code)
    if response.status_code in (401, 403) or reason in ("InvalidAccessKeyId", "SignatureDoesNotMatch", "AccessDenied"):
        return CloudError(f"{PROVIDERS.get(cfg.provider, 'The storage')} refused the key ({reason}). Check the key ID, the secret key "
                          "and that the key may read and write this bucket.")
    if reason == "NoSuchBucket" or response.status_code == 404:
        return CloudError(f"There's no bucket called {cfg.bucket} there. Check the bucket name and the address.")
    return CloudError(f"The storage answered with an error ({reason}).")


def _send(cfg: Config, method: str, key: str, content=b"", payload_hash: str = EMPTY_HASH,
          headers: dict[str, str] | None = None, timeout: float = 60.0) -> httpx.Response:
    sent = sign_headers(method, cfg.host, _path(cfg, key), cfg.region, cfg.key_id, cfg.secret, payload_hash,
                        datetime.now(timezone.utc), headers)
    sent.pop("host")
    try:
        with httpx.Client(timeout=timeout) as client:
            return client.request(method, _url(cfg, key), content=content, headers=sent)
    except httpx.HTTPError as exc:
        raise CloudError(f"Couldn't reach the storage at {cfg.host} ({exc.__class__.__name__}).") from exc


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


CONTENT_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
                 ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime", ".mkv": "video/x-matroska"}


def upload(cfg: Config, key: str, path: Path) -> None:
    size = path.stat().st_size
    headers = {"content-type": CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream"),
               "content-length": str(size)}
    with path.open("rb") as handle:
        response = _send(cfg, "PUT", key, content=handle, payload_hash=_file_hash(path), headers=headers,
                         timeout=max(60.0, size / (256 * 1024)))
    if response.status_code >= 300:
        raise _explain(cfg, response)


def download(cfg: Config, key: str, path: Path) -> None:
    response = _send(cfg, "GET", key, timeout=600.0)
    if response.status_code >= 300:
        raise _explain(cfg, response)
    path.write_bytes(response.content)


def remove_object(cfg: Config, key: str) -> None:
    response = _send(cfg, "DELETE", key)
    if response.status_code >= 300 and response.status_code != 404:
        raise _explain(cfg, response)


def test(cfg: Config) -> None:
    """Write, read and delete a tiny file, so a key that can only read (or only write) shows up now."""
    if not cfg.complete:
        raise CloudError("Fill in the address, the bucket, the key ID and the secret key.")
    key = f"dishstash-test/{int(time.time())}.txt"
    body = b"Dishstash checked this bucket and will delete this file."
    response = _send(cfg, "PUT", key, content=body, payload_hash=hashlib.sha256(body).hexdigest(),
                     headers={"content-type": "text/plain", "content-length": str(len(body))})
    if response.status_code >= 300:
        raise _explain(cfg, response)
    response = _send(cfg, "GET", key)
    if response.status_code >= 300 or response.content != body:
        raise CloudError("The test file went up but couldn't be read back. Check that the key may read the bucket.")
    remove_object(cfg, key)


def list_keys(cfg: Config, prefix: str) -> list[tuple[str, int]]:
    """The objects under a prefix (name and size), for backups kept in the bucket."""
    found: list[tuple[str, int]] = []
    token = ""
    while True:
        params = {"list-type": "2", "prefix": prefix}
        if token:
            params["continuation-token"] = token
        sent = sign_headers("GET", cfg.host, f"/{cfg.bucket}", cfg.region, cfg.key_id, cfg.secret, EMPTY_HASH,
                            datetime.now(timezone.utc), params=params)
        sent.pop("host")
        url = f"{urlparse(cfg.endpoint).scheme or 'https'}://{cfg.host}/{quote(cfg.bucket)}?{_query(params)}"
        try:
            with httpx.Client(timeout=60.0) as client:
                response = client.request("GET", url, headers=sent)
        except httpx.HTTPError as exc:
            raise CloudError(f"Couldn't reach the storage at {cfg.host} ({exc.__class__.__name__}).") from exc
        if response.status_code >= 300:
            raise _explain(cfg, response)
        text = response.text
        for block in re.findall(r"<Contents>(.*?)</Contents>", text, re.S):
            key = re.search(r"<Key>(.*?)</Key>", block, re.S)
            size = re.search(r"<Size>(\d+)</Size>", block)
            if key:
                found.append((key.group(1), int(size.group(1)) if size else 0))
        more = re.search(r"<NextContinuationToken>(.*?)</NextContinuationToken>", text, re.S)
        if "<IsTruncated>true</IsTruncated>" not in text or not more:
            return found
        token = more.group(1)


def fetch_to(kind: str, name: str, path: Path) -> bool:
    """Copy a file that lives in the cloud to a path here (for an export). False when it isn't in the cloud."""
    if size_of(kind, name) is None:
        return False
    download(config(), f"{kind}/{name}", path)
    return True


def link(kind: str, name: str) -> str | None:
    """A signed link to a file in the cloud, or None when it isn't there."""
    if kind not in KINDS or size_of(kind, name) is None:
        return None
    cfg = config()
    if not cfg.complete:
        return None
    return presign(cfg.host, _path(cfg, f"{kind}/{name}"), cfg.region, cfg.key_id, cfg.secret,
                   datetime.now(timezone.utc), LINK_SECONDS, urlparse(cfg.endpoint).scheme or "https")


# --- moving files -------------------------------------------------------------------------------------------------

_mover = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cloud")
_lock = threading.Lock()
_progress = {"state": "idle", "done": 0, "total": 0, "message": ""}


def _local(kind: str, name: str) -> Path:
    return (db.IMAGE_DIR if kind == "images" else db.VIDEO_DIR) / name


def _in_use(kind: str, name: str) -> bool:
    column = "image" if kind == "images" else "video"
    return db.one(f"SELECT 1 FROM recipes WHERE {column} = ?", (name,)) is not None


def _safe(name: str | None) -> bool:
    return bool(name) and "/" not in name and ".." not in name and not name.startswith(".")


def queue(kind: str, name: str | None) -> None:
    """After a recipe is saved: send its photo or video to the cloud when cloud storage is on."""
    if _safe(name) and kind in KINDS and is_on():
        _mover.submit(_offload_quietly, kind, name)


def _offload_quietly(kind: str, name: str) -> None:
    try:
        offload(kind, name)
    except CloudError as exc:
        log.warning("Couldn't move %s to the cloud: %s It stays on the server.", name, exc)
    except Exception:  # never let one file stop the queue
        log.exception("Couldn't move %s to the cloud", name)
    finally:
        db.reset_connection()


def offload(kind: str, name: str) -> bool:
    """Copy one file up and remove the server's copy. False when it stayed on the server."""
    path = _local(kind, name)
    if not path.is_file() or size_of(kind, name) is not None or not _in_use(kind, name):
        return False
    cfg = config()
    size = path.stat().st_size
    with _lock:
        used, limit = used_bytes(), limit_bytes()
        if used + size > limit:
            if settings.get("cloud_full") != "true":
                settings.put("cloud_full", "true")
                log.warning("Cloud storage is full (%s of %s): new videos and photos stay on the server", _gb(used), _gb(limit))
            return False
    upload(cfg, f"{kind}/{name}", path)
    db.execute("INSERT OR REPLACE INTO cloud_files (kind, name, size, uploaded_at) VALUES (?, ?, ?, ?)",
               (kind, name, size, db.now()))
    if not _in_use(kind, name):  # the recipe was deleted while this went up
        remove(kind, name)
        return False
    path.unlink(missing_ok=True)
    log.info("Moved %s (%s) to the cloud", name, _gb(size))
    after = used_bytes()
    if limit_bytes() and (after - size) < limit_bytes() * WARN_AT <= after:
        log.warning("Cloud storage is %s%% full (%s of %s)", round(after / limit_bytes() * 100), _gb(after), _gb(limit_bytes()))
    return True


def remove(kind: str, name: str | None) -> None:
    """A recipe's photo or video was deleted: delete it from the cloud too."""
    if not _safe(name) or size_of(kind, name) is None:
        return
    try:
        remove_object(config(), f"{kind}/{name}")
    except CloudError as exc:
        log.warning("Couldn't delete %s from the cloud: %s", name, exc)
        return
    db.execute("DELETE FROM cloud_files WHERE kind = ? AND name = ?", (kind, name))
    log.info("Deleted %s from the cloud", name)
    if used_bytes() < limit_bytes():
        settings.put("cloud_full", "false")


def bring_back(kind: str, name: str) -> None:
    path = _local(kind, name)
    cfg = config()
    if not path.is_file():
        tmp = path.with_name(path.name + ".part")
        download(cfg, f"{kind}/{name}", tmp)
        tmp.replace(path)
    remove_object(cfg, f"{kind}/{name}")
    db.execute("DELETE FROM cloud_files WHERE kind = ? AND name = ?", (kind, name))
    log.info("Brought %s back to the server", name)


def progress() -> dict:
    return dict(_progress)


def move_all(to: str) -> dict:
    """'cloud': send every photo and video on the server up. 'server': bring every one back down."""
    if _progress["state"] == "working":
        return progress()
    if to == "cloud":
        items = []
        for kind, column in (("images", "image"), ("videos", "video")):
            for row in db.all_rows(f"SELECT DISTINCT {column} AS name FROM recipes WHERE {column} IS NOT NULL AND {column} != ''"):
                if _safe(row["name"]) and _local(kind, row["name"]).is_file() and size_of(kind, row["name"]) is None:
                    items.append((kind, row["name"]))
    else:
        items = [(row["kind"], row["name"]) for row in db.all_rows("SELECT kind, name FROM cloud_files")]
    _progress.update(state="working", done=0, total=len(items), message="")
    log.info("Moving %s files %s", len(items), "to the cloud" if to == "cloud" else "back to the server")
    _mover.submit(_move, to, items)
    return progress()


def _move(to: str, items: list[tuple[str, str]]) -> None:
    kept = 0
    try:
        for kind, name in items:
            try:
                if to == "cloud":
                    if not offload(kind, name) and _local(kind, name).is_file():
                        kept += 1
                else:
                    bring_back(kind, name)
            except CloudError as exc:
                kept += 1
                log.warning("Couldn't move %s: %s", name, exc)
            _progress["done"] += 1
        where = "to the cloud" if to == "cloud" else "back to the server"
        message = f"Moved {_progress['done'] - kept} of {len(items)} files {where}."
        if kept:
            message += f" {kept} stayed where they were (see the server log)."
        log.info(message)
        _progress.update(state="done", message=message)
    except Exception as exc:
        log.exception("Moving files %s stopped", to)
        _progress.update(state="failed", message=f"Moving stopped: {exc}")
    finally:
        db.reset_connection()
