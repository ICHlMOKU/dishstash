"""What is said in a video, written down by an AI instead of by this server: the admin's choice in Smart import.

The server's own listening (faster-whisper, importers/social.py) is free and private, and works the processor hard for
every video. Google Gemini has a model made for this, which gives the time of every word; subtitles and "See it" need those.
ChatGPT's (gpt-transcribe) tells no times. When Gemini can't be asked or doesn't answer, the server listens itself.
"""

from __future__ import annotations

import base64
import io
import logging
import re
import subprocess
import threading
import time
import wave
from collections import Counter
from dataclasses import replace
from pathlib import Path

from . import ai_providers, settings
from .ai_providers import AIUnavailable

log = logging.getLogger("dishstash.listening")

MODEL = "gemini-transcribe-1"
SECONDS = 240.0
PAUSE, LONGEST, WIDEST = 0.8, 7.0, 90  # a line ends at a pause of this many seconds, and is never longer than this (seconds, letters)
_last = threading.local()


def with_ai() -> bool:
    return settings.get("listener") == "ai"


def _gemini() -> ai_providers.Provider | None:
    """Google Gemini, when whoever the work is for has it switched on."""
    return next((replace(p, model=MODEL) for p in ai_providers.active() if p.kind == "gemini"), None)


def ready() -> bool:
    return _gemini() is not None


def ai_listened() -> bool:
    """Whether an AI, and not the server, listened to the last video on this thread."""
    return getattr(_last, "ai", False)


def begin() -> None:
    _last.ai = False


def _sound_of(media: Path) -> bytes:
    """Only the sound, small: half an hour is some 5 MB."""
    done = subprocess.run(["ffmpeg", "-loglevel", "error", "-protocol_whitelist", "file,pipe", "-i", str(media), "-vn", "-ac", "1", "-ar", "16000",
                           "-c:a", "libopus", "-b:a", "24k", "-f", "ogg", "pipe:1"], capture_output=True, timeout=300)
    if done.returncode or not done.stdout:
        raise AIUnavailable(f"the sound couldn't be taken out of the video ({done.stderr.decode(errors='replace').strip()[:200] or 'there is none'})")
    return done.stdout


def _ask(provider: ai_providers.Provider, sound: bytes, kind: str, timeout: float) -> dict:
    data = ai_providers._send(
        provider, "POST", f"{ai_providers.GEMINI_URL}/interactions", timeout, headers={"x-goog-api-key": provider.key},
        json={
            "model": MODEL,
            "store": False,
            "input": [{"type": "audio", "mime_type": kind, "data": base64.b64encode(sound).decode()}],
            "generation_config": {"transcription_config": {"mode": {"type": "verbatim", "timestamp_granularities": ["word"]}}},
        },
    )
    usage = data.get("usage") or {}
    ai_providers._tokens(usage.get("total_input_tokens"), usage.get("total_output_tokens"), usage.get("total_thought_tokens"))
    return data


def _offset(value) -> float | None:
    """"12.340s" → 12.34"""
    try:
        return float(str(value).strip().removesuffix("s"))
    except ValueError:
        return None


def read(data: dict) -> tuple[str, list[tuple[float, float, str]], str]:
    """Out of the answer: the whole text, each word with its times, and the language."""
    texts, words, languages = [], [], Counter()
    for step in data.get("steps") or []:
        if not isinstance(step, dict) or step.get("type") not in (None, "model_output"):
            continue
        for part in step.get("content") or []:
            if not isinstance(part, dict) or not isinstance(part.get("text"), str):
                continue
            texts.append(part["text"])
            for note in part.get("annotations") or []:
                if not isinstance(note, dict) or note.get("type") != "word_info":
                    continue
                start, end, word = _offset(note.get("start_offset")), _offset(note.get("end_offset")), str(note.get("text") or "").strip()
                if start is None or not word:
                    continue
                words.append((start, max(start, end if end is not None else start), word))
                if note.get("language_code"):
                    languages[str(note["language_code"]).split("-")[0].lower()] += 1
    return " ".join(text.strip() for text in texts if text.strip()), words, languages.most_common(1)[0][0] if languages else ""


def lines_of(text: str, words: list[tuple[float, float, str]]) -> list[tuple[float, float, str]]:
    """The words as lines, as the server's own listening gives them: one for each sentence or breath. They are cut out of
    [text], which has the spaces and full stops right in every language."""
    places, at = [], 0
    for _, _, word in words:
        found = text.find(word, at)
        if found < 0 or found - at > 200:  # not written the same way there: then the words themselves, one after the other
            places = None
            break
        places.append(found)
        at = found + len(word)
    lines, first = [], 0
    for i, (start, end, word) in enumerate(words):
        last = i == len(words) - 1
        if not last:
            following = words[i + 1]
            between = text[places[i] + len(word):places[i + 1]] if places else ""
            stops = bool(re.search(r"[.!?…؟。！？]\s*$", word + between))
            letters = (places[i + 1] - places[first]) if places else sum(len(w) + 1 for _, _, w in words[first:i + 2])
            if not (stops or following[0] - end >= PAUSE or following[1] - words[first][0] > LONGEST or letters > WIDEST):
                continue
        said = text[places[first]:len(text) if last else places[i + 1]] if places else " ".join(w for _, _, w in words[first:i + 1])
        lines.append((words[first][0], max(end, words[first][0]), " ".join(said.split())))
        first = i + 1
    return [line for line in lines if line[2]]


def hear(media: Path) -> tuple[list[tuple[float, float, str]], str]:
    """What is said in the video, as (from, to, words), and in which language."""
    provider = _gemini()
    if provider is None:
        raise AIUnavailable("Google Gemini isn't switched on")
    ai_providers.start_counting()
    started, answered = time.monotonic(), False
    try:
        data = _ask(provider, _sound_of(media), "audio/ogg", SECONDS)
        text, words, language = read(data)
        if text and not words:
            raise AIUnavailable("Google Gemini gave no times for the words")
        answered = True
    except subprocess.SubprocessError as exc:
        raise AIUnavailable(f"the sound couldn't be taken out of the video ({exc.__class__.__name__})") from exc
    finally:
        ai_providers.count_answer(provider, MODEL, answered=answered)
    _last.ai = True
    log.info("Google Gemini listened in %.1f s: %s words, %s", time.monotonic() - started, len(words), getattr(ai_providers._used, "text", "") or "tokens not told")
    return lines_of(text, words), language


def check() -> None:
    """Before it's switched on: a second of silence, to see that this key may use the model. Raises AIUnavailable."""
    provider = _gemini()
    if provider is None:
        raise AIUnavailable("Listening with AI is done by Google Gemini. Set it up and switch it on above first.")
    sound = io.BytesIO()
    with wave.open(sound, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(16000)
        file.writeframes(bytes(32000))
    try:
        _ask(provider, sound.getvalue(), "audio/wav", 60.0)
    except AIUnavailable as exc:
        if "(400)" not in str(exc) or isinstance(exc, ai_providers.ModelGone):
            raise
        log.info("Gemini's listening answers, though not about silence: %s", exc)  # the key and the model are right
