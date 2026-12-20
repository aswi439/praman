"""Tests for the five designed Executive Summary templates and Hindi/Telugu output support."""

from __future__ import annotations

import html
import io
import json

from PIL import Image
from pypdf import PdfReader

from dynamism.services.deliverables.content import inject_content_metadata, validate_content
from dynamism.services.deliverables.infographics import extract_visual_model
from dynamism.services.deliverables.registry import load_deliverable_registry
from dynamism.services.deliverables.renderers import HtmlRenderer, PdfRenderer, PngRenderer, SvgRenderer
from dynamism.services.deliverables.summaries import (
    SUMMARY_LANGUAGES,
    SUMMARY_LAYOUTS,
    extract_summary_model,
    render_summary_html,
)
from dynamism.paths import repo_root


def _sample_summary_content(language: str = "en") -> dict:
    if language == "hi":
        return {
            "definition_id": "writ.executive_summary_series",
            "title": "क्यू4 एआई प्लेटफॉर्म कार्यकारी सारांश",
            "subtitle": "स्थानीय दस्तावेज़ और साक्ष्य विश्लेषण संक्षेप",
            "metadata": {"language": "hi", "audience": "EXECUTIVES", "tone": "professional"},
            "sections": [
                {
                    "id": "summary",
                    "title": "सारांश",
                    "blocks": [
                        {
                            "type": "paragraph",
                            "kind": "source_derived_claim",
                            "evidence_ids": ["evd_HI01"],
                            "text": "स्थानीय मॉडल पाइपलाइन ने 100% साक्ष्य अनुपालन और 24 दस्तावेज़ प्रसंस्करण पूर्ण किया।",
                        }
                    ],
                },
                {
                    "id": "key_points",
                    "title": "मुख्य बिंदु",
                    "blocks": [
                        {
                            "type": "list",
                            "kind": "source_derived_claim",
                            "evidence_ids": ["evd_HI01"],
                            "items": [
                                "त्वरित स्थानीय अनुमान और शून्य बाहरी डेटा रिसाव।",
                                "सभी 5 कार्यकारी डिज़ाइन लेआउट PDF में समर्थित।",
                                "मानव समीक्षा और सुरक्षा गेट पूर्ण रूप से लागू।",
                            ],
                        }
                    ],
                },
                {
                    "id": "recommendations",
                    "title": "अनुशंसाएँ",
                    "blocks": [
                        {
                            "type": "list",
                            "kind": "recommendation",
                            "evidence_ids": ["evd_HI01"],
                            "items": ["प्रोडक्शन कार्यक्षेत्र में बहुभाषी सारांश सक्रिय करें।"],
                        }
                    ],
                },
            ],
            "citations": [{"evidence_id": "evd_HI01", "location": {"location_type": "document", "page_number": 1}}],
            "gaps": [],
        }
    if language == "te":
        return {
            "definition_id": "writ.executive_brief",
            "title": "ఎగ్జిక్యూటివ్ సారాంశం మరియు వ్యూహం",
            "subtitle": "లోకల్ AI విశ్లేషణ మరియు ఆధార నివేదిక",
            "metadata": {"language": "te", "audience": "EXECUTIVES", "tone": "professional"},
            "sections": [
                {
                    "id": "summary",
                    "title": "సారాంశం",
                    "blocks": [
                        {
                            "type": "paragraph",
                            "kind": "source_derived_claim",
                            "evidence_ids": ["evd_TE01"],
                            "text": "లోకల్ మోడల్ పైప్‌లైన్ 98% కచ్చితత్వంతో 12 ప్రధాన అంశాలను గుర్తించింది.",
                        }
                    ],
                },
                {
                    "id": "key_points",
                    "title": "ముఖ్య అంశాలు",
                    "blocks": [
                        {
                            "type": "list",
                            "kind": "source_derived_claim",
                            "evidence_ids": ["evd_TE01"],
                            "items": [
                                "పూర్తి భద్రతతో లోకల్ PDF మరియు HTML నివేదికల ఉత్పత్తి.",
                                "తెలుగు మరియు హిందీ భాషలలో స్పష్టమైన అవుట్‌పుట్.",
                                "అడ్మిన్ ఆమోదం మరియు ఆడిట్ ట్రేసింగ్.",
                            ],
                        }
                    ],
                },
            ],
            "citations": [{"evidence_id": "evd_TE01", "location": {"location_type": "document", "page_number": 1}}],
            "gaps": [],
        }
    return {
        "definition_id": "writ.executive_brief",
        "title": "Enterprise Cloud & AI Strategy Executive Summary",
        "subtitle": "Consolidated findings from Q4 architecture and security dossiers",
        "metadata": {"language": "en", "audience": "EXECUTIVES", "tone": "professional"},
        "sections": [
            {
                "id": "summary",
                "title": "Summary",
                "blocks": [
                    {
                        "type": "paragraph",
                        "kind": "source_derived_claim",
                        "evidence_ids": ["evd_SUM01"],
                        "text": "Local inference pipelines processed 48 sources with 100% citation traceability.",
                    },
                    {
                        "type": "metrics",
                        "kind": "source_derived_claim",
                        "evidence_ids": ["evd_SUM01"],
                        "items": [
                            {"label": "Sources Covered", "value": "48", "unit": "docs"},
                            {"label": "Traceability", "value": "100%", "unit": "verified"},
                        ],
                    },
                ],
            },
            {
                "id": "key_points",
                "title": "Key Points",
                "blocks": [
                    {
                        "type": "list",
                        "kind": "source_derived_claim",
                        "evidence_ids": ["evd_SUM01"],
                        "items": [
                            "All inference runs strictly inside local host hardware.",
                            "Multilingual Hindi & Telugu output is enabled for Summary workflows.",
                            "Automated gate validation confirms evidence citations prior to release.",
                        ],
                    }
                ],
            },
            {
                "id": "recommendations",
                "title": "Recommendations",
                "blocks": [
                    {
                        "type": "list",
                        "kind": "recommendation",
                        "evidence_ids": ["evd_SUM01"],
                        "items": ["Adopt standardized executive layouts across all project dossiers."],
                    }
                ],
            },
        ],
        "citations": [{"evidence_id": "evd_SUM01", "location": {"location_type": "document", "page_number": 1}}],
        "gaps": [],
    }


def test_all_five_summary_layouts_render_html_and_pdf_cleanly() -> None:
    content = _sample_summary_content("en")
    html_renderer = HtmlRenderer()
    pdf_renderer = PdfRenderer()

    for layout in SUMMARY_LAYOUTS:
        opts = {"definition_id": "writ.executive_brief", "summary_layout": layout}
        model = extract_summary_model(content, opts)
        assert model.layout == layout

        html_bytes = html_renderer.render(content, options=opts)
        html_text = html_bytes.decode("utf-8")
        assert content["title"] in html.unescape(html_text)
        assert html_renderer.validate(html_bytes, content).valid

        pdf_bytes = pdf_renderer.render(content, options=opts)
        assert pdf_bytes.startswith(b"%PDF-")
        pdf_val = pdf_renderer.validate(pdf_bytes, content)
        assert pdf_val.valid, (layout, pdf_val.details)
        extracted = "".join(pg.extract_text() or "" for pg in PdfReader(io.BytesIO(pdf_bytes)).pages)
        assert "evd_SUM01" in extracted


def test_summary_supports_hindi_and_telugu_pdf_validation_and_delivery() -> None:
    registry = load_deliverable_registry(repo_root())
    definition = registry.get("writ.executive_brief").definition
    pdf_renderer = PdfRenderer()

    for lang in ("hi", "te"):
        content = _sample_summary_content(lang)
        injected = inject_content_metadata(
            content,
            definition,
            {"language": lang, "audience": "EXECUTIVES", "tone": "professional", "detail_level": "standard"},
            request_id="trq_TEST",
            evidence_ids=[f"evd_{lang.upper()}01"],
            output_constraints={"summary_layout": "executive_grid", "summary_language": lang},
        )
        source_text = "100% 24 98% 12 5"
        res = validate_content(
            injected,
            definition,
            config={"language": lang, "audience": "EXECUTIVES"},
            allowed_evidence_ids={f"evd_{lang.upper()}01"},
            evidence_text_by_id={f"evd_{lang.upper()}01": source_text},
        )
        assert res.valid, (lang, res.errors)

        html_out = render_summary_html(injected, options={"definition_id": definition.id, "summary_layout": "executive_grid"})
        assert f'lang="{lang}"' in html_out
        assert injected["title"] in html_out

        pdf_bytes = pdf_renderer.render(
            injected,
            options={"definition_id": definition.id, "summary_layout": "executive_grid", "summary_language": lang},
        )
        assert pdf_bytes.startswith(b"%PDF-")
        pdf_val = pdf_renderer.validate(pdf_bytes, injected)
        assert pdf_val.valid, (lang, pdf_val.details)
        extracted = "".join(pg.extract_text() or "" for pg in PdfReader(io.BytesIO(pdf_bytes)).pages)
        assert f"evd_{lang.upper()}01" in extracted
        assert SUMMARY_LANGUAGES[lang] in ("Hindi", "Telugu")


def test_email_letter_and_instagram_post_templates_render_cleanly() -> None:
    # 1. Formal Business Email / Plain-Paper Letter template (orange-bordered white PDF/HTML)
    email_content = {
        "definition_id": "writ.management_memo",
        "title": "Q4 AI Security Compliance Rollout Notice",
        "subtitle": "Management communication for review team",
        "metadata": {"language": "en", "audience": "MANAGEMENT", "tone": "professional"},
        "sections": [
            {
                "id": "purpose",
                "title": "Purpose",
                "blocks": [
                    {
                        "type": "paragraph",
                        "kind": "source_derived_claim",
                        "evidence_ids": ["evd_EM01"],
                        "text": "This letter confirms the rollout schedule for local AI audit verification.",
                    }
                ],
            },
            {
                "id": "background",
                "title": "Background",
                "blocks": [
                    {
                        "type": "paragraph",
                        "kind": "source_derived_claim",
                        "evidence_ids": ["evd_EM01"],
                        "text": "All 12 verification checks now execute locally without external calls.",
                    }
                ],
            },
            {
                "id": "findings",
                "title": "Findings",
                "blocks": [
                    {
                        "type": "paragraph",
                        "kind": "source_derived_claim",
                        "evidence_ids": ["evd_EM01"],
                        "text": "Gate validation completed with zero blocking policy issues.",
                    }
                ],
            },
            {
                "id": "recommendations",
                "title": "Recommendations",
                "blocks": [
                    {
                        "type": "paragraph",
                        "kind": "recommendation",
                        "evidence_ids": ["evd_EM01"],
                        "text": "Please review and approve the attached schedule before Friday.",
                    }
                ],
            },
        ],
        "citations": [{"evidence_id": "evd_EM01"}],
        "gaps": [],
    }
    email_opts = {"definition_id": "writ.management_memo", "communication_template": "email_letter"}
    html_bytes = HtmlRenderer().render(email_content, options=email_opts)
    assert "em-frame" in html_bytes.decode("utf-8")
    assert "#EA7D24" in html_bytes.decode("utf-8")
    pdf_bytes = PdfRenderer().render(email_content, options=email_opts)
    assert PdfRenderer().validate(pdf_bytes, email_content).valid

    # 2. Instagram Pill-Guide visual post template (PNG + SVG)
    ig_content = {
        "definition_id": "vis.social_card",
        "title": "Instagram posting guide",
        "subtitle": "Key creator tactics from Q4 playbook",
        "metadata": {"language": "en", "post_layout": "instagram_post"},
        "sections": [
            {
                "id": "visual",
                "title": "Social card",
                "blocks": [
                    {
                        "type": "diagram",
                        "kind": "source_derived_claim",
                        "evidence_ids": ["evd_IG01"],
                        "nodes": [
                            {"id": "c1", "label": "Reels", "detail": "5-9 seconds for fun | 20-40 seconds educational"},
                            {"id": "c2", "label": "Carousels", "detail": "5-10 slides | Strong opening hook on slide 1"},
                            {"id": "c3", "label": "Single Posts", "detail": "Include strong caption | Try crisp infographics"},
                            {"id": "c4", "label": "Stories", "detail": "Post 2-3 daily | Keep audience engaged"},
                        ],
                        "edges": [
                            {"from": "c1", "to": "c2"},
                            {"from": "c2", "to": "c3"},
                            {"from": "c3", "to": "c4"},
                        ],
                    }
                ],
            }
        ],
        "citations": [{"evidence_id": "evd_IG01"}],
        "gaps": [],
    }
    ig_opts = {"definition_id": "vis.social_card", "post_layout": "instagram_post", "format": "png"}
    assert extract_visual_model(ig_content, ig_opts).layout == "instagram_post"
    png_bytes = PngRenderer().render(ig_content, options=ig_opts)
    img = Image.open(io.BytesIO(png_bytes))
    assert img.width == 1200 and img.height > 1200
    assert PngRenderer().validate(png_bytes, {**ig_content, "_render_format": "png"}).valid

    svg_bytes = SvgRenderer().render(ig_content, options={**ig_opts, "format": "svg"})
    assert SvgRenderer().validate(svg_bytes, ig_content).valid
    assert "#9343CF" in svg_bytes.decode("utf-8")
