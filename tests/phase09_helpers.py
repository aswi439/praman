"""Shared Phase 09 test helpers. No production code imports this module."""

from __future__ import annotations

import json
import re
import threading
import time
from typing import Any

from dynamism.db.session import transaction
from dynamism.errors import DynamismError, ErrorCode
from phase07_helpers import make_project, make_task, seed_evidence

DEFINITION_PATTERN = re.compile(r"Deliverable definition: ([a-z][a-z0-9_]*\.[a-z0-9_]+)")

TERMINAL = {
    "GENERATED",
    "GENERATED_WITH_WARNINGS",
    "PARTIALLY_GENERATED",
    "FAILED",
    "BLOCKED",
    "CANCELLED",
}


def default_content(definition: Any, evidence_id: str, **overrides: Any) -> dict[str, Any]:
    """Build valid structured content for one definition from a real evidence id."""
    sections: list[dict[str, Any]] = []
    for section in definition.sections:
        if section.visual:
            blocks = [
                {
                    "type": "diagram",
                    "kind": "source_derived_claim",
                    "evidence_ids": [evidence_id],
                    "nodes": [
                        {"id": "n1", "label": "Detect"},
                        {"id": "n2", "label": "Respond"},
                    ],
                    "edges": [{"from": "n1", "to": "n2", "label": "then"}],
                }
            ]
        elif section.tabular:
            blocks = [
                {
                    "type": "table",
                    "kind": "source_derived_claim",
                    "evidence_ids": [evidence_id],
                    "columns": ["Item", "Value"],
                    "rows": [["Revenue", "120 units"]],
                }
            ]
        elif definition.workflow.template == "template.slides":
            blocks = [
                {
                    "type": "list",
                    "kind": "direct_observation",
                    "evidence_ids": [evidence_id],
                    "items": [
                        {"text": "Revenue was 120 units at the close of March.", "evidence_ids": [evidence_id], "kind": "direct_observation"}
                    ],
                }
            ]
        else:
            blocks = [
                {
                    "type": "paragraph",
                    "kind": "direct_observation",
                    "evidence_ids": [evidence_id],
                    "text": "Revenue was 120 units at the close of March.",
                }
            ]
        sections.append({"id": section.id, "title": section.title, "blocks": blocks})
    content: dict[str, Any] = {
        "definition_id": definition.id,
        "title": f"{definition.name} fixture",
        "sections": sections,
        "citations": [{"evidence_id": evidence_id}],
        "gaps": [],
    }
    content.update(overrides)
    return content


class DeliverableRouter:
    """Deterministic router stub keyed by the deliverable definition in the prompt.

    It labels itself as a mock runtime. Tests provide either one content dict or a
    callable returning a content dict / raising an exception for each definition.
    """

    def __init__(
        self,
        registry: Any,
        definitions: dict[str, Any],
        *,
        evidence_id: str = "",
        is_mock: bool = True,
        delay: float = 0.0,
        capabilities_error: Exception | None = None,
    ) -> None:
        self.registry = registry
        self.definitions = {key: (list(value) if isinstance(value, list) else value) for key, value in definitions.items()}
        self.evidence_id = evidence_id
        self.is_mock = is_mock
        self.delay = delay
        self.capabilities_error = capabilities_error
        self.lock = threading.Lock()
        self.calls: list[dict[str, Any]] = []
        self.prompt_texts: list[str] = []

    def capabilities(self) -> dict[str, Any]:
        if self.capabilities_error is not None:
            raise self.capabilities_error
        return {"capabilities": {"chat": ["mdl_stub"]}, "models": 1}

    def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        text = "\n".join(str(item.get("content") or "") for item in messages)
        match = DEFINITION_PATTERN.search(text)
        definition_id = match.group(1) if match else "unknown"
        with self.lock:
            self.calls.append({"definition_id": definition_id, "messages": messages, **kwargs})
            self.prompt_texts.append(text)
            entry = self.definitions.get(definition_id)
            if isinstance(entry, list):
                value = entry.pop(0) if entry else None
            else:
                value = entry
        if self.delay:
            time.sleep(self.delay)
        if value is None:
            resolved = self.registry.get(definition_id)
            if resolved is None:
                raise DynamismError(ErrorCode.MODEL_UNAVAILABLE, 503, "No stub output", "No stub output configured.")
            value = default_content(resolved.definition, self.evidence_id)
        if callable(value):
            value = value(text)
        if isinstance(value, Exception):
            raise value
        if isinstance(value, str):
            content = value
            parsed = None
        else:
            content = json.dumps(value)
            parsed = value
        return {
            "status": "ok",
            "output": {"content": content, "parsed": parsed},
            "model": {
                "id": "mdl_stub",
                "name": "stub-instruct",
                "runtime": "stub",
                "version_digest": "sha256:stub",
                "is_mock": self.is_mock,
            },
            "usage": {"completion_tokens": 24, "total_tokens": 48},
            "timing": {"total_ms": 10},
        }


def seed_task(client, name: str = "Phase 09 project", *, texts: list[str] | None = None) -> dict[str, Any]:
    project_id = make_project(client, name)
    task_id = make_task(client, project_id)
    evidence_ids = seed_evidence(
        project_id,
        task_id,
        texts or ["Revenue was 120 units at the close of March.", "Costs were 80 units in March."],
        claims=["Revenue was 120 units."],
    )
    return {"project_id": project_id, "task_id": task_id, "evidence_ids": evidence_ids}


def submit_transformation(client, fixture: dict[str, Any], **body: Any):
    payload: dict[str, Any] = {
        "project_id": fixture["project_id"],
        "task_id": fixture["task_id"],
    }
    config = body.pop("config", None) or {}
    formats = body.pop("formats", None)
    deliverable_formats = body.pop("deliverable_formats", None)
    payload.update(body)
    if formats is not None:
        if isinstance(formats, dict):
            deliverable_formats = formats
        else:
            payload["formats"] = formats
    if deliverable_formats is not None:
        payload["deliverable_formats"] = deliverable_formats
    for key, value in config.items():
        mapped = "detail_level" if key == "detail" else key
        if mapped in {
            "audience",
            "tone",
            "language",
            "detail_level",
            "objective",
            "style",
            "audio_style",
            "audio_length",
            "audio_voice",
            "audio_language",
            "video_style",
            "video_animation",
            "video_length",
            "video_format",
            "video_focus",
            "video_focus_note",
            "video_voice",
            "video_language",
        }:
            payload[mapped] = value
    return client.post("/api/v1/transformations", json=payload)


def wait_for(client, transformation_id: str, *, timeout: float = 40.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/transformations/{transformation_id}")
        assert response.status_code == 200, response.text
        last = response.json()
        if last["status"] in TERMINAL:
            return last
        time.sleep(0.05)
    raise AssertionError(f"transformation {transformation_id} did not finish; last status {last.get('status')}")


def claim_count(task_id: str) -> int:
    from dynamism.db.models import Claim
    from sqlalchemy import func, select

    with transaction() as session:
        return int(session.execute(select(func.count()).select_from(Claim).where(Claim.task_id == task_id)).scalar_one())
