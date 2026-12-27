"""Verify template/layout isolation when generating all 5 studio outputs in one batch."""

from __future__ import annotations

from types import SimpleNamespace

from dynamism.services.deliverables.content import inject_content_metadata
from dynamism.services.deliverables.infographics import resolve_infographic_layout
from dynamism.services.deliverables.renderers import RENDERERS
from dynamism.services.deliverables.summaries import (
    content_has_non_latin,
    is_email_letter,
    is_summary_deliverable,
    resolve_summary_layout,
)


def _sample_content(def_id: str, title: str, body: str) -> dict:
    return {
        "definition_id": def_id,
        "title": title,
        "subtitle": "Subheading — Grounded Evidence",
        "metadata": {"deliverable_id": def_id, "language": "en", "audience": "MANAGEMENT", "tone": "professional"},
        "sections": [
            {
                "id": "summary",
                "title": "Summary",
                "blocks": [
                    {"type": "paragraph", "text": body},
                    {
                        "type": "diagram",
                        "nodes": [
                            {"id": "n1", "label": "Ingest", "detail": "Parse files | Extract chunks"},
                            {"id": "n2", "label": "Index", "detail": "Build RAG index | Attach metadata"},
                            {"id": "n3", "label": "Verify", "detail": "Check claims | Track citations"},
                            {"id": "n4", "label": "Deliver", "detail": "Render outputs | Human review"},
                        ],
                        "edges": [
                            {"from": "n1", "to": "n2"},
                            {"from": "n2", "to": "n3"},
                            {"from": "n3", "to": "n4"},
                        ],
                    },
                ],
            }
        ],
        "citations": [{"evidence_id": "evd_test_1", "location_title": "Part 6"}],
    }


def test_five_output_batch_isolates_email_summary_report_infographic_and_post() -> None:
    batch_constraints = {
        "summary_layout": "kpi_pillars",
        "communication_template": "email_letter",
        "post_layout": "instagram_post",
        "infographic_layout": "radial_ring",
    }

    # Punctuation like em-dash '—' in English must NEVER trigger Indic/non-Latin summary rendering.
    report = _sample_content(
        "writ.technical_report",
        "Technical Report: DYNAMISM",
        "Canonical Evidence State (CES) records claims — distinct from vector search.",
    )
    assert content_has_non_latin(report) is False
    assert is_email_letter("writ.technical_report", batch_constraints) is False
    assert is_summary_deliverable("writ.technical_report", batch_constraints) is False

    # inject_content_metadata scopes each constraint strictly to its deliverable family.
    sum_injected = inject_content_metadata(
        _sample_content("writ.research_summary", "Research Summary", "Grounded summary prose."),
        definition=SimpleNamespace(id="writ.research_summary", version="1.0"),
        config={"audience": "MANAGEMENT", "tone": "professional", "language": "en", "detail_level": "standard", "objective": "inform", "style": "neutral"},
        request_id="trq_test",
        evidence_ids=["evd_test_1"],
        output_constraints=batch_constraints,
    )
    assert "communication_template" not in sum_injected["metadata"]
    assert sum_injected["metadata"]["summary_layout"] == "kpi_pillars"
    assert resolve_summary_layout(sum_injected, {"definition_id": "writ.research_summary"}) == "kpi_pillars"

    memo_injected = inject_content_metadata(
        _sample_content("writ.management_memo", "Management Memo", "Formal memo update."),
        definition=SimpleNamespace(id="writ.management_memo", version="1.0"),
        config={"audience": "MANAGEMENT", "tone": "professional", "language": "en", "detail_level": "standard", "objective": "inform", "style": "neutral"},
        request_id="trq_test",
        evidence_ids=["evd_test_1"],
        output_constraints=batch_constraints,
    )
    assert memo_injected["metadata"]["communication_template"] == "email_letter"
    assert is_email_letter("writ.management_memo", {"definition_id": "writ.management_memo"}) is True

    info_injected = inject_content_metadata(
        _sample_content("vis.visual_abstract", "Visual Abstract", "Workflow overview."),
        definition=SimpleNamespace(id="vis.visual_abstract", version="1.0"),
        config={"audience": "MANAGEMENT", "tone": "professional", "language": "en", "detail_level": "standard", "objective": "inform", "style": "neutral"},
        request_id="trq_test",
        evidence_ids=["evd_test_1"],
        output_constraints=batch_constraints,
    )
    assert "post_layout" not in info_injected["metadata"]
    assert resolve_infographic_layout(info_injected, {"definition_id": "vis.visual_abstract"}) == "radial_ring"

    post_injected = inject_content_metadata(
        _sample_content("vis.social_card", "Instagram Guide", "Key highlights."),
        definition=SimpleNamespace(id="vis.social_card", version="1.0"),
        config={"audience": "MANAGEMENT", "tone": "professional", "language": "en", "detail_level": "standard", "objective": "inform", "style": "neutral"},
        request_id="trq_test",
        evidence_ids=["evd_test_1"],
        output_constraints=batch_constraints,
    )
    assert resolve_infographic_layout(post_injected, {"definition_id": "vis.social_card"}) == "instagram_post"

    # Rendered HTML checks: Research Summary and Technical Report must NOT contain Formal Business Email header.
    html_renderer = RENDERERS.for_format("html")
    assert html_renderer is not None
    sum_html = html_renderer.render(sum_injected, options={"definition_id": "writ.research_summary", **batch_constraints}).decode("utf-8")
    rep_html = html_renderer.render(report, options={"definition_id": "writ.technical_report", **batch_constraints}).decode("utf-8")
    memo_html = html_renderer.render(memo_injected, options={"definition_id": "writ.management_memo", **batch_constraints}).decode("utf-8")
    assert "Formal Business Email" not in sum_html
    assert "Formal Business Email" not in rep_html
    assert "Executive Summary" not in rep_html and "kpi-ring" not in rep_html
    assert "Formal Business Email" in memo_html
