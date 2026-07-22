from __future__ import annotations

from batch_tts_audio.config import (
    ENGINE_AIVIS,
    ENGINE_IRODORI,
    ENGINE_KOKORO,
    ENGINE_PIPER,
    AppConfig,
    Profile,
    validate_config,
)


def test_legacy_config_migrates_to_current_version() -> None:
    legacy = {
        "voicevox_url": "http://localhost:10101",
        "piper_exe": "piper.exe",
        "skip_filled": False,
        "irodori_voice": "sample",
        "profiles": [
            {
                "name": "Japanese",
                "enabled": True,
                "note_type": "Mining",
                "tts_engine": "voicevox",
                "speaker_id": 123,
                "speed_scale": 1.2,
                "word_field": "Word",
                "audio_field": "Audio",
                "sentence_field": "Sentence",
                "sentence_audio_field": "SentenceAudio",
                "generate_sentence_audio": True,
                "generate_eng_audio": True,
                "eng_field": "English",
                "eng_audio_field": "EnglishAudio",
                "eng_tts_engine": "piper",
                "eng_piper_model": "amy.onnx",
            }
        ],
    }

    config = AppConfig.from_dict(legacy)

    assert config.schema_version == 5
    assert config.skip_populated_fields is False
    assert config.engines.aivis_url == "http://localhost:10101"
    assert config.engines.piper_executable == "piper.exe"
    assert config.engines.irodori_voice == "sample"
    assert config.engines.kokoro_url == "http://127.0.0.1:5051"
    assert config.engines.kokoro_voice == "af_heart"
    profile = config.profiles[0]
    assert profile.primary_engine == ENGINE_AIVIS
    assert profile.aivis_speaker_id == 123
    assert profile.speed == 1.2
    assert profile.word_text_field == "Word"
    assert profile.sentence_audio_field == "SentenceAudio"
    assert profile.extra_engine == ENGINE_PIPER
    assert profile.extra_piper_model == "amy.onnx"


def test_legacy_values_win_over_anki_shallow_merged_defaults() -> None:
    merged = {
        "schema_version": 2,
        "skip_populated_fields": True,
        "engines": {
            "aivis_url": "http://127.0.0.1:10101",
            "piper_executable": "",
        },
        "voicevox_url": "http://192.168.1.8:10101",
        "piper_exe": "C:/tts/piper.exe",
        "skip_filled": False,
        "profiles": [
            {
                "name": "Legacy",
                "note_type": "Mining",
                "tts_engine": "voicevox",
                "word_field": "Word",
                "audio_field": "Audio",
            }
        ],
    }

    config = AppConfig.from_dict(merged)

    assert config.skip_populated_fields is False
    assert config.engines.aivis_url == "http://192.168.1.8:10101"
    assert config.engines.piper_executable == "C:/tts/piper.exe"


def test_current_version_round_trip_is_lossless() -> None:
    original = AppConfig(
        profiles=[
            Profile(
                name="Irodori",
                note_type="Japanese",
                primary_engine=ENGINE_IRODORI,
                word_text_field="Expression",
                word_audio_field="Audio",
                sentence_enabled=False,
            )
        ]
    )

    restored = AppConfig.from_dict(original.to_dict())

    assert restored.to_dict() == original.to_dict()


def test_version_3_random_irodori_voice_migrates_to_curated_male() -> None:
    restored = AppConfig.from_dict(
        {
            "schema_version": 3,
            "engines": {"irodori_voice": "none"},
            "profiles": [],
        }
    )

    assert restored.engines.irodori_voice == "jvs001_male"
    assert restored.engines.irodori_num_steps == 40
    assert restored.engines.irodori_cfg_scale_speaker == 3.0


def test_kokoro_profile_and_settings_round_trip() -> None:
    original = AppConfig(
        profiles=[
            Profile(
                name="English",
                note_type="English Mining",
                primary_engine=ENGINE_KOKORO,
                speed=1.1,
                word_text_field="Word",
                word_audio_field="WordAudio",
                sentence_enabled=False,
            )
        ]
    )
    original.engines.kokoro_url = "http://127.0.0.1:5052"
    original.engines.kokoro_voice = "am_michael"

    restored = AppConfig.from_dict(original.to_dict())

    assert restored.to_dict() == original.to_dict()


def test_validation_rejects_ambiguous_enabled_profiles() -> None:
    fields = {"Mining": {"Word", "Audio"}}
    config = AppConfig(
        profiles=[
            Profile(
                name="One",
                note_type="Mining",
                word_text_field="Word",
                word_audio_field="Audio",
                sentence_enabled=False,
            ),
            Profile(
                name="Two",
                note_type="Mining",
                word_text_field="Word",
                word_audio_field="Audio",
                sentence_enabled=False,
            ),
        ]
    )

    issues = validate_config(config, fields)

    assert any(issue.severity == "error" and "already uses" in issue.message for issue in issues)
