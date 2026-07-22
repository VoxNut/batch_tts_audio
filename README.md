# Batch TTS Audio

Batch TTS Audio generates local MP3 files for selected Anki notes and writes
Anki `[sound:…]` tags into fields you choose. Each note type gets its own
profile, so Japanese and English card layouts can share one add-on without
hard-coded field names.

## Engines

| Engine | Intended use | Requirement |
| --- | --- | --- |
| AivisSpeech | Japanese | A running VOICEVOX-compatible AivisSpeech server |
| Irodori-TTS | Japanese, including reference voices | A running [Irodori-TTS-Server](https://github.com/Aratako/Irodori-TTS-Server) |
| [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) | Natural English (recommended) | The companion fallback server running on port 5051 |
| Piper | Lightweight legacy English fallback | A Piper executable and an ONNX voice model |

`ffmpeg` must be available on `PATH`; the add-on uses it to create compact,
Anki-compatible MP3 files.

## Usage

1. Open **Tools → Batch TTS Audio Settings…**.
2. Configure and check the engines you want to use.
3. Add a profile, select its Anki note type, and choose source/audio fields.
4. In Anki's Browser, select notes.
5. Choose **Generate TTS Audio** from the context menu or press
   <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>V</kbd>.

Generation runs as an Anki background collection operation. Network and model
work no longer blocks the browser UI, and all note changes are grouped into one
undoable operation.

Kokoro expects the configured server to expose `POST /v1/audio/speech` and
`GET /api/kokoro/voices`. This installation's Yomitan fallback server provides
both endpoints at `http://127.0.0.1:5051` through CPU-only ONNX Runtime, so
Irodori retains the GPU. The default English voice is `af_heart`; use
**Load voices** in the Engines tab to choose from all voices exposed by the
server.

### Curated Japanese reference voices

Irodori uses a stable, studio-recorded JVS reference instead of its
unconstrained `none` voice:

- `jvs001_male` — male and the default;
- `jvs002_female` — female.

Use **Load voices** in the Engines tab to discover the reference files installed
on Irodori-TTS-Server, then select either voice. **Check connection** verifies
that the selected file really exists before a batch begins.

The recordings come from the official
[JVS corpus](https://sites.google.com/site/shinnosuketakamichi/research-topics/jvs_corpus),
which contains studio recordings by professional Japanese speakers. Its audio
may be used personally and for non-commercial research, but must not be copied
into this repository or otherwise redistributed. Download the official JVS001
and JVS002 samples locally and place them in the Irodori server's `voices`
folder as `jvs001_male.wav` and `jvs002_female.wav`.

Use one clean, continuous utterance of roughly three to eight seconds for each
reference file. Long samples containing multiple separate utterances or pauses
can leak tonal codec artifacts into very short generated words. This setup uses
the longest uninterrupted passage from each official sample.

Irodori runs with 40 quality steps, linear sampling, and speaker guidance `3.0`.
Short sentences remain a single synthesis request even when they contain `、`;
only text longer than 80 non-space characters is eligible for punctuation-aware
chunking.

## Profiles

A profile contains:

- one note type and primary engine;
- an optional word/expression field pair;
- an optional sentence field pair (including `span.group` sentence splitting);
- one optional additional field pair, which may use another engine.

Field pickers are populated from the selected note type. Two enabled profiles
cannot target the same note type, avoiding ambiguous configuration.

## Caching and performance

Audio filenames include a readable text slug and a hash of every setting that
can affect the waveform. This prevents collisions between speakers, speeds,
models, Irodori voices, Kokoro voices, and server endpoints. Identical requests
are synthesized once per batch and reused across all matching notes.

Existing populated audio fields are skipped by default. Disable that option in
the Engines tab when you intentionally want to replace their audio.

## Upgrading from the original version

Legacy `voicevox`, `speaker_id`, `speed_scale`, and field keys are migrated in
memory to the version 2 schema. Saving the new dialog writes the migrated
configuration through Anki's add-on configuration manager.

## Development

The pure configuration, text, cache, and batch-planning modules can be tested
without launching Anki:

```bash
python -m pip install pytest ruff
ruff check .
ruff format --check .
python -m compileall -q .
pytest
```

Anki/Qt integration lives in `addon.py` and `ui.py`; the remaining modules are
kept independent enough for normal unit testing.
