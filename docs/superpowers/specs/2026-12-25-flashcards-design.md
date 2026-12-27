# Interactive Flashcards Output — Design

Date: 2026-12-25
Status: Approved

## Intent and why

The Studio has a Flashcards tile, but it is disabled and the existing
`edu.flashcards` deliverable only produces JSON and CSV. The user wants a
NotebookLM-style flashcard experience from any uploaded source: a deck of
compact landscape cards, flip-to-answer, Know / Don't know / Not sure tracking,
filter tabs, keyboard shortcuts, and colourful card art.

The user supplied a 40-second reference video and seven card designs. The card
view follows the video. The plain charcoal card is replaced with the seven
uploaded designs, rotated and cropped to the same compact landscape shape, and
embedded in the output so the deck works offline.

## Goals

1. A new active deliverable `vis.flashcards` outputs one self-contained HTML
   deck from the validated deliverable content.
2. The Studio tile "Flashcards" is enabled. The user sets number of cards,
   difficulty, language, topic focus, and quick focus chips before generating.
3. The viewer matches the reference video: dark full-screen viewer, deck title,
   "View N sources", hint line, live-count filter tabs (Today's set / Don't
   know / Know / All), compact landscape card with counter and menu, See answer,
   answer side with Explain, previous/next arrows, Don't know / Not sure / Know
   buttons, Good content / Bad content, Space to flip and arrows to move.
4. Cards use the seven uploaded designs as landscape art. Portrait art is
   rotated 90 degrees and centre-cropped to the compact card aspect ratio.
   The answer side keeps the design with a dark tint; it is not a plain black
   card.
5. Every card question, answer and explanation is grounded in the source
   evidence. No new facts, numbers, dates or names are invented.
6. The in-app workspace shows an inline preview and a full-screen modal, like
   the Mind Map viewer.
7. Everything stays local and offline. No new Python or JavaScript packages.

## Non-goals

- Changing the existing `edu.flashcards` JSON/CSV deliverable.
- AI image generation per card, or generated illustrations from the source.
- A cloud service, account sync, or live AI explanation at view time.
- Spaced-repetition scheduling beyond local "Know / Don't know / Not sure"
  state for the generated deck.
- Editing cards inside the viewer.

## Anti-goals (failure would look like)

- A card shows placeholder text such as "Question 1" or "Answer here".
- A card shows a fact or number that is not in the source evidence.
- Text overflows or becomes unreadable on a colourful design or on mobile.
- The blue "Know" state leaves the deck stuck, or counts do not add up to the
  deck size.
- The viewer shows a simple black card with plain text.
- Portrait art is squashed or stretched instead of rotated and cropped.

## Constraints

- Windows 11, local `qwen3:4b-instruct-2507-q4_K_M` through the local gateway.
  Model calls are slow, so the default deck size is 10 cards.
- Python 3.12, FastAPI, Pillow / `ffmpeg` available. No new packages.
- Existing timeouts: `orchestrator_task_timeout_seconds=600`,
  `inference_timeout_seconds=420.0`, generation wall clock 600 s.
- The HTML page must be self-contained: no external scripts, styles, fonts or
  image URLs. Art is embedded as base64 data URIs.
- The deliverable registry has 171 definitions today. Adding `vis.flashcards`
  makes 172 total and 164 active.

## Approaches considered

### Deliverable identity

- **A. Add `vis.flashcards` (chosen).** Mirrors `vis.mind_map`, keeps the
  existing `edu.flashcards` JSON/CSV contract intact, and gives a clean active
  HTML deliverable for the Studio tile.
- **B. Change `edu.flashcards` to HTML.** Fewer new files, but changes an
  existing output contract and mixes JSON/CSV users with the interactive deck.

### Card content shape

- **A. One `diagram` block with one node per card (chosen).** Uses the existing
  validator and evidence-linkage rules. Node `label` is the question, `detail`
  is the answer, `group` is the topic tag, `explanation` is the short why.
- **B. New block type `flashcard`.** Cleaner name, but requires validator,
  renderer and schema changes across the generic content layer.

### Card art

- **A. Pre-process the uploaded images to landscape JPEGs and embed them
  (chosen).** Gives the exact uploaded designs, no runtime dependency, compact
  file size, and offline output.
- **B. CSS-drawn cards only.** Small and sharp, but does not use the uploaded
  designs the user asked for.

## Decisions

- Deliverable id: `vis.flashcards`; name "Flashcards"; family
  `visual_communication`; template `template.visual`; format `html`; renderer
  `renderer.html`.
- Schema required section: `cards` only. The single block is
  `type="diagram"`, `kind="source_derived_claim"`, with `evidence_ids`.
- Card node contract: `id`, `label` (question, 6-18 words), `detail` (answer,
  max about 35 words), `group` (topic tag, 1-3 words), `explanation` (one short
  grounded sentence, no new numbers). No edges.
- Config options: `flashcard_count` (`10`, `15`, `20`, `30`; default `10`),
  `flashcard_difficulty` (`easy`, `medium`, `hard`; default `medium`). Stored
  in `output_constraints` and copied to content metadata.
- Message instruction: exact count, difficulty style, language, topic focus,
  source grounding, and explicit ban on placeholder text.
- Runtime evidence fallback: same as `vis.mind_map`. If the diagram block has no
  valid evidence IDs, attach all permitted evidence IDs.
- Art assets: seven landscape JPEGs in
  `apps/api/dynamism/services/deliverables/flashcard_art/` at 960x436:
  `index-wood.jpg`, `index-yellow.jpg`, `polka-dots.jpg`, `botanical.jpg`,
  `question-arch.jpg`, `watercolours.jpg`, `school-doodle.jpg`. Portrait art is
  rotated clockwise, then centre-cropped.
- Card designs cycle by card index across the seven assets. Each card keeps its
  design when filtered.
- Viewer card: `width: min(760px, 88vw); aspect-ratio: 2.2 / 1`, same compact
  landscape shape as the video. Text auto-shrinks to fit.
- "Today's set" = cards not marked Know and not marked Don't know. "Don't
  know" = cards marked Don't know. "Know" = cards marked Know. "All" = every
  card. Counts always add up to the deck size.
- Progress is stored in `localStorage` under a deck key. A menu action resets
  progress.
- Feedback states: Know shows a blue "I know this" acknowledgment; Don't know
  shows an amber "Still learning" acknowledgment; Not sure advances without
  changing the Know/Don't know counts.
- Viewer controls: Space flips; arrow keys move; Explain reveals the stored
  explanation; Copy deck / Print / Full screen / Reset / Close work offline.
  Close posts `dynamism-flashcards-close` when embedded.
- In-app viewer: `FlashcardArtifactPreview` mirrors `MindMapArtifactPreview`:
  inline iframe, "Open flashcards" full-screen modal, security pause banner,
  and a "Load flashcards preview" confirm button.

## What is left to the builder

- Exact copy and styling details of the viewer, as long as the video elements
  above are present.
- Palette tuning per design so question and answer text stay readable.
- Robust extraction when the local model returns fewer cards or weak fields:
  fall back to list/key-value blocks, then section text, never placeholders.
- Tests for extraction, art embedding, validation, metadata, registry counts,
  Studio options, and a real local generation plus headless browser check.
