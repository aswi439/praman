"""Phase 09 unit tests: deliverable registry, content validation and renderer metadata."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from dynamism.paths import repo_root
from dynamism.services.deliverables.content import validate_content
from dynamism.services.deliverables.registry import (
    CAPABILITY_STATES,
    FAMILIES,
    load_deliverable_registry,
)
from dynamism.services.deliverables.renderers import RENDERERS


@pytest.fixture(scope="module")
def registry():
    return load_deliverable_registry(repo_root())


def _definition(registry, deliverable_id: str):
    resolved = registry.get(deliverable_id)
    assert resolved is not None
    return resolved.definition


# --------------------------------------------------------------------------- catalogue
def test_catalogue_has_170_valid_definitions_and_no_load_errors(registry) -> None:
    assert len(registry.all()) == 172
    assert registry.load_errors == []
    assert registry.counts()["total"] == 172
    ids = [item.definition.id for item in registry.all()]
    assert len(set(ids)) == 172
    families = {item.definition.family for item in registry.all()}
    assert families == set(FAMILIES)
    assert all(item.definition.version == "1.0.0" for item in registry.all())
    assert all(item.definition.review.requires_human is True for item in registry.all())


def test_capability_states_are_computed_and_not_inflated(registry) -> None:
    states = {item.capability_state for item in registry.all()}
    assert states <= set(CAPABILITY_STATES)
    active = [item for item in registry.all() if item.definition.status == "active"]
    assert len(active) >= 25
    for item in active:
        assert item.capability_state == "PRODUCTION_READY", item.definition.id
        assert item.selectable is True
        for fmt in item.definition.outputs.formats:
            renderer = RENDERERS.for_format(fmt)
            assert renderer is not None, (item.definition.id, fmt)
    for item in registry.all():
        if item.capability_state == "BLOCKED":
            assert item.blocked_reason, item.definition.id
            assert item.selectable is False
        if item.definition.status == "draft":
            assert item.capability_state in {"DEFINED", "BLOCKED"}
            assert item.selectable is False
    blocked = [item for item in registry.all() if item.capability_state == "BLOCKED"]
    assert len(blocked) == 0
    # Local audio output is operational now; video still needs a video encoder.
    narration = registry.get("aud.tts_narration")
    assert narration.capability_state == "PRODUCTION_READY"
    assert narration.selectable is True
    # Video renderer is operational now and the catalog entry is active.
    assert registry.get("vid.explainer_video").capability_state == "PRODUCTION_READY"
    # Interactive mind map is an active HTML deliverable.
    mind_map = registry.get("vis.mind_map")
    assert mind_map is not None and mind_map.capability_state == "PRODUCTION_READY"
    assert mind_map.selectable is True
    # Interactive flashcards is an active HTML deliverable.
    flashcards = registry.get("vis.flashcards")
    assert flashcards is not None and flashcards.capability_state == "PRODUCTION_READY"
    assert flashcards.selectable is True
    # Active script-only audio deliverables are operational.
    assert registry.get("aud.narration_script").capability_state == "PRODUCTION_READY"


def test_every_active_definition_has_required_sections_and_schema(registry) -> None:
    for item in registry.all():
        definition = item.definition
        assert definition.section_ids()
        assert definition.required_section_ids()
        schema = registry.content_schema_document(definition.id)
        assert schema is not None
        assert schema["x-definition-id"] == definition.id
        assert sorted(schema["x-required-sections"]) == sorted(definition.required_section_ids())
        assert definition.workflow.generator_agent == "content.deliverable_generation"
        assert "evidence.retrieval" in definition.workflow.skills


def test_filtering_search_and_template_registry(registry) -> None:
    assert all(item.definition.family == "cybersecurity" for item in registry.filter(family="cybersecurity"))
    assert registry.filter(selectable_only=True)
    assert all(item.selectable for item in registry.filter(selectable_only=True))
    found = registry.filter(search="executive")
    assert any(item.definition.id == "writ.executive_brief" for item in found)
    assert len(registry.templates()) == 13
    assert all(item.definition.workflow.template in {t.id for t in registry.templates()} for item in registry.all())


def test_natural_language_resolution_and_blocked_explanation(registry) -> None:
    ids = [item.definition.id for item in registry.resolve_from_text("Convert this source into an executive summary.")]
    assert "writ.executive_brief" in ids
    ids = [item.definition.id for item in registry.resolve_from_text("Create an 8-slide presentation for the board.")]
    assert "pres.management_review" in ids or "pres.board_deck" in ids
    ids = [item.definition.id for item in registry.resolve_from_text("Generate the writ.technical_report now.")]
    assert "writ.technical_report" in ids
    blocked = registry.resolve_from_text("Generate a podcast audio file and an MP4 explainer video.")
    assert all(item.capability_state == "PRODUCTION_READY" for item in blocked)
    assert registry.resolve_from_text("") == []


# --------------------------------------------------------------------------- validation rules
def _mini_repo(tmp_path: Path, definition_id: str = "writ.executive_brief") -> Path:
    root = repo_root()
    (tmp_path / "catalog" / "outputs").mkdir(parents=True)
    (tmp_path / "schemas" / "deliverables").mkdir(parents=True)
    (tmp_path / "catalog" / "templates.yaml").write_text(
        (root / "catalog" / "templates.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    source_yaml = (root / "catalog" / "outputs" / f"{definition_id}.yaml").read_text(encoding="utf-8")
    (tmp_path / "catalog" / "outputs" / f"{definition_id}.yaml").write_text(source_yaml, encoding="utf-8")
    schema = (root / "schemas" / "deliverables" / f"{definition_id}.json").read_text(encoding="utf-8")
    (tmp_path / "schemas" / "deliverables" / f"{definition_id}.json").write_text(schema, encoding="utf-8")
    return tmp_path


def _mutate_definition(root: Path, definition_id: str, mutate) -> None:
    path = root / "catalog" / "outputs" / f"{definition_id}.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    mutate(raw)
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")


def test_invalid_definition_is_rejected_with_field(tmp_path: Path) -> None:
    root = _mini_repo(tmp_path)
    registry = load_deliverable_registry(root)
    assert len(registry.all()) == 1 and not registry.load_errors

    cases = [
        ("requires_human_false", lambda raw: raw["review"].__setitem__("requires_human", False), "review.requires_human"),
        ("unregistered_renderer", lambda raw: raw["outputs"]["renderers"].__setitem__("md", "renderer.missing"), "outputs.renderers"),
        ("unregistered_format", lambda raw: raw["outputs"]["formats"].append("doc"), "outputs.renderers"),
        ("unknown_template", lambda raw: raw["workflow"].__setitem__("template", "template.missing"), "workflow.template"),
        ("missing_schema", lambda raw: raw.__setitem__("content_schema", "schemas/deliverables/missing.json"), "content_schema"),
        ("facts_optional", lambda raw: raw["required_evidence"].__setitem__("facts_must_cite", False), "required_evidence.facts_must_cite"),
    ]
    for name, mutate, field in cases:
        case_root = _mini_repo(tmp_path / name)
        _mutate_definition(case_root, "writ.executive_brief", mutate)
        broken = load_deliverable_registry(case_root)
        assert broken.all() == [], name
        assert broken.load_errors, name
        assert field in broken.load_errors[0]["field"] or field in broken.load_errors[0]["error"], (name, broken.load_errors)


def test_deprecated_definition_is_not_selectable(tmp_path: Path) -> None:
    case_root = _mini_repo(tmp_path / "deprecated")
    _mutate_definition(case_root, "writ.executive_brief", lambda raw: raw.__setitem__("status", "deprecated"))
    registry = load_deliverable_registry(case_root)
    resolved = registry.get("writ.executive_brief")
    assert resolved is not None
    assert resolved.capability_state == "DEPRECATED"
    assert resolved.selectable is False


# --------------------------------------------------------------------------- content validation
def test_content_validation_accepts_complete_content(registry) -> None:
    from phase09_helpers import default_content

    definition = _definition(registry, "writ.executive_brief")
    content = default_content(definition, "evd_1")
    result = validate_content(
        content,
        definition,
        config={"language": "en", "audience": "EXECUTIVES"},
        allowed_evidence_ids={"evd_1"},
        evidence_text_by_id={"evd_1": "Revenue was 120 units at the close of March."},
    )
    assert result.valid, result.errors
    assert result.checks["required_sections"] == "passed"
    assert result.checks["numbers_preserved"] == "passed"


def test_content_validation_rejects_missing_section_and_bad_number(registry) -> None:
    from phase09_helpers import default_content

    definition = _definition(registry, "writ.executive_brief")
    content = default_content(definition, "evd_1")
    content["sections"] = [section for section in content["sections"] if section["id"] != "key_points"]
    result = validate_content(content, definition, allowed_evidence_ids={"evd_1"})
    assert not result.valid
    assert any(error["code"] == "REQUIRED_SECTION_MISSING" for error in result.errors)

    content = default_content(definition, "evd_1")
    content["sections"][0]["blocks"][0]["text"] = "Revenue was 999 units at the close of March."
    result = validate_content(
        content,
        definition,
        allowed_evidence_ids={"evd_1"},
        evidence_text_by_id={"evd_1": "Revenue was 120 units at the close of March."},
    )
    assert not result.valid
    assert any(error["code"] == "NUMBER_NOT_IN_SOURCE" for error in result.errors)
    assert result.checks["numbers_preserved"] == "failed"


def test_content_validation_rejects_unknown_evidence_and_language_mismatch(registry) -> None:
    from phase09_helpers import default_content

    definition = _definition(registry, "writ.executive_brief")
    content = default_content(definition, "evd_fake")
    result = validate_content(content, definition, allowed_evidence_ids={"evd_1"})
    assert not result.valid
    assert any(error["code"] == "UNKNOWN_EVIDENCE" for error in result.errors)

    content = default_content(definition, "evd_1", metadata={"language": "fr"})
    result = validate_content(content, definition, config={"language": "en"}, allowed_evidence_ids={"evd_1"})
    assert not result.valid
    assert any(error["code"] == "LANGUAGE_MISMATCH" for error in result.errors)


def test_content_validation_flags_duplicates_and_bad_tables(registry) -> None:
    from phase09_helpers import default_content

    definition = _definition(registry, "dat.risk_matrix")
    content = default_content(definition, "evd_1")
    table = content["sections"][0]["blocks"][0]
    assert table["type"] == "table"
    table["rows"] = [["only one cell"]]
    result = validate_content(content, definition, allowed_evidence_ids={"evd_1"})
    assert not result.valid
    assert any(error["code"] == "INVALID_TABLE_ROW" for error in result.errors)

    definition = _definition(registry, "writ.executive_brief")
    content = default_content(definition, "evd_1")
    long_text = "Revenue was 120 units at the close of March and this sentence is repeated across sections."
    for section in content["sections"]:
        section["blocks"] = [
            {
                "type": "paragraph",
                "kind": "direct_observation",
                "evidence_ids": ["evd_1"],
                "text": long_text,
            }
        ]
    result = validate_content(content, definition, allowed_evidence_ids={"evd_1"})
    assert result.valid
    assert "DUPLICATE_CONTENT" in result.warnings


# --------------------------------------------------------------------------- renderer registry
def test_renderer_registry_metadata_and_states() -> None:
    operational = [item for item in RENDERERS.list() if item["status"] == "OPERATIONAL"]
    deferred = [item for item in RENDERERS.list() if item["status"] != "OPERATIONAL"]
    assert len(operational) == 21
    assert {fmt for item in operational for fmt in item["formats"]} >= {"md", "html", "txt", "json", "yaml", "csv", "xlsx", "xml", "pdf", "docx", "pptx", "svg", "png", "jpg", "srt", "vtt", "zip", "stix", "sql", "ipynb", "py", "sh", "wav", "mp3"}
    assert not deferred
    assert all(item["version"] and item["validation_method"] for item in operational)
    assert RENDERERS.for_format("md") is not None
    assert RENDERERS.for_format("mp4") is not None
    assert RENDERERS.for_format("unknown") is None
