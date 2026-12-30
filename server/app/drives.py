"""Google Drive, Dropbox and OneDrive as cloud storage for recipe photos and videos, signed in with an account's
own sign-in page (OAuth), for the whole server (the admin) or for one person.

Every server uses its own sign-in app for each service, which the admin makes once (Google Cloud, Microsoft Entra,
the Dropbox App Console) and pastes into Settings → Storage: the address the service sends people back to is this
server's own, so no one else's app or server is involved. The server keeps only a refresh token per account and
turns it into short-lived access tokens when it needs one.

Each service only ever sees Dishstash's own files:
- Google Drive with the drive.file scope (files this app made), in a folder called Dishstash;
- Dropbox as an "App folder" app (Apps/<the app's name>);
- OneDrive with Files.ReadWrite.AppFolder (Apps/<the app's name>).

A file's key is the same as in S3 storage ("images/<name>", "videos/<name>", "backups/<name>"). A video is played
from a short-lived link (Dropbox, OneDrive) or, for Google Drive, which has no such links, passed through the
server.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Iterator
from urllib.parse import quote, urlencode

import httpx

from . import settings

if TYPE_CHECKING:
    from .cloud import Config

log = logging.getLogger("dishstash.storage")


class DriveError(Exception):
    """Something the person can act on, in plain words."""


class SignInGone(DriveError):
    """The account's sign-in was removed or has run out: only connecting it again helps."""


@dataclass(frozen=True)
class Service:
    name: str
    authorize: str
    token: str
    scope: str
    extra: tuple[tuple[str, str], ...] = ()


SERVICES = {
    "gdrive": Service(
        "Google Drive",
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "https://www.googleapis.com/auth/drive.file",
        (("access_type", "offline"), ("prompt", "consent")),
    ),
    "dropbox": Service(
        "Dropbox",
        "https://www.dropbox.com/oauth2/authorize",
        "https://api.dropboxapi.com/oauth2/token",
        "",  # an App folder app gets the permissions set in its App Console
        (("token_access_type", "offline"),),
    ),
    "onedrive": Service(
        "OneDrive",
        "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "Files.ReadWrite.AppFolder User.Read offline_access",
        (("prompt", "select_account"),),
    ),
}

CALLBACK = "/api/storage/callback"
GOOGLE_FOLDER = "Dishstash"
DROPBOX_SIMPLE_MAX = 140 * 1024 * 1024  # Dropbox takes up to 150 MB in one request
ONEDRIVE_SIMPLE_MAX = 200 * 1024 * 1024  # OneDrive takes up to 250 MB in one request
CHUNK = 32 * 320 * 1024  # 10 MiB: OneDrive wants upload pieces in multiples of 320 KiB


# --- the sign-in apps the admin made ------------------------------------------------------------------------------

def app_of(service: str) -> tuple[str, str]:
    """This server's sign-in app for a service: its client ID and secret ("" when not set up)."""
    return settings.get(f"oauth_{service}_id").strip(), settings.get(f"oauth_{service}_secret").strip()


def ready(service: str) -> bool:
    client_id, secret = app_of(service)
    return bool(client_id and secret and redirect())


def redirect() -> str:
    """Where the services send people back to: this server's own https address."""
    return settings.get("oauth_redirect").strip()


def redirect_for(address: str) -> str:
    address = address.strip().rstrip("/")
    if not address.startswith("https://"):
        raise DriveError("Signing in to Google, Dropbox or Microsoft needs this server's https address (the one you "
                         "use away from home), not a home-network address. Connect the app with it, then try again.")
    return address + CALLBACK


# --- signing in ----------------------------------------------------------------------------------------------------

_pending: dict[str, dict] = {}
_pending_lock = threading.Lock()
PENDING_SECONDS = 20 * 60


def forget_pending() -> None:
    """Sign-ins that were begun before a backup was put back: who had that number can be somebody else now."""
    with _pending_lock:
        _pending.clear()


def start(service: str, store: str, user_id: int, web: bool = False) -> str:
    """The address of the service's sign-in page for one account; the answer comes back to CALLBACK."""
    if service not in SERVICES:
        raise DriveError("That isn't a service Dishstash can use.")
    if not ready(service):
        raise DriveError(f"{SERVICES[service].name} isn't set up on this server yet. The admin sets it up in "
                         "Settings → Storage.")
    client_id, _ = app_of(service)
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    with _pending_lock:
        now = time.time()
        for old in [k for k, v in _pending.items() if now - v["at"] > PENDING_SECONDS] + list(_pending)[:max(0, len(_pending) - 1000)]:
            _pending.pop(old, None)
        _pending[state] = {"service": service, "store": store, "user_id": user_id, "verifier": verifier, "at": now, "web": web}
    params = {
        "client_id": client_id,
        "redirect_uri": redirect(),
        "response_type": "code",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        **dict(SERVICES[service].extra),
    }
    if SERVICES[service].scope:
        params["scope"] = SERVICES[service].scope
    return f"{SERVICES[service].authorize}?{urlencode(params)}"


def look(state: str) -> dict | None:
    """The sign-in this answer belongs to, without using it up."""
    with _pending_lock:
        found = _pending.get(state or "")
    return found if found and time.time() - found["at"] <= PENDING_SECONDS else None


def take(state: str) -> dict | None:
    """The sign-in this answer belongs to, once: a state is used up when it comes back."""
    with _pending_lock:
        found = _pending.pop(state or "", None)
    if found is None or time.time() - found["at"] > PENDING_SECONDS:
        return None
    return found


def finish(pending: dict, code: str) -> str:
    """Trade the code the service sent back for a refresh token."""
    service = pending["service"]
    client_id, secret = app_of(service)
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect(),
        "client_id": client_id,
        "client_secret": secret,
        "code_verifier": pending["verifier"],
    }
    if service == "onedrive":
        form["scope"] = SERVICES[service].scope
    answer = _token_request(service, form)
    token = answer.get("refresh_token") or ""
    if not token:
        raise DriveError(f"{SERVICES[service].name} didn't give Dishstash a lasting sign-in. Remove Dishstash's "
                         "access in your account's settings, then connect again.")
    return token


def _token_request(service: str, form: dict) -> dict:
    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.request("POST", SERVICES[service].token, data=form,
                                      headers={"accept": "application/json"})
    except httpx.HTTPError as exc:
        raise DriveError(f"Couldn't reach {SERVICES[service].name} ({exc.__class__.__name__}).") from exc
    try:
        answer = response.json()
    except ValueError:
        answer = {}
    if response.status_code >= 300:
        reason = str(answer.get("error") or response.status_code)
        detail = str(answer.get("error_description") or "")[:160]
        if reason == "invalid_grant":
            raise SignInGone(f"{SERVICES[service].name} no longer accepts this sign-in (it was removed, expired or "
                             "the password changed). Connect it again.")
        if reason in ("invalid_client", "unauthorized_client"):
            raise DriveError(f"{SERVICES[service].name} didn't accept this server's sign-in app ({reason}). Check its "
                             "client ID and secret in Settings → Storage.")
        raise DriveError(f"{SERVICES[service].name} refused the sign-in ({reason}{': ' + detail if detail else ''}).")
    return answer


# --- access tokens -------------------------------------------------------------------------------------------------

_access: dict[tuple[str, str], tuple[str, float]] = {}
# Microsoft (and sometimes Dropbox) replace the account's refresh token when it's used, and the old one may be used only
# once: (store, old token) → the one that took its place, for a Config that was read just before.
_replaced: dict[tuple[str, str], str] = {}
_access_lock = threading.Lock()  # for the three dicts; held for a moment only
_asking: dict[str, threading.Lock] = {}  # store → held while its token is refreshed, so everyone else waits for that one


def access_token(cfg: Config) -> str:
    """A short-lived token for this account, refreshed shortly before it runs out: once, however many ask at that moment."""
    with _access_lock:
        asking = _asking.setdefault(cfg.store, threading.Lock())
    with asking:
        with _access_lock:
            cfg.token = _replaced.get((cfg.store, cfg.token), cfg.token)
            found = _access.get((cfg.store, cfg.token))
        if found and found[1] - 60 > time.time():
            return found[0]
        return _refresh(cfg)


def _refresh(cfg: Config) -> str:
    client_id, secret = app_of(cfg.provider)
    form = {"grant_type": "refresh_token", "refresh_token": cfg.token, "client_id": client_id, "client_secret": secret}
    if SERVICES[cfg.provider].scope and cfg.provider == "onedrive":
        form["scope"] = SERVICES[cfg.provider].scope
    answer = _token_request(cfg.provider, form)
    token = str(answer.get("access_token") or "")
    if not token:
        raise DriveError(f"{SERVICES[cfg.provider].name} didn't give Dishstash an access token.")
    renewed = str(answer.get("refresh_token") or "")
    if renewed and renewed != cfg.token:
        from . import cloud

        cloud.keep_token(cfg.store, cfg.token, renewed)
        with _access_lock:
            _access.pop((cfg.store, cfg.token), None)
            older = [key for key, now in _replaced.items() if key[0] == cfg.store and now == cfg.token]
            for key in older:
                _replaced[key] = renewed
            _replaced[(cfg.store, cfg.token)] = renewed
            for key in [key for key in _replaced if key[0] == cfg.store][:-20]:
                del _replaced[key]
        cfg.token = renewed
    with _access_lock:
        _access[(cfg.store, cfg.token)] = (token, time.time() + float(answer.get("expires_in") or 3600))
    return token


def forget(store: str) -> None:
    with _access_lock:
        for known in (_access, _replaced):
            for key in [k for k in known if k[0] == store]:
                known.pop(key, None)


def _call(cfg: Config, method: str, url: str, *, json_body=None, content=None, headers: dict | None = None,
          params: dict | None = None, timeout: float = 60.0, auth: bool = True, follow: bool = False) -> httpx.Response:
    sent = dict(headers or {})
    if auth:
        sent["authorization"] = f"Bearer {access_token(cfg)}"
    if json_body is not None:
        content = json.dumps(json_body).encode()
        sent.setdefault("content-type", "application/json")
    try:
        with httpx.Client(timeout=timeout, follow_redirects=follow) as client:
            return client.request(method, url, content=content, headers=sent, params=params)
    except httpx.HTTPError as exc:
        raise DriveError(f"Couldn't reach {SERVICES[cfg.provider].name} ({exc.__class__.__name__}).") from exc


def save_stream(response: httpx.Response, path: Path) -> None:
    """A file straight onto the disk, however big, never the whole of it in memory."""
    with path.open("wb") as out:
        for chunk in response.iter_bytes(256 * 1024):
            out.write(chunk)


def _call_to_file(cfg: Config, method: str, url: str, path: Path, *, headers: dict | None = None, params: dict | None = None,
                  follow: bool = False) -> None:
    sent = {**(headers or {}), "authorization": f"Bearer {access_token(cfg)}"}
    try:
        with httpx.Client(timeout=600.0, follow_redirects=follow) as client:
            with client.stream(method, url, headers=sent, params=params) as response:
                if response.status_code >= 300:
                    response.read()
                    raise _fail(cfg, response, "downloading")
                save_stream(response, path)
    except httpx.HTTPError as exc:
        raise DriveError(f"Couldn't reach {SERVICES[cfg.provider].name} ({exc.__class__.__name__}).") from exc


def _fail(cfg: Config, response: httpx.Response, doing: str) -> DriveError:
    name = SERVICES[cfg.provider].name
    try:
        answer = response.json()
    except ValueError:
        answer = {}
    text = json.dumps(answer)[:300] if answer else response.text[:200]
    if response.status_code in (401, 403):
        return DriveError(f"{name} refused {doing} ({response.status_code}). Connect it again, or check the sign-in "
                          "app's permissions.")
    if "insufficient_space" in text or "storageQuotaExceeded" in text or "quotaLimitReached" in text \
            or response.status_code == 507:
        return DriveError(f"The {name} account is full.")
    return DriveError(f"{name} answered with an error while {doing} ({response.status_code}).")


# --- the account --------------------------------------------------------------------------------------------------

def account(cfg: Config) -> str:
    """The signed-in account's email (or name), to show who is connected."""
    if cfg.provider == "gdrive":
        response = _call(cfg, "GET", "https://www.googleapis.com/drive/v3/about", params={"fields": "user(emailAddress,displayName)"})
        if response.status_code < 300:
            user = response.json().get("user") or {}
            return str(user.get("emailAddress") or user.get("displayName") or "")
    elif cfg.provider == "dropbox":
        response = _call(cfg, "POST", "https://api.dropboxapi.com/2/users/get_current_account", content=b"null",
                         headers={"content-type": "application/json"})
        if response.status_code < 300:
            found = response.json()
            return str(found.get("email") or (found.get("name") or {}).get("display_name") or "")
    else:
        response = _call(cfg, "GET", "https://graph.microsoft.com/v1.0/me", params={"$select": "userPrincipalName,mail,displayName"})
        if response.status_code < 300:
            found = response.json()
            return str(found.get("mail") or found.get("userPrincipalName") or found.get("displayName") or "")
    return ""


def usage(cfg: Config) -> tuple[int, int] | None:
    """(used, total) bytes of the account, or None when the service doesn't say."""
    try:
        if cfg.provider == "gdrive":
            response = _call(cfg, "GET", "https://www.googleapis.com/drive/v3/about", params={"fields": "storageQuota"},
                             timeout=15.0)
            quota = response.json().get("storageQuota") or {} if response.status_code < 300 else {}
            return (int(quota.get("usage") or 0), int(quota.get("limit") or 0)) if quota else None
        if cfg.provider == "dropbox":
            response = _call(cfg, "POST", "https://api.dropboxapi.com/2/users/get_space_usage", content=b"null",
                             headers={"content-type": "application/json"}, timeout=15.0)
            if response.status_code >= 300:
                return None
            found = response.json()
            return int(found.get("used") or 0), int((found.get("allocation") or {}).get("allocated") or 0)
        response = _call(cfg, "GET", "https://graph.microsoft.com/v1.0/me/drive", params={"$select": "quota"}, timeout=15.0)
        quota = response.json().get("quota") or {} if response.status_code < 300 else {}
        return (int(quota.get("used") or 0), int(quota.get("total") or 0)) if quota else None
    except (DriveError, ValueError, TypeError):
        return None


def google_folder(cfg: Config) -> str:
    """The Dishstash folder in Google Drive: the one this app made before, or a new one."""
    folder = "application/vnd.google-apps.folder"
    response = _call(cfg, "GET", "https://www.googleapis.com/drive/v3/files", params={
        "q": f"name = '{GOOGLE_FOLDER}' and mimeType = '{folder}' and trashed = false",
        "fields": "files(id)", "spaces": "drive",
    })
    if response.status_code >= 300:
        raise _fail(cfg, response, "looking for the Dishstash folder")
    found = response.json().get("files") or []
    if found:
        return str(found[0]["id"])
    response = _call(cfg, "POST", "https://www.googleapis.com/drive/v3/files", params={"fields": "id"},
                     json_body={"name": GOOGLE_FOLDER, "mimeType": folder})
    if response.status_code >= 300:
        raise _fail(cfg, response, "making the Dishstash folder")
    return str(response.json()["id"])


# --- files ---------------------------------------------------------------------------------------------------------

def _dropbox_arg(value: dict) -> dict:
    # Dropbox-API-Arg must be ASCII: anything else escaped as \\uXXXX
    return {"dropbox-api-arg": json.dumps(value, ensure_ascii=True), "content-type": "application/octet-stream"}


def _onedrive_item(key: str) -> str:
    return f"https://graph.microsoft.com/v1.0/me/drive/special/approot:/{quote(key)}:"


def _google_find(cfg: Config, key: str) -> tuple[str, int] | None:
    safe = key.replace("\\", "\\\\").replace("'", "\\'")
    response = _call(cfg, "GET", "https://www.googleapis.com/drive/v3/files", params={
        "q": f"name = '{safe}' and '{cfg.folder}' in parents and trashed = false",
        "fields": "files(id,size)", "spaces": "drive",
    })
    if response.status_code >= 300:
        raise _fail(cfg, response, "looking for a file")
    found = response.json().get("files") or []
    return (str(found[0]["id"]), int(found[0].get("size") or 0)) if found else None


def upload(cfg: Config, key: str, path: Path, content_type: str) -> str:
    """Send a file up. Returns the service's own name for it (Google Drive's file ID), or ""."""
    size = path.stat().st_size
    timeout = max(60.0, size / (256 * 1024))
    if cfg.provider == "gdrive":
        response = _call(cfg, "POST", "https://www.googleapis.com/upload/drive/v3/files",
                         params={"uploadType": "resumable", "fields": "id"},
                         json_body={"name": key, "parents": [cfg.folder]},
                         headers={"x-upload-content-type": content_type, "x-upload-content-length": str(size)})
        if response.status_code >= 300 or not response.headers.get("location"):
            raise _fail(cfg, response, "starting an upload")
        with path.open("rb") as handle:
            response = _call(cfg, "PUT", response.headers["location"], content=handle,
                             headers={"content-length": str(size), "content-type": content_type}, timeout=timeout)
        if response.status_code >= 300:
            raise _fail(cfg, response, "uploading")
        return str(response.json().get("id") or "")
    if cfg.provider == "dropbox":
        target = {"path": f"/{key}", "mode": "overwrite", "mute": True}
        if size <= DROPBOX_SIMPLE_MAX:
            with path.open("rb") as handle:
                response = _call(cfg, "POST", "https://content.dropboxapi.com/2/files/upload", content=handle,
                                 headers=_dropbox_arg(target), timeout=timeout)
            if response.status_code >= 300:
                raise _fail(cfg, response, "uploading")
            return ""
        with path.open("rb") as handle:
            response = _call(cfg, "POST", "https://content.dropboxapi.com/2/files/upload_session/start",
                             content=handle.read(CHUNK), headers=_dropbox_arg({"close": False}), timeout=300.0)
            if response.status_code >= 300:
                raise _fail(cfg, response, "starting an upload")
            session = response.json()["session_id"]
            offset = handle.tell()
            while offset < size:
                piece = handle.read(CHUNK)
                last = handle.tell() >= size
                cursor = {"session_id": session, "offset": offset}
                if last:
                    response = _call(cfg, "POST", "https://content.dropboxapi.com/2/files/upload_session/finish",
                                     content=piece, headers=_dropbox_arg({"cursor": cursor, "commit": target}), timeout=300.0)
                else:
                    response = _call(cfg, "POST", "https://content.dropboxapi.com/2/files/upload_session/append_v2",
                                     content=piece, headers=_dropbox_arg({"cursor": cursor, "close": False}), timeout=300.0)
                if response.status_code >= 300:
                    raise _fail(cfg, response, "uploading")
                offset = handle.tell()
        return ""
    # OneDrive
    if size <= ONEDRIVE_SIMPLE_MAX:
        with path.open("rb") as handle:
            response = _call(cfg, "PUT", _onedrive_item(key) + "/content", content=handle,
                             headers={"content-type": content_type, "content-length": str(size)}, timeout=timeout)
        if response.status_code >= 300:
            raise _fail(cfg, response, "uploading")
        return ""
    response = _call(cfg, "POST", _onedrive_item(key) + "/createUploadSession",
                     json_body={"item": {"@microsoft.graph.conflictBehavior": "replace"}})
    if response.status_code >= 300:
        raise _fail(cfg, response, "starting an upload")
    target = response.json()["uploadUrl"]
    with path.open("rb") as handle:
        offset = 0
        while offset < size:
            piece = handle.read(CHUNK)
            end = offset + len(piece) - 1
            # the upload address carries its own permission: no Authorization header to it
            response = _call(cfg, "PUT", target, content=piece, auth=False, timeout=300.0, headers={
                "content-length": str(len(piece)), "content-range": f"bytes {offset}-{end}/{size}"})
            if response.status_code >= 300:
                raise _fail(cfg, response, "uploading")
            offset = end + 1
    return ""


def download(cfg: Config, key: str, path: Path, ref: str = "") -> None:
    if cfg.provider == "gdrive":
        file_id = ref or (_google_find(cfg, key) or ("", 0))[0]
        if not file_id:
            raise DriveError(f"{key} isn't in Google Drive any more.")
        _call_to_file(cfg, "GET", f"https://www.googleapis.com/drive/v3/files/{file_id}", path, params={"alt": "media"})
    elif cfg.provider == "dropbox":
        _call_to_file(cfg, "POST", "https://content.dropboxapi.com/2/files/download", path, headers=_dropbox_arg({"path": f"/{key}"}))
    else:
        _call_to_file(cfg, "GET", _onedrive_item(key) + "/content", path, follow=True)


def remove(cfg: Config, key: str, ref: str = "") -> None:
    if cfg.provider == "gdrive":
        file_id = ref or (_google_find(cfg, key) or ("", 0))[0]
        if not file_id:
            return
        response = _call(cfg, "DELETE", f"https://www.googleapis.com/drive/v3/files/{file_id}")
        missing = response.status_code == 404
    elif cfg.provider == "dropbox":
        response = _call(cfg, "POST", "https://api.dropboxapi.com/2/files/delete_v2", json_body={"path": f"/{key}"})
        missing = response.status_code == 409 and "not_found" in response.text
    else:
        response = _call(cfg, "DELETE", _onedrive_item(key))
        missing = response.status_code == 404
    if response.status_code >= 300 and not missing:
        raise _fail(cfg, response, "deleting")


def link(cfg: Config, key: str) -> str | None:
    """A short-lived address the phone can play the file from, or None (Google Drive: passed through the server)."""
    if cfg.provider == "dropbox":
        response = _call(cfg, "POST", "https://api.dropboxapi.com/2/files/get_temporary_link", json_body={"path": f"/{key}"})
        if response.status_code >= 300:
            raise _fail(cfg, response, "making a link")
        return str(response.json()["link"])
    if cfg.provider == "onedrive":
        response = _call(cfg, "GET", _onedrive_item(key))
        if response.status_code >= 300:
            raise _fail(cfg, response, "making a link")
        return str(response.json()["@microsoft.graph.downloadUrl"])
    return None


def open_stream(cfg: Config, key: str, ref: str, wanted_range: str | None) -> tuple[int, dict, Iterator[bytes]]:
    """Google Drive: the file passed through, with the part the player asked for (Range) when it asked for one."""
    file_id = ref or (_google_find(cfg, key) or ("", 0))[0]
    if not file_id:
        raise DriveError(f"{key} isn't in Google Drive any more.")
    headers = {"authorization": f"Bearer {access_token(cfg)}"}
    if wanted_range:
        headers["range"] = wanted_range
    client = httpx.Client(timeout=httpx.Timeout(60.0, read=300.0))
    try:
        request = client.build_request("GET", f"https://www.googleapis.com/drive/v3/files/{file_id}",
                                       params={"alt": "media"}, headers=headers)
        response = client.send(request, stream=True)
    except httpx.HTTPError as exc:
        client.close()
        raise DriveError(f"Couldn't reach Google Drive ({exc.__class__.__name__}).") from exc
    if response.status_code == 416:  # the player asked past the end
        told = {name: response.headers[name] for name in ("content-range",) if name in response.headers}
        response.close()
        client.close()
        return 416, told, iter(())
    if response.status_code >= 300:
        response.close()
        client.close()
        raise DriveError(f"Google Drive answered with an error while sending {key} ({response.status_code}).")
    passed = {name: response.headers[name] for name in ("content-length", "content-range", "accept-ranges")
              if name in response.headers}
    passed.setdefault("accept-ranges", "bytes")

    def body() -> Iterator[bytes]:
        try:
            yield from response.iter_bytes(256 * 1024)
        finally:
            response.close()
            client.close()

    return response.status_code, passed, body()


def list_keys(cfg: Config, prefix: str) -> list[tuple[str, int]]:
    """Files whose key starts with prefix ("backups/"), with their sizes."""
    found: list[tuple[str, int]] = []
    if cfg.provider == "gdrive":
        page = ""
        while True:
            params = {"q": f"'{cfg.folder}' in parents and trashed = false", "fields": "nextPageToken,files(name,size)",
                      "pageSize": "1000", "spaces": "drive"}
            if page:
                params["pageToken"] = page
            response = _call(cfg, "GET", "https://www.googleapis.com/drive/v3/files", params=params)
            if response.status_code >= 300:
                raise _fail(cfg, response, "listing files")
            answer = response.json()
            found += [(f["name"], int(f.get("size") or 0)) for f in answer.get("files") or [] if f["name"].startswith(prefix)]
            page = answer.get("nextPageToken") or ""
            if not page:
                return found
    folder = prefix.rstrip("/")
    if cfg.provider == "dropbox":
        response = _call(cfg, "POST", "https://api.dropboxapi.com/2/files/list_folder", json_body={"path": f"/{folder}"})
        while True:
            if response.status_code == 409 and "not_found" in response.text:
                return found
            if response.status_code >= 300:
                raise _fail(cfg, response, "listing files")
            answer = response.json()
            found += [(f"{folder}/{e['name']}", int(e.get("size") or 0)) for e in answer.get("entries") or [] if e.get(".tag") == "file"]
            if not answer.get("has_more"):
                return found
            response = _call(cfg, "POST", "https://api.dropboxapi.com/2/files/list_folder/continue",
                             json_body={"cursor": answer["cursor"]})
    url = _onedrive_item(folder) + "/children"
    while url:
        response = _call(cfg, "GET", url)
        if response.status_code == 404:
            return found
        if response.status_code >= 300:
            raise _fail(cfg, response, "listing files")
        answer = response.json()
        found += [(f"{folder}/{e['name']}", int(e.get("size") or 0)) for e in answer.get("value") or [] if "file" in e]
        url = answer.get("@odata.nextLink") or ""
    return found
