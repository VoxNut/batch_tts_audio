"""TTS engine adapters with a small, uniform interface."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .config import (
    ENGINE_AIVIS,
    ENGINE_IRODORI,
    ENGINE_KOKORO,
    ENGINE_PIPER,
    EngineSettings,
)


class EngineError(RuntimeError):
    """A user-facing synthesis or engine configuration error."""


@dataclass(frozen=True)
class SynthesisSpec:
    text: str
    engine: str
    speaker_id: int = 888_753_760
    speed: float = 1.0
    piper_model: str = ""


def _startup_info() -> Any:
    if os.name != "nt":
        return None
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return info


def _http_error_message(error: urllib.error.HTTPError) -> str:
    try:
        body = error.read(500).decode("utf-8", errors="replace").strip()
    except Exception:
        body = ""
    detail = f": {body}" if body else ""
    return f"HTTP {error.code} {error.reason}{detail}"


def _read_bytes(request: urllib.request.Request, timeout: float) -> bytes:
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        raise EngineError(_http_error_message(error)) from error
    except urllib.error.URLError as error:
        raise EngineError(str(error.reason)) from error
    except TimeoutError as error:
        raise EngineError("request timed out") from error


def _read_json(url: str, timeout: float = 5) -> Any:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    raw = _read_bytes(request, timeout)
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise EngineError(f"invalid JSON response from {url}") from error


def synthesize(spec: SynthesisSpec, settings: EngineSettings) -> bytes:
    text = spec.text.strip()
    if not text:
        raise EngineError("cannot synthesize empty text")
    if spec.engine == ENGINE_AIVIS:
        return _synthesize_aivis(text, spec, settings)
    if spec.engine == ENGINE_IRODORI:
        return _synthesize_irodori(text, spec, settings)
    if spec.engine == ENGINE_KOKORO:
        return _synthesize_kokoro(text, spec, settings)
    if spec.engine == ENGINE_PIPER:
        return _synthesize_piper(text, spec, settings)
    raise EngineError(f"unknown TTS engine: {spec.engine}")


def _synthesize_aivis(text: str, spec: SynthesisSpec, settings: EngineSettings) -> bytes:
    base_url = settings.aivis_url.rstrip("/")
    params = urllib.parse.urlencode({"text": text, "speaker": spec.speaker_id})
    query_request = urllib.request.Request(
        f"{base_url}/audio_query?{params}", data=b"", method="POST"
    )
    query_raw = _read_bytes(query_request, timeout=30)
    try:
        query = json.loads(query_raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise EngineError("AivisSpeech returned an invalid audio query") from error

    query["speedScale"] = spec.speed
    synthesis_request = urllib.request.Request(
        f"{base_url}/synthesis?" + urllib.parse.urlencode({"speaker": spec.speaker_id}),
        data=json.dumps(query, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    wav = _read_bytes(synthesis_request, timeout=180)
    if len(wav) <= 44:
        raise EngineError("AivisSpeech returned empty audio")
    return wav


def _synthesize_irodori(text: str, spec: SynthesisSpec, settings: EngineSettings) -> bytes:
    payload = {
        "model": settings.irodori_model,
        "input": text,
        "voice": settings.irodori_voice or "none",
        "response_format": "wav",
        "speed": spec.speed,
        "irodori": {
            "num_steps": settings.irodori_num_steps,
            "seed": settings.irodori_seed,
            "t_schedule_mode": "linear",
            "cfg_scale_speaker": settings.irodori_cfg_scale_speaker,
            "chunking_enabled": True,
            "chunk_min_chars": 80,
        },
    }
    request = urllib.request.Request(
        f"{settings.irodori_url.rstrip('/')}/v1/audio/speech",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    wav = _read_bytes(request, timeout=900)
    if len(wav) <= 44:
        raise EngineError("Irodori-TTS returned empty audio")
    return wav


def _synthesize_kokoro(text: str, spec: SynthesisSpec, settings: EngineSettings) -> bytes:
    payload = {
        "model": "kokoro",
        "input": text,
        "voice": settings.kokoro_voice,
        "response_format": "wav",
        "speed": spec.speed,
    }
    request = urllib.request.Request(
        f"{settings.kokoro_url.rstrip('/')}/v1/audio/speech",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    wav = _read_bytes(request, timeout=180)
    if len(wav) <= 44:
        raise EngineError("Kokoro returned empty audio")
    return wav


def _synthesize_piper(text: str, spec: SynthesisSpec, settings: EngineSettings) -> bytes:
    executable = Path(settings.piper_executable).expanduser()
    model = Path(spec.piper_model).expanduser()
    if not executable.is_file():
        raise EngineError(f"Piper executable not found: {executable}")
    if not model.is_file():
        raise EngineError(f"Piper model not found: {model}")

    wav_path = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp:
            wav_path = temp.name
        completed = subprocess.run(
            [str(executable), "--model", str(model), "--output_file", wav_path],
            input=text.encode("utf-8"),
            capture_output=True,
            timeout=180,
            startupinfo=_startup_info(),
        )
        if completed.returncode:
            stderr = completed.stderr.decode("utf-8", errors="replace").strip()
            raise EngineError(f"Piper failed: {stderr[:500] or completed.returncode}")
        try:
            wav = Path(wav_path).read_bytes()
        except OSError as error:
            raise EngineError("Piper did not create an audio file") from error
        if len(wav) <= 44:
            raise EngineError("Piper returned empty audio")
        return wav
    except subprocess.TimeoutExpired as error:
        raise EngineError("Piper synthesis timed out") from error
    except OSError as error:
        raise EngineError(str(error)) from error
    finally:
        if wav_path:
            with suppress(OSError):
                os.unlink(wav_path)


def synthesis_fingerprint(spec: SynthesisSpec, settings: EngineSettings) -> Dict[str, Any]:
    """Return only settings that can change the generated waveform."""
    common: Dict[str, Any] = {"engine": spec.engine, "speed": spec.speed}
    if spec.engine == ENGINE_AIVIS:
        common.update(
            {
                "server": settings.aivis_url.rstrip("/"),
                "speaker_id": spec.speaker_id,
            }
        )
    elif spec.engine == ENGINE_IRODORI:
        common.update(
            {
                "server": settings.irodori_url.rstrip("/"),
                "model": settings.irodori_model,
                "voice": settings.irodori_voice,
                "steps": settings.irodori_num_steps,
                "seed": settings.irodori_seed,
                "cfg_scale_speaker": settings.irodori_cfg_scale_speaker,
                "sampler": "linear",
            }
        )
    elif spec.engine == ENGINE_KOKORO:
        common.update(
            {
                "server": settings.kokoro_url.rstrip("/"),
                "voice": settings.kokoro_voice,
            }
        )
    elif spec.engine == ENGINE_PIPER:
        common["model"] = str(Path(spec.piper_model).expanduser().resolve())
    return common


def check_aivis(settings: EngineSettings) -> str:
    version = _read_json(f"{settings.aivis_url.rstrip('/')}/version", timeout=5)
    return f"AivisSpeech {str(version).strip()}"


def list_aivis_speakers(settings: EngineSettings) -> List[Tuple[int, str]]:
    speakers = _read_json(f"{settings.aivis_url.rstrip('/')}/speakers", timeout=10)
    output: List[Tuple[int, str]] = []
    for speaker in speakers if isinstance(speakers, list) else []:
        name = str(speaker.get("name", "Unknown"))
        for style in speaker.get("styles", []):
            try:
                speaker_id = int(style["id"])
            except (KeyError, TypeError, ValueError):
                continue
            output.append((speaker_id, f"{name} — {style.get('name', 'Default')}"))
    return output


def check_irodori(settings: EngineSettings) -> str:
    status = _read_json(f"{settings.irodori_url.rstrip('/')}/health", timeout=5)
    model = status.get("model", {}) if isinstance(status, dict) else {}
    runtime = status.get("runtime", {}) if isinstance(status, dict) else {}
    device = model.get("model_device", "unknown device")
    state = "loaded" if runtime.get("loaded") else "not loaded"
    voices = list_irodori_voices(settings)
    if settings.irodori_voice not in voices:
        raise EngineError(
            f"voice '{settings.irodori_voice}' is unavailable "
            f"({len(voices)} reference voices found)"
        )
    return f"Irodori-TTS ({device}, {state}, voice: {settings.irodori_voice})"


def list_irodori_voices(settings: EngineSettings) -> List[str]:
    response = _read_json(
        f"{settings.irodori_url.rstrip('/')}/v1/audio/voices",
        timeout=15,
    )
    if not isinstance(response, dict) or not isinstance(response.get("data"), list):
        raise EngineError("Irodori-TTS returned an invalid voice list")
    voices = [
        str(item["id"])
        for item in response["data"]
        if isinstance(item, dict) and item.get("id") and item.get("no_ref") is False
    ]
    if not voices:
        raise EngineError("Irodori-TTS returned no reference voices")
    return voices


def list_kokoro_voices(settings: EngineSettings) -> List[str]:
    response = _read_json(
        f"{settings.kokoro_url.rstrip('/')}/api/kokoro/voices",
        timeout=15,
    )
    if not isinstance(response, dict) or not isinstance(response.get("voices"), list):
        raise EngineError("Kokoro server returned an invalid voice list")
    voices = [str(voice) for voice in response["voices"]]
    if not voices:
        raise EngineError("Kokoro server returned no voices")
    return voices


def check_kokoro(settings: EngineSettings) -> str:
    voices = list_kokoro_voices(settings)
    if settings.kokoro_voice not in voices:
        raise EngineError(
            f"voice '{settings.kokoro_voice}' is unavailable ({len(voices)} voices found)"
        )
    return f"Kokoro-82M ready ({len(voices)} voices)"


def check_piper(settings: EngineSettings) -> str:
    executable = Path(settings.piper_executable).expanduser()
    if not executable.is_file():
        raise EngineError(f"Piper executable not found: {executable}")
    return f"Piper executable found: {executable.name}"
