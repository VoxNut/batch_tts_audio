"""Configuration schema, legacy migration, and validation."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set

SCHEMA_VERSION = 5

DEFAULT_IRODORI_VOICE = "jvs001_male"

ENGINE_AIVIS = "aivis"
ENGINE_IRODORI = "irodori"
ENGINE_KOKORO = "kokoro"
ENGINE_PIPER = "piper"

ENGINE_LABELS = {
    ENGINE_AIVIS: "AivisSpeech (Japanese)",
    ENGINE_IRODORI: "Irodori-TTS (Japanese)",
    ENGINE_KOKORO: "Kokoro-82M (English)",
    ENGINE_PIPER: "Piper (local model)",
}


def normalize_engine(value: Any, default: str = ENGINE_AIVIS) -> str:
    engine = str(value or "").strip().lower()
    aliases = {
        "voicevox": ENGINE_AIVIS,
        "aivis": ENGINE_AIVIS,
        "aivisspeech": ENGINE_AIVIS,
        "irodori": ENGINE_IRODORI,
        "irodori-tts": ENGINE_IRODORI,
        "kokoro": ENGINE_KOKORO,
        "kokoro-82m": ENGINE_KOKORO,
        "piper": ENGINE_PIPER,
    }
    return aliases.get(engine, default)


def _bounded_float(value: Any, default: float, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _bounded_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


@dataclass
class EngineSettings:
    aivis_url: str = "http://127.0.0.1:10101"
    irodori_url: str = "http://127.0.0.1:8088"
    irodori_model: str = "irodori-tts"
    irodori_voice: str = DEFAULT_IRODORI_VOICE
    irodori_num_steps: int = 40
    irodori_seed: int = 42
    irodori_cfg_scale_speaker: float = 3.0
    kokoro_url: str = "http://127.0.0.1:5051"
    kokoro_voice: str = "af_heart"
    piper_executable: str = ""

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "EngineSettings":
        return cls(
            aivis_url=str(raw.get("aivis_url", cls.aivis_url)).strip(),
            irodori_url=str(raw.get("irodori_url", cls.irodori_url)).strip(),
            irodori_model=(
                str(raw.get("irodori_model", cls.irodori_model)).strip() or cls.irodori_model
            ),
            irodori_voice=(
                str(raw.get("irodori_voice", cls.irodori_voice)).strip() or cls.irodori_voice
            ),
            irodori_num_steps=_bounded_int(
                raw.get("irodori_num_steps"), cls.irodori_num_steps, 4, 100
            ),
            irodori_seed=_bounded_int(raw.get("irodori_seed"), cls.irodori_seed, 0, 2_147_483_647),
            irodori_cfg_scale_speaker=_bounded_float(
                raw.get("irodori_cfg_scale_speaker"),
                cls.irodori_cfg_scale_speaker,
                0.0,
                10.0,
            ),
            kokoro_url=str(raw.get("kokoro_url", cls.kokoro_url)).strip(),
            kokoro_voice=(
                str(raw.get("kokoro_voice", cls.kokoro_voice)).strip() or cls.kokoro_voice
            ),
            piper_executable=str(raw.get("piper_executable", "")).strip(),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "aivis_url": self.aivis_url,
            "irodori_url": self.irodori_url,
            "irodori_model": self.irodori_model,
            "irodori_voice": self.irodori_voice,
            "irodori_num_steps": self.irodori_num_steps,
            "irodori_seed": self.irodori_seed,
            "irodori_cfg_scale_speaker": self.irodori_cfg_scale_speaker,
            "kokoro_url": self.kokoro_url,
            "kokoro_voice": self.kokoro_voice,
            "piper_executable": self.piper_executable,
        }


@dataclass
class Profile:
    name: str = "New profile"
    enabled: bool = True
    note_type: str = ""

    primary_engine: str = ENGINE_AIVIS
    aivis_speaker_id: int = 888_753_760
    speed: float = 1.0
    piper_model: str = ""

    word_text_field: str = ""
    word_audio_field: str = ""

    sentence_enabled: bool = True
    sentence_text_field: str = ""
    sentence_audio_field: str = ""

    extra_enabled: bool = False
    extra_text_field: str = ""
    extra_audio_field: str = ""
    extra_engine: str = ENGINE_KOKORO
    extra_piper_model: str = ""

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Profile":
        return cls(
            name=str(raw.get("name", "New profile")).strip() or "New profile",
            enabled=bool(raw.get("enabled", True)),
            note_type=str(raw.get("note_type", "")).strip(),
            primary_engine=normalize_engine(raw.get("primary_engine", raw.get("tts_engine"))),
            aivis_speaker_id=_bounded_int(
                raw.get("aivis_speaker_id", raw.get("speaker_id")),
                888_753_760,
                0,
                2_147_483_647,
            ),
            speed=_bounded_float(raw.get("speed", raw.get("speed_scale")), 1.0, 0.25, 4.0),
            piper_model=str(raw.get("piper_model", "")).strip(),
            word_text_field=str(raw.get("word_text_field", raw.get("word_field", ""))).strip(),
            word_audio_field=str(raw.get("word_audio_field", raw.get("audio_field", ""))).strip(),
            sentence_enabled=bool(
                raw.get(
                    "sentence_enabled",
                    raw.get("generate_sentence_audio", True),
                )
            ),
            sentence_text_field=str(
                raw.get("sentence_text_field", raw.get("sentence_field", ""))
            ).strip(),
            sentence_audio_field=str(raw.get("sentence_audio_field", "")).strip(),
            extra_enabled=bool(raw.get("extra_enabled", raw.get("generate_eng_audio", False))),
            extra_text_field=str(raw.get("extra_text_field", raw.get("eng_field", ""))).strip(),
            extra_audio_field=str(
                raw.get("extra_audio_field", raw.get("eng_audio_field", ""))
            ).strip(),
            extra_engine=normalize_engine(
                raw.get("extra_engine", raw.get("eng_tts_engine")),
                default=ENGINE_KOKORO,
            ),
            extra_piper_model=str(
                raw.get("extra_piper_model", raw.get("eng_piper_model", ""))
            ).strip(),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "enabled": self.enabled,
            "note_type": self.note_type,
            "primary_engine": self.primary_engine,
            "aivis_speaker_id": self.aivis_speaker_id,
            "speed": self.speed,
            "piper_model": self.piper_model,
            "word_text_field": self.word_text_field,
            "word_audio_field": self.word_audio_field,
            "sentence_enabled": self.sentence_enabled,
            "sentence_text_field": self.sentence_text_field,
            "sentence_audio_field": self.sentence_audio_field,
            "extra_enabled": self.extra_enabled,
            "extra_text_field": self.extra_text_field,
            "extra_audio_field": self.extra_audio_field,
            "extra_engine": self.extra_engine,
            "extra_piper_model": self.extra_piper_model,
        }

    def duplicate(self, name: Optional[str] = None) -> "Profile":
        return replace(self, name=name or f"{self.name} copy")


@dataclass
class AppConfig:
    schema_version: int = SCHEMA_VERSION
    skip_populated_fields: bool = True
    engines: EngineSettings = field(default_factory=EngineSettings)
    profiles: List[Profile] = field(default_factory=list)

    @classmethod
    def from_dict(cls, raw: Optional[Mapping[str, Any]]) -> "AppConfig":
        source: Mapping[str, Any] = raw or {}
        try:
            source_schema = int(source.get("schema_version", 0))
        except (TypeError, ValueError):
            source_schema = 0
        engine_source = dict(source.get("engines", {}) or {})

        # Anki shallow-merges config.json into the user's legacy config. That can
        # make an old config look like version 2 while its original flat keys are
        # still the authoritative values, so detect the legacy shape directly.
        legacy_keys = {
            "voicevox_url",
            "kokoro_url",
            "piper_exe",
            "skip_filled",
        }
        profiles_raw = source.get("profiles", []) or []
        has_legacy_profile = any(
            isinstance(item, Mapping)
            and any(
                key in item
                for key in (
                    "tts_engine",
                    "speaker_id",
                    "speed_scale",
                    "word_field",
                    "audio_field",
                    "generate_eng_audio",
                )
            )
            for item in profiles_raw
        )
        is_legacy = bool(legacy_keys.intersection(source)) or has_legacy_profile

        # Legacy global keys from the original one-file add-on.
        legacy_engines = {
            "aivis_url": source.get(
                "voicevox_url",
                source.get("kokoro_url", "http://127.0.0.1:10101"),
            ),
            "irodori_url": source.get("irodori_url", "http://127.0.0.1:8088"),
            "irodori_model": source.get("irodori_model", "irodori-tts"),
            "irodori_voice": source.get("irodori_voice", DEFAULT_IRODORI_VOICE),
            "irodori_num_steps": source.get("irodori_num_steps", 40),
            "irodori_seed": source.get("irodori_seed", 42),
            "irodori_cfg_scale_speaker": source.get("irodori_cfg_scale_speaker", 3.0),
            # The original add-on used a flat ``kokoro_url`` key as an
            # Aivis-compatible Japanese fallback, so do not reuse that legacy
            # value for the new English Kokoro server.
            "kokoro_url": "http://127.0.0.1:5051",
            "kokoro_voice": "af_heart",
            "piper_executable": source.get(
                "piper_executable",
                source.get("piper_exe", ""),
            ),
        }
        for key, value in legacy_engines.items():
            if is_legacy:
                engine_source[key] = value
            else:
                engine_source.setdefault(key, value)

        # Version 3 used Irodori's ``none`` voice, which generates an
        # unconstrained speaker. Migrate it to the curated local male reference
        # so repeated batches and Yomitan lookups keep one stable identity.
        if source_schema < 4 and str(engine_source.get("irodori_voice", "")).strip().lower() in {
            "",
            "none",
        }:
            engine_source["irodori_voice"] = DEFAULT_IRODORI_VOICE

        # Version 4 used a speed-oriented 24-step sampler with strong speaker
        # guidance. Short cloned words exposed codec tones, so move old configs
        # to the model's full quality sampler and gentler reference guidance.
        if source_schema < 5:
            if _bounded_int(engine_source.get("irodori_num_steps"), 40, 4, 100) <= 24:
                engine_source["irodori_num_steps"] = 40
            engine_source.setdefault("irodori_cfg_scale_speaker", 3.0)

        if not profiles_raw and source.get("note_type"):
            profiles_raw = [source]

        if is_legacy:
            skip_populated_fields = bool(source.get("skip_filled", True))
        else:
            skip_populated_fields = bool(source.get("skip_populated_fields", True))

        return cls(
            schema_version=SCHEMA_VERSION,
            skip_populated_fields=skip_populated_fields,
            engines=EngineSettings.from_dict(engine_source),
            profiles=[Profile.from_dict(item) for item in profiles_raw],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "skip_populated_fields": self.skip_populated_fields,
            "engines": self.engines.to_dict(),
            "profiles": [profile.to_dict() for profile in self.profiles],
        }


@dataclass(frozen=True)
class ConfigIssue:
    severity: str
    message: str


def validate_config(
    config: AppConfig,
    note_fields: Optional[Mapping[str, Set[str]]] = None,
) -> List[ConfigIssue]:
    issues: List[ConfigIssue] = []
    enabled_note_types: Set[str] = set()

    for index, profile in enumerate(config.profiles, start=1):
        label = profile.name or f"Profile {index}"
        if not profile.name.strip():
            issues.append(ConfigIssue("error", f"Profile {index} needs a name."))
        if not profile.enabled:
            continue
        if not profile.note_type:
            issues.append(ConfigIssue("error", f"{label}: choose a note type."))
            continue
        if profile.note_type in enabled_note_types:
            issues.append(
                ConfigIssue(
                    "error",
                    f"{label}: another enabled profile already uses '{profile.note_type}'.",
                )
            )
        enabled_note_types.add(profile.note_type)

        mappings = [
            ("word", profile.word_text_field, profile.word_audio_field, True),
            (
                "sentence",
                profile.sentence_text_field,
                profile.sentence_audio_field,
                profile.sentence_enabled,
            ),
            (
                "additional audio",
                profile.extra_text_field,
                profile.extra_audio_field,
                profile.extra_enabled,
            ),
        ]
        active_mapping_count = 0
        for mapping_name, source_field, target_field, active in mappings:
            if not active:
                continue
            if source_field or target_field:
                active_mapping_count += 1
                if not source_field or not target_field:
                    issues.append(
                        ConfigIssue(
                            "error",
                            f"{label}: {mapping_name} needs both source and audio fields.",
                        )
                    )
        if not active_mapping_count:
            issues.append(ConfigIssue("error", f"{label}: configure at least one field pair."))

        available = note_fields.get(profile.note_type) if note_fields else None
        if note_fields is not None and available is None:
            issues.append(
                ConfigIssue(
                    "warning",
                    f"{label}: note type '{profile.note_type}' was not found.",
                )
            )
        elif available is not None:
            referenced: Iterable[str] = (
                profile.word_text_field,
                profile.word_audio_field,
                profile.sentence_text_field if profile.sentence_enabled else "",
                profile.sentence_audio_field if profile.sentence_enabled else "",
                profile.extra_text_field if profile.extra_enabled else "",
                profile.extra_audio_field if profile.extra_enabled else "",
            )
            for field_name in referenced:
                if field_name and field_name not in available:
                    issues.append(
                        ConfigIssue(
                            "error",
                            f"{label}: field '{field_name}' does not exist on "
                            f"'{profile.note_type}'.",
                        )
                    )

        used_engines = {profile.primary_engine}
        if profile.extra_enabled:
            used_engines.add(profile.extra_engine)
        if ENGINE_PIPER in used_engines and not config.engines.piper_executable:
            issues.append(ConfigIssue("warning", f"{label}: Piper executable is not set."))
        if profile.primary_engine == ENGINE_PIPER and not profile.piper_model:
            issues.append(ConfigIssue("warning", f"{label}: primary Piper model is not set."))
        if (
            profile.extra_enabled
            and profile.extra_engine == ENGINE_PIPER
            and not profile.extra_piper_model
        ):
            issues.append(ConfigIssue("warning", f"{label}: additional Piper model is not set."))

    return issues
