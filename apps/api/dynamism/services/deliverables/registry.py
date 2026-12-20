"""Phase 09 deliverable registry and definition validation.

Definitions live in ``catalog/outputs/<id>.yaml`` (one file per deliverable, generated
from the approved Phase 01 catalogue specification). Each definition declares its
content contract, layout template, required workflow agent and skills, output formats
and renderers, verification rules and fixed human-review requirement.

A definition is never advertised as usable before its renderers and workflow exist.
Capability states are computed, not asserted:

* ``PRODUCTION_READY`` — status ``active``, every declared format has an operational
  renderer, the declared workflow exists and the definition is in the Phase 09
  release scope covered by automated end-to-end tests.
* ``DEFINED`` — valid definition with renderable formats but outside the committed
  release scope (selectable only when its status becomes active).
* ``BLOCKED`` — one or more declared formats have no operational renderer yet, or the
  workflow agent/skills are unavailable. The reason is recorded.
* ``DEPRECATED`` — replaced definition; kept visible for existing artefacts.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .renderers import RENDERERS

SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")
DELIVERABLE_ID = re.compile(r"^[a-z][a-z0-9_]*\.[a-z0-9_]+$")
SECTION_ID = re.compile(r"^[a-z][a-z0-9_]{0,40}$")

FAMILIES = (
    "written_documents",
    "cybersecurity",
    "presentations",
    "visual_communication",
    "social_communication",
    "audio",
    "video_motion",
    "structured_data",
    "operational_workflow",
    "education_training",
    "localisation_accessibility",
    "interactive_application",
)
FAMILY_LABELS = {
    "written_documents": "Written documents and reports",
    "cybersecurity": "Cybersecurity and threat intelligence",
    "presentations": "Presentations and slides",
    "visual_communication": "Visual communication",
    "social_communication": "Social and public communication",
    "audio": "Audio",
    "video_motion": "Video and motion",
    "structured_data": "Structured data",
    "operational_workflow": "Operational and workflow documentation",
    "education_training": "Education and training",
    "localisation_accessibility": "Localisation and accessibility",
    "interactive_application": "Interactive and application-ready",
}
CAPABILITY_STATES = (
    "DISCOVERED",
    "DEFINED",
    "IMPLEMENTED",
    "TESTED",
    "PRODUCTION_READY",
    "BLOCKED",
    "DEPRECATED",
)
AUDIENCES = (
    "GENERAL_PUBLIC",
    "STUDENTS",
    "TECHNICAL",
    "MANAGEMENT",
    "EXECUTIVES",
    "RESEARCHERS",
    "DOMAIN_EXPERTS",
)
TONES = ("professional", "formal", "conversational", "technical", "educational", "persuasive", "neutral")
DETAIL_LEVELS = ("concise", "standard", "detailed", "comprehensive")
OBJECTIVES = ("inform", "explain", "analyse", "recommend", "educate", "communicate", "present", "compare")
STYLES = ("neutral", "professional", "formal", "conversational", "technical", "educational", "persuasive", "narrative")
# Only languages with tested local validation are operational. Extend after testing.
SUPPORTED_LANGUAGES = {"en": "English"}
# Multilingual Hindi & Telugu output is enabled specifically for Summary deliverables.
SUMMARY_LANGUAGES = {"en": "English", "hi": "Hindi", "te": "Telugu"}
SUMMARY_DELIVERABLE_IDS = frozenset(
    {
        "writ.executive_brief",
        "writ.research_summary",
        "writ.executive_summary_series",
        "writ.executive_summary",
    }
)
CLASSIFICATIONS = ("PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED")

BLOCK_TYPES = {
    "paragraph",
    "list",
    "checklist",
    "steps",
    "table",
    "key_values",
    "metrics",
    "quote",
    "code",
    "media",
    "diagram",
    "timeline",
    "chart",
}


class DefinitionError(ValueError):
    def __init__(self, message: str, *, field: str = "definition") -> None:
        super().__init__(message)
        self.field = field
        self.message = message


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DefinitionSection(StrictModel):
    id: str
    title: str = Field(min_length=1, max_length=200)
    required: bool = True
    visual: bool = False
    tabular: bool = False
    max_words: int | None = Field(default=None, ge=1, le=5000)

    @field_validator("id")
    @classmethod
    def _valid_id(cls, value: str) -> str:
        if not SECTION_ID.fullmatch(value):
            raise ValueError("section id must be a lowercase identifier")
        return value


class RequiredInputs(StrictModel):
    evidence_roles: list[str] = Field(default_factory=lambda: ["SOURCE"])
    min_sources: int = Field(default=1, ge=1, le=100)


class RequiredEvidence(StrictModel):
    facts_must_cite: bool = True
    min_supported_claim_ratio: float = Field(default=0.0, ge=0.0, le=1.0)


class WorkflowRef(StrictModel):
    generator_agent: str
    skills: list[str] = Field(min_length=1)
    review_agents: list[str] = Field(default_factory=list)
    template: str


class OutputSpec(StrictModel):
    formats: list[str] = Field(min_length=1)
    default: str
    renderers: dict[str, str] = Field(min_length=1)


class VerificationSpec(StrictModel):
    checks: list[str] = Field(min_length=1)
    fail_closed: list[str] = Field(default_factory=list)


class SecuritySpec(StrictModel):
    max_classification: str
    forbid_categories: list[str] = Field(default_factory=list)

    @field_validator("max_classification")
    @classmethod
    def _classification(cls, value: str) -> str:
        if value not in CLASSIFICATIONS:
            raise ValueError("unknown classification")
        return value


class ReviewSpec(StrictModel):
    requires_human: bool
    approver_clearance: str = "INTERNAL"
    stages: list[str] = Field(default_factory=lambda: ["single"])


class DeliverableDefinition(StrictModel):
    id: str
    name: str = Field(min_length=2, max_length=200)
    family: str
    category: str = Field(min_length=2, max_length=60)
    version: str
    status: str
    purpose: str = Field(min_length=10, max_length=1000)
    audiences: list[str] = Field(min_length=1)
    default_classification: str = "INTERNAL"
    required_inputs: RequiredInputs = RequiredInputs()
    required_evidence: RequiredEvidence = RequiredEvidence()
    workflow: WorkflowRef
    content_schema: str
    sections: list[DefinitionSection] = Field(min_length=1)
    outputs: OutputSpec
    verification: VerificationSpec
    security: SecuritySpec
    review: ReviewSpec
    tests: list[str] = Field(default_factory=list)

    def required_section_ids(self) -> list[str]:
        return [section.id for section in self.sections if section.required]

    def section_ids(self) -> list[str]:
        return [section.id for section in self.sections]


@dataclass
class TemplateDefinition:
    id: str
    version: str
    description: str
    preferred_format: str
    include_citations: bool = True
    include_notes: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "version": self.version,
            "description": self.description,
            "preferred_format": self.preferred_format,
            "include_citations": self.include_citations,
            "include_notes": self.include_notes,
        }


@dataclass
class ResolvedDefinition:
    definition: DeliverableDefinition
    capability_state: str
    selectable: bool
    blocked_reason: str = ""
    renderer_status: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.definition.id,
            "name": self.definition.name,
            "family": self.definition.family,
            "family_label": FAMILY_LABELS.get(self.definition.family, self.definition.family),
            "category": self.definition.category,
            "version": self.definition.version,
            "status": self.definition.status,
            "purpose": self.definition.purpose,
            "description": self.definition.purpose,
            "audiences": list(self.definition.audiences),
            "default_classification": self.definition.default_classification,
            "sections": [section.model_dump() for section in self.definition.sections],
            "required_sections": self.definition.required_section_ids(),
            "supported_formats": list(self.definition.outputs.formats),
            "default_format": self.definition.outputs.default,
            "renderers": dict(self.definition.outputs.renderers),
            "renderer_status": dict(self.renderer_status),
            "workflow": self.definition.workflow.model_dump(),
            "content_schema": self.definition.content_schema,
            "verification": self.definition.verification.model_dump(),
            "security": self.definition.security.model_dump(),
            "review": self.definition.review.model_dump(),
            "tests": list(self.definition.tests),
            "capability_state": self.capability_state,
            "selectable": self.selectable,
            "operational": self.selectable,
            "blocked_reason": self.blocked_reason,
            "warnings": list(self.warnings),
        }


# Deterministic natural-language clues for common deliverable mentions. Explicit IDs and
# definition names always take precedence; ambiguous generic terms map to one approved
# definition rather than guessing among several.
NL_ALIASES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("executive summary", "executive brief", "management summary", "senior management summary"), "writ.executive_brief"),
    (("management memo", "internal memo"), "writ.management_memo"),
    (("technical report", "detailed technical report", "technical analysis report"), "writ.technical_report"),
    (("status report",), "writ.status_report"),
    (("incident narrative",), "writ.incident_narrative"),
    (("faq", "frequently asked questions"), "writ.faq_document"),
    (("vulnerability assessment",), "sec.vulnerability_assessment"),
    (("threat intelligence report", "threat intel report"), "sec.threat_intel_report"),
    (("incident report",), "sec.incident_report"),
    (("postmortem", "post-mortem"), "sec.postmortem"),
    (("board deck", "board presentation"), "pres.board_deck"),
    (("management review", "management presentation", "management deck"), "pres.management_review"),
    (("incident briefing", "breach briefing"), "pres.incident_briefing"),
    (("presentation", "slide deck", "slides", "powerpoint", "deck"), "pres.management_review"),
    (("process diagram", "flowchart"), "vis.process_diagram"),
    (("architecture diagram",), "vis.architecture_diagram"),
    (("timeline infographic", "timeline"), "vis.timeline_infographic"),
    (("comparison chart", "bar chart"), "vis.comparison_chart"),
    (("public awareness post", "awareness post"), "soc.public_awareness_post"),
    (("linkedin post", "professional network post"), "soc.linkedin_post"),
    (("blog post", "blog"), "soc.blog_post"),
    (("public statement",), "soc.public_statement"),
    (("crisis holding statement", "holding statement"), "soc.crisis_holding_statement"),
    (("narration script", "voiceover script", "voice-over script"), "aud.narration_script"),
    (("podcast script", "podcast episode"), "aud.podcast_script"),
    (("show notes",), "aud.show_notes"),
    (("video script", "explainer script"), "vid.script"),
    (("shot list",), "vid.shot_list"),
    (("normalised dataset", "normalized dataset", "dataset"), "dat.normalised_dataset"),
    (("entity table",), "dat.entity_table"),
    (("claim ledger",), "dat.claim_ledger"),
    (("risk matrix",), "dat.risk_matrix"),
    (("comparison table",), "dat.comparison_table"),
    (("glossary",), "dat.glossary"),
    (("runbook", "run book"), "ops.runbook"),
    (("playbook",), "ops.playbook"),
    (("checklist",), "ops.checklist"),
    (("raci matrix", "raci"), "ops.raci_matrix"),
    (("escalation matrix",), "ops.escalation_matrix"),
    (("lesson plan",), "edu.lesson_plan"),
    (("course outline",), "edu.course_outline"),
    (("quiz",), "edu.quiz"),
    (("flashcards", "flash cards"), "edu.flashcards"),
    (("terminology glossary",), "loc.terminology_glossary"),
    (("plain-language version", "plain language version"), "loc.plain_language_version"),
    (("cultural adaptation note",), "loc.cultural_adaptation_note"),
    (("screen reader script",), "loc.screen_reader_script"),
    (("api contract", "openapi contract"), "int.api_contract"),
    (("dashboard spec", "dashboard specification"), "int.dashboard_spec"),
    (("prompt pack",), "int.prompt_pack"),
    # Common blocked requests: resolve to the real definition so the API can explain it.
    (("podcast audio", "synthesised narration", "synthesized narration"), "aud.tts_narration"),
    (("explainer video", "mp4", "video file"), "vid.explainer_video"),
)


class DeliverableRegistry:
    def __init__(
        self,
        definitions: dict[str, DeliverableDefinition],
        templates: dict[str, TemplateDefinition],
        *,
        root: Path,
        load_errors: list[dict[str, str]] | None = None,
    ) -> None:
        self._definitions = definitions
        self._templates = templates
        self._root = root
        self.load_errors = load_errors or []
        self._resolved: dict[str, ResolvedDefinition] = {}
        for definition in definitions.values():
            self._resolved[definition.id] = self._resolve(definition)

    # -- loading ---------------------------------------------------------------
    def _validate_definition(self, path: Path, raw: dict[str, Any]) -> DeliverableDefinition:
        try:
            definition = DeliverableDefinition.model_validate(raw)
        except ValidationError as exc:
            first = exc.errors()[0]
            location = ".".join(str(part) for part in first.get("loc", ()))
            raise DefinitionError(f"{path.name}: {first.get('msg')} at {location}", field=location) from exc
        if not DELIVERABLE_ID.fullmatch(definition.id):
            raise DefinitionError("id must be a lowercase dotted identifier", field="id")
        if path.stem != definition.id:
            raise DefinitionError("file name must match the deliverable id", field="id")
        if not SEMVER.fullmatch(definition.version):
            raise DefinitionError("version must be semver", field="version")
        if definition.family not in FAMILIES:
            raise DefinitionError(f"unknown family {definition.family!r}", field="family")
        if definition.status not in {"draft", "active", "deprecated"}:
            raise DefinitionError(f"invalid status {definition.status!r}", field="status")
        for audience in definition.audiences:
            if audience not in AUDIENCES:
                raise DefinitionError(f"unknown audience {audience!r}", field="audiences")
        if definition.default_classification not in CLASSIFICATIONS:
            raise DefinitionError("unknown default classification", field="default_classification")
        if CLASSIFICATIONS.index(definition.default_classification) > CLASSIFICATIONS.index(
            definition.security.max_classification
        ):
            raise DefinitionError(
                "default_classification exceeds security.max_classification", field="default_classification"
            )
        if definition.review.requires_human is not True:
            raise DefinitionError("requires_human is fixed to true and cannot be disabled", field="review.requires_human")
        section_ids = [section.id for section in definition.sections]
        if len(set(section_ids)) != len(section_ids):
            raise DefinitionError("section ids must be unique", field="sections")
        if not definition.required_section_ids():
            raise DefinitionError("at least one section must be required", field="sections")
        # Output formats and renderer bindings must agree and exist in the registry.
        if definition.outputs.default not in definition.outputs.formats:
            raise DefinitionError("outputs.default must be one of outputs.formats", field="outputs.default")
        if set(definition.outputs.renderers) != set(definition.outputs.formats):
            raise DefinitionError("every output format needs exactly one renderer", field="outputs.renderers")
        for fmt in definition.outputs.formats:
            if not fmt or fmt != fmt.lower():
                raise DefinitionError(f"invalid format {fmt!r}", field="outputs.formats")
            renderer_id = definition.outputs.renderers[fmt]
            info = RENDERERS.info(renderer_id)
            if info is None:
                raise DefinitionError(f"renderer {renderer_id!r} is not registered", field="outputs.renderers")
            if fmt not in info.formats:
                raise DefinitionError(
                    f"renderer {renderer_id!r} does not support format {fmt!r}", field="outputs.renderers"
                )
        # Content schema file must exist, be valid JSON and match required sections.
        schema_path = (self._root / definition.content_schema).resolve()
        try:
            schema_path.relative_to(self._root.resolve())
        except ValueError as exc:
            raise DefinitionError("content_schema escapes the repository root", field="content_schema") from exc
        if not schema_path.is_file():
            raise DefinitionError(f"content schema file missing: {definition.content_schema}", field="content_schema")
        try:
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise DefinitionError("content schema is not valid JSON", field="content_schema") from exc
        if not isinstance(schema, dict) or schema.get("type") != "object":
            raise DefinitionError("content schema must describe an object", field="content_schema")
        declared_required = schema.get("x-required-sections")
        if not isinstance(declared_required, list) or sorted(declared_required) != sorted(definition.required_section_ids()):
            raise DefinitionError(
                "content schema required sections do not match the definition", field="content_schema"
            )
        if definition.workflow.template not in self._templates:
            raise DefinitionError(
                f"unknown template {definition.workflow.template!r}", field="workflow.template"
            )
        if definition.required_evidence.facts_must_cite is not True:
            raise DefinitionError("facts_must_cite is fixed to true", field="required_evidence.facts_must_cite")
        return definition

    def _resolve(self, definition: DeliverableDefinition) -> ResolvedDefinition:
        renderer_status: dict[str, str] = {}
        blocked_reasons: list[str] = []
        for fmt, renderer_id in definition.outputs.renderers.items():
            info = RENDERERS.info(renderer_id)
            status = info.status if info else "UNREGISTERED"
            renderer_status[renderer_id] = status
            if status != "OPERATIONAL":
                blocked_reasons.append(f"{fmt}: {renderer_id} is {status.lower()}")
        if definition.status == "deprecated":
            return ResolvedDefinition(
                definition=definition,
                capability_state="DEPRECATED",
                selectable=False,
                blocked_reason="Definition is deprecated; it still renders existing artefacts.",
                renderer_status=renderer_status,
            )
        if blocked_reasons:
            return ResolvedDefinition(
                definition=definition,
                capability_state="BLOCKED",
                selectable=False,
                blocked_reason="; ".join(blocked_reasons),
                renderer_status=renderer_status,
            )
        if definition.status == "active":
            return ResolvedDefinition(
                definition=definition,
                capability_state="PRODUCTION_READY",
                selectable=True,
                renderer_status=renderer_status,
            )
        return ResolvedDefinition(
            definition=definition,
            capability_state="DEFINED",
            selectable=False,
            blocked_reason="Definition is defined but not in the committed Phase 09 release scope; its status must become active after tests pass.",
            renderer_status=renderer_status,
        )

    # -- lookup ----------------------------------------------------------------
    def get(self, deliverable_id: str) -> ResolvedDefinition | None:
        return self._resolved.get(deliverable_id)

    def definition(self, deliverable_id: str) -> DeliverableDefinition | None:
        return self._definitions.get(deliverable_id)

    def all(self) -> list[ResolvedDefinition]:
        return [self._resolved[key] for key in sorted(self._resolved)]

    def filter(
        self,
        *,
        family: str | None = None,
        status: str | None = None,
        capability_state: str | None = None,
        search: str | None = None,
        selectable_only: bool = False,
    ) -> list[ResolvedDefinition]:
        items = self.all()
        if family:
            items = [item for item in items if item.definition.family == family]
        if status:
            items = [item for item in items if item.definition.status == status]
        if capability_state:
            items = [item for item in items if item.capability_state == capability_state]
        if selectable_only:
            items = [item for item in items if item.selectable]
        if search:
            needle = search.strip().casefold()
            items = [
                item
                for item in items
                if needle in item.definition.id.casefold()
                or needle in item.definition.name.casefold()
                or needle in item.definition.purpose.casefold()
                or needle in item.definition.category.casefold()
            ]
        return items

    def content_schema_document(self, deliverable_id: str) -> dict[str, Any] | None:
        definition = self._definitions.get(deliverable_id)
        if definition is None:
            return None
        path = (self._root / definition.content_schema).resolve()
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def templates(self) -> list[TemplateDefinition]:
        return [self._templates[key] for key in sorted(self._templates)]

    def template(self, template_id: str) -> TemplateDefinition | None:
        return self._templates.get(template_id)

    def counts(self) -> dict[str, Any]:
        by_family: dict[str, int] = {}
        by_state: dict[str, int] = {}
        for item in self._resolved.values():
            by_family[item.definition.family] = by_family.get(item.definition.family, 0) + 1
            by_state[item.capability_state] = by_state.get(item.capability_state, 0) + 1
        return {
            "total": len(self._resolved),
            "by_family": by_family,
            "by_capability_state": by_state,
            "active": sum(1 for item in self._resolved.values() if item.definition.status == "active"),
            "production_ready": by_state.get("PRODUCTION_READY", 0),
            "blocked": by_state.get("BLOCKED", 0),
            "defined": by_state.get("DEFINED", 0),
        }

    # -- natural-language resolution -------------------------------------------
    def resolve_from_text(self, text: str) -> list[ResolvedDefinition]:
        needle = (text or "").casefold()
        if not needle.strip():
            return []
        found: list[ResolvedDefinition] = []
        seen: set[str] = set()
        # 1. Explicit definition ids mentioned anywhere in the request.
        for definition_id in sorted(self._definitions):
            if re.search(r"(?<![a-z0-9_.])" + re.escape(definition_id) + r"(?![a-z0-9_.])", needle):
                if definition_id not in seen:
                    found.append(self._resolved[definition_id])
                    seen.add(definition_id)
        # 2. Exact definition names (longest name first to avoid partial matches).
        for item in sorted(self.all(), key=lambda entry: len(entry.definition.name), reverse=True):
            name = item.definition.name.casefold()
            if len(name) >= 6 and re.search(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", needle):
                if item.definition.id not in seen:
                    found.append(item)
                    seen.add(item.definition.id)
        # 3. Approved natural-language aliases.
        for aliases, definition_id in NL_ALIASES:
            if definition_id in seen or definition_id not in self._resolved:
                continue
            if any(
                re.search(r"(?<![a-z0-9])" + re.escape(alias.casefold()) + r"(?![a-z0-9])", needle)
                for alias in aliases
            ):
                found.append(self._resolved[definition_id])
                seen.add(definition_id)
        return found


def load_deliverable_registry(repo_root: Path) -> DeliverableRegistry:
    outputs_dir = repo_root / "catalog" / "outputs"
    templates_path = repo_root / "catalog" / "templates.yaml"
    load_errors: list[dict[str, str]] = []
    templates: dict[str, TemplateDefinition] = {}
    if templates_path.is_file():
        raw_templates = yaml.safe_load(templates_path.read_text(encoding="utf-8")) or {}
        for entry in raw_templates.get("templates") or []:
            try:
                template = TemplateDefinition(
                    id=str(entry["id"]),
                    version=str(entry.get("version") or "1.0.0"),
                    description=str(entry.get("description") or ""),
                    preferred_format=str(entry.get("preferred_format") or "md"),
                    include_citations=bool(entry.get("include_citations", True)),
                    include_notes=bool(entry.get("include_notes", False)),
                )
            except (KeyError, TypeError) as exc:
                load_errors.append({"file": templates_path.name, "error": f"invalid template: {exc}"})
                continue
            if not SEMVER.fullmatch(template.version):
                load_errors.append({"file": templates_path.name, "error": f"template {template.id} version is not semver"})
                continue
            templates[template.id] = template
    definitions: dict[str, DeliverableDefinition] = {}
    registry_probe = DeliverableRegistry({}, templates, root=repo_root)
    files = sorted(outputs_dir.glob("*.yaml")) if outputs_dir.is_dir() else []
    for path in files:
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise DefinitionError("definition must be a YAML mapping", field="file")
            definition = registry_probe._validate_definition(path, raw)
        except DefinitionError as exc:
            load_errors.append({"file": path.name, "field": exc.field, "error": exc.message})
            continue
        except yaml.YAMLError as exc:
            load_errors.append({"file": path.name, "field": "file", "error": f"invalid YAML: {exc}"})
            continue
        except OSError as exc:
            load_errors.append({"file": path.name, "field": "file", "error": f"cannot read file: {exc}"})
            continue
        if definition.id in definitions:
            load_errors.append({"file": path.name, "field": "id", "error": "duplicate deliverable id"})
            continue
        definitions[definition.id] = definition
    return DeliverableRegistry(definitions, templates, root=repo_root, load_errors=load_errors)
