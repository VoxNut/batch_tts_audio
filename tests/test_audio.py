from __future__ import annotations

from batch_tts_audio.audio import audio_filename, extract_sentences, plain_text
from batch_tts_audio.config import ENGINE_AIVIS, ENGINE_KOKORO, EngineSettings
from batch_tts_audio.engines import SynthesisSpec


def test_plain_text_decodes_entities_and_breaks() -> None:
    assert plain_text("猫&nbsp;&amp;<br>犬") == "猫 &\n犬"


def test_extract_sentences_handles_nested_group_spans() -> None:
    value = (
        '<span class="group">今日は<span class="reading">きょう</span>です。</span>'
        '<span class="group extra">明日です。</span>'
    )

    assert extract_sentences(value) == ["今日はきょうです。", "明日です。"]


def test_audio_filename_is_stable_and_voice_specific() -> None:
    settings = EngineSettings()
    first = SynthesisSpec("こんにちは", ENGINE_AIVIS, speaker_id=1, speed=1.0)
    same = SynthesisSpec("こんにちは", ENGINE_AIVIS, speaker_id=1, speed=1.0)
    different_voice = SynthesisSpec("こんにちは", ENGINE_AIVIS, speaker_id=2, speed=1.0)

    assert audio_filename(first, settings) == audio_filename(same, settings)
    assert audio_filename(first, settings) != audio_filename(different_voice, settings)
    assert audio_filename(first, settings).endswith(".mp3")


def test_kokoro_filename_changes_with_voice_and_server() -> None:
    spec = SynthesisSpec("hello", ENGINE_KOKORO, speed=1.0)
    heart = EngineSettings(kokoro_voice="af_heart")
    michael = EngineSettings(kokoro_voice="am_michael")
    other_server = EngineSettings(
        kokoro_voice="af_heart",
        kokoro_url="http://127.0.0.1:5052",
    )

    assert audio_filename(spec, heart) != audio_filename(spec, michael)
    assert audio_filename(spec, heart) != audio_filename(spec, other_server)
