"""Timers that ring with the page closed: the message only the browser can read, and only to the browser makers."""

import base64
import json
import time

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app import db, push

# the worked example in RFC 8291, section 5
PLAIN = b"When I grow up, I want to be a watermelon"
THEIRS = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
OURS_PRIVATE = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
SALT = "DGv6ra1nlYgDCS1FRnbzlw"
SENT = ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4M"
        "qgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")
APPLE = {"endpoint": "https://web.push.apple.com/QOabc123", "keys": {"p256dh": THEIRS, "auth": AUTH}}


def test_the_message_is_encrypted_like_the_standard_says():
    key = ec.derive_private_key(int.from_bytes(push._bytes(OURS_PRIVATE), "big"), ec.SECP256R1())
    assert push._b64(push.encrypt(PLAIN, THEIRS, AUTH, salt=push._bytes(SALT), key=key)) == SENT


@pytest.mark.parametrize("endpoint", ["http://web.push.apple.com/x", "https://192.168.86.1/x", "https://push.apple.com.evil.example/x", "https://localhost/x",
                                      "https://evilpush.apple.com.example/x", "https://web.push.apple.com:8443/x", "https://me@web.push.apple.com/x", "", "file:///etc/passwd"])
def test_only_the_browser_makers_are_written_to(endpoint):
    with pytest.raises(push.PushProblem):
        push.check({**APPLE, "endpoint": endpoint})


def test_the_four_browser_makers_are():
    for host in ("web.push.apple.com", "fcm.googleapis.com", "updates.push.services.mozilla.com", "wns2-par02p.notify.windows.com"):
        assert push.check({**APPLE, "endpoint": f"https://{host}/abc"})


@pytest.fixture(scope="module")
def signed_in(app_module):
    from fastapi.testclient import TestClient

    from app import auth

    row = db.one("SELECT id FROM users WHERE username = 'pushy'")
    user_id = row["id"] if row else auth.create_user("pushy", "long-enough", "Pushy")
    client = TestClient(app_module.app)
    client.headers["Authorization"] = f"Bearer {auth.create_session(user_id)}"
    return client


def test_a_timer_is_sent_when_its_over_and_only_once(signed_in, monkeypatch):
    sent = []

    def answer(request):
        sent.append(request)
        return httpx.Response(201)

    real = httpx.Client
    monkeypatch.setattr(push.httpx, "Client", lambda **_: real(transport=httpx.MockTransport(answer)))
    monkeypatch.setattr(push._wake, "set", lambda: None)  # this test rings it by hand
    body = {"key": "t1", "label": "Step 4, Skewers", "seconds": 300, "place": "/recipes/9/cook", "subscription": APPLE}
    assert signed_in.post("/api/push/timers", json=body).status_code == 200
    assert signed_in.post("/api/push/timers", json={**body, "key": "t2"}).status_code == 200
    assert signed_in.delete("/api/push/timers/t2").status_code == 200
    assert push.ring_due(time.time() + 100) == 0
    assert push.ring_due(time.time() + 301) == 1
    assert push.ring_due(time.time() + 302) == 0
    request = sent[0]
    assert str(request.url) == APPLE["endpoint"] and request.headers["content-encoding"] == "aes128gcm"
    token = request.headers["authorization"].split("t=")[1].split(",")[0]
    claims = json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))
    assert claims["aud"] == "https://web.push.apple.com" and claims["exp"] > time.time()
    assert b"Skewers" not in request.content  # the push service can't read it


def test_what_isnt_a_timer(signed_in):
    body = {"key": "t1", "label": "x", "seconds": 300, "place": "/", "subscription": APPLE}
    for change in ({"seconds": 0}, {"seconds": 1e6}, {"place": "https://evil.example"}, {"place": "//evil.example"}, {"key": "a/b"}, {"label": "x" * 400}):
        assert signed_in.post("/api/push/timers", json={**body, **change}).status_code == 422, change
    assert signed_in.post("/api/push/timers", json={**body, "subscription": {"endpoint": "https://10.0.0.1/"}}).status_code == 400
    assert httpx  # signed out: nothing
    signed_in.headers, kept = {}, signed_in.headers
    assert signed_in.post("/api/push/timers", json=body).status_code == 401
    signed_in.headers = kept


def test_a_sign_in_from_a_cookies_file_keeps_only_that_site(signed_in):
    from app import logins

    text = ("# Netscape HTTP Cookie File\n#HttpOnly_.instagram.com\tTRUE\t/\tTRUE\t1893456000\tsessionid\tabc123\n"
            ".instagram.com\tTRUE\t/\tTRUE\t1893456000\tcsrftoken\tzz\n.mybank.example\tTRUE\t/\tTRUE\t1893456000\tsession\tsecret\n"
            "notinstagram.com\tTRUE\t/\tTRUE\t1893456000\tsessionid\tother\n")
    answer = signed_in.post("/api/settings/login/instagram/file", files={"file": ("cookies.txt", text)})
    assert answer.status_code == 200 and answer.json()["instagram_login"] is True
    user = db.one("SELECT id FROM users WHERE username = 'pushy'")["id"]
    kept = logins.path_for(user, "instagram").read_text()
    assert "abc123" in kept and "zz" in kept and "secret" not in kept and "other" not in kept
    assert signed_in.post("/api/settings/login/tiktok/file", files={"file": ("cookies.txt", text)}).status_code == 400
    signed_in.delete("/api/settings/login/instagram")


def test_a_backup_holds_neither_the_key_nor_anyones_message_address(signed_in):
    import sqlite3

    from app import backup

    push.public_key()
    signed_in.post("/api/push/timers", json={"key": "t9", "label": "x", "seconds": 3000, "place": "/", "subscription": APPLE})
    copy = sqlite3.connect(backup.make_backup("manual"))
    assert not copy.execute("SELECT 1 FROM settings WHERE key = 'push_key'").fetchone()
    assert not copy.execute("SELECT 1 FROM push_timers").fetchone()
    signed_in.delete("/api/push/timers/t9")
