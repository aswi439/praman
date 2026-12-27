# Video Overview Output Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the local, offline Video Overview output (`vid.explainer_video`) that renders Narration-synced animated slides (text, diagrams, charts) to MP4 with selectable video style, animation style, voice and length.

**Architecture:** A deterministic scene planner (`video_plan.py`) turns validated content into scenes. Per-scene narration is synthesized with the existing `services/speech` voices, so each scene's real audio length sets its screen time. A new `services/video/` package draws 1280x720 frames with Pillow themes and animation styles and pipes raw frames plus the narration WAV into one `ffmpeg` process (H.264 + AAC MP4). `VideoRenderer` (`renderer.mp4`) becomes the second documented renderer exception.

**Tech Stack:** Python 3.12, FastAPI, Pillow 11, `ffmpeg`/`ffprobe` 9, existing `services/speech` (Kokoro / Indic Tiny TTS), Next.js 15 + TypeScript.

**Spec:** `docs/superpowers/specs/2026-12-24-video-output-design.md`

## Global Constraints

- Local and offline only. No cloud service. No new model download and no new Python package.
- Video: MP4, 1280x720, 24 fps, H.264 `yuv420p`, CRF 23, preset `veryfast`, AAC 128 kbps, `+faststart`.
- Config fields and defaults: `video_style` (`editorial` | `midnight` | `paper`, default `editorial`), `video_animation` (`calm` | `buildup` | `kinetic`, default `calm`), `video_length` (`short` | `middle` | `indepth`, default `short`), `video_voice` (`female` | `male`, default `female`), `video_language` (`en` | `hi` | `ta`, default `en`).
- Word budgets at ~140 words/min: Short 130, Middle 360, In-depth 500. Accepted duration bands in seconds: Short 5–75, Middle 100–215, In-depth 190–275.
- Narration cap: 8,000 characters. Voices: calm speed 0.9, 0.35 s pause between scenes.
- Scene kinds: `title`, `statement`, `steps`, `metrics`, `chart`, `comparison`.
- First active deliverable: `vid.explainer_video` only. `vid.animated_diagram` and `vid.social_vertical_clip` stay draft.
- Missing speech model or `ffmpeg` gives a clear failed/BLOCKED result, never empty or placeholder MP4 bytes.
- Do not create git commits unless the user asks.

## Review Focus

- A user picks Hindi or Tamil: the frames must show real glyphs, not boxes; a missing language font fails with a clear message.
- A scene's narration is rewritten to Hindi/Tamil and contains a number that is not in the content: that sentence must be dropped, and an empty scene must disappear.
- A user picks Middle or In-depth: total narration stays near the word budget and the MP4 duration falls in the chosen band, or validation records a warning.
- Content with only citations, gaps or notes, or a very long source: render must fail with a clear message, not hang or write a 0-byte MP4.
- `ffmpeg` fails halfway through encoding: render must raise a clear error and return no partial file, and temp files must be cleaned.

---

### Task 1: Config fields, validation, API request and meta options

**Files:**
- Modify: `apps/api/dynamism/services/deliverables/service.py` (constants near line 148, `normalize_config` around line 295, `output_constraints` fallback around line 1427)
- Modify: `apps/api/dynamism/api/v1/deliverables.py` (`TransformationCreate`, `deliverable_meta`, new `_video_availability`)
- Modify: `apps/api/dynamism/services/deliverables/content.py` (metadata copy around line 409)
- Modify: `apps/web/lib/api.ts`, `apps/web/lib/deliverable-types.ts`
- Modify: `tests/phase09_helpers.py` (`submit_transformation` config map)
- Test: `tests/unit/test_video_config.py`, `tests/integration/test_transformations.py` (meta assertions)

**Interfaces:**
- Produces: `normalize_config` returns `video_style`, `video_animation`, `video_length`, `video_voice`, `video_language`; meta `options` has `video_styles`, `video_animations`, `video_lengths`, `video_voices`, `video_languages` (each `{value, label}`) and `video_availability: dict[str, str]` with `en`, `hi`, `ta`, `ffmpeg` entries (`"ok"` or a reason).

- [ ] **Step 1:** Write failing unit tests in `tests/unit/test_video_config.py`: defaults for all five fields; valid values pass through; each bad value raises `DynamismError` with the field name and message `Video style` / `Video animation` / `Video length` / `Video voice` / `Video language`.
- [ ] **Step 2:** Run `PYTHONPATH=apps/api:. ./.venv/Scripts/python.exe -m pytest tests/unit/test_video_config.py -q`; expect failure because validation is missing.
- [ ] **Step 3:** Add `VIDEO_*_VALUES` constants, validation and defaults in `service.py`; copy video fields from `output_constraints` when config values are empty; add the five request fields and meta option lists plus `_video_availability()` checking `speech_service.availability()` and `shutil.which("ffmpeg")`; copy video fields into content metadata for the three `vid.*` definitions; add the five fields to `api.ts`, meta types to `deliverable-types.ts`, and video keys to `tests/phase09_helpers.py`.
- [ ] **Step 4:** Run the unit test and `tests/integration/test_transformations.py::test_catalogue_meta_and_definition_api`; expect PASS.

### Task 2: Scene planner

**Files:**
- Create: `apps/api/dynamism/services/deliverables/video_plan.py`
- Test: `tests/unit/test_video_plan.py`

**Interfaces:**
- Consumes: `audio_script.py` skip rules and `_ground_numbers`-style number check; `services/speech/rewrite.py::rewrite_for_audio`.
- Produces:
  - Constants: `VIDEO_STYLES = ("editorial", "midnight", "paper")`, `VIDEO_ANIMATIONS = ("calm", "buildup", "kinetic")`, `VIDEO_LENGTHS = ("short", "middle", "indepth")`, `VIDEO_VOICES = ("female", "male")`, `VIDEO_LANGUAGES = ("en", "hi", "ta")`, `VIDEO_WORD_BUDGETS = {"short": 130, "middle": 360, "indepth": 500}`, `VIDEO_LENGTH_BANDS = {"short": (5, 75), "middle": (100, 215), "indepth": (190, 275)}`, `MAX_VIDEO_SCRIPT_CHARS = 8000`.
  - `@dataclass Scene`: `id: str`, `kind: str`, `title: str`, `narration: str`, `visual: dict[str, Any]`, `word_budget: int`.
  - `build_scenes(content: dict[str, Any], *, length: str = "short", language: str = "en", rewriter: Rewriter | None = None) -> list[Scene]`.
- Rules: title scene first from content title; blocks map paragraph/quote -> `statement`, list/checklist/steps -> `steps`, key_values/metrics -> `metrics`, chart -> `chart`, two lists in one section -> `comparison`; code only as `statement` card when alone in a section; skip sections like audio; trim to word budget at sentence boundaries; one rewrite pass on the full narration when language differs from content language or is `hi`/`ta`; ground numbers; redistribute rewritten sentences to scenes by word budget; drop empty scenes; raise `ValueError` when no scenes remain or script over 8,000 characters.

- [ ] **Step 1:** Write failing tests: title first; skip citations/gaps/notes; each block kind maps to its scene kind; Short/Middle/In-depth narration stays within budget; trimming never cuts a sentence; unsupported number is dropped after rewrite; scene with no narration is dropped; bad length raises `ValueError`; over-cap content raises `ValueError`.
- [ ] **Step 2:** Run `pytest tests/unit/test_video_plan.py -q`; expect ImportError.
- [ ] **Step 3:** Implement `video_plan.py`.
- [ ] **Step 4:** Run tests; expect PASS; run `tests/unit/test_audio_script.py` to confirm no audio regression.

### Task 3: Fun with frames (themes, layouts, fonts)

**Files:**
- Create: `apps/api/dynamism/services/video/__init__.py`
- Create: `apps/api/dynamism/services/video/frames.py`
- Test: `tests/unit/test_video_frames.py`

**Interfaces:**
- Consumes: `Scene` from Task 2; palettes/color helpers and font discovery from `services/deliverables/infographics.py`.
- Produces:
  - `FRAME_WIDTH = 1280`, `FRAME_HEIGHT = 720`, `FRAME_RATE = 24`.
  - `THEMES: dict[str, dict[str, str]]` with background, surface, ink, muted, accent, accent2 for `editorial`, `midnight`, `paper`.
  - `resolve_font(language: str, *, bold: bool = False) -> Path`; raises `VideoRenderError` if no installed font has the needed glyphs.
  - `draw_scene(scene: Scene, *, theme: str, animation: str, progress: float, reveal: float, font_language: str) -> PIL.Image.Image` returning a 1280x720 RGB frame; `progress` in 0..1 is position in the scene, `reveal` in 0..1 is the reveal amount for the Build-up animation. Pure function.
  - `VideoRenderError(Exception)` in `services/video/__init__.py`.

- [ ] **Step 1:** Write failing tests: every scene kind × theme returns 1280x720 RGB; text never renders outside the safe margin (test via a long-text scene and a helper `text_fits` or bounding check); each animation style changes the early frame vs the hold frame; Hindi and Tamil sample strings produce non-blank glyph pixels with the resolved font (skip with a message if the font is missing on the machine).
- [ ] **Step 2:** Run `pytest tests/unit/test_video_frames.py -q`; expect ImportError.
- [ ] **Step 3:** Implement `frames.py`: theme tables, background + static layer cache keyed by `(scene id, theme, kind)`, layout functions per scene kind (title, statement with metric callouts, numbered step cards or timeline, metric cards, bar/line chart, two-column comparison), text wrapping by measured width, and `ease_out_cubic`.
- [ ] **Step 4:** Run tests; expect PASS.

### Task 4: Animation styles

**Files:**
- Modify: `apps/api/dynamism/services/video/frames.py`
- Test: `tests/unit/test_video_frames.py`

**Interfaces:**
- Produces: `scene_frames(scene, *, theme, animation, duration_seconds, fps=24, font_language) -> Iterator[bytes]` yielding raw RGB24 frames of exactly `round(duration_seconds * fps)` bytes-frames. Entry animation takes 1.2–1.8 s then holds; bottom progress bar advances with scene time.

- [ ] **Step 1:** Write failing tests: frame count equals `round(duration * 24)`; frame bytes length equals `1280 * 720 * 3`; first frame differs from a late frame for each animation style; `calm` and `kinetic` hold steady after 2 s (small pixel diff); `buildup` reveals items in order (early frame has fewer drawn item regions than the hold frame).
- [ ] **Step 2:** Run tests; expect failure.
- [ ] **Step 3:** Implement reveal schedules: `calm` fade + stagger rise, `buildup` sequential item draw and connector/chart grow, `kinetic` scale-in title, slide bullets and keyword/number sweep; add the thin progress bar.
- [ ] **Step 4:** Run tests; expect PASS; time `scene_frames` for a 15 s scene and record the result in the task note.

### Task 5: Speech timing, MP4 encode, renderer

**Files:**
- Create: `apps/api/dynamism/services/video/encode.py`
- Create: `apps/api/dynamism/services/video/narration.py`
- Modify: `apps/api/dynamism/services/deliverables/renderers.py` (`AudioRenderer` area and `RendererRegistry`)
- Modify: `apps/api/dynamism/services/deliverables/service.py` (render loop video options and `_video_length`, `content.py` already copies metadata)
- Test: `tests/unit/test_video_renderer.py`

**Interfaces:**
- Produces:
  - `narration.py`: `synthesize_scenes(scenes, *, language, voice) -> tuple[list[float], bytes]` returning per-scene durations and one WAV (mono 16-bit, scenes joined by 0.35 s silent pause); `speech_service.SpeechUnavailable` propagates.
  - `encode.py`: `encode_mp4(frames: Iterable[bytes], wav: bytes, *, width=1280, height=720, fps=24) -> bytes`; raises `VideoRenderError` when `ffmpeg` is missing or fails; uses temp files only in `tempfile.TemporaryDirectory()`.
  - `VideoRenderer`: `id = "renderer.mp4"`, `formats = ("mp4",)`, `render(content, *, options)` and `validate(data, content)` (uses `ffprobe`; reports codecs, width, height, fps, duration; length-band check with warning). Registered OPERATIONAL; remove the deferred `renderer.mp4` entry.
- Pipeline: `is_video_def = fmt == "mp4"`; pass `video_style`, `video_animation`, `video_length`, `video_voice`, `video_language`; add `_video_length` to validation content.
- MIME type: add `"mp4": "video/mp4"` to `service.py::MIME_TYPES`.

- [ ] **Step 1:** Write failing tests with stubbed speech: render a two-scene content returns bytes starting with an ISO BMFF box and containing `moov`; `validate` passes and reports h264/aac and duration; missing voice raises `SpeechUnavailable`; missing `ffmpeg` (monkeypatch `shutil.which` for ffmpeg) raises `VideoRenderError`; duration-band miss adds a warning; `ffprobe` validation rejects non-MP4 bytes.
- [ ] **Step 2:** Run tests; expect failure.
- [ ] **Step 3:** Implement `narration.py`, `encode.py`, `VideoRenderer`, registry and pipeline wiring.
- [ ] **Step 4:** Run `pytest tests/unit/test_video_renderer.py -q`; expect PASS; run `tests/unit/test_audio_renderer.py`; expect PASS.

### Task 6: MP4 security inspector

**Files:**
- Modify: `apps/api/dynamism/services/security/inspection.py`
- Test: `tests/unit/test_security_video.py`

**Interfaces:**
- Produces: `VIDEO_FORMATS = {"mp4"}` added to `SUPPORTED_FORMATS`; `_inspect_video(data: bytes) -> InspectionResult`: verifies a valid `ftyp` box (size and known brand), walks top-level ISO BMFF box sizes (bounds-checked) and requires `moov` and `mdat`, scans short printable metadata strings inside `moov` with `_scan`, sets `checks["content_read"]="passed"`, `checks["executable_content"]="none"`. Truncated, non-MP4 or overlapping boxes return `status="INCOMPLETE"`, never COMPLETE.

- [ ] **Step 1:** Write failing tests: a minimal valid box layout passes; `b"not video"` is INCOMPLETE; a truncated file (cut inside `mdat`) is INCOMPLETE; a box size larger than file is INCOMPLETE; a secret keyword in `moov` text metadata produces a finding.
- [ ] **Step 2:** Run tests; expect failure.
- [ ] **Step 3:** Implement `_inspect_video` and route `mp4` in `inspect_bytes`.
- [ ] **Step 4:** Run tests; expect PASS; run `tests/unit/test_security_inspection.py` if present.

### Task 7: Catalog activation and web UI

**Files:**
- Modify: `catalog/outputs/vid.explainer_video.yaml` (`status: active`, purpose text)
- Modify: `apps/web/components/create/notebook-output-studio.tsx` (video tile, `STUDIO_PRESETS.video`, modal options, draft state)
- Modify: `apps/web/components/create/create-workflow.tsx` (send video fields when a video deliverable is selected)
- Modify: `apps/web/components/workspace/multi-output-panel.tsx` (MP4 `<video controls>` preview)
- Modify: `apps/web/lib/deliverable-types.ts` (`DeliverableMeta.renderers` shape if needed for `video_availability`)
- Test: `apps/web/tests/notebook-output-studio.test.tsx`, `tests/unit/test_deliverables_registry.py`, `tests/integration/test_transformations.py`, `tests/integration/test_video_output.py`

**Interfaces:**
- Consumes: meta options from Task 1.
- Produces: video category options in the studio modal; `video_style`, `video_animation`, `video_length`, `video_voice`, `video_language` in the transformation request; `VIDEO_FORMATS = new Set(["mp4"])` preview branch.

- [ ] **Step 1:** Update unit/integration tests that assert the old blocked state and renderer counts; add `tests/integration/test_video_output.py` (speech stubbed): `vid.explainer_video` generates an mp4 artifact with the chosen fields; missing voice reaches FAILED/PARTIALLY_GENERATED/BLOCKED with `RENDER_FAILED`; bad field value returns 422. Add frontend test for sending the five fields.
- [ ] **Step 2:** Run backend unit tests (`test_deliverables_registry.py`, `test_video_output.py` integration with `PYTHONPATH=apps/api:.:tests`); expect failure before changes.
- [ ] **Step 3:** Activate the catalog YAML; add tile badge "Working", presets, modal selects (Video style, Animation, Length, Voice, Language), availability note, request fields and preview player.
- [ ] **Step 4:** Run backend tests; run `npm run typecheck` (or `npx tsc --noEmit`) and `npm run build` in `apps/web`; run `npx vitest run tests/notebook-output-studio.test.tsx`; expect PASS.

### Task 8: End-to-end checks and live sample

**Files:**
- No code changes unless a check fails.
- Test: unit files from Tasks 1–7, integration `tests/integration/test_video_output.py`.

**Interfaces:**
- Consumes: everything above.

- [ ] **Step 1:** Run the video unit tests together: `PYTHONPATH=apps/api:. ./.venv/Scripts/python.exe -m pytest tests/unit/test_video_config.py tests/unit/test_video_plan.py tests/unit/test_video_frames.py tests/unit/test_video_renderer.py tests/unit/test_security_video.py -q`; expect PASS.
- [ ] **Step 2:** Run integration test: `PYTHONPATH=apps/api:.:tests ./.venv/Scripts/python.exe -m pytest tests/integration/test_video_output.py -q`; expect PASS.
- [ ] **Step 3:** Restart API and worker on the new code, render one live Short English video from an existing task with sources (no speech stub), inspect with `ffprobe` (h264, aac, 1280x720, duration in band) and download it; confirm the MP4 starts with an `ftyp` box. Record real render time for Short; render Middle/In-depth only if time allows, otherwise report the measured Short time and do not claim others.
- [ ] **Step 4:** Build the web app (`npm run build`), restart `next start` on port 3005, and report that the UI was not visually checked unless the user looks at it.
