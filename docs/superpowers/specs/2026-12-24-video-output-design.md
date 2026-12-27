# Video Overview Output — Design

Date: 2026-12-24
Status: Draft for approval

## Intent and why

DYNAMISM can make audio output with local voices in English, Hindi and Tamil. It
cannot make a video output: `vid.explainer_video`, `vid.animated_diagram` and
`vid.social_vertical_clip` are drafts that point to `renderer.mp4`, which is marked
deferred. The "Video Overview" tile in the Outputs Studio shows "Soon".

The user wants a **Video Overview** like the video overviews in Gemini NotebookLM:
narrated slides where text, diagrams and charts animate and change with the voice.
The user picks a video style, an animation style, a voice and a length. Everything
stays local and offline.

## Goals

1. A user picks `vid.explainer_video`, chooses Video style, Animation, Length, Voice
   and Language, and gets a downloadable MP4 with narration.
2. The video is built from the validated deliverable content. Slides, diagrams and
   charts show text, numbers and steps that already exist in the content. No new
   facts, numbers or names are invented.
3. Each scene stays on screen for the exact time its narration takes. Slide cuts,
   reveals and highlights follow the voice, not a fixed timer.
4. Output is a standard MP4 (H.264 video, AAC audio, 1280x720, 24 fps) that plays in
   the web preview, in a normal player, and in the export bundle.
5. Work runs in the worker like audio output. Long renders report status and do not
   freeze the page.
6. Missing models or missing `ffmpeg` give a clear BLOCKED or failed render, never a
   silent or placeholder video.

## Non-goals

- True AI-generated video clips, talking avatars, or image/video diffusion models.
- Cloud video, speech or rendering services of any kind.
- Vertical 9:16 output (`vid.social_vertical_clip` stays draft for a follow-up).
- Animated diagram as a separate active deliverable (`vid.animated_diagram` stays
  draft for a follow-up; its diagram scenes are part of the Explainer video).
- Background music, sound effects, multi-speaker dialogues, voice cloning.
- Burned-in subtitles or a sidecar SRT file (follow-up).
- Languages other than English, Hindi and Tamil.
- Video for the full "Story" length (only the three chosen lengths below).

## Anti-goals (failure would look like)

- Slides that show facts, numbers or conclusions not in the deliverable content.
- Narration and visuals out of step: a slide that changes mid-sentence, or a static
  screen for a long time.
- A video that looks like a raw text dump: unreadable small text, text spilling out
  of layout boxes, missing glyphs for Hindi or Tamil, or a frozen single frame.
- Hiding a multi-minute render behind a frozen page.
- Reporting success when the MP4 is unplayable, or when the chosen length is missed.

## Constraints and facts on this machine

- Windows 11, RTX 3050 Laptop GPU with 6 GB VRAM (about 3.8 GB already in use),
  24 GB RAM. 4 GB-class local models only. Offline only.
- Installed: `ffmpeg` / `ffprobe` 9.0.1 on PATH with `libx264` and `aac`;
  `pillow` 11.1.0; `opencv-python` 5.1.0.95; `numpy` 2.5.5; `python-pptx` 1.0.2.
- Local speech is ready: `services/speech/service.py` speaks English (Kokoro via
  `sherpa_onnx`), Hindi and Tamil (Indic Tiny TTS via `onnxruntime`), female and
  male, at calm speed 0.9. It returns WAV or MP3 bytes.
- The infographic engine (`services/deliverables/infographics.py`) already draws
  palettes, fonts, cards, timelines and charts with Pillow and SVG. It is built for
  posters, not 16:9 video frames, so its palette and helpers are reused, not its
  full page layouts.
- Renderers are pure content-to-bytes functions, with one documented exception for
  audio (`renderer.wav_mp3`). Video needs speech and `ffmpeg`, so it is the second
  documented exception.
- The audio content builder (`audio_script.py`) already defines what text is spoken
  and what is skipped (citations, gaps, production notes), with word budgets, number
  grounding and a cross-language rewrite through the local gateway.
- Windows fonts: Nirmala UI has Devanagari and Tamil glyphs. The English UI font
  may not, so font choice depends on the video language.

## Approaches considered

### Rendering engine

#### A. Pillow frames piped to `ffmpeg` (chosen)

- Synthesize narration per scene with the existing speech service. The WAV bytes
  give the exact duration of every scene.
- Draw each frame with Pillow at 1280x720 and stream raw RGB frames into `ffmpeg`
  stdin. `ffmpeg` encodes H.264 (`libx264`, `veryfast`, CRF 23, `yuv420p`) and
  muxes the narration WAV as AAC (`128k`) with `+faststart`.
- Pros: only installed tools, no new dependency, no GPU, full control over layout
  and animation timing, easy to unit test (a frame is just an image; a stub speech
  backend gives a valid small MP4), exact audio-video sync.
- Cons: CPU bound. A 1-minute video is about 1,440 frames; a 3–4 minute video is
  about 4,300–5,800 frames. Estimate about 1–3 minutes of render time for a Short
  video and 5–12 minutes for In-depth on this machine. That is acceptable inside
  the worker, and will be measured during build.

#### B. OpenCV `VideoWriter` with audio muxed after

- Similar frame drawing, written through OpenCV instead of piped to `ffmpeg`.
- Cons: OpenCV writes video only, so a second `ffmpeg` pass is still needed to add
  audio; codec control is worse; no real gain. Rejected.

#### C. HTML/CSS animation captured by a browser (Playwright) and recorded

- Slides as web pages, recorded with a headless browser, audio muxed later.
- Cons: needs a browser recorder and a virtual clock for exact sync, heavy memory,
  much slower than frame drawing, and the result depends on browser timing.
  Rejected.

### Video styles (look of the canvas)

1. **Editorial** (default, closest to NotebookLM): white canvas, dark ink text,
   cobalt/teal accents, clean cards, thin timeline lines, one accent color per
   scene.
2. **Midnight**: deep navy background, light text, glowing amber/teal highlights,
   darker chart panels. Good for executive briefings and evening viewing.
3. **Paper**: warm cream background, serif-style headings, hand-drawn-looking
   underlines and sketch borders, muted ink colors. Good for teaching and stories.

All three use the same scene layouts and animations, only colors, backgrounds and
decoration change. This keeps one layout engine and three small theme tables.

### Animation styles (how content moves)

1. **Calm** (default, NotebookLM-like): scene fades in from the background over
   0.35 s; title and blocks rise and fade in with a short stagger; key numbers
   pulse once; bullets draw a highlight bar as the narration reaches them.
2. **Build-up**: diagram and step scenes draw in order: nodes appear one by one,
   connectors grow between them, boxes fill, then the chart bars grow to value.
   Text scenes behave like Calm.
3. **Kinetic**: larger motion and stronger emphasis: title scales in, bullets
   slide from the side one by one, key words and numbers pop with a color sweep,
   cards tilt in slightly. Still calm enough to read; no flashing.

A scene never animates for its whole length. The entry animation finishes in about
1.2–1.8 s, then the slide holds with small progress cues (subtle highlight and an
optional thin progress bar at the bottom).

### Voices

Reuse the audio voices exactly. No new voice model and no new download.

- Language: English, Hindi, Tamil (`video_language`: `en` | `hi` | `ta`).
- Voice: female (calm, default) or male (`video_voice`: `female` | `male`).
- Pace: calm, speed 0.9, same as audio, with a 0.35 s pause between scenes.
- If the content language differs from the video language, one local Qwen pass
  through the Model Gateway rewrites the whole narration, numbers are checked
  against the content, and only then the narration is split per scene. This
  reuses `services/speech/rewrite.py` logic.
- "Voice style" means the language and gender pair. Persona or emotion styles
  (whisper, excited) are a non-goal because the installed models have one calm
  delivery per voice.

### Lengths

Same three lengths as Audio Summary, with the same calm pace (about 140 words per
minute) and the same word budgets. Scene counts assume 20–40 spoken words per
scene.

| Length | Label | Words | Scenes | Target duration | Accepted band |
|--------|-------|-------|--------|-----------------|---------------|
| `short` | Short (up to 1 min) | 130 | 4–6 | about 55 s | 5–75 s |
| `middle` | Middle (2 to 3 min) | 360 | 10–14 | about 2.6 min | 100–215 s |
| `indepth` | In-depth (3 to 4 min) | 500 | 14–20 | about 3.6 min | 190–275 s |

- A video always starts with a `title` scene built from the deliverable title.
  The final scene is the last kept statement or step scene, held to the end. No
  "thanks for watching" text that is not in the content.
- If a scene has no narration, it is dropped.
- Hard cap: total narration 8,000 characters (about 5–6 minutes of speech). Over
  the cap, generation stops with a clear message.

## Decisions (my calls unless the user decides otherwise)

1. **Renderer:** `renderer.mp4` becomes OPERATIONAL as the second documented
   renderer exception. It calls the local speech service and `ffmpeg` inside the
   worker. It reads no database, writes only short-lived temp files in the system
   temp folder, cleans them up, and returns the MP4 bytes. It validates its own
   output by reopening it with `ffprobe`.
2. **First deliverable enabled:** `vid.explainer_video` becomes `status: active`
   and selectable, with formats `[mp4]`. `vid.animated_diagram` and
   `vid.social_vertical_clip` stay draft until the first passes its checks.
3. **Config fields:** add to generation config and the transformation request:
   - `video_style`: `editorial` | `midnight` | `paper` (default `editorial`)
   - `video_animation`: `calm` | `buildup` | `kinetic` (default `calm`)
   - `video_length`: `short` | `middle` | `indepth` (default `short`)
   - `video_voice`: `female` | `male` (default `female`)
   - `video_language`: `en` | `hi` | `ta` (default `en`)
   Unknown values fail validation with the same clear message style as the audio
   fields.
4. **Format and size:** MP4, 1280x720, 24 fps, H.264 High profile level 4.0,
   `yuv420p`, CRF 23, `veryfast` preset, AAC 128 kbps mono or stereo, faststart.
   If `ffmpeg` is missing, generation stops with a clear BLOCKED reason.
5. **Scene source:** deterministic scene planner from the validated content, same
   section rules and skip list as `audio_script.py`. Blocks map to scene layouts:
   - Title -> `title` scene.
   - Paragraph or quote -> `statement` scene (short text) with key numbers as
     metric cards when present; long paragraphs split by sentence.
   - List, checklist, steps -> `steps` scene (numbered cards, or timeline for
     chronological steps) for Build-up animation.
   - Key values, metrics, chart blocks -> `metrics` or `chart` scene (bar or line
     chart drawn from the numbers in the content).
   - Comparisons (two lists side by side) -> `comparison` scene.
   - Code -> shown as a short monospace card only when it is the only content in
     a section; never more than six lines.
6. **Number grounding for rewritten languages:** same rule as audio. Every number
   in the rewritten narration must exist in the source content; otherwise that
   sentence is dropped. If the scene's narration becomes empty, the scene is
   dropped; if all scenes are empty, render fails with a warning.
7. **Fonts:** English uses a clear sans (Segoe UI or Bahnschrift if present);
   Hindi and Tamil use Nirmala UI if present, else another installed font with the
   needed glyphs. A startup smoke check draws one sample string per language per
   theme and fails with a clear message if a font cannot show the glyphs.
8. **Security inspection:** add an MP4 inspector in
   `services/security/inspection.py`: check the ISO BMFF header (`ftyp` brand),
   check top-level boxes are well formed and contain `moov` and `mdat`, confirm
   the file has no executable content, and scan short readable metadata strings.
   Unreadable or malformed files are reported INCOMPLETE, never passed.
9. **Length check:** validation records the observed duration and compares it to
   the chosen length band above. A miss is a warning on the artifact (like audio),
   not a silent pass.
10. **Preview:** review screen shows an HTML5 `<video controls>` player for MP4
    artifacts, plus normal download. The export bundle includes the MP4 unchanged.

## How it works

### 1. Backend modules

- `apps/api/dynamism/services/deliverables/video_plan.py`
  - Constants: `VIDEO_STYLES`, `VIDEO_ANIMATIONS`, `VIDEO_LENGTHS`,
    `VIDEO_VOICES`, `VIDEO_LANGUAGES`, `VIDEO_WORD_BUDGETS`,
    `VIDEO_LENGTH_BANDS`.
  - `build_scenes(content, *, length, language, rewriter) -> list[Scene]`.
  - A `Scene` is a small dataclass: `id`, `kind` (`title`, `statement`, `steps`,
    `metrics`, `chart`, `comparison`), `title`, `narration`, `visual` (bullets,
    cards, steps, values, chart series), and `word_budget`.
  - Steps: collect candidate scenes from content in reading order using the
    audio skip rules; trim to the chosen word budget without cutting a sentence;
    join narration; apply one rewrite pass if needed; ground numbers; split the
    rewritten narration back across scenes by sentence using each scene's word
    budget.
- `apps/api/dynamism/services/video/`
  - `frames.py`: frame drawing for the three themes and all scene layouts. One
    function `draw_frame(scene, theme, animation, t, duration) -> PIL.Image`.
    Easing helpers (`ease_out_cubic`, fade, slide, grow), text wrapping that
    respects measured text width, font resolver per language and theme, small
    bitmap cache for backgrounds and static layers so each frame only redraws the
    moving parts. Reuses palettes and color helpers from `infographics.py`.
  - `encode.py`: `render_video(scenes, theme, animation, wav_bytes, ...) -> bytes`.
    Opens one `ffmpeg` process: raw RGB frames on stdin, the narration WAV as the
    audio input, writes MP4 to stdout. Raises a typed `VideoError` when `ffmpeg`
    is missing or exits non-zero. Never returns a partial file.
- `apps/api/dynamism/services/video/audio.py` (or a small helper inside
  `widgets.py`): synthesizes each scene with `speech_service.synthesize`,
  concatenates WAV PCM with 0.35 s pauses, returns one WAV plus per-scene
  durations in seconds. Uses the same sample rate across scenes (one voice).
- `apps/api/dynamism/services/deliverables/renderers.py`:
  - `VideoRenderer` with `id = "renderer.mp4"`, formats `("mp4",)`. `render`
    builds scenes, synthesizes narration, draws and encodes, returns MP4 bytes.
    `validate` uses `ffprobe` to read container, duration, video codec, audio
    codec, width/height and frame rate; checks length band when `video_length` is
    known.
  - Remove `renderer.mp4` from the deferred table and register `VideoRenderer`.

### 2. Pipeline wiring

- `service.py::normalize_config`: validate the five video fields and return them
  in the config; API request model gains the five fields; `create_transformation`
  passes them; `output_constraints` fallback handles them like the audio fields.
- `content.py`: copy the chosen video fields into content metadata
  (`video_style`, `video_animation`, `video_length`, `video_voice`,
  `video_language`) so the review screen can show them.
- Worker render loop: treat `fmt == "mp4"` like audio: fill render options
  (`video_style`, `video_animation`, `video_length`, `video_voice`,
  `video_language`, `definition_id`), add `_video_length` to the validation
  content, and isolate a render failure as `RENDER_FAILED` like other formats.
- `vid.explainer_video.yaml`: status `active`, purpose text updated to describe
  the narrated video. Registry then marks it selectable.
- `deliverables/meta`: expose `video_styles`, `video_animations`, `video_lengths`,
  `video_voices`, `video_languages`, and `video_availability` (speech
  availability per language plus whether `ffmpeg` is present).

### 3. Web UI

- Outputs Studio (`notebook-output-studio.tsx`):
  - `video` tile becomes available with badge "Working" and a short subtitle.
  - `STUDIO_PRESETS.video` with `vid.explainer_video` ("Video overview",
    formats `[mp4]`, badge "Working") and the other two video definitions as
    "Soon".
  - Modal options: Video style, Animation, Length, Voice, Language, using the
    audio option layout and the meta option lists; estimated duration note for
    the chosen length; disabled voice options with "voice not installed" when
    `video_availability` says the language voice is missing; a note that renders
    run in the background and wait-time grows with length.
- `create-workflow.tsx`: send the five video fields only when a video deliverable
  is selected, same pattern as audio.
- `multi-output-panel.tsx` and the review page: MP4 preview with
  `<video controls preload="metadata">`, plus download. No autoplay.
- New status text while rendering, if the existing panel already shows worker
  status for audio; no new progress system.

### 4. Build order ("one by one")

1. Config fields, validation, API request/meta, metadata copy.
2. Scene planner and its unit tests.
3. Frame themes, layouts, fonts (including Hindi/Tamil glyph smoke check).
4. Animation styles and static-layer cache.
5. Per-scene speech timing, concatenation, `ffmpeg` encode, `VideoRenderer`
   render + validate, registry and deferred table update.
6. Security MP4 inspector.
7. Catalog activation and web UI (tile, presets, modal, request fields, preview).
8. Checks: unit tests, one integration test with stubbed speech, frontend
   typecheck and build, then one live Short render in the app and `ffprobe`
   inspection; spot-check English, Hindi and Tamil frames for fonts.

Each step ends with its own check before the next starts.

## What is left to the builder

- Measure the real render time on this machine for Short, Middle and In-depth
  before fixing the wait-time text in the UI.
- Decide whether `vid.animated_diagram` and `vid.social_vertical_clip` switch on
  in a small follow-up (default: follow-up, reuse `renderer.mp4`; vertical needs
  a 9:16 layout pass).
- Optional follow-up: sidecar SRT built from scene timings, and burned-in captions
  as an option.
- Localise the new video UI labels in the Hindi and Telugu UI dictionaries.
- No new model download is needed. If a speech voice for the chosen language is
  not installed, the meta shows the existing fetch instructions and rendering
  reports BLOCKED with that reason.

## Test plan

- Unit: scene kinds and order from sample content; skip citations/gaps/notes;
  word budgets and sentence-safe trimming per length; number grounding removes
  unsupported numbers; scene drop when narration becomes empty.
- Unit: config validation errors for each bad video field value.
- Unit: frame drawing returns a 1280x720 RGB image for every scene kind, theme
  and animation style; text does not overflow its box; Hindi and Tamil sample
  text draws with the chosen font (skip with a clear message if the font is
  missing on another OS).
- Unit: renderer with a stubbed speech service and real `ffmpeg` returns bytes
  that start with an `ftyp` box; `validate` passes and reports codecs and
  duration; missing `ffmpeg` raises a clear error, not empty bytes.
- Unit: MP4 security inspector accepts a small rendered MP4 and rejects a
  non-MP4 or truncated file as INCOMPLETE.
- Integration: deterministic mock run for `vid.explainer_video` (speech stubbed)
  reaches GENERATED with an mp4 artifact; a run with a missing voice reaches
  BLOCKED with a reason.
- Frontend: output options render and send the five video fields; typecheck and
  build pass.
- Manual watch: one Short video in each theme, each animation style and each
  language, and one Middle video; check voice sync, readability, no frozen
  frames, no clipped or missing glyphs. Visual review only after the automated
  checks pass.
