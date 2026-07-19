from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List

from batch_tts_audio.batch import run_batch
from batch_tts_audio.config import AppConfig, Profile


class FakeNote(dict):
    def __init__(self, note_type: str, **fields: str) -> None:
        super().__init__(fields)
        self._note_type = note_type

    def note_type(self) -> Dict[str, str]:
        return {"name": self._note_type}


class FakeCollection:
    def __init__(self, notes: Dict[int, FakeNote]) -> None:
        self.notes = notes
        self.updated: List[FakeNote] = []
        self.undo_name = ""

    def get_note(self, note_id: int) -> FakeNote:
        return self.notes[note_id]

    def update_notes(
        self, notes: Iterable[FakeNote], skip_undo_entry: bool = False
    ) -> Dict[str, Any]:
        self.updated.extend(notes)
        return {"updated": len(self.updated), "skip": skip_undo_entry}

    def add_custom_undo_entry(self, name: str) -> int:
        self.undo_name = name
        return 7

    def merge_undo_entries(self, target: int) -> Dict[str, Any]:
        return {"target": target, "updated": len(self.updated)}


def _config(skip_populated: bool = True) -> AppConfig:
    return AppConfig(
        skip_populated_fields=skip_populated,
        profiles=[
            Profile(
                name="Mining",
                note_type="Mining",
                word_text_field="Word",
                word_audio_field="Audio",
                sentence_enabled=False,
            )
        ],
    )


def test_identical_requests_are_rendered_once_and_reused(tmp_path: Path) -> None:
    collection = FakeCollection(
        {
            1: FakeNote("Mining", Word="猫", Audio=""),
            2: FakeNote("Mining", Word="猫", Audio=""),
        }
    )
    rendered: List[str] = []

    def renderer(spec, settings, destination: Path) -> None:
        rendered.append(spec.text)
        destination.write_bytes(b"x" * 1024)

    result = run_batch(
        collection,
        [1, 2],
        _config(),
        tmp_path,
        renderer=renderer,
    )

    assert rendered == ["猫"]
    assert result.generated_audio == 1
    assert result.updated_notes == 2
    assert collection.notes[1]["Audio"] == collection.notes[2]["Audio"]
    assert collection.notes[1]["Audio"].startswith("[sound:tts_aivis_")
    assert collection.undo_name == "Generate TTS audio"


def test_populated_fields_are_skipped_without_rendering(tmp_path: Path) -> None:
    collection = FakeCollection({1: FakeNote("Mining", Word="猫", Audio="[sound:existing.mp3]")})

    def renderer(spec, settings, destination: Path) -> None:
        raise AssertionError("renderer should not be called")

    result = run_batch(
        collection,
        [1],
        _config(skip_populated=True),
        tmp_path,
        renderer=renderer,
    )

    assert result.skipped_populated_fields == 1
    assert result.updated_notes == 0
    assert collection.notes[1]["Audio"] == "[sound:existing.mp3]"
