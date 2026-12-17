"""The video's sound is read by faster-whisper, which opens it with PyAV.

Seen 2026-12-18: "Couldn't transcribe …: open() got an unexpected keyword argument 'metadata_errors'": PyAV 19
dropped an option faster-whisper 1.2.1 still passes, so every video was skipped. This opens real audio the same way.
"""

import math
import struct
import wave

import pytest


def test_faster_whisper_can_open_audio(tmp_path):
    audio = pytest.importorskip("faster_whisper.audio")
    path = tmp_path / "tone.wav"
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(16000)
        out.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 10))) for i in range(16000)))
    assert len(audio.decode_audio(str(path))) == 16000
