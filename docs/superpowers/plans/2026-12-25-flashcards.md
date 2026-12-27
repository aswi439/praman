# Interactive Flashcards Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the local, offline interactive Flashcards output (`vis.flashcards`) with a NotebookLM-style viewer, colourful landscape card art from the uploaded designs, Studio options, in-app preview and tests.

**Architecture:** A new active deliverable and schema hold one `diagram` block whose nodes are cards. `services/deliverables/flashcards.py` extracts the deck, embeds seven pre-processed landscape card designs as data URIs and renders one self-contained HTML page with CSS/JS. The Studio tile enables options for count, difficulty, language and topic. A new `FlashcardArtifactPreview` component mirrors the Mind Map viewer.

**Tech Stack:** Python 3.12, FastAPI, existing `HtmlRenderer`, `ffmpeg` for one-time art processing, Next.js 15 + TypeScript + React, Vitest, existing local model gateway.

**Spec:** `docs/superpowers/specs/2026-12-25-flashcards-design.md`

## Global Constraints

- Local and offline only. No cloud service, no new Python or JavaScript package.
- Deliverable id: `vis.flashcards`; formats `[html]`; renderer `renderer.html`; section `cards`.
- Existing `edu.flashcards` JSON/CSV stays unchanged.
- Card art: seven 960x436 JPEGs embedded as base64 data URIs. Portrait art rotates clockwise before centre crop.
- Options: `flashcard_count` in `10 | 15 | 20 | 30` (default `10`), `flashcard_difficulty` in `easy | medium | hard` (default `medium`).
- Card shape: compact landscape, `aspect-ratio: 2.2 / 1`; question and answer text must fit without clipping.
- Counts: Today's set = not know and not don't know; Don't know = don't know; Know = know; All = all cards.
- Keyboard: Space flips; arrow keys navigate.
- Registry: 172 total / 164 active after the new definition.
- Do not create git commits unless the user asks.

## Review Focus

- A source with very few facts: the deck must not show placeholder questions or answers; fallback must use real source text or return a clear error.
- A very long question or answer: the card text must shrink to fit, not clip or push controls off the card.
- A generated deck where the local model omits `evidence_ids` on the diagram block: the runtime fallback must attach the permitted evidence IDs so generation does not fail.
- A user clicks Know until the current filter empties, then switches to the Know or All tab: counts and the card counter must stay valid and no card may be stuck.
- A security-blocked artifact opens in the workspace: the preview must pause and offer the existing confirm-to-load path, not auto-load the blocked file.

---

### Task 1: Landscape card art assets

**Files:**
- Create: `apps/api/dynamism/services/deliverables/flashcard_art/index-wood.jpg`
- Create: `apps/api/dynamism/services/deliverables/flashcard_art/index-yellow.jpg`
- Create: `apps/api/dynamism/services/deliverables/flashcard_art/polka-dots.jpg`
- Create: `apps/api/dynamism/services/deliverables/flashcard_art/botanical.jpg`
- Create: `apps/api/dynamism/services/deliverables/flashcard_art/question-arch.jpg`
- Create: `apps/api/dynamism/services/deliverables/flashcard_art/watercolours.jpg`
- Create: `apps/api/dynamism/services/deliverables/flashcard_art/school-doodle.jpg`

**Interfaces:**
- Produces: seven JPEG assets at 960x436 read by `flashcards.py` via `Path(__file__).with_name("flashcard_art")`.

- [ ] **Step 1:** Check the dimensions of the seven uploaded images in `.cloud-attachments` with `ffprobe`.
- [ ] **Step 2:** For the portrait designs run `transpose=1`, scale to width 960, then `crop=960:436`; for the landscape designs scale to width 960, then `crop=960:436`. Write each JPEG at quality 3.
- [ ] **Step 3:** Verify all seven files are 960x436 and inspect them visually.

### Task 2: Deliverable definition, schema, metadata and registry counts

**Files:**
- Create: `catalog/outputs/vis.flashcards.yaml`
- Create: `schemas/deliverables/vis.flashcards.json`
- Modify: `apps/api/dynamism/services/deliverables/content.py` (infographic exclusion and metadata)
- Modify: `apps/api/dynamism/services/deliverables/registry.py` (natural-language resolution if needed)
- Modify: `tests/unit/test_deliverables_registry.py` (counts and `vis.flashcards` assertion)
- Modify: `tests/integration/test_transformations.py` (counts to 172 total / 164 active and `vis.flashcards` check)

**Interfaces:**
- Produces: registry entry `vis.flashcards`; metadata keys `flashcard_count` and `flashcard_difficulty`.

- [ ] **Step 1:** Add the YAML and JSON schema mirroring `vis.mind_map` with required section `cards`.
- [ ] **Step 2:** Exclude `vis.flashcards` from the infographic flag alongside `vis.mind_map`; copy `output_constraints.flashcard_count` and `flashcard_difficulty` into metadata for `vis.flashcards`.
- [ ] **Step 3:** Update count assertions and add a registry assertion that `vis.flashcards` is active and production-ready.
- [ ] **Step 4:** Run `test_deliverables_registry.py` and `test_catalogue_meta_and_definition_api`; expect PASS.

### Task 3: Flashcards renderer and validation

**Files:**
- Create: `apps/api/dynamism/services/deliverables/flashcards.py`
- Create: `tests/unit/test_flashcards.py`
- Modify: `apps/api/dynamism/services/deliverables/renderers.py` (branch `vis.flashcards` in `HtmlRenderer.render` and `validate`)

**Interfaces:**
- Produces:
  - `extract_flashcards(content: dict[str, Any]) -> dict[str, Any]` with keys `title`, `fileStem`, `sources`, `cards` (list of `id`, `question`, `answer`, `explanation`, `topic`, `design`), `difficulty`.
  - `render_flashcards_html(content: dict[str, Any], *, options: dict[str, Any] | None = None) -> str`
  - `validate_flashcards_html(data: bytes, content: dict[str, Any]) -> ValidationResult`

- [ ] **Step 1:** Write failing tests for: extraction from a diagram block; fallback from list/key-value blocks; no placeholder cards; title fallback; HTML is self-contained, has 7 embedded data URIs, `id="flashcards-data"`, `id="deck"`, card shape CSS, and validates; bad HTML fails validation.
- [ ] **Step 2:** Implement extraction, art loading, HTML template with the video-style viewer JS and `validate_flashcards_html`.
- [ ] **Step 3:** Add the `vis.flashcards` branch in `HtmlRenderer` for render and validate.
- [ ] **Step 4:** Run `tests/unit/test_flashcards.py`; expect PASS.

### Task 4: Generation instruction and citation fallback

**Files:**
- Modify: `apps/api/dynamism/services/deliverables/service.py` (`build_generation_instruction`; skip generic visual block for `vis.flashcards`; line ~2293 visual flag exclusion)
- Modify: `apps/api/dynamism/services/agents/runtime.py` (`_citation_attach` diagram evidence fallback for `vis.flashcards`)
- Test: `tests/unit/test_mindmap.py` or `tests/unit/test_agents_unit.py` (add a flashcard fallback test)

**Interfaces:**
- Consumes: `ctx.instruction` containing `Deliverable definition: vis.flashcards`.
- Produces: strict flashcard instruction and evidence fallback.

- [ ] **Step 1:** Add a unit test that `build_generation_instruction` for `vis.flashcards` contains the section `cards`, card fields, count, difficulty and no placeholder rule.
- [ ] **Step 2:** Add a test that the citation fallback fills `evidence_ids` for a `vis.flashcards` diagram block.
- [ ] **Step 3:** Implement the instruction and runtime fallback; skip generic visual block for `vis.flashcards`.
- [ ] **Step 4:** Run the focused unit tests; expect PASS.

### Task 5: Studio options and create-workflow wiring

**Files:**
- Modify: `apps/web/components/create/notebook-output-studio.tsx` (category key, preset, tile enabled, modal state/props, dedicated options panel, chip, hide generic fields for flashcards)
- Modify: `apps/web/components/create/create-workflow.tsx` (`DraftState`, `EMPTY_DRAFT`, props/callbacks, `output_constraints`)
- Modify: `apps/web/lib/api.ts`, `apps/web/lib/deliverable-types.ts` (`flashcard_counts`, `flashcard_difficulties`)
- Modify: `apps/api/dynamism/api/v1/deliverables.py` (meta options for flashcard counts/difficulties)
- Modify: `tests/notebook-output-studio.test.tsx` (entry and options test)

**Interfaces:**
- Produces: Studio tile `studio-tile-flashcards`; modal fields for number of cards, difficulty, language, topic and quick chips; request constraints `flashcard_count` and `flashcard_difficulty`.

- [ ] **Step 1:** Add the `vis.flashcards` test entry and a failing test that clicking the tile configures count and difficulty and saves `vis.flashcards` with `html`.
- [ ] **Step 2:** Add meta options and web types.
- [ ] **Step 3:** Wire the tile, modal state, options panel, chip and constraints.
- [ ] **Step 4:** Run `npx vitest run tests/notebook-output-studio.test.tsx`; expect PASS.

### Task 6: In-app flashcards viewer

**Files:**
- Create: `apps/web/components/workspace/flashcards-viewer.tsx`
- Modify: `apps/web/components/workspace/multi-output-panel.tsx` (render `FlashcardArtifactPreview` for `vis.flashcards`)

**Interfaces:**
- Produces: `FlashcardArtifactPreview({ artifact, allowSecurityConfirm })`, mirroring `MindMapArtifactPreview` with inline iframe, full-screen modal, security pause and close bridge.

- [ ] **Step 1:** Implement the component with download fetch, `?confirm_security=1`, `role="dialog"`, Escape close and `dynamism-flashcards-close` message handling.
- [ ] **Step 2:** Branch in `multi-output-panel.tsx` next to `vis.mind_map`.
- [ ] **Step 3:** Run `npm run build` in `apps/web`; expect PASS.

### Task 7: Integration check and real generation

**Files:**
- No product file changes unless checks find a defect.

- [ ] **Step 1:** Run the focused backend suite: `test_flashcards.py`, `test_mindmap.py`, `test_deliverables_registry.py`, `test_agents_unit.py`, `test_orchestration_units.py`, `test_catalogue_meta_and_definition_api`.
- [ ] **Step 2:** Restart API, worker, gateway and web with the new code; confirm health.
- [ ] **Step 3:** Generate one real flashcard deck from the known source task with count 10 and medium difficulty; wait for success; confirm 10 cards, art embedded and no citation error.
- [ ] **Step 4:** Open the artifact in headless Chrome: confirm initial card, filter counts, Space flip, Know update, arrows, Explain, source chip and no console errors.
- [ ] **Step 5:** Report what was checked and what remains unverified.
