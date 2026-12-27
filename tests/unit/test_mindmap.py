"""Unit tests for the interactive mind map deliverable."""

from __future__ import annotations

from dynamism.services.deliverables.mindmap import (
    extract_mindmap,
    render_mindmap_html,
    validate_mindmap_html,
)


def _content() -> dict:
    nodes = [
        {"id": "r", "label": "Air Pollution–Weather Coupled Forecasting System", "group": "root", "detail": ""},
        {"id": "b1", "label": "Problem Overview & Target", "group": "branch", "detail": ""},
        {"id": "b2", "label": "Primary Beneficiaries", "group": "branch", "detail": ""},
        {"id": "b3", "label": "Root Causes of Delhi Pollution", "group": "branch", "detail": ""},
        {"id": "b4", "label": "Key Technical Concepts", "group": "branch", "detail": ""},
        {"id": "c1", "label": "Problem ID: SIH-26082", "group": "leaf", "detail": "Hackathon problem statement."},
        {"id": "c2", "label": "72-hour AQI forecast", "group": "leaf", "detail": "Dashboard for three days."},
        {"id": "c3", "label": "Government agencies", "group": "leaf", "detail": "Public health sectors."},
        {"id": "c4", "label": "Stubble Burning", "group": "leaf", "detail": "Parali burning episodes."},
        {"id": "c5", "label": "Atmospheric Inversion", "group": "leaf", "detail": "Warm air acts as a lid."},
        {"id": "c6", "label": "WRF-Chem", "group": "leaf", "detail": "Weather and chemistry model."},
    ]
    edges = [
        {"from": "r", "to": "b1"},
        {"from": "r", "to": "b2"},
        {"from": "r", "to": "b3"},
        {"from": "r", "to": "b4"},
        {"from": "b1", "to": "c1"},
        {"from": "b1", "to": "c2"},
        {"from": "b2", "to": "c3"},
        {"from": "b3", "to": "c4"},
        {"from": "b3", "to": "c5"},
        {"from": "b4", "to": "c6"},
    ]
    return {
        "definition_id": "vis.mind_map",
        "title": "Delhi NCR Air Pollution–Weather Coupled Forecasting",
        "subtitle": "Interactive overview of the source",
        "sections": [
            {
                "id": "map",
                "title": "Mind Map",
                "blocks": [
                    {
                        "type": "diagram",
                        "kind": "source_derived_claim",
                        "evidence_ids": ["evd_1"],
                        "nodes": nodes,
                        "edges": edges,
                    }
                ],
            }
        ],
        "citations": [{"evidence_id": "evd_1", "label": "SIH26082_AirPollution_Forecasting"}],
        "gaps": [],
        "metadata": {"language": "en"},
    }


def test_mindmap_extracts_tree_from_diagram_block() -> None:
    data = extract_mindmap(_content())
    tree = data["tree"]
    assert tree["label"].startswith("Air Pollution")
    assert len(tree["children"]) == 4
    labels = {child["label"]: child for child in tree["children"]}
    assert len(labels["Root Causes of Delhi Pollution"]["children"]) == 2
    assert "Atmospheric Inversion" in [item["label"] for item in labels["Root Causes of Delhi Pollution"]["children"]]
    assert data["title"].endswith("Mind Map")
    assert data["sources"] == ["SIH26082_AirPollution_Forecasting"]


def test_mindmap_falls_back_to_sections_when_diagram_is_missing() -> None:
    content = {
        "definition_id": "vis.mind_map",
        "title": "River Plan",
        "sections": [
            {"id": "map", "title": "Mind Map", "blocks": [{"type": "paragraph", "text": "The plan cuts flood risk. It adds two pumps."}]},
            {"id": "costs", "title": "Costs", "blocks": [{"type": "list", "items": [{"text": "Pumps cost 120 units"}, {"text": "Sirens cost 80 units"}]}]},
        ],
        "citations": [],
        "gaps": [],
    }
    tree = extract_mindmap(content)["tree"]
    assert tree["label"] == "River Plan"
    assert len(tree["children"]) >= 1
    assert any(child["label"] == "Costs" for child in tree["children"])


def test_mindmap_html_is_self_contained_and_valid() -> None:
    content = _content()
    page = render_mindmap_html(content)
    written = page.encode("utf-8")
    assert page.startswith("<!DOCTYPE html>")
    assert 'id="mindmap-data"' in page and 'id="canvas"' in page
    assert "Atmospheric Inversion" in page
    assert "function toggleNode" in page
    assert "View 1 source" in page
    assert "<script src=" not in page
    result = validate_mindmap_html(written, content)
    assert result.valid, result.details
    assert result.details["nodes"] == 11
    # An external script must fail validation.
    tampered = page.replace("</head>", '<script src="https://example.test/x.js"></script></head>').encode("utf-8")
    assert not validate_mindmap_html(tampered, content).valid
