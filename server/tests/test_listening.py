"""Videos listened to by Google Gemini instead of the server."""

import types

import pytest
from fastapi.testclient import TestClient

from app import ai_providers, auth, db, listening, settings, subtitles
from app.importers import social


def answer(words, text, language="en-US"):
    return {"status": "completed", "steps": [
        {"type": "model_output", "content": [{"type": "text", "text": text, "annotations": [
            {"type": "word_info", "text": word, "start_offset": f"{start}s", "end_offset": f"{end}s", "language_code": language} for start, end, word in words]}]}],
        "usage": {"total_input_tokens": 300, "total_output_tokens": 40, "total_thought_tokens": 0}}


WORDS = [(0.1, 0.4, "Chop"), (0.4, 0.6, "the"), (0.6, 1.1, "onions"), (1.2, 1.5, "Now"), (1.5, 1.9, "fry"), (1.9, 2.1, "them"), (4.0, 4.3, "for"), (4.3, 4.3, "five"), (4.3, 5.0, "minutes")]
TEXT = "Chop the onions. Now fry them for five minutes."


@pytest.fixture
def gemini(app_module):
    name = "listening-admin"
    user = auth.create_user(name, "long-enough", "Admin")
    db.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (user,))
    db.execute("DELETE FROM ai_answers")
    settings.put("ai_order", "")
    ai_providers.save(ai_providers.Provider("gemini", enabled=True, key="g-key-12345678", model="gemini-3.8-flash", models=["gemini-3.8-flash"]))
    settings.put("listener", "ai")
    yield types.SimpleNamespace(user=user, client=TestClient(app_module.app, headers={"Authorization": f"Bearer {auth.create_session(user)}"}))
    for key in ("ai_gemini_key", "ai_gemini_model", "ai_gemini_enabled", "ai_gemini_models", "listener"):
        settings.put(key, "")
    db.execute("DELETE FROM users WHERE id = ?", (user,))


def test_words_become_lines_with_their_times():
    text, words, language = listening.read(answer(WORDS, TEXT))
    assert (text, language, len(words)) == (TEXT, "en", 9)
    assert listening.lines_of(text, words) == [(0.1, 1.1, "Chop the onions."), (1.2, 2.1, "Now fry them"), (4.0, 5.0, "for five minutes.")]
    # written another way in the text: the words themselves
    assert listening.lines_of("Something else", words[:3]) == [(0.1, 1.1, "Chop the onions")]
    # no spaces between the words
    assert listening.lines_of("切洋葱。炒一下", [(0, 1, "切"), (1, 2, "洋葱"), (2, 3, "炒"), (3, 4, "一下")]) == [(0, 2, "切洋葱。"), (2, 4, "炒一下")]
    long = [(i * 0.5, i * 0.5 + 0.5, f"word{i}") for i in range(60)]
    lines = listening.lines_of(" ".join(w for _, _, w in long), long)
    assert all(end - start <= listening.LONGEST and len(said) <= listening.WIDEST for start, end, said in lines)
    assert " ".join(said for _, _, said in lines) == " ".join(w for _, _, w in long)
    assert listening.lines_of("", []) == [] and listening.read({}) == ("", [], "")


def test_gemini_listens_and_its_tokens_are_counted(gemini, monkeypatch, tmp_path):
    sent = []

    def send(provider, method, url, timeout, json=None, headers=None):
        sent.append((url, json, provider.model))
        return answer(WORDS, TEXT)

    monkeypatch.setattr(ai_providers, "_send", send)
    monkeypatch.setattr(listening, "_sound_of", lambda media: b"sound")
    monkeypatch.setattr(social, "_get_whisper", lambda: pytest.fail("the server doesn't have to listen"))
    with ai_providers.acting_for(gemini.user):
        assert social.transcribe(tmp_path / "clip.mp4") == TEXT
    assert listening.ai_listened()
    url, body, _ = sent[0]
    assert url.endswith("/interactions") and body["model"] == listening.MODEL and body["store"] is False
    assert body["generation_config"]["transcription_config"]["mode"] == {"type": "verbatim", "timestamp_granularities": ["word"]}
    assert subtitles.said_in("clip.mp4")[1] == (1.2, 2.1, "Now fry them") and subtitles._spoken_in("clip.mp4") == "en"
    row = db.one("SELECT model, answers, sent, received FROM ai_answers WHERE user_id = ?", (gemini.user,))
    assert tuple(row) == (listening.MODEL, 1, 300, 40)
    db.execute("DELETE FROM video_subtitles WHERE video = 'clip.mp4'")


@pytest.mark.parametrize("why", ["refused", "no times", "no gemini", "no sound"])
def test_when_gemini_doesnt_the_server_listens(gemini, monkeypatch, tmp_path, why):
    def send(*args, **kwargs):
        if why == "refused":
            raise ai_providers.AIUnavailable("Google Gemini is out of quota or busy right now")
        return answer([], TEXT)

    monkeypatch.setattr(ai_providers, "_send", send)
    if why != "no sound":
        monkeypatch.setattr(listening, "_sound_of", lambda media: b"sound")
    if why == "no gemini":
        settings.put("ai_gemini_enabled", "false")
    segment = types.SimpleNamespace(start=0, end=2, text=" Fry it.")
    monkeypatch.setattr(social, "_get_whisper", lambda: types.SimpleNamespace(transcribe=lambda *a, **b: ([segment], types.SimpleNamespace(language="en", duration=2))))
    media = tmp_path / "clip2.mp4"
    media.write_bytes(b"not a video")
    assert social.transcribe(media) == "Fry it." and not listening.ai_listened()
    db.execute("DELETE FROM video_subtitles WHERE video = 'clip2.mp4'")


def test_switching_it_on_tries_the_key_first(gemini, monkeypatch):
    settings.put("listener", "server")
    says = {}

    def send(*args, **kwargs):
        if says.get("no"):
            raise ai_providers.AIUnavailable(says["no"])
        return {}

    monkeypatch.setattr(ai_providers, "_send", send)
    put = lambda who: gemini.client.put("/api/settings", json={"listener": who})  # noqa: E731
    says["no"] = "Google Gemini refused the key"
    refused = put("ai")
    assert refused.status_code == 400 and "refused the key" in refused.json()["detail"] and not listening.with_ai()
    says["no"] = "Google Gemini answered with an error (400): no speech found"
    assert put("ai").json()["listener"] == "ai"
    assert put("server").json() | {} and not listening.with_ai()
    settings.put("ai_gemini_enabled", "false")
    assert gemini.client.get("/api/settings").json()["listener_ready"] is False
    assert "Set it up" in put("ai").json()["detail"]
    assert put("nobody").status_code == 400
