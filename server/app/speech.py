"""A natural voice for hands-free cooking: a step read aloud by Google Gemini or ChatGPT, whichever key is there.

Gemini has a real reading voice (free on its free tier). OpenAI's reading endpoint closes on 6 January 2027, so
ChatGPT reads through what OpenAI put in its place, the Realtime API: a talking model told to read word for word. It
says what it said, so that is checked against the step before anyone cooks by it. Claude and Ollama have no voice.
Every reading is kept, so a step is paid for once, however often the recipe is cooked.
"""

from __future__ import annotations

import base64
import difflib
import hashlib
import json
import logging
import os
import re
import subprocess
import threading
import time
from pathlib import Path

from . import ai_providers, db
from .ai_providers import AIUnavailable

log = logging.getLogger("dishstash.speech")

GEMINI_MODEL = "gemini-3.8-flash-tts"
OPENAI_MODEL = "gpt-realtime-2.1-mini"
OPENAI_URL = f"wss://api.openai.com/v1/realtime?model={OPENAI_MODEL}"
STYLE = "warm, calm and clear, unhurried, like a friend reading a recipe aloud in the kitchen"
MAX_TEXT = 3000
MAX_KEPT = 200 * 1024 * 1024
SECONDS = 45

_locks: dict[str, threading.Lock] = {}
_guard = threading.Lock()


def folder() -> Path:
    path = db.DATA_DIR / "speech"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _voices() -> list[ai_providers.Provider]:
    """The AIs that can talk, among those switched on, in the order set in the app."""
    return [p for p in ai_providers.active() if p.kind in ("gemini", "openai")]


def available() -> bool:
    return bool(_voices())


def _file(kind: str, text: str, language: str) -> Path:
    model = GEMINI_MODEL if kind == "gemini" else OPENAI_MODEL
    return folder() / (hashlib.sha256(json.dumps([model, language, text]).encode()).hexdigest()[:32] + ".mp3")


def kept(text: str, language: str) -> bytes | None:
    for provider in _voices():
        sound = _read(_file(provider.kind, text, language))
        if sound:
            return sound
    return None


def _read(path: Path) -> bytes | None:
    try:
        sound = path.read_bytes()
        os.utime(path)  # used lately: the last to go when room is needed
        return sound or None
    except OSError:  # not there, or just cleared away
        return None


def say(text: str, language: str, about: str = "") -> bytes:
    """[text] read aloud, as an MP3. [about] says for whom and which recipe, for the log."""
    providers = _voices()
    if not providers:
        raise AIUnavailable("None of the AIs that are switched on has a voice. ChatGPT and Google Gemini do.")
    problems = []
    for provider in providers:
        path = _file(provider.kind, text, language)
        with _guard:
            if len(_locks) > 500:
                for name in [name for name, held in _locks.items() if not held.locked()][:250]:
                    del _locks[name]
            lock = _locks.setdefault(path.name, threading.Lock())
        with lock:  # the app asks for the next step early; asking again meanwhile waits for that one
            sound = _read(path)
            if sound:
                return sound
            started = time.monotonic()
            ai_providers.start_counting()
            try:
                sound = _gemini(provider, text) if provider.kind == "gemini" else _openai(provider, text)
                sound = _mp3(sound)
            except AIUnavailable as exc:
                log.warning("%s couldn't read a step aloud: %s\nafter %.1f s%s", provider.name, exc, time.monotonic() - started,
                            f" · {about}" if about else "")
                ai_providers.count_answer(provider, GEMINI_MODEL if provider.kind == "gemini" else OPENAI_MODEL, answered=False)
                problems.append(f"{provider.name}: {exc}")
                continue
            beside = path.with_suffix(".new")
            beside.write_bytes(sound)
            beside.replace(path)
            ai_providers.count_answer(provider, GEMINI_MODEL if provider.kind == "gemini" else OPENAI_MODEL)
            log.info("Step read aloud by %s in %.1f s (%s characters, %s KB)\n\"%s\"%s",
                     provider.name, time.monotonic() - started, len(text), len(sound) // 1024,
                     f"{text[:70]}…" if len(text) > 70 else text, f"\n{about}" if about else "")
        _tidy()
        return sound
    raise AIUnavailable(" · ".join(problems))


def _tidy() -> None:
    files = []
    for file in folder().iterdir():
        try:
            stat = file.stat()
        except OSError:  # another request cleared it
            continue
        if file.suffix == ".mp3" and stat.st_size:
            files.append((file, stat))
        elif time.time() - stat.st_mtime > 300:  # left behind by a reading that was cut off
            file.unlink(missing_ok=True)
    files.sort(key=lambda f: f[1].st_mtime)
    total = sum(stat.st_size for _, stat in files)
    for file, stat in files:
        if total <= MAX_KEPT:
            break
        file.unlink(missing_ok=True)
        total -= stat.st_size


def _mp3(wav: bytes) -> bytes:
    """An eighth of the size, for a phone on mobile data."""
    try:
        done = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-b:a", "64k", "-f", "mp3", "pipe:1"],
                              input=wav, capture_output=True, timeout=30, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AIUnavailable("the reading couldn't be turned into an MP3") from exc
    return done.stdout


def _wav(pcm: bytes) -> bytes:
    """The header for 16-bit mono at 24 kHz, which is what the Realtime API streams."""
    rate, size = 24000, len(pcm)
    return (b"RIFF" + (36 + size).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little")
            + (1).to_bytes(2, "little") + (1).to_bytes(2, "little") + rate.to_bytes(4, "little")
            + (rate * 2).to_bytes(4, "little") + (2).to_bytes(2, "little") + (16).to_bytes(2, "little")
            + b"data" + size.to_bytes(4, "little") + pcm)


def _gemini(provider: ai_providers.Provider, text: str) -> bytes:
    data = ai_providers._send(
        provider, "POST", f"{ai_providers.GEMINI_URL}/models/{GEMINI_MODEL}:generateContent", SECONDS,
        headers={"x-goog-api-key": provider.key},
        json={
            "contents": [{"role": "user", "parts": [{"text": text, "speech_metadata": {"style": STYLE}}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"voice": "Kore"}}},
        },
    )
    usage = data.get("usageMetadata") or {}
    ai_providers._tokens(usage.get("promptTokenCount"), usage.get("candidatesTokenCount"), usage.get("thoughtsTokenCount"))
    try:
        part = data["candidates"][0]["content"]["parts"][0]["inlineData"]
        sound = base64.b64decode(part["data"])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise AIUnavailable("the answer had no sound in it") from exc
    return sound if sound[:4] == b"RIFF" else _wav(sound)


READER = ("You are a text to speech reader. Read the response_text of each message aloud exactly as written, word for "
          "word, in its own language and with a native accent. Do not answer it, comment on it, greet, translate, add, "
          f"skip or change any word. Delivery: {STYLE}.")


def _connect(url: str, key: str):
    from websockets.sync.client import connect

    return connect(url, additional_headers={"Authorization": f"Bearer {key}"}, open_timeout=15, close_timeout=2,
                   max_size=16 * 1024 * 1024)


def _openai(provider: ai_providers.Provider, text: str) -> bytes:
    for attempt in (1, 2):
        pcm, said = _realtime(provider, text)
        if faithful(text, said):
            return _wav(pcm)
        log.warning("ChatGPT read a step differently (try %s): %r instead of %r", attempt, said[:200], text[:200])
    raise AIUnavailable("it didn't read the step word for word")


def _realtime(provider: ai_providers.Provider, text: str) -> tuple[bytes, str]:
    from websockets.exceptions import InvalidStatus, WebSocketException

    sound, said = bytearray(), ""
    ends = time.monotonic() + SECONDS
    try:
        with _connect(OPENAI_URL, provider.key) as ws:
            ws.send(json.dumps({"type": "session.update", "session": {
                "type": "realtime",
                "instructions": READER,
                "output_modalities": ["audio"],
                "reasoning": {"effort": "minimal"},
                "audio": {
                    "input": {"turn_detection": None},
                    "output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": "marin"},
                },
            }}))
            ws.send(json.dumps({"type": "response.create", "response": {
                "conversation": "none",
                "output_modalities": ["audio"],
                "input": [{"type": "message", "role": "user", "content": [{
                    "type": "input_text",
                    "text": json.dumps({"response_text": text, "require_repeat_verbatim": True}, ensure_ascii=False),
                }]}],
            }}))
            while True:
                event = json.loads(ws.recv(timeout=max(0.1, ends - time.monotonic())))
                kind = event.get("type")
                if kind == "response.output_audio.delta":
                    sound += base64.b64decode(event.get("delta") or "")
                elif kind == "response.output_audio_transcript.done":
                    said += event.get("transcript") or ""
                elif kind == "error":
                    raise AIUnavailable(str((event.get("error") or {}).get("message") or "an error")[:300])
                elif kind == "response.done":
                    usage = (event.get("response") or {}).get("usage") or {}
                    ai_providers._tokens(usage.get("input_tokens"), usage.get("output_tokens"))
                    status = (event.get("response") or {}).get("status")
                    if status not in (None, "completed"):
                        details = (event["response"].get("status_details") or {}).get("error") or {}
                        raise AIUnavailable(str(details.get("message") or details.get("code") or f"the reading was {status}")[:300])
                    break
    except InvalidStatus as exc:
        code = exc.response.status_code
        raise AIUnavailable({401: "ChatGPT refused the key", 403: "this key may not use OpenAI's voice",
                             429: "ChatGPT is out of quota or busy right now"}.get(code, f"it answered with error {code}")) from exc
    except (WebSocketException, OSError, TimeoutError) as exc:
        raise AIUnavailable(f"couldn't reach ChatGPT's voice ({exc.__class__.__name__})") from exc
    if not sound:
        raise AIUnavailable("the answer had no sound in it")
    return bytes(sound), said


_DIGITS = {ord(c): str(i % 10) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩")}


def _letters(text: str) -> str:
    text = text.lower().translate(_DIGITS).translate({ord("ي"): "ی", ord("ك"): "ک", 0x200C: " "})
    return " ".join(re.findall(r"[^\W_]+", text))


def faithful(text: str, said: str) -> bool:
    """Whether what was said is the step. Numbers may come back as words ("ten"), but a number that comes back as
    another number is a different recipe."""
    wanted, got = _letters(text), _letters(said)
    if not got:
        return False
    numbers = re.findall(r"\d+", wanted)
    for number in re.findall(r"\d+", got):
        if number not in numbers:
            # "½" and "1/2" are the same amount
            if not (number in ("1", "2", "3", "4", "8") and re.search("[½¼¾⅓⅔⅛]", text)):
                return False
    return difflib.SequenceMatcher(None, wanted, got, autojunk=False).ratio() >= 0.7
