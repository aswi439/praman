# Audio Output and Audio Input — Design

Date: 2026-12-24
Status: Draft for approval

## Intent and why

DYNAMISM creates evidence-grounded deliverables from user sources. Today it can make
summary, slides, email and post outputs, and it can accept audio uploads that are
transcribed. It cannot make an audio output: the audio deliverables in the catalog
(`aud.tts_narration`, `aud.short_clip`, `aud.audiobook_chapter`) point to
`renderer.wav_mp3`, which is marked deferred because no local text-to-speech model is
installed.

The user wants:

- an audio output the user can choose, with a style (Story or Summary), a length
  (Short / Middle / In-depth, for Summary) and a voice (calm female by default, or male);
- audio output in **English, Hindi and Tamil**;
- audio input that works as a normal source for any deliverable.

Everything stays local and offline.

## Goals

1. A user picks an audio deliverable, chooses Style, Length, Voice and Language, and
   gets a downloadable WAV or MP3 in that voice and language.
2. **Story** narrates the full source content from start to finish.
3. **Summary** gives a spoken summary at the chosen length:
   - Short: up to 1 minute (about 120–140 spoken words);
   - Middle: 2–3 minutes (about 300–420 words);
   - In-depth: 3–4 minutes (about 450–560 words).
4. Voices: calm female (default) and male. For English the voices come from Kokoro-82M.
   For Hindi and Tamil they come from Indic Tiny TTS (CC-BY-4.0 weights, ONNX Runtime).
5. Audio upload (`.wav`, `.mp3`, `.m4a`, `.flac`, `.ogg`) is accepted in the source
   studio, transcribed by the installed local Whisper model, and the transcript feeds
   the normal generation pipeline as evidence.
6. Audio artifacts can be played in review and downloaded in the export bundle.

## Non-goals

- Audio input in languages other than English (Whisper `tiny.en` is English only).
- Telugu and other languages for audio output.
- MP4 video output, subtitles from audio timing, and voice cloning.
- Music, sound effects, or multi-speaker dialogues.
- Cloud speech services of any kind.

## Anti-goals (failure would look like)

- Inventing spoken content that the deliverable content does not support.
- A voice that sounds robotic or rushed, or a "calm female" that is not calm.
- Hiding a long render behind a frozen page: long Story renders must run in the worker
  and report status like other deliverables.
- Claiming audio works when the model or `ffmpeg` is missing: the deliverable must
  report BLOCKED with a clear reason instead.

## Constraints and facts on this machine

- Windows 11, 8 GB VRAM, 24 GB RAM; 4 GB-class local models only.
- Already installed: `sherpa_onnx` 2.0.4, `onnxruntime` 1.32.0, `torch` 2.11.0 (CUDA),
  `faster-whisper` 1.2.1, `ffmpeg` 9.0.1 on PATH.
- Whisper `models/whisper/tiny.en` is installed. Audio understanding already calls
  `asr.transcribe` during `understand_source`.
- Renderers are currently pure content -> bytes functions and must reopen and validate
  their own bytes. Audio synthesis needs a model call, so the audio renderer is a
  documented exception (see Decisions).
- Existing config has `language` (en only, plus hi/te for Summary deliverables). Audio
  needs its own language choice because audio starts with English, Hindi and Tamil.

## Approaches considered

### A. Kokoro-82M for English, Indic Tiny TTS for Hindi and Tamil (chosen, updated after probe)

- **Kokoro-82M** (Apache-2.0, 82M params) runs through `sherpa_onnx`, already installed.
  The `kokoro-int8-multi-lang-v1_0` archive (about 130 MB) carries English and Hindi
  speakers: `af_heart` (warm female, top quality grade), `am_michael` (male),
  `hf_alpha` / `hm_omega` (Hindi). Fast on CPU, no espeak install needed.
- **Probe finding:** sherpa-onnx 2.x no longer uses espeak-ng for Kokoro, so non-English
  Kokoro voices need a per-language lexicon file. The archive ships lexicons for
  English and Chinese only, so Kokoro spoke English but could not speak Hindi here.
  The original Tamil plan, Indic Parler-TTS, is gated on Hugging Face (HTTP 401 without
  an accepted licence token), so it cannot be installed unattended.
- **Chosen for Hindi and Tamil:** **Indic Tiny TTS**
  (`sulabhkatiyar/indic-tiny-tts-hindi` and `-tamil`, 22.5M params each, ungated,
  weights CC-BY-4.0, code MIT, 24 kHz, about 96 MB per language). It runs on ONNX
  Runtime only, needs no espeak and no GPU, has a real `female` and `male` voice per
  language, and beats larger models on its published character-error test.
- Trade-off: two speech engines, but both are small, permissively licensed, ungated and
  already supported by installed runtimes (`sherpa_onnx`, `onnxruntime`).

### B. Piper for everything

Fast, small, simple. Rejected earlier: the engine is GPL-3.0, the common calm female
voice has unclear training-data rights, and Piper has no dependable Tamil voice with a
known licence.

### C. Kokoro through `kokoro-onnx`

Same model quality as A, but adds `phonemizer` and espeak (GPL) and gives no benefit
over the `sherpa_onnx` already installed. Rejected.

## Decisions (my calls unless the user decides otherwise)

1. **Engines:** Kokoro via `sherpa_onnx` for `en`; Indic Tiny TTS via `onnxruntime`
   for `hi` and `ta`. MMS-TTS was rejected (CC-BY-NC, one voice only); Indic Parler-TTS
   was rejected because its download is gated.
2. **Default voice mapping:**
   - `en` female: `af_heart`; male: `am_michael`.
   - `hi` female/male: Indic Tiny TTS `female`/`male`.
   - `ta` female/male: Indic Tiny TTS `female`/`male`.
3. **Calm delivery:** speaking speed about 0.9x and a short pause between paragraphs,
   for all three languages.
4. **Script building (deterministic, from the validated deliverable content):**
   - Story: every section in reading order, paragraph/list/steps/key-value lines only.
     Citations, gaps, tables-as-grids and code are skipped, except code is read as
     plain words only when it is the only text in a section. Add a short pause between
     sections.
   - Summary: take the deliverable's key statements in section order and trim to the
     word budget of the chosen length. No new model pass for English.
   - Because the content may be in a different language than the audio, when
     `audio_language` differs from the content language (and for Hindi/Tamil Summary),
     one local model pass through the existing gateway rewrites the chosen script into
     the audio language at the same word budget. Number tokens must all still appear in
     the source content; otherwise the block is dropped. Grounding stays grounded.
5. **The renderer exception:** `renderer.wav_mp3` calls a new local speech service
   (`services/speech/`) inside the worker. It does not read the database or write
   anything except its own output bytes. All other renderers stay pure.
6. **Config fields:** add to generation config:
   - `audio_style`: `story` | `summary` (default `summary`)
   - `audio_length`: `short` | `middle` | `indepth` (default `short`); used by Summary,
     ignored by Story
   - `audio_voice`: `female` | `male` (default `female`)
   - `audio_language`: `en` | `hi` | `ta` (default `en`)
   Unknown values fail validation with a clear message, like existing fields.
7. **First deliverable enabled:** `aud.tts_narration` becomes active and selectable.
   `aud.short_clip` and `aud.audiobook_chapter` reuse the same renderer and are enabled
   after the first passes its checks.
8. **Output files:** WAV is 16-bit mono, 24 kHz (16 kHz if the Tamil backend outputs
   only that). MP3 is encoded from the WAV with the installed `ffmpeg` (mono, 64 kbps).
   If `ffmpeg` is missing, MP3 is reported BLOCKED and WAV still works.
9. **Limits:** Story of a very long source is allowed, but a warning shows the
   estimated duration before generation. Audio script text cap: 25,000 characters
   (about 25–30 minutes of speech); over that, generation stops with a clear message.

## How it works

### 1. Voice models and setup

- `scripts/fetch_tts_model.py`: downloads the Kokoro int8 archive into
  `models/tts/kokoro/`, and with `--indian` the Indic Tiny TTS folders into
  `models/tts/indic-tiny-hi/` and `models/tts/indic-tiny-ta/`. No model is downloaded
  at runtime.
- The speech engines are not routed through the Model Gateway (they do not use the
  gateway's chat/embed capability list). `services/speech.availability()` reports each
  language as `ok` or a plain missing-model reason, and the catalogue meta endpoint
  exposes it as `options.audio_availability` without loading a model.

### 2. Speech service (`apps/api/dynamism/services/speech/`)

- `service.py`: `synthesize(text, *, language, voice, out_format) -> bytes`.
  - Picks the backend by language.
  - Splits text into paragraphs, synthesizes each, joins with a 0.3 s pause.
  - Writes 16-bit mono PCM WAV (24 kHz).
  - For `mp3`, pipes WAV through `ffmpeg -f wav -i - -codec:a libmp3lame -b:a 64k -f mp3 -`.
  - Raises a typed error when the model is missing or fails. Never returns silent or
    placeholder audio.
- One speech engine stays loaded at a time; loading another unloads the previous one.
- `voices.py`: the language/voice table from Decision 2.
- `rewrite.py`: one local Qwen pass through the Model Gateway when the audio language
  differs from the content language (or the content is English and the audio is Hindi or
  Tamil); numbers are checked against the source content.

### 3. Audio renderer (`renderer.wav_mp3`)

- Replaces the deferred entry in `renderers.py`; status becomes OPERATIONAL with
  dependencies listed as "Kokoro-82M (sherpa-onnx), Indic Parler-TTS (transformers),
  ffmpeg".
- `render(content, options)`: builds the script (see `script.py`), calls the speech
  service, returns bytes.
- `validate(data, content)`: reopens the WAV with `wave` (or the MP3 with `ffprobe`),
  checks channels, sample rate, duration > 0, and for Summary that duration is within
  the chosen length band (Short <= 70 s, Middle 105–200 s, In-depth 195–260 s). A miss
  beyond the band records a warning in validation details, not a silent pass.
- Security inspection: `services/security/inspection.py` gains a WAV/MP3 inspector
  (header read, metadata scan) so the release gate can inspect audio instead of
  blocking it as an unsupported format.

### 4. Script module (`services/deliverables/audio_script.py`)

- `build_script(content, *, style, length, language, rewrite)`.
- Word budgets (calm pace about 140 words/min): short 130, middle 360, indepth 500.
- Story: sections in order, spacing between sections, skip citation and gap sections.
- Summary: key statements per section, in order, up to budget; always keeps the title
  line first; never cuts mid-sentence.
- Cross-language rewrite (Decision 4): one gateway text call with the local Qwen model;
  output trimmed to budget; every number in the output must exist in the source
  content, else that sentence is removed; if empty after checks, fail with a warning.

### 5. Pipeline wiring (`services/deliverables/service.py`)

- `normalize_config` accepts and validates the four audio fields.
- `_resolve_formats` keeps the format/definition rules; `wav` and `mp3` now have an
  operational renderer so `aud.tts_narration` becomes selectable.
- Render options passed to renderers include `audio_style`, `audio_length`,
  `audio_voice`, `audio_language`, `definition_id`.
- Worker runs the render like any other deliverable; status, warnings and artifacts are
  unchanged. `GENERATED_WITH_WARNINGS` is used when the length band is missed.

### 6. API

- Existing transformation request payload already passes config through; the new
  fields need no new endpoint.
- Serializer exposes the chosen audio settings on the deliverable record for the review
  screen.
- Health/model state shows `speech_synthesis: {en: ok|missing, hi: ..., ta: ...}`.

### 7. Web UI

- Outputs Studio: when an audio deliverable is selected, show:
  - Style: Story / Summary (default Summary)
  - Length: Short (up to 1 min) / Middle (2–3 min) / In-depth (3–4 min), hidden when
    Story is selected
  - Voice: Female (calm) / Male (default Female)
  - Language: English / हिंदी / தமிழ் (default English)
  - Estimated duration text next to the options; if a language voice is not installed,
    the option is disabled with "voice not installed".
- Review screen: an inline audio player for `wav`/`mp3` artifacts, plus normal download.
- Source studio: accept `.mp3`, `.m4a`, `.flac`, `.ogg` in the file picker (`.wav`
  already accepted); after upload, show a short transcript preview and the existing
  warning when transcription is unavailable.

### 8. Audio input

- Existing path already works: registry -> ingestion (`extract_audio`) -> understanding
  (`media.analyze_audio` -> `asr.transcribe`) -> CES evidence. This design only:
  - confirms UI picker lists all five audio formats;
  - confirms the transcript appears as evidence and in the source panel;
  - adds one integration test: upload a short WAV, transcript becomes evidence, a
    Summary deliverable generates from it.
- English only. If the speech model is missing, upload still stores metadata and shows
  the existing warning.

## What is left to the builder

- Decide whether `aud.short_clip` and `aud.audiobook_chapter` switch on in a small
  follow-up (default: follow-up; both reuse `renderer.wav_mp3`).
- Localise the new audio UI labels in the Hindi and Telugu UI dictionaries.
- Audio input remains English-only (Whisper `tiny.en`); a multilingual Whisper model is
  a separate follow-up.

## Test plan

- Unit: word budgets per length; Story vs Summary script building; skip citations;
  voice table per language; config validation errors for bad values.
- Unit: renderer with a stubbed speech backend returns a valid WAV header and duration
  check; missing model raises a clear error, not empty audio.
- Integration: deterministic mock run for `aud.tts_narration` in wav and mp3 (speech
  backend stubbed) reaches GENERATED with an artifact; one run with missing voice
  reaches BLOCKED with a reason.
- Frontend: output options render and send the four new config fields; typecheck and
  build pass.
- Manual listen: one short and one middle sample in English female/male, Hindi
  female/male, Tamil female/male; check calm pace and clear pronunciation before
  calling it done.
