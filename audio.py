"""Text extraction, deterministic cache names, and audio conversion."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from contextlib import suppress
from pathlib import Path
from typing import Any, List

from .config import EngineSettings
from .engines import EngineError, SynthesisSpec, synthesis_fingerprint, synthesize

_INVALID_FILENAME = re.compile(r"[\\/:*?\"<>|\x00-\x1f\s]+")
_TAG = re.compile(r"<[^>]+>")
_BREAK = re.compile(r"<(?:br\s*/?|/p|/div)\s*>", re.IGNORECASE)
_GROUP_OPEN = re.compile(
    r"<span\b[^>]*class=[\"'][^\"']*\bgroup\b[^\"']*[\"'][^>]*>",
    re.IGNORECASE,
)
_SPAN_OPEN = re.compile(r"<span\b[^>]*>", re.IGNORECASE)
_SPAN_CLOSE = re.compile(r"</span\s*>", re.IGNORECASE)


class AudioConversionError(RuntimeError):
    pass


def plain_text(value: str) -> str:
    """Convert the subset of HTML commonly found in Anki fields to text."""
    if not value:
        return ""
    with_breaks = _BREAK.sub("\n", value)
    without_tags = _TAG.sub("", with_breaks)
    decoded = html.unescape(without_tags).replace("\xa0", " ")
    lines = [re.sub(r"[\t\r\f\v ]+", " ", line).strip() for line in decoded.split("\n")]
    return "\n".join(line for line in lines if line).strip()


def extract_sentences(value: str) -> List[str]:
    """Extract Senren-style ``span.group`` sentences, with a plain fallback."""
    if not value or not value.strip():
        return []

    sentences: List[str] = []
    for match in _GROUP_OPEN.finditer(value):
        start = match.end()
        depth = 1
        position = start
        while depth > 0:
            next_open = _SPAN_OPEN.search(value, position)
            next_close = _SPAN_CLOSE.search(value, position)
            if next_close is None:
                break
            if next_open is not None and next_open.start() < next_close.start():
                depth += 1
                position = next_open.end()
                continue
            depth -= 1
            if depth == 0:
                sentence = plain_text(value[start : next_close.start()])
                if sentence:
                    sentences.append(sentence)
            position = next_close.end()

    if sentences:
        return sentences
    fallback = plain_text(value)
    return [fallback] if fallback else []


def audio_filename(spec: SynthesisSpec, settings: EngineSettings) -> str:
    fingerprint = {
        "text": spec.text,
        "voice": synthesis_fingerprint(spec, settings),
    }
    digest = hashlib.sha256(
        json.dumps(
            fingerprint,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()[:12]
    slug = _INVALID_FILENAME.sub("_", plain_text(spec.text)).strip("._")
    slug = slug[:48] or "audio"
    return f"tts_{spec.engine}_{slug}_{digest}.mp3"


def cached_audio(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size > 512
    except OSError:
        return False


def _startup_info() -> Any:
    if os.name != "nt":
        return None
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return info


def require_ffmpeg() -> str:
    executable = shutil.which("ffmpeg")
    if not executable:
        raise AudioConversionError("ffmpeg was not found. Install it and add it to PATH.")
    return executable


def render_to_mp3(
    spec: SynthesisSpec,
    settings: EngineSettings,
    destination: Path,
) -> None:
    """Synthesize and atomically install an MP3 in Anki's media folder."""
    ffmpeg = require_ffmpeg()
    try:
        wav = synthesize(spec, settings)
    except EngineError:
        raise

    destination.parent.mkdir(parents=True, exist_ok=True)
    temp_path = ""
    try:
        with tempfile.NamedTemporaryFile(
            suffix=".mp3", delete=False, dir=str(destination.parent)
        ) as temp:
            temp_path = temp.name
        completed = subprocess.run(
            [
                ffmpeg,
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                "pipe:0",
                "-codec:a",
                "libmp3lame",
                "-qscale:a",
                "2",
                "-ar",
                "44100",
                temp_path,
            ],
            input=wav,
            capture_output=True,
            timeout=120,
            startupinfo=_startup_info(),
        )
        if completed.returncode:
            stderr = completed.stderr.decode("utf-8", errors="replace").strip()
            raise AudioConversionError(f"ffmpeg failed: {stderr[:500]}")
        if not cached_audio(Path(temp_path)):
            raise AudioConversionError("ffmpeg produced an empty MP3")
        os.replace(temp_path, destination)
        temp_path = ""
    except subprocess.TimeoutExpired as error:
        raise AudioConversionError("ffmpeg conversion timed out") from error
    except OSError as error:
        raise AudioConversionError(str(error)) from error
    finally:
        if temp_path:
            with suppress(OSError):
                os.unlink(temp_path)
