"""The AIs smart import can use: Ollama on your own server, Google Gemini, Claude and ChatGPT.

Each one has its own switch in the app. When several are on they are asked in the order set in the app, and when
one fails (offline, a refused key, out of free quota) the next one is asked, so an import never stops at one AI.
API keys stay on the server: the app only ever sees their last four characters.

Whose AIs: the admin's (the server's own) by default. A person can instead use their own keys, kept apart from
the admin's, and the admin can turn the server's AIs off for any one person (People). What is in force for the work at hand is set with
editing() (Settings → Smart import) or acting_for() (an import, nutrition, Make it cheaper).
"""

from __future__ import annotations

import base64
import contextvars
import copy
import json
import logging
import re
import socket
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlparse

import httpx

from . import cancel, db, net, settings

log = logging.getLogger("dishstash.ai")


class AIUnavailable(Exception):
    pass


class NoAnswer(AIUnavailable):
    """The AI was silent or down for a moment: the same question can be answered when it's asked again."""


class ModelGone(AIUnavailable):
    """The AI company has shut this model down, or this key may not use it any more."""


KINDS = ("ollama", "gemini", "claude", "openai")
NAMES = {"ollama": "Ollama", "gemini": "Google Gemini", "claude": "Claude", "openai": "ChatGPT"}
CLOUD = ("gemini", "claude", "openai")

# A whole recipe as JSON is well under this many tokens. Without a limit, a small model that starts repeating
# itself keeps writing until the request times out (seen 2026-12-17: 9,379 tokens and a 4-minute wait).
MAX_ANSWER_TOKENS = 4096
# Cloud models may think before answering, and that thinking counts against the limit, so they get more room.
CLOUD_ANSWER_TOKENS = 16000

OPENAI_URL = "https://api.openai.com/v1"
CLAUDE_URL = "https://api.anthropic.com/v1"
CLAUDE_VERSION = "2026-10-21"  # the version in Anthropic's structured-output example (read 2026-12-18)
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"


@dataclass
class Provider:
    kind: str
    enabled: bool = False
    url: str = ""
    key: str = ""
    model: str = ""
    models: list[str] = field(default_factory=list)
    owner: int | None = None  # whose keys: None for the server's, a person's id for their own

    @property
    def name(self) -> str:
        return NAMES[self.kind]

    @property
    def ready(self) -> bool:
        """Set up enough to be asked: an address and a model for Ollama, a key and a model for the others."""
        if self.kind == "ollama":
            return bool(self.url and self.model)
        return bool(self.key and self.model)


# --- whose AIs ------------------------------------------------------------------------------------------------

# None: the server's AIs, set up by the admin. A person's id: that person's own keys.
_scope: contextvars.ContextVar[int | None] = contextvars.ContextVar("ai_scope", default=None)
# True while working for someone the admin doesn't let use the server's AIs.
_blocked: contextvars.ContextVar[bool] = contextvars.ContextVar("ai_blocked", default=False)
# Who the work is done for, whoever's AI does it: their answers are counted. None: nobody's, such as a key being tested.
_for: contextvars.ContextVar[int | None] = contextvars.ContextVar("ai_for", default=None)


def _get(key: str) -> str:
    owner = _scope.get()
    if owner is None:
        return settings.get(key)
    row = db.one("SELECT value FROM user_settings WHERE user_id = ? AND key = ?", (owner, key))
    return row["value"] if row is not None else ""


def _put(key: str, value: str) -> None:
    owner = _scope.get()
    if owner is None:
        settings.put(key, value)
        return
    db.execute(
        "INSERT INTO user_settings (user_id, key, value) VALUES (?, ?, ?) "
        "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value",
        (owner, key, value),
    )


def allowed(user_id: int) -> bool:
    """Whether the admin lets this person use the server's AIs (the switch in People; on unless turned off)."""
    row = db.one("SELECT is_admin, ai_allowed FROM users WHERE id = ?", (user_id,))
    return row is None or bool(row["is_admin"]) or bool(row["ai_allowed"])


def source_of(user_id: int) -> str:
    """'own' when this person uses their own keys, otherwise 'server'. The admin's own are the server's."""
    row = db.one("SELECT is_admin, ai_source FROM users WHERE id = ?", (user_id,))
    if row is None or row["is_admin"]:
        return "server"
    return "own" if row["ai_source"] == "own" else "server"


def set_source(user_id: int, source: str) -> None:
    db.execute("UPDATE users SET ai_source = ? WHERE id = ?", ("own" if source == "own" else "server", user_id))


@contextmanager
def _use(scope: int | None, blocked: bool, person: int | None = None):
    for_token = _for.set(person)
    scope_token = _scope.set(scope)
    blocked_token = _blocked.set(blocked)
    try:
        yield
    finally:
        _scope.reset(scope_token)
        _blocked.reset(blocked_token)
        _for.reset(for_token)


def editing(user: dict):
    """Settings → Smart import: the admin sets up the server's AIs, anyone else their own."""
    return _use(None if user["is_admin"] else user["id"], False)


def _person(user_id: int) -> tuple[str, str, bool]:
    """Who it is, whose AIs they use and whether they may use the server's, all read at one moment."""
    row = db.one("SELECT uid, is_admin, ai_source, ai_allowed FROM users WHERE id = ?", (user_id,))
    if row is None:
        return "", "server", True
    own = not row["is_admin"] and row["ai_source"] == "own"
    return row["uid"], "own" if own else "server", bool(row["is_admin"] or row["ai_allowed"])


def asked_by(user_id: int) -> tuple[str, str]:
    """Who asks, and with whose AI. What is decided by it (who may see the answer) and the work itself both go by this one
    reading: hand it to acting_for() when the work begins."""
    return _person(user_id)[:2]


def acting_for(user_id: int | None, asked: tuple[str, str] | None = None):
    """While working for this person: their own AIs, the server's, or none when the admin turned it off for them. It stays
    the same for all of the work, whatever is switched meanwhile; own_keys() says which it is. With [asked], work is refused
    when that isn't who and what it was asked with."""
    if user_id is None:
        return _use(None, False)
    uid, source, may = _person(user_id)
    if asked is not None and (uid, source) != asked:
        raise AIUnavailable("The AI settings were changed meanwhile. Try again.")
    return _use(user_id, False, user_id) if source == "own" else _use(None, not may, user_id)


def blocked() -> bool:
    return _blocked.get()


def own_keys() -> bool:
    return _scope.get() is not None


def server_ready() -> bool:
    """The server's own AIs are set up, whoever is asking."""
    with _use(None, False):
        return bool(active())


def missing_message() -> str:
    """Why there is no AI for the work at hand, in the words of the one it is done for."""
    if _blocked.get():
        return "The admin has turned off their AI for you. Add your own in Settings → Smart import."
    if _scope.get() is not None:
        return "Add your own AI in Settings → Smart import, or switch to the server's AI there."
    return "Smart import isn't set up. Turn on an AI in Settings → Smart import."


def _whose() -> str:
    owner = _scope.get()
    if owner is None:
        return ""
    row = db.one("SELECT display_name FROM users WHERE id = ?", (owner,))
    return f", {row['display_name'] if row else 'a person'}'s own key"


def _check_public(url: str) -> None:
    """A person's own Ollama has to be on the internet. The server never calls addresses on its own network
    for someone else, or anyone could use it to look around the admin's home network."""
    host = urlparse(url).hostname or ""
    if not host or urlparse(url).scheme not in ("http", "https"):
        raise AIUnavailable("Type your Ollama address first.")
    try:
        found = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except OSError as exc:
        raise AIUnavailable(f"Couldn't find {host}. Check the address.") from exc
    for address in found:
        if not net.public_ip(address):
            raise AIUnavailable(
                f"{host} is a private or home-network address. Your own Ollama has to be reachable from the "
                "internet, for example through a Cloudflare tunnel."
            )


# --- what is saved -------------------------------------------------------------------------------------------

def _json_list(raw: str) -> list:
    try:
        value = json.loads(raw) if raw else []
    except ValueError:
        return []
    return value if isinstance(value, list) else []


def order() -> list[str]:
    saved = [kind for kind in _json_list(_get("ai_order")) if kind in KINDS]
    return list(dict.fromkeys(saved + list(KINDS)))


def set_order(kinds: list[str]) -> None:
    wanted = [kind for kind in kinds if kind in KINDS]
    _put("ai_order", json.dumps(list(dict.fromkeys(wanted + list(KINDS)))))


def load(kind: str) -> Provider:
    if kind == "ollama":
        # Ollama keeps the settings it always had, so the container's OLLAMA_URL / OLLAMA_MODEL still work.
        return Provider(
            kind,
            enabled=_get("ai_ollama_enabled") != "false",
            url=_get("ollama_url").strip(),
            model=_get("ollama_model").strip(),
            models=_json_list(_get("ai_ollama_models")),
            owner=_scope.get(),
        )
    return Provider(
        kind,
        enabled=_get(f"ai_{kind}_enabled") == "true",
        key=_get(f"ai_{kind}_key").strip(),
        model=_get(f"ai_{kind}_model").strip(),
        models=_json_list(_get(f"ai_{kind}_models")),
        owner=_scope.get(),
    )


def save(provider: Provider) -> None:
    if provider.kind == "ollama":
        _put("ollama_url", provider.url)
        _put("ollama_model", provider.model)
        _put("ai_ollama_enabled", "true" if provider.enabled else "false")
    else:
        _put(f"ai_{provider.kind}_key", provider.key)
        _put(f"ai_{provider.kind}_model", provider.model)
        _put(f"ai_{provider.kind}_enabled", "true" if provider.enabled else "false")
    _put(f"ai_{provider.kind}_models", json.dumps(provider.models))


def all_providers() -> list[Provider]:
    return [load(kind) for kind in order()]


def active() -> list[Provider]:
    """The AIs to ask, in order: switched on and set up (none while the server's aren't shared with this person)."""
    if _blocked.get():
        return []
    return [p for p in all_providers() if p.enabled and p.ready]


NOTES = {
    "ollama": "Runs on your own server. Free and private; slower on a small graphics card.",
    "gemini": "Has a free tier. On the free tier Google may use what you send to improve its products.",
    "claude": "Paid per use, a fraction of a cent per recipe with Haiku.",
    "openai": "Paid per use, a fraction of a cent per recipe with GPT-6 Luna.",
}


OWN_OLLAMA_NOTE = ("Runs on your own computer. The server has to reach it over the internet, so a home "
                   "address like 192.168… won't work.")


def public(provider: Provider) -> dict:
    """What the app may see: never the key itself."""
    return {
        "kind": provider.kind,
        "name": provider.name,
        "enabled": provider.enabled,
        "ready": provider.ready,
        "url": provider.url if provider.kind == "ollama" else "",
        "model": provider.model,
        "models": provider.models,
        "has_key": bool(provider.key),
        "key_hint": f"…{provider.key[-4:]}" if len(provider.key) >= 8 else "",
        "note": OWN_OLLAMA_NOTE if provider.kind == "ollama" and provider.owner is not None else NOTES[provider.kind],
    }


# --- asking ----------------------------------------------------------------------------------------------------

_purposes: dict[int, str] = {}
_used = threading.local()


def purpose(schema: dict, words: str) -> dict:
    """What an AI is asked for with this answer shape, for the log."""
    _purposes[id(schema)] = words
    return schema


def start_counting() -> None:
    """Before a question: what the AI says it used is added up from here."""
    _used.text, _used.tokens = "", (0, 0)


def _tokens(sent, received, thinking=None) -> None:
    """What one request took. An answer that was cut off is paid for too, and so is a second try, so they add up.
    [thinking]: where it's told apart from the answer, as Gemini does; it costs the same."""
    numbers = [n if isinstance(n, int) else 0 for n in (sent, received, thinking)]
    if not any(numbers):
        return
    before = getattr(_used, "tokens", (0, 0))
    _used.tokens = (before[0] + numbers[0], before[1] + numbers[1] + numbers[2])
    _used.text = f"{_used.tokens[0]:,} tokens in, {_used.tokens[1]:,} out"


def count_answer(provider: Provider, model: str = "", answered: bool = True) -> None:
    """For AI usage: what this AI used for the person the work is for, also when nothing came of it ([answered] is false).
    Never in the way of the work itself."""
    person, (sent, received) = _for.get(), getattr(_used, "tokens", (0, 0))
    if person is None or not (answered or sent or received):
        return
    try:
        db.execute(
            "INSERT INTO ai_answers (user_id, day, provider, model, own, answers, sent, received) SELECT id, ?, ?, ?, ?, ?, ?, ? FROM users WHERE id = ? "
            "ON CONFLICT(user_id, day, provider, model, own) DO UPDATE SET answers = answers + excluded.answers, sent = sent + excluded.sent, received = received + excluded.received",
            (date.today().isoformat(), provider.kind, model or provider.model, 1 if own_keys() else 0, 1 if answered else 0, sent, received, person))
    except Exception:  # noqa: BLE001  (a full disk, a backup being put back)
        log.warning("Couldn't count that answer for AI usage", exc_info=True)


# A cloud AI now and then never answers a question, or says it's down for a moment, and answers the same one a moment later.
DOWN_FOR_A_MOMENT = (500, 502, 503, 504, 529)  # 529 is Claude's "overloaded"
RETRY_PAUSE = 3.0
SHORT_QUESTION = 90.0  # seconds: too few to share between two tries


def _ask_again(provider: Provider, prompt: str, schema: dict, timeout: float, pictures: list[bytes] | None) -> dict:
    """The only AI there is, a cloud one, gets a second try when the first had no answer. The two share the time: most of
    it is the first one's, for the bigger models that think for a while."""
    given = {"pictures": pictures} if pictures else {}
    if provider.kind not in CLOUD or timeout <= SHORT_QUESTION:
        return ask(provider, prompt, schema, timeout, **given)
    try:
        return ask(provider, prompt, schema, timeout * 2 / 3, **given)
    except NoAnswer as exc:
        log.warning("%s didn't answer (%s), asking once more", provider.name, exc)
        time.sleep(RETRY_PAUSE)
        cancel.check()
        return ask(provider, prompt, schema, timeout / 3, **given)


def chat(prompt: str, schema: dict, timeout: float = 240.0, pictures: list[bytes] | None = None) -> dict:
    """Ask the first AI that answers, in the order set in the app. [pictures] are JPEGs to look at with the question."""
    providers = active()
    if not providers:
        raise AIUnavailable(missing_message())
    problems = []
    whose = _whose()
    for provider in providers:
        cancel.check()
        started = time.monotonic()
        start_counting()
        what = _purposes.get(id(schema), "")
        try:
            if len(providers) == 1:
                answer = _ask_again(provider, prompt, schema, timeout, pictures)
            else:  # the next AI is the second try
                answer = ask(provider, prompt, schema, timeout, pictures) if pictures else ask(provider, prompt, schema, timeout)
        except AIUnavailable as exc:
            following = providers[providers.index(provider) + 1:]
            log.warning("%s (%s%s) didn't answer: %s\n%s", provider.name, provider.model, whose, exc, " · ".join(part for part in (
                what, f"after {time.monotonic() - started:.1f} s", f"{len(prompt):,} characters asked",
                f"asking {following[0].name} next" if following else "no other AI to ask") if part))
            count_answer(provider, answered=False)
            problems.append(f"{provider.name}: {exc}")
            continue
        except BaseException:  # stopped halfway: what was used is used
            count_answer(provider, answered=False)
            raise
        log.info("Answered by %s (%s%s) in %.1f s\n%s", provider.name, provider.model, whose, time.monotonic() - started,
                 " · ".join(part for part in (
                     what, f"{len(prompt):,} characters asked", f"{len(pictures)} pictures shown" if pictures else "", _used.text) if part)
                 + f"\nit said: {in_short(answer)}")
        count_answer(provider)
        return answer
    raise AIUnavailable(" · ".join(problems))


def in_short(answer, longest: int = 700) -> str:
    """An AI's answer as somebody would read it in the log: its words, without what only a program needs."""
    def words(value) -> str:
        if isinstance(value, dict):
            return " ".join(said for each in value.values() if (said := words(each)))
        if isinstance(value, (list, tuple)):
            return "; ".join(said for each in value if (said := words(each)))
        if isinstance(value, bool):
            return "yes" if value else "no"
        return " ".join(str("" if value is None else value).split())

    if not isinstance(answer, dict):
        return words(answer)[:longest]
    parts = []
    for name, value in answer.items():
        said = words(value)
        if said:
            count = f" ({len(value)})" if isinstance(value, list) and len(value) > 1 else ""
            room = max(120, longest // max(1, len(answer)))
            parts.append(f"{name.replace('_', ' ')}{count}: {said[:room].rstrip() + '…' if len(said) > room else said}")
    return " · ".join(parts)[:longest * 2] or "nothing"


def ask(provider: Provider, prompt: str, schema: dict, timeout: float = 240.0, pictures: list[bytes] | None = None) -> dict:
    try:
        return _ask(provider, prompt, schema, timeout, pictures)
    except ModelGone as exc:
        if not _next_model(provider, exc):
            raise
    return _ask(provider, prompt, schema, timeout, pictures)


def _next_model(provider: Provider, why: Exception) -> bool:
    """The model that was picked is gone: the one the app would pick now takes its place, here and in the settings."""
    gone = provider.model
    try:
        models = [name for name in list_models(provider.kind, key=provider.key) if name != gone]
    except AIUnavailable:
        return False
    model = default_model(provider.kind, models)
    if not model:
        return False
    log.warning("%s no longer has %s, so %s is used from now on\n%s", provider.name, gone, model, why)
    provider.model, provider.models = model, models
    if _get(f"ai_{provider.kind}_model").strip() == gone:  # somebody may have picked another meanwhile
        _put(f"ai_{provider.kind}_model", model)
        _put(f"ai_{provider.kind}_models", json.dumps(models))
    return True


def _ask(provider: Provider, prompt: str, schema: dict, timeout: float, pictures: list[bytes] | None) -> dict:
    shown = [base64.b64encode(picture).decode() for picture in pictures or []]
    if provider.kind == "ollama":
        return _ask_ollama(provider, prompt, schema, timeout, shown)
    if provider.kind == "openai":
        return _ask_openai(provider, prompt, schema, timeout, shown)
    if provider.kind == "claude":
        return _ask_claude(provider, prompt, schema, timeout, shown)
    return _ask_gemini(provider, prompt, schema, timeout, shown)


def strict_schema(schema: dict) -> dict:
    """The same schema with every object closed and every field required, as ChatGPT and Claude ask for."""
    result = copy.deepcopy(schema)

    def close(node):
        if isinstance(node, dict):
            if node.get("type") == "object" and isinstance(node.get("properties"), dict):
                node["additionalProperties"] = False
                node["required"] = list(node["properties"])
            for value in node.values():
                close(value)
        elif isinstance(node, list):
            for value in node:
                close(value)

    close(result)
    return result


# ChatGPT: code "model_not_found", or "The model `…` has been deprecated". Claude: not_found_error with "model: …".
# Gemini: "models/… is not found for API version" or "is no longer available".
_GONE = re.compile(r"model_not_found|not_found_error\W.*\bmodel\b|models?\b.{0,120}\b(?:has been (?:deprecated|retired|shut down)|is not found|does not exist|is no longer available)", re.I | re.S)
MAX_ANSWER_BYTES = 8 * 1024 * 1024


def _request(provider: Provider, method: str, url: str, timeout: float, **kwargs) -> httpx.Response:
    """A person's own Ollama is an address they typed: only the public internet, checked at the moment of connecting,
    and never more of an answer than an AI gives. The server's own and the AI companies are asked as they are."""
    if provider.kind != "ollama" or provider.owner is None:
        with httpx.Client(timeout=timeout) as client:
            return client.request(method, url, **kwargs)
    _check_public(url)
    with net.client(timeout=timeout, follow_redirects=False) as client:
        with client.stream(method, url, **kwargs) as response:
            try:
                body = net.read_capped(response, MAX_ANSWER_BYTES, max_seconds=timeout)
            except net.TooBig as exc:
                raise httpx.ReadError(f"the answer was too long ({exc})") from exc
    return httpx.Response(response.status_code, content=body, request=response.request)


def _send(provider: Provider, method: str, url: str, timeout: float, **kwargs) -> dict:
    """One request to an AI's web API, with its failures put in plain words."""
    try:
        response = _request(provider, method, url, timeout, **kwargs)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        kind = NoAnswer if isinstance(exc, httpx.TransportError) else AIUnavailable
        if isinstance(exc, httpx.ReadTimeout):
            raise kind(f"{provider.name} gave no answer within {timeout:.0f} seconds") from exc
        raise kind(f"couldn't reach {provider.name} ({exc.__class__.__name__})") from exc
    if response.status_code in DOWN_FOR_A_MOMENT:
        raise NoAnswer(f"{provider.name} answered with an error ({response.status_code}): {response.text[:300]}")
    if response.status_code in (401, 403) or (
        # Gemini answers a wrong key with 400 and the reason API_KEY_INVALID.
        response.status_code == 400 and ("API_KEY_INVALID" in response.text or "API key not valid" in response.text)
    ):
        raise AIUnavailable(f"{provider.name} refused the key")
    if response.status_code == 429:
        raise AIUnavailable(f"{provider.name} is out of quota or busy right now")
    if provider.kind in CLOUD and response.status_code in (400, 404, 410) and _GONE.search(response.text):
        raise ModelGone(f"{provider.name} doesn't have {provider.model} any more: {response.text[:300]}")
    if response.status_code >= 400:
        raise AIUnavailable(f"{provider.name} answered with an error ({response.status_code}): {response.text[:300]}")
    try:
        return response.json()
    except ValueError as exc:
        raise AIUnavailable(f"{provider.name} gave an answer that couldn't be read") from exc


def _parse(provider: Provider, text: str) -> dict:
    try:
        value = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise AIUnavailable(f"{provider.name} gave an answer that couldn't be read") from exc
    if not isinstance(value, dict):
        raise AIUnavailable(f"{provider.name} gave an answer in the wrong shape")
    return value


_capabilities: dict[tuple[str, str], list[str]] = {}


def _can(url: str, model: str, what: str, owner: int | None = None) -> bool:
    """Whether the Ollama model says it can do this ("thinking", "vision")."""
    key = (url, model)
    if key not in _capabilities:
        try:
            response = _request(Provider("ollama", url=url, owner=owner), "POST", url.rstrip("/") + "/api/show", 15.0, json={"model": model})
            _capabilities[key] = list(response.json().get("capabilities") or [])
        except (AIUnavailable, httpx.HTTPError, httpx.InvalidURL, ValueError, AttributeError, TypeError):
            return False
    return what in _capabilities[key]


def _can_think(url: str, model: str, owner: int | None = None) -> bool:
    """A thinking mode has to be switched off for quick, direct answers."""
    return _can(url, model, "thinking", owner)


# A home graphics card holds only a few pictures at once, and each takes it a while.
OLLAMA_PICTURES = 8


def spread(items: list, most: int) -> list:
    """At most this many of them, evenly from the first to the last."""
    if len(items) <= most:
        return items
    return [items[round(i * (len(items) - 1) / (most - 1))] for i in range(most)]


def _ask_ollama(provider: Provider, prompt: str, schema: dict, timeout: float, shown: list[str] | None = None) -> dict:
    url = provider.url.rstrip("/") + "/api/chat"
    payload = {
        "model": provider.model,
        "messages": [{"role": "user", "content": prompt}],
        "format": schema,
        "stream": False,
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": MAX_ANSWER_TOKENS},
        "keep_alive": "10m",
    }
    if shown:
        if not _can(provider.url, provider.model, "vision", provider.owner):
            raise AIUnavailable(f"{provider.model} can't look at pictures")
        payload["messages"][0]["images"] = spread(shown, OLLAMA_PICTURES)
        payload["options"]["num_ctx"] = 16384
    if _can_think(provider.url, provider.model, provider.owner):
        payload["think"] = False
    try:
        response = _request(provider, "POST", url, timeout, json=payload)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise AIUnavailable(f"couldn't reach Ollama at {provider.url}: {exc}") from exc
    if response.status_code != 200:
        raise AIUnavailable(f"Ollama answered with an error ({response.status_code}): {response.text[:200]}")
    try:
        answer = response.json()
        if answer.get("done_reason") == "length":
            log.warning("Ollama stopped at the %s-token limit; the answer may be cut short", MAX_ANSWER_TOKENS)
        content = answer["message"]["content"]
        _tokens(answer.get("prompt_eval_count"), answer.get("eval_count"))
    except (KeyError, ValueError, TypeError) as exc:
        raise AIUnavailable("Ollama gave an answer that couldn't be read.") from exc
    return _parse(provider, content)


def _ask_openai(provider: Provider, prompt: str, schema: dict, timeout: float, shown: list[str] | None = None) -> dict:
    pictures = [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}} for data in shown or []]
    payload = {
        "model": provider.model,
        "messages": [{"role": "user", "content": [*pictures, {"type": "text", "text": prompt}] if pictures else prompt}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": strict_schema(schema), "strict": True},
        },
        "max_completion_tokens": CLOUD_ANSWER_TOKENS,
    }
    data = _send(provider, "POST", f"{OPENAI_URL}/chat/completions", timeout,
                 json=payload, headers={"Authorization": f"Bearer {provider.key}"})
    usage = data.get("usage") or {}
    _tokens(usage.get("prompt_tokens"), usage.get("completion_tokens"))
    try:
        choice = data["choices"][0]
        message = choice["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise AIUnavailable("ChatGPT gave an answer that couldn't be read") from exc
    if choice.get("finish_reason") == "length":
        raise AIUnavailable("ChatGPT stopped before finishing the answer")
    if message.get("refusal"):
        raise AIUnavailable(f"ChatGPT declined: {str(message['refusal'])[:200]}")
    return _parse(provider, message.get("content") or "")


def _ask_claude(provider: Provider, prompt: str, schema: dict, timeout: float, shown: list[str] | None = None) -> dict:
    pictures = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}} for data in shown or []]
    payload = {
        "model": provider.model,
        "max_tokens": CLOUD_ANSWER_TOKENS,
        "messages": [{"role": "user", "content": [*pictures, {"type": "text", "text": prompt}] if pictures else prompt}],
        "output_config": {"format": {"type": "json_schema", "schema": strict_schema(schema)}},
    }
    data = _send(provider, "POST", f"{CLAUDE_URL}/messages", timeout, json=payload,
                 headers={"x-api-key": provider.key, "anthropic-version": CLAUDE_VERSION})
    usage = data.get("usage") or {}
    _tokens(usage.get("input_tokens"), usage.get("output_tokens"))
    if data.get("stop_reason") == "max_tokens":
        raise AIUnavailable("Claude stopped before finishing the answer")
    text = "".join(block.get("text", "") for block in data.get("content") or [] if block.get("type") == "text")
    return _parse(provider, text)


def _gemini_text(provider: Provider, data: dict) -> str:
    try:
        candidate = data["candidates"][0]
    except (KeyError, IndexError, TypeError) as exc:
        raise AIUnavailable("Google Gemini gave no answer (it may have blocked the text)") from exc
    if candidate.get("finishReason") == "MAX_TOKENS":
        raise AIUnavailable("Google Gemini stopped before finishing the answer")
    parts = (candidate.get("content") or {}).get("parts") or []
    return "".join(part.get("text", "") for part in parts if not part.get("thought"))


def _ask_gemini(provider: Provider, prompt: str, schema: dict, timeout: float, shown: list[str] | None = None) -> dict:
    url = f"{GEMINI_URL}/models/{provider.model}:generateContent"
    headers = {"x-goog-api-key": provider.key}
    pictures = [{"inlineData": {"mimeType": "image/jpeg", "data": data}} for data in shown or []]
    contents = [{"role": "user", "parts": [*pictures, {"text": prompt}]}]
    config = {"temperature": 0, "maxOutputTokens": CLOUD_ANSWER_TOKENS}
    # The current form (GenerationConfig.responseFormat, API reference read 2026-12-18). Its text.mimeType is a named
    # value, APPLICATION_JSON; the MIME text "application/json" is refused with 400 "Invalid value at
    # 'generation_config.response_format.text.mime_type'" (seen on Tower, 18 Dec 04:11).
    current = {**config, "responseFormat": {"text": {"mimeType": "APPLICATION_JSON", "schema": schema}}}
    try:
        data = _send(provider, "POST", url, timeout, json={"contents": contents, "generationConfig": current}, headers=headers)
    except AIUnavailable as exc:
        # Google writes the field as response_format in its errors and responseFormat in requests.
        said = str(exc).replace("_", "").lower()
        if "(400)" not in said or "responseformat" not in said:
            raise
        # Models that only know the earlier form of the same request.
        earlier = {**config, "responseMimeType": "application/json", "responseJsonSchema": schema}
        data = _send(provider, "POST", url, timeout, json={"contents": contents, "generationConfig": earlier}, headers=headers)
    usage = data.get("usageMetadata") or {}
    _tokens(usage.get("promptTokenCount"), usage.get("candidatesTokenCount"), usage.get("thoughtsTokenCount"))
    return _parse(provider, _gemini_text(provider, data))


# --- testing a key or address, and choosing a model ---------------------------------------------------------

_SKIP_OPENAI = ("audio", "realtime", "transcribe", "tts", "image", "search", "embedding", "moderation", "dall-e", "whisper")
_SKIP_GEMINI = ("embedding", "image", "tts", "live", "audio", "veo", "imagen", "aqa")


def list_models(kind: str, url: str = "", key: str = "") -> list[str]:
    probe = Provider(kind, url=url, key=key, owner=_scope.get())
    if kind == "ollama":
        data = _send(probe, "GET", url.rstrip("/") + "/api/tags", 15.0)
        names = [m.get("name", "") for m in data.get("models", [])]
    elif kind == "openai":
        data = _send(probe, "GET", f"{OPENAI_URL}/models", 20.0, headers={"Authorization": f"Bearer {key}"})
        names = [m.get("id", "") for m in data.get("data", [])]
        names = [n for n in names if n.startswith(("gpt-", "o1", "o3", "o4", "chatgpt")) and not any(s in n for s in _SKIP_OPENAI)]
    elif kind == "claude":
        data = _send(probe, "GET", f"{CLAUDE_URL}/models?limit=100", 20.0,
                     headers={"x-api-key": key, "anthropic-version": CLAUDE_VERSION})
        names = [m.get("id", "") for m in data.get("data", [])]
    else:
        data = _send(probe, "GET", f"{GEMINI_URL}/models?pageSize=200", 20.0, headers={"x-goog-api-key": key})
        # The model list names what each model can do as supportedGenerationMethods; Google's own samples now
        # read supportedActions instead (docs read 2026-12-18), so either is accepted.
        names = [
            str(m.get("name", "")).removeprefix("models/")
            for m in data.get("models", [])
            if "generateContent" in ((m.get("supportedGenerationMethods") or []) + (m.get("supportedActions") or []))
        ]
        names = [n for n in names if n.startswith("gemini") and not any(s in n for s in _SKIP_GEMINI)]
    return sorted({n for n in names if n}, key=_newest_first)


def _newest_first(name: str):
    numbers = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", name)[:2]]
    return ([-n for n in numbers] + [0, 0])[:2] + [name]


def default_model(kind: str, models: list[str], current: str = "") -> str:
    """Keep the chosen model when it is still offered; otherwise the quick, cheap one each service suggests."""
    if current and current in models:
        return current
    if not models:
        return ""

    def plain(name: str) -> bool:
        return not any(word in name for word in ("preview", "exp", "lite", "nano", "latest"))

    if kind == "openai":
        # "luna" is the small one of each family since GPT-6, "mini" before that
        picks = sorted((m for m in models if re.fullmatch(r"gpt-[\d.]+-luna", m)), key=_newest_first) or [m for m in models if "mini" in m and plain(m.replace("mini", ""))]
    elif kind == "claude":
        if "claude-haiku-5-5" in models:
            return "claude-haiku-5-5"
        picks = [m for m in models if "haiku" in m]
    elif kind == "gemini":
        picks = [m for m in models if "flash" in m and plain(m)]
    else:
        picks = []
    return (picks or models)[0]


PING_SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}


def test_and_turn_on(kind: str, url: str | None = None, key: str | None = None) -> Provider:
    """Check the address or key really works, then save it and switch this AI on.

    A cloud AI is also asked one tiny question, so a key that can list models but not answer
    (no billing set up, a model it may not use) shows up here rather than in the middle of an import.
    """
    provider = load(kind)
    if kind == "ollama":
        if url is not None:
            url = url.strip().rstrip("/")
            if url and not url.startswith(("http://", "https://")):
                url = "http://" + url
            provider.url = url
        if not provider.url:
            raise AIUnavailable("Type your Ollama address first.")
    else:
        if key is not None and key.strip():
            provider.key = key.strip()
        if not provider.key:
            raise AIUnavailable(f"Paste your {provider.name} API key first.")
    models = list_models(kind, url=provider.url, key=provider.key)
    if not models:
        raise AIUnavailable(f"{provider.name} has no models this key can use." if kind != "ollama"
                            else "Ollama has no models yet. Pull one first, for example gemma3:4b.")
    provider.models = models
    provider.model = default_model(kind, models, provider.model)
    if kind != "ollama":
        answer = ask(provider, 'Reply with {"ok": true}.', PING_SCHEMA, timeout=60.0)
        if answer.get("ok") is not True:
            raise AIUnavailable(f"{provider.name} answered, but not as asked. Try another model.")
    was_on = provider.enabled
    provider.enabled = True
    save(provider)
    if kind != "ollama" and not was_on:
        # A cloud AI you have just added is usually the one you want tried first.
        set_order([kind] + [k for k in order() if k != kind])
    return provider
