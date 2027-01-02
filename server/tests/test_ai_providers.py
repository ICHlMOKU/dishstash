"""The AI choices: Ollama, Gemini, Claude and ChatGPT, each with a switch, tried in order with fallback."""

import json

import pytest

from app import ai, ai_providers, settings

RECIPE_SHAPE = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "ingredients": {"type": "array", "items": {"type": "object", "properties": {"text": {"type": "string"}}}},
    },
    "required": ["title"],
}


class Answer:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body
        self.text = json.dumps(body)

    def json(self):
        return self._body


class FakeWeb:
    """Stands in for httpx.Client: answers by URL and remembers every request."""

    def __init__(self, routes):
        self.routes = routes
        self.sent = []

    def __call__(self, timeout=None):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def request(self, method, url, json=None, headers=None):
        self.sent.append({"method": method, "url": url, "json": json, "headers": headers or {}})
        for part, answer in self.routes.items():
            if part in url:
                return answer(json) if callable(answer) else answer
        return Answer(404, {"error": "not found"})


@pytest.fixture
def clean_ai(app_module):
    from app import db

    db.init()
    keys = ["ollama_url", "ollama_model", "ai_order", "ai_ollama_enabled", "ai_ollama_models"]
    for kind in ai_providers.CLOUD:
        keys += [f"ai_{kind}_key", f"ai_{kind}_model", f"ai_{kind}_enabled", f"ai_{kind}_models"]
    for key in keys:
        settings.put(key, "")
    yield
    for key in keys:
        settings.put(key, "")


def turn_on(kind, model, key="sk-test-123456789"):
    ai_providers.save(ai_providers.Provider(kind, enabled=True, key=key, model=model, models=[model]))


def test_each_service_is_asked_for_an_answer_in_the_recipe_shape(clean_ai, monkeypatch):
    answer = {"title": "Kuku", "ingredients": [{"text": "6 eggs"}]}
    web = FakeWeb({
        "api.openai.com/v1/chat/completions": Answer(200, {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answer)}}]}),
        "api.anthropic.com/v1/messages": Answer(200, {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(answer)}]}),
        ":generateContent": Answer(200, {"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"text": "thinking about it", "thought": True}, {"text": json.dumps(answer)}]}}]}),
    })
    monkeypatch.setattr(ai_providers.httpx, "Client", web)

    openai = ai_providers.Provider("openai", True, key="sk-openai-1111", model="gpt-5-mini")
    assert ai_providers.ask(openai, "read this", RECIPE_SHAPE) == answer
    sent = web.sent[-1]
    assert sent["headers"]["Authorization"] == "Bearer sk-openai-1111"
    schema = sent["json"]["response_format"]["json_schema"]
    assert schema["strict"] is True
    assert schema["schema"]["additionalProperties"] is False
    assert schema["schema"]["required"] == ["title", "ingredients"]  # strict mode wants every field
    assert schema["schema"]["properties"]["ingredients"]["items"]["additionalProperties"] is False
    assert "max_completion_tokens" in sent["json"]

    claude = ai_providers.Provider("claude", True, key="sk-ant-2222", model="claude-haiku-5-5")
    assert ai_providers.ask(claude, "read this", RECIPE_SHAPE) == answer
    sent = web.sent[-1]
    assert sent["headers"]["x-api-key"] == "sk-ant-2222"
    assert sent["headers"]["anthropic-version"] == ai_providers.CLAUDE_VERSION
    assert sent["json"]["output_config"]["format"]["type"] == "json_schema"

    gemini = ai_providers.Provider("gemini", True, key="AIza-3333", model="gemini-3.8-flash")
    assert ai_providers.ask(gemini, "read this", RECIPE_SHAPE) == answer  # the thinking part is left out
    sent = web.sent[-1]
    assert sent["url"].endswith("/models/gemini-3.8-flash:generateContent")
    assert sent["headers"]["x-goog-api-key"] == "AIza-3333"
    assert sent["json"]["generationConfig"]["responseFormat"]["text"] == {"mimeType": "APPLICATION_JSON", "schema": RECIPE_SHAPE}


def test_gemini_falls_back_to_the_earlier_request_form(clean_ai, monkeypatch):
    def gemini(payload):
        if "responseFormat" in payload["generationConfig"]:
            # Google names the field in snake case in its errors.
            return Answer(400, {"error": {"message": "Invalid JSON payload received. Unknown name \"response_format\" at 'generation_config'"}})
        return Answer(200, {"candidates": [{"content": {"parts": [{"text": '{"title": "Ash"}'}]}}]})

    web = FakeWeb({":generateContent": gemini})
    monkeypatch.setattr(ai_providers.httpx, "Client", web)
    provider = ai_providers.Provider("gemini", True, key="AIza-3333", model="gemini-3.8-flash")
    assert ai_providers.ask(provider, "read this", RECIPE_SHAPE) == {"title": "Ash"}
    assert web.sent[-1]["json"]["generationConfig"]["responseJsonSchema"] == RECIPE_SHAPE


def test_several_ais_are_tried_in_order_and_the_next_answers_when_one_fails(clean_ai, monkeypatch):
    turn_on("gemini", "gemini-3.8-flash")
    turn_on("claude", "claude-haiku-5-5")
    settings.put("ollama_url", "http://ollama.local:11434")
    settings.put("ollama_model", "gemma3:4b")
    ai_providers.set_order(["gemini", "claude", "ollama"])
    web = FakeWeb({
        ":generateContent": Answer(429, {"error": "quota"}),
        "api.anthropic.com/v1/messages": Answer(200, {"content": [{"type": "text", "text": '{"title": "Kuku"}'}]}),
    })
    monkeypatch.setattr(ai_providers.httpx, "Client", web)

    assert [p.kind for p in ai_providers.active()] == ["gemini", "claude", "ollama"]
    assert ai._chat("read this", RECIPE_SHAPE) == {"title": "Kuku"}
    assert [s["url"].split("/")[2] for s in web.sent] == ["generativelanguage.googleapis.com", "api.anthropic.com"]

    # Switched off, an AI is skipped; with nothing on, smart import is off.
    for kind in ("gemini", "claude", "ollama"):
        provider = ai_providers.load(kind)
        provider.enabled = False
        ai_providers.save(provider)
    assert ai.configured() is False
    with pytest.raises(ai.AIUnavailable):
        ai._chat("read this", RECIPE_SHAPE)


def test_default_models_are_the_quick_cheap_ones():
    assert ai_providers.default_model("openai", ["gpt-5.5", "gpt-5-mini", "gpt-5-nano"]) == "gpt-5-mini"
    assert ai_providers.default_model("openai", ["gpt-6.2-sol", "gpt-5.4-mini", "gpt-5.6-luna", "gpt-6-luna", "gpt-6.1-terra"]) == "gpt-6-luna"
    assert ai_providers.default_model("claude", ["claude-opus-5-5", "claude-haiku-5-5"]) == "claude-haiku-5-5"
    gemini = sorted(["gemini-3.5-flash", "gemini-3.8-flash", "gemini-3.8-flash-lite", "gemini-4-argon"], key=ai_providers._newest_first)
    assert ai_providers.default_model("gemini", gemini) == "gemini-3.8-flash"
    assert ai_providers.default_model("gemini", gemini, current="gemini-3.5-flash") == "gemini-3.5-flash"


def test_gemini_models_are_read_from_either_field_and_a_wrong_key_says_so(clean_ai, monkeypatch):
    web = FakeWeb({"generativelanguage.googleapis.com/v1beta/models?": Answer(200, {"models": [
        {"name": "models/gemini-3.8-flash", "supportedActions": ["generateContent", "countTokens"]},
        {"name": "models/gemini-3.6-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/text-embedding-005", "supportedActions": ["embedContent"]},
    ]})})
    monkeypatch.setattr(ai_providers.httpx, "Client", web)
    assert ai_providers.list_models("gemini", key="AIza-good") == ["gemini-3.8-flash", "gemini-3.6-flash"]

    wrong = FakeWeb({"generativelanguage.googleapis.com": Answer(400, {"error": {
        "code": 400, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT",
        "details": [{"reason": "API_KEY_INVALID"}]}})})
    monkeypatch.setattr(ai_providers.httpx, "Client", wrong)
    with pytest.raises(ai_providers.AIUnavailable, match="refused the key"):
        ai_providers.list_models("gemini", key="AIza-wrong")


def test_the_only_ai_is_asked_once_more_when_it_doesnt_answer(clean_ai, monkeypatch):
    """Issue #2: one question of an import never got its answer, and the same one was answered 20 times out of 20 later."""
    turn_on("claude", "claude-haiku-5-5")
    good = Answer(200, {"content": [{"type": "text", "text": '{"title": "Kuku"}'}]})
    silent = ai_providers.httpx.ReadTimeout("no answer")
    waits, answers = [], []

    def request(provider, method, url, timeout, **kwargs):
        waits.append((provider.kind, round(timeout)))
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(ai_providers, "_request", request)
    monkeypatch.setattr(ai_providers, "RETRY_PAUSE", 0)

    def ask(timeout, *given):
        waits.clear()
        answers[:] = given
        return ai._chat("read this", RECIPE_SHAPE, timeout)

    for first in (silent, ai_providers.httpx.ConnectError("no route"), Answer(529, {"error": "overloaded"}), Answer(503, {})):
        assert ask(240.0, first, good) == {"title": "Kuku"}
        assert waits == [("claude", 160), ("claude", 80)], "together as long as one question could take"
    assert ask(240.0, good) == {"title": "Kuku"} and len(waits) == 1
    with pytest.raises(ai.AIUnavailable, match="gave no answer within 80 seconds"):
        ask(240.0, silent, silent)
    assert len(waits) == 2, "twice, not more"
    # what asking again can't change, and a short question, are asked once and have all of the time
    for answer, timeout in ((Answer(401, {}), 240.0), (Answer(429, {}), 240.0), (Answer(400, {}), 240.0), (silent, 90.0)):
        with pytest.raises(ai.AIUnavailable):
            ask(timeout, answer)
        assert len(waits) == 1
    assert waits == [("claude", 90)]
    # with another AI on, that one is the second try
    turn_on("openai", "gpt-5.5")
    second = Answer(200, {"choices": [{"finish_reason": "stop", "message": {"content": '{"title": "Soup"}'}}]})
    both = [p.kind for p in ai_providers.active()]
    assert ask(240.0, silent, second if both[1] == "openai" else good)["title"] in ("Soup", "Kuku")
    assert [kind for kind, _ in waits] == both and {seconds for _, seconds in waits} == {240}


@pytest.mark.parametrize("kind, old, listed, new, gone", [
    ("openai", "gpt-5-mini", {"data": [{"id": "gpt-6-luna"}, {"id": "gpt-6.2-sol"}, {"id": "gpt-5-mini"}]}, "gpt-6-luna",
     Answer(404, {"error": {"message": "The model `gpt-5-mini` has been deprecated", "code": "model_not_found"}})),
    ("claude", "claude-haiku-4-5", {"data": [{"id": "claude-haiku-5-5"}]}, "claude-haiku-5-5",
     Answer(404, {"type": "error", "error": {"type": "not_found_error", "message": "model: claude-haiku-4-5"}})),
    ("gemini", "gemini-2.5-flash", {"models": [{"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]}]}, "gemini-3.8-flash",
     Answer(404, {"error": {"code": 404, "message": "models/gemini-2.5-flash is not found for API version v1beta"}})),
])
def test_a_model_that_was_shut_down_makes_room_for_the_next(clean_ai, monkeypatch, kind, old, listed, new, gone):
    turn_on(kind, old)
    said = '{"title": "Kuku"}'
    good = {"openai": {"choices": [{"finish_reason": "stop", "message": {"content": said}}]}, "claude": {"content": [{"type": "text", "text": said}]},
            "gemini": {"candidates": [{"content": {"parts": [{"text": said}]}}]}}[kind]
    asked = []

    class Web(FakeWeb):
        def request(self, method, url, json=None, headers=None):
            if method == "GET":
                return Answer(200, listed)
            asked.append(new if new in url or (json or {}).get("model") == new else old)
            return Answer(200, good) if asked[-1] == new else gone

    monkeypatch.setattr(ai_providers.httpx, "Client", Web({}))
    assert ai_providers.chat("read this", RECIPE_SHAPE) == {"title": "Kuku"}
    assert asked == [old, new] and ai_providers.load(kind).model == new
    ai_providers.chat("and this", RECIPE_SHAPE)
    assert asked == [old, new, new], "it stays picked"


def test_another_error_keeps_the_model(clean_ai, monkeypatch):
    turn_on("openai", "gpt-6-luna")
    monkeypatch.setattr(ai_providers.httpx, "Client", FakeWeb({"chat/completions": Answer(400, {"error": {"message": "Invalid value for the model's answer"}})}))
    with pytest.raises(ai_providers.AIUnavailable):
        ai_providers.chat("read this", RECIPE_SHAPE)
    assert ai_providers.load("openai").model == "gpt-6-luna"
