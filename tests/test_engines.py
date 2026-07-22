from __future__ import annotations

import json
import urllib.request

from batch_tts_audio.config import ENGINE_IRODORI, ENGINE_KOKORO, EngineSettings
from batch_tts_audio.engines import (
    SynthesisSpec,
    list_irodori_voices,
    list_kokoro_voices,
    synthesize,
)


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None

    def read(self) -> bytes:
        return self.body


def test_kokoro_adapter_uses_openai_speech_endpoint(monkeypatch) -> None:
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data)
        return FakeResponse(b"RIFF" + (b"x" * 100))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    settings = EngineSettings(
        kokoro_url="http://localhost:5051/",
        kokoro_voice="am_michael",
    )

    wav = synthesize(
        SynthesisSpec("Hello", ENGINE_KOKORO, speed=1.15),
        settings,
    )

    assert wav.startswith(b"RIFF")
    assert captured["url"] == "http://localhost:5051/v1/audio/speech"
    assert captured["payload"] == {
        "model": "kokoro",
        "input": "Hello",
        "voice": "am_michael",
        "response_format": "wav",
        "speed": 1.15,
    }


def test_irodori_adapter_avoids_short_comma_chunk_and_uses_quality_sampler(
    monkeypatch,
) -> None:
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data)
        return FakeResponse(b"RIFF" + (b"x" * 100))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    settings = EngineSettings(
        irodori_url="http://localhost:8088/",
        irodori_voice="jvs001_male",
    )

    wav = synthesize(
        SynthesisSpec("法律が、生活を左右する。", ENGINE_IRODORI),
        settings,
    )

    assert wav.startswith(b"RIFF")
    assert captured["url"] == "http://localhost:8088/v1/audio/speech"
    assert captured["timeout"] == 900
    options = captured["payload"]["irodori"]
    assert options["num_steps"] == 40
    assert options["t_schedule_mode"] == "linear"
    assert options["cfg_scale_speaker"] == 3.0
    assert options["chunk_min_chars"] == 80
    assert "first_sentence_chunk_min_chars" not in options


def test_kokoro_voice_listing(monkeypatch) -> None:
    def fake_urlopen(_request, timeout):
        assert timeout == 15
        return FakeResponse(json.dumps({"voices": ["af_heart", "am_michael"]}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    assert list_kokoro_voices(EngineSettings()) == ["af_heart", "am_michael"]


def test_irodori_voice_listing_excludes_unconstrained_voice(monkeypatch) -> None:
    payload = {
        "object": "list",
        "data": [
            {"id": "jvs001_male", "no_ref": False},
            {"id": "jvs002_female", "no_ref": False},
            {"id": "none", "no_ref": True},
        ],
    }

    def fake_urlopen(_request, timeout):
        assert timeout == 15
        return FakeResponse(json.dumps(payload).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    assert list_irodori_voices(EngineSettings()) == [
        "jvs001_male",
        "jvs002_female",
    ]
