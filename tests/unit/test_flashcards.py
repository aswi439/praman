"""Unit tests for the interactive flashcards deliverable and smooth deck transitions."""

from __future__ import annotations

from dynamism.services.deliverables.flashcards import (
    ART_FILES,
    extract_flashcards,
    render_flashcards_html,
    validate_flashcards_html,
)


def _sample_content(count: int = 10) -> dict:
    nodes = [
        {
            "id": f"c{idx + 1}",
            "label": f"What key mechanism does step {idx + 1} enforce in verification?",
            "detail": f"Step {idx + 1} verifies claim provenance against cited evidence before export.",
            "group": "Verification" if idx % 2 == 0 else "Architecture",
            "explanation": f"Grounded provenance ensures step {idx + 1} prevents unsupported statements.",
        }
        for idx in range(count)
    ]
    return {
        "definition_id": "vis.flashcards",
        "title": "DYNAMISM Verification Deck",
        "subtitle": "Interactive review deck",
        "sections": [
            {
                "id": "cards",
                "title": "Flashcards",
                "blocks": [
                    {
                        "type": "diagram",
                        "kind": "source_derived_claim",
                        "evidence_ids": ["evd_01SAMPLE"],
                        "nodes": nodes,
                    }
                ],
            }
        ],
        "citations": [{"evidence_id": "evd_01SAMPLE", "label": "System Architecture Spec"}],
        "gaps": [],
        "metadata": {"flashcard_difficulty": "medium"},
    }


def test_extract_flashcards_cycles_all_seven_designs_and_embeds_art() -> None:
    extracted = extract_flashcards(_sample_content(10))
    assert len(extracted["cards"]) == 10
    assert len(extracted["art"]) == len(ART_FILES) == 7
    assert all(item.startswith("data:image/jpeg;base64,") for item in extracted["art"])
    assert [card["design"] for card in extracted["cards"][:7]] == list(range(7))
    assert extracted["cards"][7]["design"] == 0


def test_render_flashcards_html_has_3d_flip_per_design_zones_and_passes_validation() -> None:
    content = _sample_content(10)
    html_text = render_flashcards_html(content)
    validation = validate_flashcards_html(html_text.encode("utf-8"), content)
    assert validation.valid is True
    assert validation.details == {"cards": 10, "missing": []}
    for marker in (
        'class="card-face card-front"',
        'class="card-face card-back"',
        'id="card-art-back"',
        'class="deck-ghost g1"',
        'class="explain-wrap"',
        ".card.flipped { transform: rotateY(180deg); }",
        ".card.swipe-know",
        ".card.leave-left",
        '.card[data-design="6"] .card-body',
    ):
        assert marker in html_text
