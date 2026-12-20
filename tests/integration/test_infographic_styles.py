"""Tests for the six infographic layouts, tree workflow graphs, and SVG/PNG parity."""

from __future__ import annotations

import io
import json
from pathlib import Path

from PIL import Image

from dynamism.services.deliverables.infographics import INFOGRAPHIC_LAYOUTS, extract_visual_model
from dynamism.services.deliverables.renderers import PngRenderer, SvgRenderer


def _tree_content() -> dict:
    return {
        "definition_id": "vis.visual_abstract",
        "title": "DYNAMISM Architecture & AI Pipeline",
        "subtitle": "Layered local-first processing from ingestion to export",
        "sections": [
            {
                "id": "visual",
                "title": "System Architecture",
                "blocks": [
                    {
                        "type": "diagram",
                        "kind": "source_derived_claim",
                        "evidence_ids": ["evd_01ARCH"],
                        "nodes": [
                            {
                                "id": "src",
                                "label": "Source Ingestion",
                                "group": "Input Tier",
                                "detail": "PDF, Excel, DOCX and URL extraction",
                            },
                            {
                                "id": "ces",
                                "label": "Evidence Index",
                                "group": "Storage Tier",
                                "detail": "FTS5 indexed chunks in SQLite",
                            },
                            {
                                "id": "api",
                                "label": "Backend FastAPI",
                                "group": "Control Tier",
                                "detail": "REST orchestration & policy checks",
                            },
                            {
                                "id": "llm",
                                "label": "Local Model Router",
                                "group": "Inference Tier",
                                "detail": "Ollama local GPU inference engine",
                            },
                            {
                                "id": "ren",
                                "label": "Deliverable Renderers",
                                "group": "Output Tier",
                                "detail": "Vector SVG, 2x PNG, PDF & Office export",
                            },
                            {
                                "id": "ui",
                                "label": "Studio Web UI",
                                "group": "Presentation",
                                "detail": "Live inspection & batch security approval",
                            },
                        ],
                        "edges": [
                            {"from": "src", "to": "ces", "label": "chunks"},
                            {"from": "ces", "to": "api", "label": "context"},
                            {"from": "api", "to": "llm", "label": "prompt"},
                            {"from": "llm", "to": "ren", "label": "structured JSON"},
                            {"from": "ren", "to": "ui", "label": "preview"},
                            {"from": "api", "to": "ui", "label": "status events"},
                        ],
                    }
                ],
            }
        ],
        "citations": [{"evidence_id": "evd_01ARCH", "location": {"location_type": "document", "page_number": 1}}],
        "gaps": [],
    }


def _timeline_content() -> dict:
    return {
        "definition_id": "vis.timeline_infographic",
        "title": "Product Transformation Roadmap",
        "subtitle": "From raw document intake to verified human release",
        "sections": [
            {
                "id": "visual",
                "title": "Execution Phases",
                "blocks": [
                    {
                        "type": "timeline",
                        "kind": "source_derived_claim",
                        "evidence_ids": ["evd_02ROAD"],
                        "events": [
                            {
                                "when": "Phase 01 · Intake",
                                "label": "Discover Sources",
                                "detail": "Ingest files, URLs, and raw text into indexed canonical evidence blocks.",
                            },
                            {
                                "when": "Phase 02 · Plan",
                                "label": "Analyze Scope",
                                "detail": "Classify audience, language, detail level, and visual diagram strategy.",
                            },
                            {
                                "when": "Phase 03 · Build",
                                "label": "Team Assembly",
                                "detail": "Coordinate specialized worker prompts with strict source-only citations.",
                            },
                            {
                                "when": "Phase 04 · Verify",
                                "label": "Metrics & Audit",
                                "detail": "Validate schema integrity, factual numbers, and SVG/PNG output bounds.",
                            },
                            {
                                "when": "Phase 05 · Share",
                                "label": "Network Export",
                                "detail": "Publish approved deliverables simultaneously or bundle into a ZIP archive.",
                            },
                        ],
                    }
                ],
            }
        ],
        "citations": [{"evidence_id": "evd_02ROAD"}],
        "gaps": [],
    }


def _steps_content(count: int = 8) -> dict:
    sample_steps = [
        ("Audit Data Sources", "Verify input completeness, classification policy, and deduplicated text spans."),
        ("Stakeholder Align", "Configure target executive audience, professional tone, and detail depth."),
        ("Growth Benchmarks", "Extract verified baseline revenue and efficiency metrics verbatim."),
        ("Global Distribution", "Translate key insights consistently across supported regional languages."),
        ("Milestone Schedule", "Sequence delivery windows and dependency handoffs across sprints."),
        ("Risk & Governance", "Enforce citation traceability and human-in-the-loop approval gates."),
        ("Smart Synthesis", "Generate concise conclusions backed directly by evidence references."),
        ("Network Launch", "Deliver multi-format SVG, crisp raster PNG, and PDF briefs simultaneously."),
    ]
    return {
        "definition_id": "vis.one_page_infographic",
        "title": "8 Steps Infographic Workflow",
        "subtitle": "End-to-end delivery blueprint for verifiable outputs",
        "sections": [
            {
                "id": "visual",
                "title": "Key Pillars",
                "blocks": [
                    {
                        "type": "steps",
                        "kind": "source_derived_claim",
                        "evidence_ids": ["evd_03STEPS"],
                        "items": [{"text": f"{t}: {d}"} for t, d in sample_steps[:count]],
                    }
                ],
            }
        ],
        "citations": [{"evidence_id": "evd_03STEPS"}],
        "gaps": [],
    }


def test_tree_layer_assignment_and_fallback_connections() -> None:
    connected = extract_visual_model(_tree_content())
    assert connected.layout == "tree_workflow"
    layers = {n.id: n.layer for n in connected.nodes}
    assert layers["src"] < layers["ces"] < layers["api"] < layers["llm"] < layers["ren"] < layers["ui"]

    # When an input diagram has nodes without edges, synthetic tree edges connect hierarchy tiers.
    disconnected = _tree_content()
    disconnected["sections"][0]["blocks"][0]["edges"] = []
    for n in disconnected["sections"][0]["blocks"][0]["nodes"]:
        n.pop("group", None)
    fallback_model = extract_visual_model(disconnected)
    assert len(fallback_model.edges) == len(fallback_model.nodes) - 1
    assert any(n.layer > 0 for n in fallback_model.nodes)


def test_all_infographic_layouts_render_and_validate_png_and_svg() -> None:
    svg_renderer = SvgRenderer()
    png_renderer = PngRenderer()

    cases = [
        ("tree_workflow", _tree_content()),
        ("ribbon_timeline", _timeline_content()),
        ("winding_timeline", _timeline_content()),
        ("radial_ring", _steps_content(8)),
        ("zigzag_loops", _steps_content(4)),
        ("gear_cycle", _steps_content(8)),
        (
            "comparison_chart",
            {
                "definition_id": "vis.comparison_chart",
                "title": "Quarterly Capacity Comparison",
                "subtitle": "Throughput across core pipeline stages",
                "sections": [
                    {
                        "id": "visual",
                        "title": "Metrics",
                        "blocks": [
                            {
                                "type": "chart",
                                "kind": "source_derived_claim",
                                "evidence_ids": ["evd_04CHART"],
                                "chart_type": "bar",
                                "labels": ["Intake", "Index", "Infer", "Validate", "Render"],
                                "values": [42, 68, 95, 81, 90],
                            }
                        ],
                    }
                ],
                "citations": [{"evidence_id": "evd_04CHART"}],
                "gaps": [],
            },
        ),
    ]

    for layout_name, content in cases:
        assert layout_name in INFOGRAPHIC_LAYOUTS
        opts_svg = {"format": "svg", "infographic_layout": layout_name}
        svg_bytes = svg_renderer.render(content, options=opts_svg)
        svg_check = svg_renderer.validate(svg_bytes, content)
        assert svg_check.valid, (layout_name, svg_check.details)

        opts_png = {"format": "png", "infographic_layout": layout_name}
        png_bytes = png_renderer.render(content, options=opts_png)
        png_check = png_renderer.validate(png_bytes, {**content, "_render_format": "png"})
        assert png_check.valid, (layout_name, png_check.details)
        assert png_check.details["width"] == 1200
        img = Image.open(io.BytesIO(png_bytes))
        assert img.width == 1200 and img.height >= 620
