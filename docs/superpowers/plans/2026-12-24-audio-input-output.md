# Audio Output and Audio Input Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add local text-to-speech audio deliverables (Story / Summary, three lengths, female or male voice, English / Hindi / Tamil) and make audio uploads a working source.

**Architecture:** A new `services/speech/` module wraps two local engines behind one `synthesize()` call: Kokoro-82M through `sherpa_onnx` for English and Hindi, and Indic Parler-TTS through `transformers` for Tamil. A new operational `renderer.wav_mp3` builds a spoken script from the validated deliverable content, synthesizes WAV, and encodes MP3 with `ffmpeg`. Audio options travel in `output_constraints` and are validated in `normalize_config`.

**Tech Stack:** Python 3.12, FastAPI, `sherpa_onnx` 2.0.4, `transformers` + `torch`, `ffmpeg`, Next.js 15 + TypeScript.

**Spec:** `docs/superpowers/specs/2026-12-24-audio-input-output-design.md`

## Global Constraints

- English only for audio input (Whisper `tiny.en`). Audio output: `en`, `hi`, `ta`.
- Length word budgets at ~140 words/min: Short 130, Middle 360, In-depth 500.
- Voice defaults: `female`; style default `summary`; length default `short`; language default `en`.
- Calm delivery: speed 0.9.
- Story narrates the full content; Summary is trimmed to the chosen budget.
- No cloud service. No model download at runtime.
- A missing model or `ffmpeg` must produce a clear BLOCKED/failed result, never silent audio.
- Renderer exception: `renderer.wav_mp3` may call the local speech service. All other renderers stay pure.

## Review Focus

- A user picks Story with no length value: Story must ignore length and narrate everything.
- A user picks Tamil before the Tamil model is installed: generation must fail with a clear reason, not empty audio.
- Hindi/Tamil text must be spoken in the right script; a script with only citations or gap notes must not produce a silent file.
- A long Story must not exceed the 25,000-character script cap silently.
- A Summary that misses its length band must record a warning, not claim success.

---

### Task 1: Speech module and voice table

**Files:**
- Create: `apps/api/dynamism/services/speech/__init__.py`
- Create: `apps/api/dynamism/services/speech/voices.py`
- Create: `apps/api/dynamism/services/speech/service.py`
- Test: `tests/unit/test_speech_service.py`

**Interfaces:**
- Produces: `VOICES: dict[str, dict[str, Voice]]`, `resolve_voice(language, gender) -> Voice`, `synthesize(text, *, language="en", voice="female", out_format="wav") -> bytes`, `availability() -> dict[str, str]`, `SpeechUnavailable(Exception)`.

- [ ] Write failing tests for the voice table, language validation and availability states.
- [ ] Run the tests; expect ImportError.
- [ ] Implement `voices.py` (Kokoro speaker ids from the official table, Tamil speakers from config) and `service.py` (WAV join, `ffmpeg` MP3 encode, model cache, typed errors).
- [ ] Run the tests; expect PASS.

### Task 2: Kokoro model fetch and real synthesis

**Files:**
- Create: `scripts/fetch_tts_model.py`
- Modify: `models/registry.yaml`

**Interfaces:**
- Produces: `models/tts/kokoro/` with `model.int8.onnx`, `voices.bin`, `tokens.txt`, `espeak-ng-data/`; registry entries `mdl_kokoro_tts`, `mdl_indic_parler_tts`.

- [ ] Run the fetch script for Kokoro.
- [ ] Synthesize one English sentence and one Hindi sentence; check duration > 1 s and sample rate.
- [ ] Add registry entries; confirm health reports `speech_synthesis` without loading the model.

### Task 3: Audio script builder

**Files:**
- Create: `apps/api/dynamism/services/deliverables/audio_script.py`
- Test: `tests/unit/test_audio_script.py`

**Interfaces:**
- Produces: `AUDIO_STYLES`, `AUDIO_LENGTHS`, `AUDIO_VOICES`, `AUDIO_LANGUAGES`, `WORD_BUDGETS`, `build_script(content, *, style, length, language="en", rewriter=None) -> str`.

- [ ] Tests: Story keeps every section and skips citations/gaps; Summary respects budgets and sentence boundaries; bad values raise `ValueError`.
- [ ] Implement; run tests.

### Task 4: Audio renderer

**Files:**
- Modify: `apps/api/dynamism/services/deliverables/renderers.py`
- Test: `tests/unit/test_audio_renderer.py`

**Interfaces:**
- Consumes: `build_script`, `synthesize`.
- Produces: `AudioRenderer` with `id="renderer.wav_mp3"`, formats `("wav","mp3")`, registered as OPERATIONAL.

- [ ] Tests with a stubbed speech function: WAV header and duration validation; missing model raises; summary band warning appears in `details`.
- [ ] Implement renderer and registry change; run tests.

### Task 5: Config, pipeline and catalog

**Files:**
- Modify: `apps/api/dynamism/services/deliverables/service.py` (normalize_config, effective config, render options)
- Modify: `catalog/outputs/aud.tts_narration.yaml` (status active)
- Modify: `apps/api/dynamism/api/v1/deliverables.py` (meta options)
- Test: `tests/unit/test_deliverables_registry.py`, `tests/integration/test_transformations.py`

- [ ] Tests: config validation accepts/rejects the four audio fields; `aud.tts_narration` is selectable and PRODUCTION_READY; blocked-audio assertions updated.
- [ ] Implement; run focused tests.

### Task 6: Web UI

**Files:**
- Modify: `apps/web/components/create/notebook-output-studio.tsx` (audio tile and options)
- Modify: `apps/web/components/create/create-workflow.tsx` (draft state, constraints, payload)
- Modify: `apps/web/lib/deliverable-types.ts` (meta types)
- Modify: `apps/web/components/workspace/multi-output-panel.tsx` (audio player)
- Test: `apps/web/tests/notebook-output-studio.test.tsx`

- [ ] Test: selecting the audio deliverable shows Style, Length, Voice, Language and sends them in `output_constraints`.
- [ ] Implement; run vitest for the changed file, typecheck and build.

### Task 7: Audio input check

**Files:**
- Modify: `apps/web/components/create/notebook-source-studio.tsx` (accept list)
- Test: `tests/integration/test_audio_input.py`

- [ ] Integration test: upload a short WAV; transcript becomes evidence; a Summary generates from it.
- [ ] Confirm picker lists `.wav .mp3 .m4a .flac .ogg`; run test.
