"""Cloud storage for recipe photos and videos: any service that speaks Amazon S3's language (Backblaze B2,
Cloudflare R2), or Google Drive, Dropbox and OneDrive signed in with an account (see drives.py). The admin connects
one for the whole server in Settings → Storage, and each person can connect their own Google Drive, Dropbox or
OneDrive for their own recipes in Settings → My storage. The database always stays on the server.

Where a file goes (its "store"): "server" (the admin's cloud storage) or "user:<id>" (that person's own).
- It is saved on the server first, as always. Then, when the recipe's owner has their own storage switched on,
  it is copied there; otherwise, when the server's cloud storage is on, there. The server's copy is then removed.
  A file in the cloud is listed in the cloud_files table with its store.
- The app asks the server for /images/<name> or /videos/<name> as before. A file still on the server is sent
  from there; a file in the cloud is answered with a short-lived link to it (a redirect), so videos stream
  straight from the cloud and the phone never sees the keys. Google Drive has no such links: its files pass
  through the server.
- Nothing goes up past the limit the admin set for the server's cloud storage (10 GB, the free amount of
  Backblaze and Cloudflare, unless changed): a file that would go over it stays on the server. At 80% the app
  warns the admin. A person's own storage has no limit here: their account's own space is the limit, and their
  files there don't count toward the storage limit the admin set for them.

S3 requests are signed with AWS Signature Version 4, written out here (no SDK): the same signing Backblaze and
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

from . import db, drives, settings

log = logging.getLogger("dishstash.storage")

KINDS = ("images", "videos")
LINK_SECONDS = 6 * 3600  # how long a link to a cloud file works: long enough to watch a video, then it expires
WARN_AT = 0.8
DEFAULT_LIMIT_GB = 10.0

PROVIDERS = {
    "b2": "Backblaze B2",
    "r2": "Cloudflare R2",
    "s3": "Other S3 storage",
    "gdrive": "Google Drive",
    "dropbox": "Dropbox",
    "onedrive": "OneDrive",
}
S3_PROVIDERS = ("b2", "r2", "s3")
DRIVES = tuple(drives.SERVICES)

# Something the person can act on, in plain words (the same error drives.py raises).
CloudError = drives.DriveError


# --- settings ---------------------------------------------------------------------------------------------------

@dataclass
class Config:
    provider: str
    endpoint: str = ""
    bucket: str = ""
    key_id: str = ""
    secret: str = ""
    region: str = ""
    token: str = ""  # Google Drive, Dropbox, OneDrive: the account's refresh token
    account: str = ""  # whose account, to show
    folder: str = ""  # Google Drive: the Dishstash folder's ID
    store: str = "server"

    @property
    def drive(self) -> bool:
        return self.provider in DRIVES

    @property
    def complete(self) -> bool:
        if self.drive:
            return bool(self.token) and (self.provider != "gdrive" or bool(self.folder))
        return bool(self.endpoint and self.bucket and self.key_id and self.secret)

    @property
    def host(self) -> str:
        return urlparse(self.endpoint).netloc

    @property
    def label(self) -> str:
        name = PROVIDERS.get(self.provider, "Cloud storage")
        if self.drive:
            return f"{name} ({self.account})" if self.account else name
        return f"{name}, bucket {self.bucket}"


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
    try:
        urlparse(endpoint).port
    except ValueError as exc:
        raise CloudError("That storage address isn't a web address.") from exc
    return endpoint


def owner_of(store: str) -> int | None:
    """The person whose own storage this is, or None for the server's."""
    return int(store.split(":", 1)[1]) if store.startswith("user:") else None


def _get(store: str, key: str) -> str:
    owner = owner_of(store)
    if owner is None:
        return settings.get(f"cloud_{key}")
    row = db.one("SELECT value FROM user_settings WHERE user_id = ? AND key = ?", (owner, f"cloud:{key}"))
    return row["value"] if row else ""


def _put(store: str, key: str, value: str) -> None:
    owner = owner_of(store)
    if owner is None:
        settings.put(f"cloud_{key}", value)
        return
    db.execute("INSERT INTO user_settings (user_id, key, value) VALUES (?, ?, ?) "
               "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value", (owner, f"cloud:{key}", value))


STORE_KEYS = ("provider", "endpoint", "bucket", "key_id", "secret", "region", "token", "account", "folder")


def config(store: str = "server") -> Config:
    endpoint = _get(store, "endpoint").strip()
    default = "b2" if store == "server" else ""
    return Config(
        provider=_get(store, "provider") or default,
        endpoint=endpoint,
        bucket=_get(store, "bucket").strip(),
        key_id=_get(store, "key_id").strip(),
        secret=_get(store, "secret").strip(),
        region=region_for(endpoint, _get(store, "region")) if endpoint else "",
        token=_get(store, "token").strip(),
        account=_get(store, "account").strip(),
        folder=_get(store, "folder").strip(),
        store=store,
    )


def save_config(cfg: Config) -> None:
    for key in STORE_KEYS:
        _put(cfg.store, key, str(getattr(cfg, key) or ""))


def clear_config(store: str) -> None:
    """Forget a storage's connection. The server's keeps which kind it was, to show it again in the form."""
    for key in STORE_KEYS[1:] if store == "server" else STORE_KEYS:
        _put(store, key, "")
    _put(store, "on", "false")
    drives.forget(store)


def set_on(store: str, on: bool) -> None:
    _put(store, "on", "true" if on else "false")


def limit_text(store: str) -> str:
    """A person's own limit as they typed it, in GB ("" for none)."""
    return _get(store, "limit_gb")


def set_limit(store: str, gb: float) -> None:
    """A person's own limit for their own storage, in GB (0: none)."""
    _put(store, "limit_gb", f"{gb:g}" if gb > 0 else "")
    _put(store, "full", "false")


def keep_token(store: str, old: str, new: str) -> None:
    """A service gave a new refresh token for the account: keep it (unless the account was changed meanwhile)."""
    with db.whichever(), db.transaction():  # the old one is used up: a backup being put back must not lose the new one
        if _get(store, "token") == old:
            _put(store, "token", new)


def is_on(store: str = "server") -> bool:
    """New photos and videos go to this storage."""
    return _get(store, "on") == "true" and config(store).complete


def store_for(owner_id: int | None) -> str | None:
    """Where a new photo or video of this person's recipe goes: their own storage, the server's, or None (stays)."""
    if owner_id is not None and is_on(f"user:{owner_id}"):
        return f"user:{owner_id}"
    return "server" if is_on("server") else None


def limit_bytes() -> int:
    """The most Dishstash puts in the server's cloud storage (the admin's limit)."""
    try:
        gb = float(settings.get("cloud_limit_gb") or DEFAULT_LIMIT_GB)
    except ValueError:
        gb = DEFAULT_LIMIT_GB
    return int(gb * 1024 ** 3)


def limit_of(store: str) -> int | None:
    """The most Dishstash puts in this storage: the admin's limit for the server's, the person's own for theirs
    (None: they set none, and their account's own space is the limit)."""
    if store == "server":
        return limit_bytes()
    try:
        gb = float(_get(store, "limit_gb") or 0)
    except ValueError:
        gb = 0
    return int(gb * 1024 ** 3) if gb > 0 else None


def own_note(store: str) -> str:
    """A warning for a person about their own storage's limit, or nothing."""
    limit = limit_of(store)
    if limit is None:
        return ""
    used = used_bytes(store)
    if _get(store, "full") == "true" or used >= limit:
        return f"Your limit is reached ({_gb(used)} of {_gb(limit)}). New videos and photos stay on the server."
    if used >= limit * WARN_AT:
        return f"{round(used / limit * 100)}% of your limit is used ({_gb(used)} of {_gb(limit)})."
    return ""


def used_bytes(store: str = "server") -> int:
    """Photos and videos in this storage, plus (for the server's) the backups kept there."""
    row = db.one("SELECT COALESCE(SUM(size), 0) AS total FROM cloud_files WHERE store = ?", (store,))
    files = int(row["total"]) if row else 0
    if store != "server":
        return files
    try:
        backups = int(settings.get("cloud_backup_bytes") or 0)
    except ValueError:
        backups = 0
    return files + backups


def file_count(store: str = "server") -> int:
    row = db.one("SELECT COUNT(*) AS n FROM cloud_files WHERE store = ?", (store,))
    return int(row["n"]) if row else 0


def size_of(kind: str, name: str) -> int | None:
    row = db.one("SELECT size FROM cloud_files WHERE kind = ? AND name = ?", (kind, name))
    return int(row["size"]) if row else None


def store_of(kind: str, name: str) -> str | None:
    row = db.one("SELECT store FROM cloud_files WHERE kind = ? AND name = ?", (kind, name))
    return row["store"] if row else None


def server_size(kind: str, name: str) -> int:
    """What this file takes in the server's cloud storage; nothing when it isn't there."""
    row = _row(kind, name)
    return int(row["size"] or 0) if row and row["store"] == "server" else 0


def server_sizes() -> dict[tuple[str, str], int]:
    return {(row["kind"], row["name"]): int(row["size"] or 0) for row in db.all_rows("SELECT kind, name, size FROM cloud_files WHERE store = 'server'")}


def _row(kind: str, name: str):
    return db.one("SELECT store, ref, size FROM cloud_files WHERE kind = ? AND name = ?", (kind, name))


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
    if 0 < n < 1024 ** 2:
        return f"{max(1, round(n / 1024))} KB"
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
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise CloudError(f"Couldn't reach the storage at {cfg.host} ({exc.__class__.__name__}).") from exc


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


CONTENT_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
                 ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime", ".mkv": "video/x-matroska"}


def upload(cfg: Config, key: str, path: Path) -> str:
    """Send a file up. Returns the service's own name for it when it has one (Google Drive), else ""."""
    content_type = CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")
    if cfg.drive:
        return drives.upload(cfg, key, path, content_type)
    _s3_upload(cfg, key, path)
    return ""


def download(cfg: Config, key: str, path: Path, ref: str = "") -> None:
    if cfg.drive:
        drives.download(cfg, key, path, ref)
    else:
        _s3_download(cfg, key, path)


def remove_object(cfg: Config, key: str, ref: str = "") -> None:
    if cfg.drive:
        drives.remove(cfg, key, ref)
    else:
        _s3_remove(cfg, key)


def test(cfg: Config) -> None:
    """Write, read and delete a tiny file, so a key that can only read (or only write) shows up now."""
    if not cfg.complete:
        raise CloudError("Fill in the address, the bucket, the key ID and the secret key.")
    if not cfg.drive:
        _s3_test(cfg)
        return
    import tempfile

    body = b"Dishstash checked this storage and will delete this file."
    key = f"dishstash-test-{int(time.time())}.txt"
    with tempfile.TemporaryDirectory() as folder:
        sent, back = Path(folder) / "sent.txt", Path(folder) / "back.txt"
        sent.write_bytes(body)
        ref = drives.upload(cfg, key, sent, "text/plain")
        drives.download(cfg, key, back, ref)
        if back.read_bytes() != body:
            raise CloudError("The test file went up but came back different.")
        drives.remove(cfg, key, ref)


def list_keys(cfg: Config, prefix: str) -> list[tuple[str, int]]:
    """The files under a prefix (name and size), for backups kept in the cloud."""
    return drives.list_keys(cfg, prefix) if cfg.drive else _s3_list_keys(cfg, prefix)


def _s3_upload(cfg: Config, key: str, path: Path) -> None:
    size = path.stat().st_size
    headers = {"content-type": CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream"),
               "content-length": str(size)}
    with path.open("rb") as handle:
        response = _send(cfg, "PUT", key, content=handle, payload_hash=_file_hash(path), headers=headers,
                         timeout=max(60.0, size / (256 * 1024)))
    if response.status_code >= 300:
        raise _explain(cfg, response)


def _s3_download(cfg: Config, key: str, path: Path) -> None:
    sent = sign_headers("GET", cfg.host, _path(cfg, key), cfg.region, cfg.key_id, cfg.secret, EMPTY_HASH, datetime.now(timezone.utc))
    sent.pop("host")
    try:
        with httpx.Client(timeout=600.0) as client:
            with client.stream("GET", _url(cfg, key), headers=sent) as response:
                if response.status_code >= 300:
                    response.read()
                    raise _explain(cfg, response)
                drives.save_stream(response, path)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise CloudError(f"Couldn't reach the storage at {cfg.host} ({exc.__class__.__name__}).") from exc


def _s3_remove(cfg: Config, key: str) -> None:
    response = _send(cfg, "DELETE", key)
    if response.status_code >= 300 and response.status_code != 404:
        raise _explain(cfg, response)


def _s3_test(cfg: Config) -> None:
    key = f"dishstash-test/{int(time.time())}.txt"
    body = b"Dishstash checked this bucket and will delete this file."
    response = _send(cfg, "PUT", key, content=body, payload_hash=hashlib.sha256(body).hexdigest(),
                     headers={"content-type": "text/plain", "content-length": str(len(body))})
    if response.status_code >= 300:
        raise _explain(cfg, response)
    response = _send(cfg, "GET", key)
    if response.status_code >= 300 or response.content != body:
        raise CloudError("The test file went up but couldn't be read back. Check that the key may read the bucket.")
    _s3_remove(cfg, key)


def _s3_list_keys(cfg: Config, prefix: str) -> list[tuple[str, int]]:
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
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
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
    row = _row(kind, name)
    if row is None:
        return False
    download(config(row["store"]), f"{kind}/{name}", path, row["ref"])
    return True


def serve(kind: str, name: str) -> tuple | None:
    """How to send a file that lives in the cloud: ("link", url) for a short-lived link to redirect to, or
    ("through", config, ref) for one passed through the server (Google Drive). None when it isn't in the cloud."""
    if kind not in KINDS:
        return None
    row = _row(kind, name)
    if row is None:
        return None
    cfg = config(row["store"])
    if not cfg.complete:
        return None
    key = f"{kind}/{name}"
    if not cfg.drive:
        return ("link", presign(cfg.host, _path(cfg, key), cfg.region, cfg.key_id, cfg.secret,
                                datetime.now(timezone.utc), LINK_SECONDS, urlparse(cfg.endpoint).scheme or "https"))
    url = drives.link(cfg, key)
    return ("link", url) if url else ("through", cfg, row["ref"])


def link(kind: str, name: str) -> str | None:
    """A signed link to a file in the cloud, or None when it isn't there (or has no links: Google Drive)."""
    found = serve(kind, name)
    return found[1] if found and found[0] == "link" else None


# --- moving files -------------------------------------------------------------------------------------------------

_mover = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cloud")
_lock = threading.Lock()
_progress: dict[str, dict] = {}
db.on_replaced(_progress.clear)


def _local(kind: str, name: str) -> Path:
    return (db.IMAGE_DIR if kind == "images" else db.VIDEO_DIR) / name


def _in_use(kind: str, name: str) -> bool:
    if kind == "images":
        return db.one("SELECT 1 FROM recipes WHERE image = :name UNION ALL SELECT 1 FROM recipe_cooked WHERE photo = :name", {"name": name}) is not None
    return db.one("SELECT 1 FROM recipes WHERE video = ?", (name,)) is not None


def _safe(name: str | None) -> bool:
    return bool(name) and "/" not in name and ".." not in name and not name.startswith(".")


def queue(kind: str, name: str | None, owner_id: int | None = None) -> None:
    """After a recipe is saved: send its photo or video to its owner's storage, or the server's, when one is on."""
    if not (_safe(name) and kind in KINDS):
        return
    store = store_for(owner_id)
    if store:
        db.afterwards(lambda: _mover.submit(db.belonging(_offload_quietly), kind, name, store))


def _offload_quietly(kind: str, name: str, store: str) -> None:
    try:
        offload(kind, name, store)
    except CloudError as exc:
        log.warning("Couldn't move %s to %s: %s It stays on the server.", name, _where(store), exc)
    except db.Restored:  # its owner can be somebody else in the backup that was put back
        raise
    except Exception:  # never let one file stop the queue
        log.exception("Couldn't move %s to the cloud", name)
    finally:
        db.reset_connection()


def _where(store: str) -> str:
    owner = owner_of(store)
    if owner is None:
        return "the cloud"
    row = db.one("SELECT display_name FROM users WHERE id = ?", (owner,))
    return f"{row['display_name'] if row else 'someone'}'s {PROVIDERS.get(config(store).provider, 'storage')}"


def offload(kind: str, name: str, store: str = "server") -> bool:
    """Copy one file up and remove the server's copy. False when it stayed on the server."""
    path = _local(kind, name)
    if not path.is_file() or size_of(kind, name) is not None or not _in_use(kind, name):
        return False
    cfg = config(store)
    if not cfg.complete:
        return False
    size = path.stat().st_size
    limit = limit_of(store)
    if limit is not None:
        with _lock:
            used = used_bytes(store)
            if used + size > limit:
                if _get(store, "full") != "true":
                    _put(store, "full", "true")
                    log.warning("%s is full (%s of %s): new videos and photos stay on the server",
                                "Cloud storage" if store == "server" else _where(store), _gb(used), _gb(limit))
                return False
    ref = upload(cfg, f"{kind}/{name}", path)
    db.execute("INSERT OR REPLACE INTO cloud_files (kind, name, size, uploaded_at, store, ref) VALUES (?, ?, ?, ?, ?, ?)",
               (kind, name, size, db.now(), store, ref))
    if not _in_use(kind, name):  # the recipe was deleted while this went up
        remove(kind, name)
        return False
    path.unlink(missing_ok=True)
    log.info("Moved %s (%s) to %s", name, _gb(size), _where(store))
    if store == "server":
        after = used_bytes()
        if limit_bytes() and (after - size) < limit_bytes() * WARN_AT <= after:
            log.warning("Cloud storage is %s%% full (%s of %s)", round(after / limit_bytes() * 100), _gb(after), _gb(limit_bytes()))
    return True


def remove(kind: str, name: str | None) -> None:
    """A recipe's photo or video was deleted: delete it from the cloud too."""
    if not _safe(name):
        return
    row = _row(kind, name)
    if row is None:
        return
    try:
        remove_object(config(row["store"]), f"{kind}/{name}", row["ref"])
    except CloudError as exc:
        log.warning("Couldn't delete %s from %s: %s", name, _where(row["store"]), exc)
        return
    db.execute("DELETE FROM cloud_files WHERE kind = ? AND name = ?", (kind, name))
    log.info("Deleted %s from %s", name, _where(row["store"]))
    limit = limit_of(row["store"])
    if limit is None or used_bytes(row["store"]) < limit:
        _put(row["store"], "full", "false")


def bring_back(kind: str, name: str) -> None:
    path = _local(kind, name)
    row = _row(kind, name)
    if row is None:
        return
    cfg = config(row["store"])
    if not path.is_file():
        tmp = path.with_name(path.name + ".part")
        try:
            download(cfg, f"{kind}/{name}", tmp, row["ref"])
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    remove_object(cfg, f"{kind}/{name}", row["ref"])
    db.execute("DELETE FROM cloud_files WHERE kind = ? AND name = ?", (kind, name))
    log.info("Brought %s back to the server from %s", name, _where(row["store"]))


def release_store(store: str) -> None:
    """Before a person's account is deleted: their own storage's files used by someone else's recipes come back to
    the server; the rest are deleted from it."""
    owner = owner_of(store)
    lost = 0
    rows = [(row["kind"], row["name"], "image" if row["kind"] == "images" else "video")
            for row in db.all_rows("SELECT kind, name FROM cloud_files WHERE store = ?", (store,))]
    needed = [(kind, name) for kind, name, column in rows
              if db.one(f"SELECT 1 FROM recipes WHERE {column} = ? AND owner_id != ?", (name, owner))]
    # first what other people still need: when it can't be fetched now, nothing is deleted and the account stays
    for kind, name in needed:
        try:
            bring_back(kind, name)
        except drives.SignInGone as exc:  # the storage doesn't let this server in any more, today or later
            lost += 1
            log.warning("Couldn't take %s out of %s, and never will: %s", name, _where(store), exc)
        except CloudError as exc:
            log.warning("Couldn't take %s out of %s: %s", name, _where(store), exc)
            raise CloudError("Other people's recipes still use photos or videos in this person's own storage, and they "
                             "couldn't be fetched right now. Nothing was deleted. Try again later.") from exc
    for kind, name, _ in rows:
        if (kind, name) not in needed:
            remove(kind, name)
    if lost:
        log.warning("%s photos or videos of other people's recipes were lost with %s", lost, _where(store))
    db.execute("DELETE FROM cloud_files WHERE store = ?", (store,))
    drives.forget(store)


def progress(store: str = "server") -> dict:
    return dict(_progress.get(store) or {"state": "idle", "done": 0, "total": 0, "message": ""})


def move_all(to: str, store: str = "server") -> dict:
    """'cloud': send every photo and video on the server that belongs in this storage up. 'server': bring every one
    in it back down."""
    with _lock:  # two taps move everything once
        if progress(store)["state"] == "working":
            return progress(store)
        _progress[store] = {"state": "working", "done": 0, "total": 0, "message": ""}
    try:
        items = _to_move(to, store)
    except BaseException:
        _progress[store] = {"state": "failed", "done": 0, "total": 0, "message": "Moving couldn't start. Try again."}
        raise
    _progress[store]["total"] = len(items)
    log.info("Moving %s files %s", len(items), f"to {_where(store)}" if to == "cloud" else f"back to the server from {_where(store)}")
    _mover.submit(db.belonging(_move), to, items, store)
    return progress(store)


def _to_move(to: str, store: str) -> list[tuple[str, str]]:
    owner = owner_of(store)
    if to == "cloud":
        items = []
        for kind, column, table, whose in (("images", "image", "recipes", "owner_id"), ("images", "photo", "recipe_cooked", "user_id"), ("videos", "video", "recipes", "owner_id")):
            rows = db.all_rows(f"SELECT DISTINCT {column} AS name, {whose} AS owner_id FROM {table} WHERE {column} IS NOT NULL AND {column} != ''")
            for row in rows:
                # the server's storage takes everyone's except those whose owner keeps their own
                belongs = row["owner_id"] == owner if owner is not None else store_for(row["owner_id"]) in ("server", None)
                if belongs and _safe(row["name"]) and _local(kind, row["name"]).is_file() and size_of(kind, row["name"]) is None:
                    items.append((kind, row["name"]))
        items = list(dict.fromkeys(items))
    else:
        items = [(row["kind"], row["name"]) for row in db.all_rows("SELECT kind, name FROM cloud_files WHERE store = ?", (store,))]
    return items


def _move(to: str, items: list[tuple[str, str]], store: str) -> None:
    state = _progress[store]
    kept = 0
    try:
        for kind, name in items:
            try:
                if to == "cloud":
                    if not offload(kind, name, store) and _local(kind, name).is_file():
                        kept += 1
                else:
                    bring_back(kind, name)
            except CloudError as exc:
                kept += 1
                log.warning("Couldn't move %s: %s", name, exc)
            state["done"] += 1
        where = f"to {_where(store)}" if to == "cloud" else "back to the server"
        message = f"Moved {state['done'] - kept} of {len(items)} files {where}."
        if kept:
            message += f" {kept} stayed where they were (see the server log)."
        log.info(message)
        state.update(state="done", message=message)
    except db.Restored:
        state.update(state="failed", message="Moving stopped, because a backup was restored. Start it again.")
        raise
    except Exception as exc:
        log.exception("Moving files %s stopped", to)
        state.update(state="failed", message=f"Moving stopped: {exc}")
    finally:
        db.reset_connection()
