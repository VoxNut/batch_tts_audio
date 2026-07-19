"""Batch planning and execution, independent from Qt widgets."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from .audio import (
    AudioConversionError,
    audio_filename,
    cached_audio,
    extract_sentences,
    plain_text,
    render_to_mp3,
)
from .config import ENGINE_PIPER, AppConfig, EngineSettings, Profile
from .engines import EngineError, SynthesisSpec

ProgressCallback = Callable[[str, int, int], None]
CancelCallback = Callable[[], bool]
RenderCallback = Callable[[SynthesisSpec, EngineSettings, Path], None]


@dataclass
class NotePlan:
    note: Any
    fields: Dict[str, List[SynthesisSpec]] = field(default_factory=dict)


@dataclass
class BatchPlan:
    notes: List[NotePlan] = field(default_factory=list)
    requests: List[SynthesisSpec] = field(default_factory=list)
    matched_notes: int = 0
    unmatched_notes: int = 0
    skipped_populated_fields: int = 0
    warnings: List[str] = field(default_factory=list)


@dataclass
class BatchResult:
    changes: Any
    selected_notes: int
    matched_notes: int = 0
    updated_notes: int = 0
    generated_audio: int = 0
    reused_audio: int = 0
    failed_audio: int = 0
    field_assignments: int = 0
    skipped_populated_fields: int = 0
    unmatched_notes: int = 0
    cancelled: bool = False
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    def summary(self) -> str:
        lines = [
            "Batch audio generation finished.",
            "",
            f"Selected notes: {self.selected_notes}",
            f"Matched notes: {self.matched_notes}",
            f"Updated notes: {self.updated_notes}",
            f"New audio files: {self.generated_audio}",
            f"Cache hits: {self.reused_audio}",
            f"Audio failures: {self.failed_audio}",
            f"Audio fields written: {self.field_assignments}",
        ]
        if self.skipped_populated_fields:
            lines.append(f"Skipped populated fields: {self.skipped_populated_fields}")
        if self.unmatched_notes:
            lines.append(f"Notes without a profile: {self.unmatched_notes}")
        if self.cancelled:
            lines.extend(["", "Cancelled; completed audio was kept."])
        if self.warnings:
            lines.extend(["", "Warnings:"])
            lines.extend(f"• {warning}" for warning in self.warnings[:8])
            if len(self.warnings) > 8:
                lines.append(f"• …and {len(self.warnings) - 8} more")
        if self.errors:
            lines.extend(["", "Errors:"])
            lines.extend(f"• {error}" for error in self.errors[:8])
            if len(self.errors) > 8:
                lines.append(f"• …and {len(self.errors) - 8} more")
        return "\n".join(lines)


def _make_spec(
    text: str,
    profile: Profile,
    extra: bool = False,
) -> SynthesisSpec:
    engine = profile.extra_engine if extra else profile.primary_engine
    piper_model = profile.extra_piper_model if extra else profile.piper_model
    return SynthesisSpec(
        text=text,
        engine=engine,
        speaker_id=profile.aivis_speaker_id,
        speed=profile.speed,
        piper_model=piper_model if engine == ENGINE_PIPER else "",
    )


def _note_has_field(note: Any, field_name: str) -> bool:
    try:
        return bool(field_name) and field_name in note
    except (KeyError, TypeError):
        return False


def _field_is_populated(note: Any, field_name: str) -> bool:
    try:
        return bool(str(note[field_name]).strip())
    except (KeyError, TypeError):
        return False


def _mapping_text(
    note: Any,
    source_field: str,
    target_field: str,
    profile: Profile,
    config: AppConfig,
    plan: BatchPlan,
    sentence: bool = False,
    extra: bool = False,
) -> Optional[List[SynthesisSpec]]:
    label = profile.name
    if not source_field or not target_field:
        return None
    if not _note_has_field(note, source_field):
        warning = f"{label}: source field '{source_field}' was not found."
        if warning not in plan.warnings:
            plan.warnings.append(warning)
        return None
    if not _note_has_field(note, target_field):
        warning = f"{label}: audio field '{target_field}' was not found."
        if warning not in plan.warnings:
            plan.warnings.append(warning)
        return None
    if config.skip_populated_fields and _field_is_populated(note, target_field):
        plan.skipped_populated_fields += 1
        return None

    raw_value = str(note[source_field])
    texts = extract_sentences(raw_value) if sentence else [plain_text(raw_value)]
    texts = [text for text in texts if text]
    if not texts:
        return None
    return [_make_spec(text, profile, extra=extra) for text in texts]


def build_batch_plan(
    collection: Any,
    note_ids: Sequence[int],
    config: AppConfig,
) -> BatchPlan:
    plan = BatchPlan()
    profile_by_note_type: Dict[str, Profile] = {}
    for profile in config.profiles:
        if profile.enabled and profile.note_type:
            profile_by_note_type.setdefault(profile.note_type, profile)

    ordered_requests: Dict[SynthesisSpec, None] = {}
    for note_id in note_ids:
        note = collection.get_note(note_id)
        note_type = note.note_type()
        note_type_name = str(note_type.get("name", ""))
        profile = profile_by_note_type.get(note_type_name)
        if profile is None:
            plan.unmatched_notes += 1
            continue
        plan.matched_notes += 1
        note_plan = NotePlan(note=note)

        word_specs = _mapping_text(
            note,
            profile.word_text_field,
            profile.word_audio_field,
            profile,
            config,
            plan,
        )
        if word_specs:
            note_plan.fields[profile.word_audio_field] = word_specs

        if profile.sentence_enabled:
            sentence_specs = _mapping_text(
                note,
                profile.sentence_text_field,
                profile.sentence_audio_field,
                profile,
                config,
                plan,
                sentence=True,
            )
            if sentence_specs:
                note_plan.fields[profile.sentence_audio_field] = sentence_specs

        if profile.extra_enabled:
            extra_specs = _mapping_text(
                note,
                profile.extra_text_field,
                profile.extra_audio_field,
                profile,
                config,
                plan,
                extra=True,
            )
            if extra_specs:
                note_plan.fields[profile.extra_audio_field] = extra_specs

        if not note_plan.fields:
            continue
        plan.notes.append(note_plan)
        for specs in note_plan.fields.values():
            for spec in specs:
                ordered_requests.setdefault(spec, None)

    plan.requests = list(ordered_requests)
    return plan


def _empty_changes(collection: Any) -> Any:
    return collection.update_notes([], skip_undo_entry=True)


def run_batch(
    collection: Any,
    note_ids: Sequence[int],
    config: AppConfig,
    media_dir: Path,
    progress: Optional[ProgressCallback] = None,
    is_cancelled: Optional[CancelCallback] = None,
    renderer: RenderCallback = render_to_mp3,
) -> BatchResult:
    plan = build_batch_plan(collection, note_ids, config)
    result = BatchResult(
        changes=_empty_changes(collection),
        selected_notes=len(note_ids),
        matched_notes=plan.matched_notes,
        skipped_populated_fields=plan.skipped_populated_fields,
        unmatched_notes=plan.unmatched_notes,
        warnings=plan.warnings,
    )
    if not plan.requests:
        return result

    tags: Dict[SynthesisSpec, str] = {}
    total = len(plan.requests)
    for index, spec in enumerate(plan.requests, start=1):
        if is_cancelled and is_cancelled():
            result.cancelled = True
            break
        label_text = plain_text(spec.text).replace("\n", " ")
        if progress:
            progress(
                f"Generating {index}/{total}: {label_text[:60]}",
                index - 1,
                total,
            )
        filename = audio_filename(spec, config.engines)
        destination = media_dir / filename
        if cached_audio(destination):
            result.reused_audio += 1
            tags[spec] = f"[sound:{filename}]"
            continue
        try:
            renderer(spec, config.engines, destination)
            if not cached_audio(destination):
                raise AudioConversionError("audio file was not created")
            result.generated_audio += 1
            tags[spec] = f"[sound:{filename}]"
        except (EngineError, AudioConversionError, OSError) as error:
            result.failed_audio += 1
            message = f"{label_text[:40]}: {error}"
            result.errors.append(message)

    if progress:
        progress("Writing audio fields…", total, total)

    updated_notes: List[Any] = []
    for note_plan in plan.notes:
        changed = False
        for target_field, specs in note_plan.fields.items():
            field_tags = [tags[spec] for spec in specs if spec in tags]
            if not field_tags:
                continue
            new_value = "".join(field_tags)
            if str(note_plan.note[target_field]) != new_value:
                note_plan.note[target_field] = new_value
                result.field_assignments += 1
                changed = True
        if changed:
            updated_notes.append(note_plan.note)

    if updated_notes:
        undo_target = collection.add_custom_undo_entry("Generate TTS audio")
        collection.update_notes(updated_notes)
        result.changes = collection.merge_undo_entries(undo_target)
        result.updated_notes = len(updated_notes)

    return result
