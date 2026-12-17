"""The AIs smart import can use: Ollama on your own server, Google Gemini, Claude and ChatGPT.

Each one has its own switch in the app. When several are on they are asked in the order set in the app, and when
one fails (offline, a refused key, out of free quota) the next one is asked, so an import never stops at one AI.
API keys stay on the server: the app only ever sees their last four characters.
"""

from __future__ import annotations

import copy
import json
import logging
import re
import time
from dataclasses import dataclass, field

import httpx

from . import settings

log = logging.getLogger("dishstash.ai")


class AIUnavailable(Exception):
    pass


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

    @property
    def name(self) -> str:
        return NAMES[self.kind]

    @property
    def ready(self) -> bool:
        """Set up enough to be asked: an address and a model for Ollama, a key and a model for the others."""
        if self.kind == "ollama":
            return bool(self.url and self.model)
        return bool(self.key and self.model)


# --- what is saved -------------------------------------------------------------------------------------------

def _json_list(raw: str) -> list:
    try:
        value = json.loads(raw) if raw else []
    except ValueError:
        return []
    return value if isinstance(value, list) else []


def order() -> list[str]:
    saved = [kind for kind in _json_list(settings.get("ai_order")) if kind in KINDS]
    return list(dict.fromkeys(saved + list(KINDS)))


def set_order(kinds: list[str]) -> None:
    wanted = [kind for kind in kinds if kind in KINDS]
    settings.put("ai_order", json.dumps(list(dict.fromkeys(wanted + list(KINDS)))))


def load(kind: str) -> Provider:
    if kind == "ollama":
        # Ollama keeps the settings it always had, so the container's OLLAMA_URL / OLLAMA_MODEL still work.
        return Provider(
            kind,
            enabled=settings.get("ai_ollama_enabled") != "false",
            url=settings.get("ollama_url").strip(),
            model=settings.get("ollama_model").strip(),
            models=_json_list(settings.get("ai_ollama_models")),
        )
    return Provider(
        kind,
        enabled=settings.get(f"ai_{kind}_enabled") == "true",
        key=settings.get(f"ai_{kind}_key").strip(),
        model=settings.get(f"ai_{kind}_model").strip(),
        models=_json_list(settings.get(f"ai_{kind}_models")),
    )


def save(provider: Provider) -> None:
    if provider.kind == "ollama":
        settings.put("ollama_url", provider.url)
        settings.put("ollama_model", provider.model)
        settings.put("ai_ollama_enabled", "true" if provider.enabled else "false")
    else:
        settings.put(f"ai_{provider.kind}_key", provider.key)
        settings.put(f"ai_{provider.kind}_model", provider.model)
        settings.put(f"ai_{provider.kind}_enabled", "true" if provider.enabled else "false")
    settings.put(f"ai_{provider.kind}_models", json.dumps(provider.models))


def all_providers() -> list[Provider]:
    return [load(kind) for kind in order()]


def active() -> list[Provider]:
    """The AIs to ask, in order: switched on and set up."""
    return [p for p in all_providers() if p.enabled and p.ready]


NOTES = {
    "ollama": "Runs on your own server. Free and private; slower on a small graphics card.",
    "gemini": "Has a free tier. On the free tier Google may use what you send to improve its products.",
    "claude": "Paid per use, a fraction of a cent per recipe with Haiku.",
    "openai": "Paid per use, a fraction of a cent per recipe with GPT-5 mini.",
}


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
        "note": NOTES[provider.kind],
    }


# --- asking ----------------------------------------------------------------------------------------------------

def chat(prompt: str, schema: dict, timeout: float = 240.0) -> dict:
    """Ask the first AI that answers, in the order set in the app."""
    providers = active()
    if not providers:
        raise AIUnavailable("Smart import isn't set up. Turn on an AI in Settings → Smart import.")
    problems = []
    for provider in providers:
        started = time.monotonic()
        try:
            answer = ask(provider, prompt, schema, timeout)
        except AIUnavailable as exc:
            log.warning("%s (%s) didn't answer: %s", provider.name, provider.model, exc)
            problems.append(f"{provider.name}: {exc}")
            continue
        log.info("Answered by %s (%s) in %.1f s", provider.name, provider.model, time.monotonic() - started)
        return answer
    raise AIUnavailable(" · ".join(problems))


def ask(provider: Provider, prompt: str, schema: dict, timeout: float = 240.0) -> dict:
    if provider.kind == "ollama":
        return _ask_ollama(provider, prompt, schema, timeout)
    if provider.kind == "openai":
        return _ask_openai(provider, prompt, schema, timeout)
    if provider.kind == "claude":
        return _ask_claude(provider, prompt, schema, timeout)
    return _ask_gemini(provider, prompt, schema, timeout)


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


def _send(provider: Provider, method: str, url: str, timeout: float, **kwargs) -> dict:
    """One request to an AI's web API, with its failures put in plain words."""
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise AIUnavailable(f"couldn't reach {provider.name} ({exc.__class__.__name__})") from exc
    if response.status_code in (401, 403) or (
        # Gemini answers a wrong key with 400 and the reason API_KEY_INVALID.
        response.status_code == 400 and ("API_KEY_INVALID" in response.text or "API key not valid" in response.text)
    ):
        raise AIUnavailable(f"{provider.name} refused the key")
    if response.status_code == 429:
        raise AIUnavailable(f"{provider.name} is out of quota or busy right now")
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


_thinking: dict[tuple[str, str], bool] = {}


def _can_think(url: str, model: str) -> bool:
    """Whether the Ollama model has a thinking mode, which has to be switched off for quick, direct answers."""
    key = (url, model)
    if key not in _thinking:
        try:
            response = httpx.post(url.rstrip("/") + "/api/show", json={"model": model}, timeout=15.0)
            capabilities = response.json().get("capabilities") or []
        except (httpx.HTTPError, ValueError, AttributeError):
            return False
        _thinking[key] = "thinking" in capabilities
    return _thinking[key]


def _ask_ollama(provider: Provider, prompt: str, schema: dict, timeout: float) -> dict:
    url = provider.url.rstrip("/") + "/api/chat"
    payload = {
        "model": provider.model,
        "messages": [{"role": "user", "content": prompt}],
        "format": schema,
        "stream": False,
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": MAX_ANSWER_TOKENS},
        "keep_alive": "10m",
    }
    if _can_think(provider.url, provider.model):
        payload["think"] = False
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(url, json=payload)
    except httpx.HTTPError as exc:
        raise AIUnavailable(f"couldn't reach Ollama at {provider.url}: {exc}") from exc
    if response.status_code != 200:
        raise AIUnavailable(f"Ollama answered with an error ({response.status_code}): {response.text[:200]}")
    try:
        answer = response.json()
        if answer.get("done_reason") == "length":
            log.warning("Ollama stopped at the %s-token limit; the answer may be cut short", MAX_ANSWER_TOKENS)
        content = answer["message"]["content"]
    except (KeyError, ValueError, TypeError) as exc:
        raise AIUnavailable("Ollama gave an answer that couldn't be read.") from exc
    return _parse(provider, content)


def _ask_openai(provider: Provider, prompt: str, schema: dict, timeout: float) -> dict:
    payload = {
        "model": provider.model,
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": strict_schema(schema), "strict": True},
        },
        "max_completion_tokens": CLOUD_ANSWER_TOKENS,
    }
    data = _send(provider, "POST", f"{OPENAI_URL}/chat/completions", timeout,
                 json=payload, headers={"Authorization": f"Bearer {provider.key}"})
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


def _ask_claude(provider: Provider, prompt: str, schema: dict, timeout: float) -> dict:
    payload = {
        "model": provider.model,
        "max_tokens": CLOUD_ANSWER_TOKENS,
        "messages": [{"role": "user", "content": prompt}],
        "output_config": {"format": {"type": "json_schema", "schema": strict_schema(schema)}},
    }
    data = _send(provider, "POST", f"{CLAUDE_URL}/messages", timeout, json=payload,
                 headers={"x-api-key": provider.key, "anthropic-version": CLAUDE_VERSION})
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


def _ask_gemini(provider: Provider, prompt: str, schema: dict, timeout: float) -> dict:
    url = f"{GEMINI_URL}/models/{provider.model}:generateContent"
    headers = {"x-goog-api-key": provider.key}
    contents = [{"role": "user", "parts": [{"text": prompt}]}]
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
    return _parse(provider, _gemini_text(provider, data))


# --- testing a key or address, and choosing a model ---------------------------------------------------------

_SKIP_OPENAI = ("audio", "realtime", "transcribe", "tts", "image", "search", "embedding", "moderation", "dall-e", "whisper")
_SKIP_GEMINI = ("embedding", "image", "tts", "live", "audio", "veo", "imagen", "aqa")


def list_models(kind: str, url: str = "", key: str = "") -> list[str]:
    probe = Provider(kind, url=url, key=key)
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
        if "gpt-5-mini" in models:
            return "gpt-5-mini"
        picks = [m for m in models if "mini" in m and plain(m.replace("mini", ""))]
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
