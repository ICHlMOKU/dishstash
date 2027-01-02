"""Admin-only: people on this server and app settings."""

from __future__ import annotations

import logging
import os
import time

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from .. import about, ai, ai_providers, auth, cloud, db, images, listening, logbook, logins, quota, settings, store, updates, usage, videos

router = APIRouter(prefix="/api")
log = logging.getLogger("dishstash.settings")


class NewUser(BaseModel):
    username: str
    password: str
    display_name: str = ""


class PasswordReset(BaseModel):
    password: str


class SettingsBody(BaseModel):
    ollama_url: str | None = None
    ollama_model: str | None = None
    transcribe: bool | None = None
    whisper_model: str | None = None
    listener: str | None = None  # who listens to videos: "server" or "ai"


class TestBody(BaseModel):
    ollama_url: str


class PlatformLogin(BaseModel):
    cookies: str


class ProviderTest(BaseModel):
    url: str | None = None  # Ollama's address
    key: str | None = None  # a cloud AI's API key; left out to test the key already saved


class ProviderChange(BaseModel):
    enabled: bool | None = None
    model: str | None = None


class ProviderOrder(BaseModel):
    order: list[str]


# The cookie that shows a sign-in really happened on each site.
LOGIN_COOKIES = {
    "instagram": ("sessionid",),
    "tiktok": ("sessionid", "sessionid_ss", "sid_tt"),
    "facebook": ("c_user",),
}
LOGIN_DOMAINS = {"instagram": ".instagram.com", "tiktok": ".tiktok.com", "facebook": ".facebook.com"}


@router.get("/users")
def users(user=Depends(auth.admin_user)):
    rows = db.all_rows(
        "SELECT u.id, u.username, u.display_name, u.is_admin, u.created_at, u.ai_daily_limit, u.storage_limit_mb, u.ai_source, u.ai_allowed, "
        "(SELECT COUNT(*) FROM recipes r WHERE r.owner_id = u.id) AS recipe_count FROM users u ORDER BY u.created_at"
    )
    used, space = quota.everyone_today(), quota.everyone_storage()
    return [
        {
            "id": r["id"],
            "username": r["username"],
            "display_name": r["display_name"],
            "is_admin": bool(r["is_admin"]),
            "recipe_count": r["recipe_count"],
            "is_you": r["id"] == user["id"],
            "ai_daily_limit": r["ai_daily_limit"],
            "ai_used_today": used.get(r["id"], 0),
            "storage_limit_mb": r["storage_limit_mb"],
            "storage_used_bytes": space.get(r["id"], 0),
            "ai_source": "own" if r["ai_source"] == "own" and not r["is_admin"] else "server",
            "ai_allowed": bool(r["is_admin"] or r["ai_allowed"]),
        }
        for r in rows
    ]


@router.get("/ai-usage")
def ai_usage(days: int = 30, person: int | None = None, everyone: bool = False, user=Depends(auth.current_user)):
    """How much AI you used, and on what. The admin can ask it of anybody, or of everyone together."""
    if days not in usage.PERIODS:
        raise HTTPException(400, "Ask for 7, 30 or 90 days.")
    if (everyone or person not in (None, user["id"])) and not user["is_admin"]:
        raise HTTPException(403, "Only the admin can see that.")
    if everyone:
        return usage.of_everyone(days)
    if person is not None and db.one("SELECT 1 FROM users WHERE id = ?", (person,)) is None:
        raise HTTPException(404, "That person isn't on this server.")
    return usage.of_person(person or user["id"], days)


class Limits(BaseModel):
    # empty: no limit
    ai_daily_limit: int | None = None
    storage_limit_mb: int | None = None
    # may they use your AI (the server's)? empty: leave as it is
    ai_allowed: bool | None = None


@router.put("/users/{user_id}/limits")
def set_limits(user_id: int, body: Limits, user=Depends(auth.admin_user)):
    person = db.one("SELECT display_name, is_admin FROM users WHERE id = ?", (user_id,))
    if person is None:
        raise HTTPException(404, "That person isn't on this server.")
    if person["is_admin"]:
        raise HTTPException(400, "The admin has no limits.")
    if (body.ai_daily_limit is not None and body.ai_daily_limit < 0) or (
        body.storage_limit_mb is not None and body.storage_limit_mb < 0
    ):
        raise HTTPException(400, "Limits can't be below zero.")
    db.execute(
        "UPDATE users SET ai_daily_limit = ?, storage_limit_mb = ? WHERE id = ?",
        (body.ai_daily_limit, body.storage_limit_mb, user_id),
    )
    if body.ai_allowed is not None:
        db.execute("UPDATE users SET ai_allowed = ? WHERE id = ?", (1 if body.ai_allowed else 0, user_id))
        log.info("%s %s use your AI", person["display_name"], "may" if body.ai_allowed else "may no longer")
    log.info(
        "Limits for %s: AI %s, storage %s",
        person["display_name"],
        "no limit" if body.ai_daily_limit is None else f"{body.ai_daily_limit} a day",
        "no limit" if body.storage_limit_mb is None else f"{body.storage_limit_mb} MB",
    )
    return {"ok": True}


@router.post("/users")
def add_user(body: NewUser, user=Depends(auth.admin_user)):
    user_id = auth.create_user(body.username, body.password, body.display_name)
    # the password you made is only to get them in: the app asks them for their own at the first sign-in
    db.execute("UPDATE users SET must_change_password = 1 WHERE id = ?", (user_id,))
    return {"id": user_id}


@router.put("/users/{user_id}/password")
def reset_password(user_id: int, body: PasswordReset, user=Depends(auth.admin_user)):
    if len(body.password) < 6:
        raise HTTPException(400, "Passwords need at least 6 characters.")
    if db.one("SELECT 1 FROM users WHERE id = ?", (user_id,)) is None:
        raise HTTPException(404, "That person isn't on this server.")
    db.execute("UPDATE users SET password_hash = ?, must_change_password = 1 WHERE id = ?",
               (auth.hash_password(body.password), user_id))
    db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    return {"ok": True}


@router.delete("/users/{user_id}")
def delete_user(user_id: int, user=Depends(auth.admin_user)):
    if user_id == user["id"]:
        raise HTTPException(400, "You can't delete your own account.")
    files = db.all_rows("SELECT image, video FROM recipes WHERE owner_id = ?", (user_id,))
    # the photos they took of what they cooked, and the ones others took of their recipes, which go with them
    cooked = db.all_rows("SELECT photo FROM recipe_cooked WHERE photo IS NOT NULL AND (user_id = :uid OR recipe_id IN (SELECT id FROM recipes WHERE owner_id = :uid))",
                         {"uid": user_id})
    # their own Google Drive, Dropbox or OneDrive: anything someone else still uses comes back here first
    try:
        cloud.release_store(f"user:{user_id}")
    except cloud.CloudError as exc:
        raise HTTPException(503, str(exc)) from exc
    gone = db.one("SELECT uid FROM users WHERE id = ?", (user_id,))
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    logins.forget_all(gone["uid"] if gone else "")
    removed = store.drop_images([*(row["image"] for row in files), *(row["photo"] for row in cooked)])
    for row in files:
        if row["video"] and not db.one("SELECT 1 FROM recipes WHERE video = ?", (row["video"],)):
            videos.delete(row["video"])
            removed += 1
    log.info("Deleted an account with %s recipes; %s photos and videos only they used were deleted", len(files), removed)
    return {"ok": True}


def _ai_settings(user: dict) -> dict:
    """Smart import for this person: the admin sees the server's AIs, anyone else their own."""
    with ai_providers.editing(user):
        providers = [ai_providers.public(p) for p in ai_providers.all_providers()]
    admin = db.one("SELECT id, display_name FROM users WHERE is_admin = 1 ORDER BY id LIMIT 1")
    return {
        "ai_providers": providers,
        "ai_allowed": ai_providers.allowed(user["id"]),
        "ai_source": ai_providers.source_of(user["id"]),
        "server_ai_ready": ai_providers.server_ready(),
        # this person's own Instagram, TikTok and Facebook sign-ins
        **{f"{platform}_login": logins.has(user["id"], platform) for platform in logins.PLATFORMS},
        "logins_shared": logins.shared(),
        # sign-ins the admin shares with everyone (shown to someone without their own)
        "shared_logins": [
            logins.NAMES[platform] for platform in logins.PLATFORMS
            if logins.shared() and admin and admin["id"] != user["id"] and logins.has(admin["id"], platform)
        ],
        "shared_by": admin["display_name"] if admin else "",
    }


def _gemini_ready() -> bool:
    with ai_providers.acting_for(None):
        return listening.ready()


@router.get("/settings")
def get_settings(user=Depends(auth.current_user)):
    if not user["is_admin"]:
        return _ai_settings(user)
    return _ai_settings(user) | {
        "ollama_url": settings.get("ollama_url"),
        "ollama_model": settings.get("ollama_model"),
        "transcribe": settings.transcribe_enabled(),
        "whisper_model": settings.get("whisper_model") or "small",
        "listener": "ai" if listening.with_ai() else "server",
        "listener_ready": _gemini_ready(),
        "instagram_cookies": logins.has(user["id"], "instagram"),
    }


class LoginsShared(BaseModel):
    shared: bool


@router.put("/settings/logins-shared")
def change_logins_shared(body: LoginsShared, user=Depends(auth.admin_user)):
    """The admin's choice: may people without their own sign-in import with the admin's?"""
    settings.put("logins_shared", "true" if body.shared else "false")
    log.info("%s's Instagram, TikTok and Facebook sign-ins are %s", user["display_name"],
             "now used for people without their own" if body.shared else "only used for their own imports")
    return get_settings(user)


class AiSource(BaseModel):
    source: str  # "server" or "own"


@router.put("/settings/ai-source")
def change_ai_source(body: AiSource, user=Depends(auth.current_user)):
    """A person picks the server's AI or their own keys."""
    if user["is_admin"]:
        raise HTTPException(400, "Your AIs are the server's.")
    if body.source not in ("server", "own"):
        raise HTTPException(400, "Pick the server's AI or your own.")
    ai_providers.set_source(user["id"], body.source)
    log.info("%s now uses %s", user["display_name"], "their own AI keys" if body.source == "own" else "the server's AI")
    return get_settings(user)


@router.put("/settings")
def save_settings(body: SettingsBody, user=Depends(auth.admin_user)):
    if body.listener not in (None, "server", "ai"):  # refused before anything is saved
        raise HTTPException(400, "Pick the server or an AI.")
    if body.listener == "ai" and not listening.with_ai():
        try:
            with ai_providers.acting_for(None):
                listening.check()
        except ai_providers.AIUnavailable as exc:
            raise HTTPException(400, str(exc)) from exc
    if body.ollama_url is not None:
        url = body.ollama_url.strip().rstrip("/")
        if url and not url.startswith(("http://", "https://")):
            url = "http://" + url
        settings.put("ollama_url", url)
    if body.ollama_model is not None:
        settings.put("ollama_model", body.ollama_model.strip())
    if body.transcribe is not None:
        settings.put("transcribe", "true" if body.transcribe else "false")
    if body.whisper_model is not None and body.whisper_model in ("tiny", "base", "small", "medium"):
        settings.put("whisper_model", body.whisper_model)
    if body.listener is not None:
        settings.put("listener", body.listener)
        log.info("Videos are now listened to by %s", "Google Gemini" if body.listener == "ai" else "the server itself")
    return get_settings(user)


@router.post("/settings/test-ai")
async def test_ai(body: TestBody, user=Depends(auth.admin_user)):
    url = body.ollama_url.strip().rstrip("/")
    if url and not url.startswith(("http://", "https://")):
        url = "http://" + url
    if not url:
        raise HTTPException(400, "Type your Ollama address first.")
    try:
        models = await run_in_threadpool(ai.list_models, url)
    except Exception as exc:
        raise HTTPException(400, f"Couldn't reach Ollama at {url}. Check the address and that Ollama is running. ({str(exc)[:120]})") from exc
    return {"models": models}


@router.post("/settings/instagram-cookies")
async def upload_cookies(file: UploadFile = File(...), user=Depends(auth.admin_user)):
    data = await file.read()
    cookies = {} if len(data) > 2 * 1024 * 1024 else site_cookies("instagram", data.decode("utf-8", errors="ignore"))
    if not cookies:
        raise HTTPException(400, "That doesn't look like an Instagram cookies file (cookies.txt format).")
    logins.save(user["id"], "instagram", cookie_file("instagram", "; ".join(f"{k}={v}" for k, v in cookies.items()), int(time.time())))
    return {"ok": True}


@router.delete("/settings/instagram-cookies")
def delete_cookies(user=Depends(auth.admin_user)):
    logins.forget(user["id"], "instagram")
    return {"ok": True}


def cookie_file(platform: str, header: str, now: int) -> str:
    """Turn a browser's 'name=value; name2=value2' cookie string into the cookies.txt file yt-dlp reads."""
    domain = LOGIN_DOMAINS[platform]
    expires = now + 365 * 24 * 3600
    lines = ["# Netscape HTTP Cookie File", "# Saved by Dishstash when you signed in from the app.", ""]
    seen = set()
    for part in header.split(";"):
        name, sep, value = part.strip().partition("=")
        name = name.strip()
        if not sep or not name or name in seen or any(c in name + value for c in "\t\r\n"):
            continue
        seen.add(name)
        lines.append("\t".join([domain, "TRUE", "/", "TRUE", str(expires), name, value.strip()]))
    return "\n".join(lines) + "\n"


@router.post("/settings/login/{platform}")
def save_login(platform: str, body: PlatformLogin, user=Depends(auth.current_user)):
    if platform not in settings.LOGIN_PLATFORMS:
        raise HTTPException(404, "Sign-in is only for Instagram, TikTok and Facebook.")
    names = {part.strip().partition("=")[0].strip() for part in body.cookies.split(";")}
    if not names & set(LOGIN_COOKIES[platform]) or len(body.cookies) > 64 * 1024:
        raise HTTPException(400, "That sign-in didn't finish. Sign in again and wait for your feed to show.")
    logins.save(user["id"], platform, cookie_file(platform, body.cookies, int(time.time())))
    log.info("Saved %s's %s sign-in from the app", user["display_name"], logins.NAMES[platform])
    return get_settings(user)


@router.post("/settings/login/{platform}/file")
async def save_login_file(platform: str, file: UploadFile = File(...), user=Depends(auth.current_user)):
    """The same sign-in from a cookies.txt file, for the web page: a website can't look into another site's sign-in.
    Only that site's own lines are kept; the rest of the file is forgotten."""
    if platform not in settings.LOGIN_PLATFORMS:
        raise HTTPException(404, "Sign-in is only for Instagram, TikTok and Facebook.")
    data = await file.read(2 * 1024 * 1024 + 1)
    name = logins.NAMES[platform]
    cookies = {} if len(data) > 2 * 1024 * 1024 else site_cookies(platform, data.decode("utf-8", errors="ignore"))
    if not set(cookies) & set(LOGIN_COOKIES[platform]):
        raise HTTPException(400, f"There's no {name} sign-in in that file. Sign in to {name} in that browser first, then save its cookies.txt again.")
    logins.save(user["id"], platform, cookie_file(platform, "; ".join(f"{k}={v}" for k, v in cookies.items()), int(time.time())))
    log.info("Saved %s's %s sign-in from a file", user["display_name"], name)
    return get_settings(user)


def site_cookies(platform: str, text: str) -> dict[str, str]:
    """One site's cookies in a cookies.txt file (tab-separated: domain, …, name, value)."""
    domain = LOGIN_DOMAINS[platform].lstrip(".")
    found = {}
    for line in text.splitlines():
        parts = line.removeprefix("#HttpOnly_").split("\t")
        if len(parts) >= 7 and (parts[0].lstrip(".") == domain or parts[0].endswith("." + domain)) and parts[5] and ";" not in parts[5] + parts[6]:
            found[parts[5]] = parts[6].strip()
    return found


@router.delete("/settings/login/{platform}")
def delete_login(platform: str, user=Depends(auth.current_user)):
    if platform not in settings.LOGIN_PLATFORMS:
        raise HTTPException(404, "Sign-in is only for Instagram, TikTok and Facebook.")
    logins.forget(user["id"], platform)
    log.info("%s signed the server out of their %s", user["display_name"], logins.NAMES[platform])
    return get_settings(user)


def _for(user: dict) -> str:
    """In the server log: whose AI settings changed (nothing for the admin's, which are the server's)."""
    return "" if user["is_admin"] else f" (for {user['display_name']}'s own keys)"


def _provider_kind(kind: str) -> str:
    if kind not in ai_providers.KINDS:
        raise HTTPException(404, "That AI isn't one Dishstash knows.")
    return kind


def _test_for(user: dict, kind: str, url: str | None, key: str | None) -> None:
    with ai_providers.editing(user):
        ai_providers.test_and_turn_on(kind, url, key)


@router.post("/settings/ai/{kind}/test")
async def test_provider(kind: str, body: ProviderTest, user=Depends(auth.current_user)):
    """Check the address or key; when it works it is saved and switched on."""
    kind = _provider_kind(kind)
    try:
        await run_in_threadpool(_test_for, user, kind, body.url, body.key)
    except ai_providers.AIUnavailable as exc:
        log.warning("Testing %s%s failed: %s", ai_providers.NAMES[kind], _for(user), exc)
        raise HTTPException(400, str(exc)) from exc
    log.info("Tested %s%s: working, saved and switched on", ai_providers.NAMES[kind], _for(user))
    return get_settings(user)


@router.put("/settings/ai/{kind}")
def change_provider(kind: str, body: ProviderChange, user=Depends(auth.current_user)):
    with ai_providers.editing(user):
        provider = ai_providers.load(_provider_kind(kind))
        if body.model is not None:
            model = body.model.strip()
            if not model or (provider.models and model not in provider.models):
                raise HTTPException(400, "Pick one of the models listed.")
            provider.model = model
        if body.enabled is not None:
            if body.enabled and not provider.ready:
                raise HTTPException(400, f"Test {provider.name} first, then it can be switched on.")
            provider.enabled = body.enabled
        ai_providers.save(provider)
    log.info("%s%s is %s, model %s", provider.name, _for(user), "on" if provider.enabled else "off", provider.model or "none")
    return get_settings(user)


@router.delete("/settings/ai/{kind}")
def remove_provider(kind: str, user=Depends(auth.current_user)):
    """Forget the key (or Ollama's address) and switch that AI off."""
    provider = ai_providers.Provider(_provider_kind(kind))
    with ai_providers.editing(user):
        ai_providers.save(provider)
    log.info("Removed %s's key or address%s", provider.name, _for(user))
    return get_settings(user)


@router.put("/settings/ai-order")
def change_order(body: ProviderOrder, user=Depends(auth.current_user)):
    with ai_providers.editing(user):
        ai_providers.set_order(body.order)
        log.info("AI order%s: %s", "" if user["is_admin"] else f" for {user['display_name']}",
                 ", ".join(ai_providers.NAMES[k] for k in ai_providers.order()))
    return get_settings(user)


@router.get("/update")
def update(now: bool = False, user=Depends(auth.admin_user)):
    """The newest Dishstash when it's later than this one, or ''. The app itself follows the server's version."""
    return updates.look(os.environ.get("DISHSTASH_VERSION", "dev"), now)


@router.get("/logs")
def logs(since: int = 0, problems: bool = False, limit: int = 500, user=Depends(auth.admin_user)):
    """The server's recent log for Settings → Logs, newest last. 'since' gives only the lines after that one."""
    lines = logbook.ring.read(since=since, problems_only=problems, limit=max(1, min(limit, 2000)))
    # "started" changes when the server restarts: its numbering begins again then
    answer = {"lines": lines, "last": lines[-1]["id"] if lines else min(since, logbook.ring.last), "started": logbook.ring.started}
    if not since:  # when the screen opens, not every few seconds while it is watched
        answer["about"] = about.facts(os.environ.get("DISHSTASH_VERSION", "dev"))
    return answer
