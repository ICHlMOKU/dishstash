"""Messages to a phone or computer whose Dishstash page is closed: a kitchen timer that is over, and what to do the
evening before a planned meal.

A browser that allowed messages gives this server an address at its maker's push service (Apple, Google, Mozilla or
Microsoft). When a timer started on the web page is over, the server sends that address a short message, encrypted so
that only that browser can read it (RFC 8291), signed with this server's own key (RFC 8292).

The Android app doesn't use this: its timers and reminders run on the phone.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import ahead, db, settings

log = logging.getLogger("dishstash.push")

# Only the browser makers' own push services: the address comes from a browser, and the server connects to it.
SERVICES = re.compile(r"(?:fcm\.googleapis\.com|(?:[\w-]+\.)*push\.apple\.com|(?:[\w-]+\.)*push\.services\.mozilla\.com|(?:[\w-]+\.)+notify\.windows\.com)")
LATE = 15 * 60  # the server was off: a timer this old isn't worth a message any more
MOST = 30  # timers one person can have running
CONTACT = "https://github.com/ICHlMOKU/dishstash"

_wake = threading.Event()


class PushProblem(Exception):
    pass


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _bytes(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _point(key) -> bytes:
    return key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _server_key() -> ec.EllipticCurvePrivateKey:
    saved = settings.get("push_key")
    if saved:
        return ec.derive_private_key(int(saved, 16), ec.SECP256R1())
    key = ec.generate_private_key(ec.SECP256R1())
    # two requests at once end up with the same key
    return ec.derive_private_key(int(settings.make("push_key", f"{key.private_numbers().private_value:064x}"), 16), ec.SECP256R1())


def public_key() -> str:
    return _b64(_point(_server_key().public_key()))


def _hkdf(salt: bytes, secret: bytes, info: bytes, length: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(secret)


def encrypt(message: bytes, p256dh: str, auth: str, *, salt: bytes | None = None, key=None) -> bytes:
    """One aes128gcm record only the browser with [p256dh] and [auth] can open."""
    theirs = _bytes(p256dh)
    key = key or ec.generate_private_key(ec.SECP256R1())
    salt = salt or os.urandom(16)
    ours = _point(key.public_key())
    shared = key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs))
    secret = _hkdf(_bytes(auth), shared, b"WebPush: info\0" + theirs + ours, 32)
    content = _hkdf(salt, secret, b"Content-Encoding: aes128gcm\0", 16)
    nonce = _hkdf(salt, secret, b"Content-Encoding: nonce\0", 12)
    return salt + (4096).to_bytes(4, "big") + bytes([len(ours)]) + ours + AESGCM(content).encrypt(nonce, message + b"\x02", None)


def _signature(endpoint: str) -> str:
    where = urlparse(endpoint)
    parts = [{"typ": "JWT", "alg": "ES256"}, {"aud": f"{where.scheme}://{where.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": CONTACT}]
    signed = ".".join(_b64(json.dumps(part, separators=(",", ":")).encode()) for part in parts)
    key = _server_key()
    r, s = decode_dss_signature(key.sign(signed.encode(), ec.ECDSA(hashes.SHA256())))
    return f"vapid t={signed}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}, k={_b64(_point(key.public_key()))}"


def check(subscription: dict) -> dict:
    """The three parts of a browser's address, or PushProblem when it isn't one."""
    endpoint = str(subscription.get("endpoint") or "")
    keys = subscription.get("keys") if isinstance(subscription.get("keys"), dict) else {}
    where = urlparse(endpoint)
    if where.scheme != "https" or where.port not in (None, 443) or where.username or len(endpoint) > 2000 or not SERVICES.fullmatch(where.hostname or ""):
        raise PushProblem("This browser's message service isn't one Dishstash knows, so it can't be sent any.")
    try:
        p256dh, auth = str(keys.get("p256dh") or ""), str(keys.get("auth") or "")
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), _bytes(p256dh))
        if len(_bytes(auth)) != 16:
            raise ValueError
    except (ValueError, TypeError) as exc:
        raise PushProblem("This browser's message address couldn't be read.") from exc
    return {"endpoint": endpoint, "p256dh": p256dh, "auth": auth}


def send(subscription: dict, message: dict, client: httpx.Client | None = None) -> bool:
    """True when the push service took it. Its answer never holds anything of the person's."""
    body = encrypt(json.dumps(message, ensure_ascii=False).encode(), subscription["p256dh"], subscription["auth"])
    headers = {"Authorization": _signature(subscription["endpoint"]), "Content-Encoding": "aes128gcm",
               "Content-Type": "application/octet-stream", "TTL": "600", "Urgency": "high"}
    host = urlparse(subscription["endpoint"]).hostname
    try:
        with client or httpx.Client(timeout=15, follow_redirects=False) as opened:
            answer = opened.post(subscription["endpoint"], content=body, headers=headers)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        log.warning("A message couldn't be sent through %s: %s", host, exc.__class__.__name__)
        return False
    if answer.status_code in (404, 410):
        log.info("A browser no longer takes messages (%s): what it was waiting for was removed", host)
        db.execute("DELETE FROM push_timers WHERE endpoint = ?", (subscription["endpoint"],))
        db.execute("DELETE FROM push_evenings WHERE endpoint = ?", (subscription["endpoint"],))
        return False
    if answer.status_code >= 300:
        log.warning("A message was refused by %s: %s %s", host, answer.status_code, answer.text[:160])
        return False
    return True


def add_timer(user_id: int, key: str, label: str, seconds: float, place: str, subscription: dict) -> None:
    found = check(subscription)
    if db.one("SELECT COUNT(*) AS n FROM push_timers WHERE user_id = ?", (user_id,))["n"] >= MOST:
        raise PushProblem("That's a lot of timers. Stop one first.")
    db.execute("INSERT OR REPLACE INTO push_timers (user_id, key, label, place, ends, endpoint, p256dh, auth) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (user_id, key, label, place, time.time() + seconds, found["endpoint"], found["p256dh"], found["auth"]))
    _wake.set()


def stop_timer(user_id: int, key: str) -> None:
    db.execute("DELETE FROM push_timers WHERE user_id = ? AND key = ?", (user_id, key))


def ring_due(now: float | None = None) -> int:
    """Sends the messages of the timers that are over. How many were sent."""
    now = now or time.time()
    sent = 0
    for row in db.all_rows("SELECT * FROM push_timers WHERE ends <= ? ORDER BY ends", (now,)):
        db.execute("DELETE FROM push_timers WHERE user_id = ? AND key = ?", (row["user_id"], row["key"]))
        if now - row["ends"] > LATE:
            continue
        if send(dict(row), {"title": "Your timer is done", "body": row["label"], "tag": f"timer-{row['key']}", "url": row["place"]}):
            sent += 1
            log.info("Told a browser its timer is done, %.0f s after it ended", max(0, time.time() - row["ends"]))
    return sent


# --- the evening before ----------------------------------------------------------------------------------------------

EVENING_LATE = 3 * 60  # minutes: the server was off or the meal was planned late, but there's still time to soak the beans
AGAIN = 10 * 60  # seconds until a reminder the push service didn't take is tried again

_tried: dict[str, float] = {}


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError) as exc:  # not found, or no name at all
        raise PushProblem("This device's time zone isn't one the server knows.") from exc


def set_evening(user_id: int, at: str, zone: str, subscription: dict) -> None:
    """This browser is told at [at] ("19:00", its own time) when something has to be done for tomorrow's meals."""
    found = check(subscription)
    _zone(zone)
    db.execute("INSERT INTO push_evenings (endpoint, user_id, p256dh, auth, at, zone, sent) VALUES (?, ?, ?, ?, ?, ?, '') ON CONFLICT(endpoint) DO UPDATE SET "
               "user_id = excluded.user_id, p256dh = excluded.p256dh, auth = excluded.auth, at = excluded.at, zone = excluded.zone",
               (found["endpoint"], user_id, found["p256dh"], found["auth"], at, zone))


def stop_evening(user_id: int, endpoint: str) -> None:
    db.execute("DELETE FROM push_evenings WHERE user_id = ? AND endpoint = ?", (user_id, endpoint))


def evening_of(user_id: int, endpoint: str) -> str | None:
    row = db.one("SELECT at FROM push_evenings WHERE user_id = ? AND endpoint = ?", (user_id, endpoint))
    return row["at"] if row else None


def remind_due(now: datetime | None = None) -> int:
    """Sends the reminders whose time has come, each at most once a day. How many were sent."""
    now = now or datetime.now(timezone.utc)
    sent = 0
    for row in db.all_rows("SELECT * FROM push_evenings"):
        try:
            there = now.astimezone(_zone(row["zone"]))
        except PushProblem:
            continue
        hour, minute = map(int, row["at"].split(":"))
        late = there.hour * 60 + there.minute - hour * 60 - minute
        today = there.date()
        if not 0 <= late <= EVENING_LATE or row["sent"] == today.isoformat():
            continue
        if now.timestamp() - _tried.get(row["endpoint"], 0) < AGAIN:
            continue
        tonight = [e for e in ahead.evenings(row["user_id"], today, 1) if e["day"] == today.isoformat()]
        if not tonight:  # nothing yet: a meal planned a little later tonight is still told about
            continue
        _tried[row["endpoint"]] = now.timestamp()
        if send(dict(row), {"title": tonight[0]["title"], "body": tonight[0]["body"], "tag": f"evening-{today}", "url": "/plan"}):
            db.execute("UPDATE push_evenings SET sent = ? WHERE endpoint = ?", (today.isoformat(), row["endpoint"]))
            _tried.pop(row["endpoint"], None)
            sent += 1
            log.info("Reminded a browser of what tomorrow's meals need")
    return sent


def _evenings() -> None:
    while True:
        try:
            db.belonging(remind_due)()
        except Exception:
            log.exception("Looking for what tomorrow's meals need failed")
        time.sleep(60 - time.time() % 60)


def _run() -> None:
    while True:
        try:
            db.belonging(ring_due)()
            coming = db.one("SELECT MIN(ends) AS at FROM push_timers")["at"]
        except db.Restored:
            coming = time.time() + 1  # a backup is being put back, with timers of its own
        except Exception:
            log.exception("Looking for timers that are done failed")
            coming = time.time() + 30
        _wake.wait(None if coming is None else max(0.2, coming - time.time()))
        # Cleared before the next look, never after it: a timer is saved first and wakes this second, so one that comes
        # while looking leaves the wait set, and one that comes just now is found by the look that follows.
        _wake.clear()


db.on_replaced(_wake.set)


def start() -> None:
    threading.Thread(target=_run, daemon=True, name="push-timers").start()
    threading.Thread(target=_evenings, daemon=True, name="evening-reminders").start()
