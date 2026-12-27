"""Request interpretation, deterministic DAG validation and optional local-AI planning.

The local model may propose *which registered agents to run and how they depend on each
other*. It never proposes instructions, permissions, timeouts, retry limits or approval
decisions. Every proposal, including a model proposal, passes the deterministic
validator before a workflow can become READY. If no local model is usable the planner
falls back to a deterministic, capability-based plan and records the limitation.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...config import Settings
from ...db.models import IngestionSource, Task, Workflow
from ...errors import DynamismError
from ...ids import new_id
from ..agents.registry import AgentRegistry
from ..agents.schemas import ManifestError, schema_key, strict_validate
from ..security.policy import Action, PolicyEnforcer
from . import providers
from .contracts import (
    CONDITION_STATUSES,
    MODEL_PLAN_SCHEMA,
    RETRYABLE_CODES,
    ModelPlan,
)
from .graph import graph_payload, validate_graph

TASK_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,23}$")
DOTTED_TOKEN = re.compile(r"(?<![a-z0-9_.])(@?[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+)(?![a-z0-9_.])")
MAX_TASK_INPUT_CHARS = 8000

OPERATIONS: tuple[dict[str, Any], ...] = (
    {
        "id": "source_analysis",
        "label": "analyse the sources and extract traceable findings",
        "keywords": (
            "analyse",
            "analyze",
            "analysis",
            "inspect",
            "examine",
            "report",
            "finding",
            "findings",
        ),
        "categories": ("source_analysis", "research_assistance"),
    },
    {
        "id": "evidence_analysis",
        "label": "extract and assess claims with supporting evidence",
        "keywords": (
            "claim",
            "claims",
            "extract",
            "assess",
            "supporting evidence",
            "evidence analysis",
            "finding",
            "findings",
        ),
        "categories": ("evidence_analysis", "claim_organisation"),
    },
    {
        "id": "quality_review",
        "label": "review quality, contradictions and coverage gaps",
        "keywords": (
            "review",
            "quality",
            "contradiction",
            "contradictions",
            "conflict",
            "conflicts",
            "governance",
            "verify",
            "challenge",
        ),
        "categories": ("evidence_quality_review", "governance_review"),
    },
    {
        "id": "summarisation",
        "label": "summarise and consolidate the analysis",
        "keywords": (
            "summarise",
            "summarize",
            "summary",
            "brief",
            "consolidate",
            "consolidation",
            "organise",
            "organize",
            "management",
            "management-oriented",
            "prepare",
        ),
        "categories": ("summarisation", "content_organisation"),
    },
)
UNSUPPORTED_OPERATIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("translation", ("translate", "translation", "french", "spanish", "german")),
    ("deliverable_file_generation", ("pdf", "powerpoint", "pptx", "docx", "xlsx", "spreadsheet")),
    ("external_action", ("send email", "delete data", "change permissions", "approve and export", "upload to")),
)
ANALYSIS_CATEGORIES = {"source_analysis", "research_assistance", "evidence_analysis", "claim_organisation"}
GOVERNANCE_CATEGORIES = {"evidence_quality_review", "governance_review"}
CONTENT_CATEGORIES = {"summarisation", "content_organisation"}
SENSITIVE_CLASSIFICATIONS = {"CONFIDENTIAL", "RESTRICTED"}


@dataclass
class PlannerResult:
    tasks: list[dict[str, Any]]
    planner_mode: str
    planner_is_mock: bool
    warnings: list[str] = field(default_factory=list)
    validation: dict[str, Any] = field(default_factory=dict)
    approval: dict[str, Any] = field(default_factory=dict)
    limitations: list[str] = field(default_factory=list)
    unsupported_operations: list[dict[str, str]] = field(default_factory=list)
    planner_notes: list[str] = field(default_factory=list)
    missing_capability: str = ""


def _clip(value: str, limit: int) -> str:
    text = (value or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _phrase_match(text: str, phrase: str) -> bool:
    pattern = r"(?<![a-z0-9])" + re.escape(phrase.casefold()) + r"(?![a-z0-9])"
    return re.search(pattern, text.casefold()) is not None


def _extract_parsed(result: dict[str, Any]) -> Any:
    output = result.get("output") or {}
    parsed = output.get("parsed")
    if isinstance(parsed, dict | list):
        return parsed
    if isinstance(parsed, str) and parsed.strip():
        try:
            return json.loads(parsed)
        except ValueError:
            return None
    content = output.get("content")
    if isinstance(content, str) and content.strip():
        text = content.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
        try:
            return json.loads(text)
        except ValueError:
            return None
    return None


def _detect_unsupported(text: str) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    for name, phrases in UNSUPPORTED_OPERATIONS:
        hits = [phrase for phrase in phrases if _phrase_match(text, phrase)]
        if hits:
            found.append({"operation": name, "matched": ", ".join(sorted(hits)[:3])})
    return found


def _role_for(manifest: Any) -> str:
    categories = set(manifest.task_categories)
    if categories & CONTENT_CATEGORIES:
        return "content"
    if categories & GOVERNANCE_CATEGORIES:
        return "governance"
    if categories & ANALYSIS_CATEGORIES:
        return "analysis"
    return "other"


def _operation_label(manifest: Any) -> str:
    categories = set(manifest.task_categories)
    for operation in OPERATIONS:
        if categories & set(operation["categories"]):
            return str(operation["label"])
    return "complete the part of the request this agent covers"


def _task_instruction(objective: str, agent_purpose: str, label: str) -> str:
    role = (
        f"\n\nTask role: {_clip(label, 220)}. "
        f"Agent responsibility: {_clip(agent_purpose, 420)}"
    )
    budget = MAX_TASK_INPUT_CHARS - len(role)
    base = _clip(objective, max(1, budget))
    return (base + role)[:MAX_TASK_INPUT_CHARS]


def _canonical_task(
    *,
    key: str,
    ordinal: int,
    agent_manifest: Any,
    objective: str,
    focus: str,
    depends_on: list[str],
    settings: Settings,
    required: bool = True,
    condition: dict[str, Any] | None = None,
    on_dependency_failure: str = "block",
    timeout_seconds: int | None = None,
    max_attempts: int | None = None,
) -> dict[str, Any]:
    label = _operation_label(agent_manifest)
    task_input: dict[str, Any] = {"instruction": _task_instruction(objective, agent_manifest.purpose, label)}
    if focus.strip():
        task_input["focus"] = _clip(focus, 500)
    allowed_timeout = min(
        int(agent_manifest.limits.max_wall_clock_s), int(settings.orchestrator_task_timeout_seconds)
    )
    allowed_attempts = int(settings.orchestrator_max_task_attempts)
    return {
        "key": key,
        "ordinal": ordinal,
        "title": _clip(f"{agent_manifest.name}: {label}", 200),
        "purpose": _clip(agent_manifest.purpose, 1200),
        "agent_id": agent_manifest.id,
        "agent_version": agent_manifest.version,
        "required": bool(required),
        "skills": list(agent_manifest.skills.required),
        "optional_skills": list(agent_manifest.skills.optional),
        "tools": list(agent_manifest.tools),
        "depends_on": list(depends_on),
        "condition": dict(condition or {}),
        "input_refs": list(depends_on),
        "on_dependency_failure": on_dependency_failure,
        "input": task_input,
        "output_contract": {
            "schema": agent_manifest.output_schema,
            "require_citations": bool(agent_manifest.quality.require_citations),
            "expected_outputs": list(agent_manifest.expected_outputs),
        },
        "timeout_seconds": allowed_timeout if timeout_seconds is None else timeout_seconds,
        "retry_policy": {
            "max_attempts": allowed_attempts if max_attempts is None else max_attempts,
            "retry_on": sorted(RETRYABLE_CODES),
        },
    }


def _model_proposal(
    router: Any,
    *,
    objective: str,
    focus: str,
    registry: AgentRegistry,
    settings: Settings,
    project_id: str,
    task_id: str,
) -> tuple[list[dict[str, Any]] | None, dict[str, Any], str]:
    """Ask the local model for an agent/dependency proposal. Returns (proposal, meta, error)."""
    ready = [loaded.manifest for loaded in registry.all() if registry.can_execute(loaded.manifest.id)]
    if not ready:
        return None, {}, "NO_READY_AGENT"
    catalog = "\n".join(
        f"- {agent.id} | {agent.name} | purpose: {_clip(agent.purpose, 220)} | "
        f"use cases: {'; '.join(agent.use_cases[:3])} | categories: {', '.join(agent.task_categories)}"
        for agent in ready
    )
    system = (
        "You are the DYNAMISM workflow planner. Propose the smallest valid set of tasks "
        "that satisfies the user's objective using ONLY the registered agents listed. "
        "Each task has a short key (t1, t2, ...), an agent_id from the list and a "
        "depends_on list of earlier task keys. Independent tasks must not depend on each "
        "other. Never invent agents, permissions or limits. Return only JSON matching the schema.\n\n"
        f"REGISTERED READY AGENTS:\n{catalog}"
    )
    user = (
        f"USER OBJECTIVE:\n{objective}\n\n"
        + (f"FOCUS:\n{focus}\n\n" if focus.strip() else "")
        + f"Return at most {settings.orchestrator_max_tasks} tasks."
    )
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    caps = router.capabilities()
    available = (caps or {}).get("capabilities") or {}
    if not available.get("chat"):
        return None, {}, "CAPABILITY_UNAVAILABLE"
    result = router.generate(
        messages,
        capability="chat",
        priority="normal",
        max_output_tokens=700,
        temperature=0.0,
        response_format={"type": "json", "schema": MODEL_PLAN_SCHEMA},
        deadline_ms=max(1000, min(120_000, int(settings.inference_timeout_seconds * 1000) - 500)),
        project_id=project_id,
        task_id=task_id,
        allow_fallback=True,
        request_id=new_id("inf"),
    )
    model = result.get("model") or {}
    meta = {
        "model_id": model.get("id"),
        "model_name": model.get("name"),
        "runtime": model.get("runtime"),
        "model_digest": model.get("version_digest"),
        "is_mock": bool(model.get("is_mock")),
    }
    parsed = _extract_parsed(result)
    if not isinstance(parsed, dict):
        return None, meta, "SCHEMA_INVALID_OUTPUT"
    try:
        validated = ModelPlan.model_validate(parsed)
    except Exception:  # noqa: BLE001 - any malformed model plan is rejected
        return None, meta, "PROPOSAL_SCHEMA_INVALID"
    if len(validated.tasks) > settings.orchestrator_max_tasks:
        return None, meta, "TOO_MANY_TASKS"
    proposal = [
        {"key": item.key, "agent_id": item.agent_id, "depends_on": list(item.depends_on)}
        for item in validated.tasks
    ]
    return proposal, meta, ""


def _tasks_from_selection(
    selection: list[dict[str, Any]],
    *,
    registry: AgentRegistry,
    objective: str,
    focus: str,
    settings: Settings,
) -> list[dict[str, Any]]:
    """Build canonical backend-owned tasks from an agent/dependency selection.

    The model never supplies limits, required flags or conditions. Governance review is
    an advisory optional task that runs only after a successful analysis dependency; a
    content summary is optional. Mandatory analysis tasks stay mandatory.
    """
    tasks: list[dict[str, Any]] = []
    selection_by_key = {item["key"]: item for item in selection}
    role_by_agent: dict[str, str] = {}
    for item in selection:
        loaded = registry.get(item["agent_id"])
        if loaded is not None:
            role_by_agent[item["agent_id"]] = _role_for(loaded.manifest)
    for index, item in enumerate(selection, start=1):
        loaded = registry.get(item["agent_id"])
        if loaded is None:
            # Keep the unknown agent in the plan so deterministic validation reports
            # AGENT_NOT_FOUND instead of silently dropping the task.
            tasks.append(
                {
                    "key": item["key"],
                    "ordinal": index,
                    "title": item["key"],
                    "purpose": "",
                    "agent_id": item["agent_id"],
                    "agent_version": "",
                    "required": bool(item.get("required", True)),
                    "skills": [],
                    "optional_skills": [],
                    "tools": [],
                    "depends_on": list(item.get("depends_on") or []),
                    "condition": dict(item.get("condition") or {}),
                    "input_refs": list(item.get("depends_on") or []),
                    "on_dependency_failure": "block",
                    "input": {"instruction": _clip(objective, MAX_TASK_INPUT_CHARS)},
                    "output_contract": {},
                    "timeout_seconds": int(settings.orchestrator_task_timeout_seconds),
                    "retry_policy": {},
                }
            )
            continue
        role = role_by_agent.get(item["agent_id"], "other")
        depends_on = list(item.get("depends_on") or [])
        required = bool(item.get("required", True))
        condition = dict(item.get("condition") or {})
        failure_policy = str(item.get("on_dependency_failure") or "block")
        if "required" not in item and role == "governance":
            required = False
            if not condition:
                analysis_keys = [
                    dep
                    for dep in depends_on
                    if role_by_agent.get(selection_by_key.get(dep, {}).get("agent_id", "")) == "analysis"
                ]
                if analysis_keys:
                    condition = {
                        "when_task": analysis_keys[0],
                        "status_in": ["SUCCEEDED", "SUCCEEDED_WITH_WARNINGS"],
                    }
        if "required" not in item and role == "content":
            required = False
        tasks.append(
            _canonical_task(
                key=item["key"],
                ordinal=index,
                agent_manifest=loaded.manifest,
                objective=objective,
                focus=focus,
                depends_on=depends_on,
                settings=settings,
                required=required,
                condition=condition,
                on_dependency_failure=failure_policy,
                timeout_seconds=item.get("timeout_seconds"),
                max_attempts=item.get("max_attempts"),
            )
        )
    return tasks


def _deterministic_selection(
    objective: str,
    registry: AgentRegistry,
    catalog: list[Any],
) -> tuple[list[dict[str, Any]], list[dict[str, str]], str]:
    """Map requested operations to registered agent categories. Never hardcodes a workflow."""
    selected: list[Any] = []
    selected_ids: set[str] = set()
    missing_operations: list[str] = []

    for operation in OPERATIONS:
        if not any(_phrase_match(objective, keyword) for keyword in operation["keywords"]):
            continue
        candidates = [
            manifest
            for manifest in catalog
            if set(manifest.task_categories) & set(operation["categories"])
        ]
        if not candidates:
            missing_operations.append(str(operation["id"]))
            continue
        candidates.sort(key=lambda item: (0 if registry.can_execute(item.id) else 1, item.id))
        chosen = candidates[0]
        if chosen.id not in selected_ids:
            selected.append(chosen)
            selected_ids.add(chosen.id)

    explicit_tokens = [match.group(1).lstrip("@").casefold() for match in DOTTED_TOKEN.finditer(objective)]
    for manifest in catalog:
        if manifest.id.casefold() in explicit_tokens and manifest.id not in selected_ids:
            selected.append(manifest)
            selected_ids.add(manifest.id)

    if not selected and not missing_operations:
        lowered = objective.casefold()
        for manifest in catalog:
            tokens = {manifest.id.casefold(), manifest.name.casefold()}
            tokens.update(category.casefold() for category in manifest.task_categories)
            tokens.update(
                part.casefold()
                for category in manifest.task_categories
                for part in category.split("_")
                if len(part) >= 5
            )
            if any(token and _phrase_match(lowered, token) for token in tokens):
                selected.append(manifest)
                selected_ids.add(manifest.id)
                break

    if not selected:
        reason = ", ".join(missing_operations) if missing_operations else "no registered agent matches"
        return [], [], reason

    def role_rank(manifest: Any) -> int:
        return {"analysis": 0, "governance": 1, "content": 2, "other": 3}.get(_role_for(manifest), 3)

    ordered = sorted(selected, key=role_rank)
    selection: list[dict[str, Any]] = []
    keys = {manifest.id: f"t{index}" for index, manifest in enumerate(ordered, start=1)}
    prior_keys: list[str] = []
    for manifest in ordered:
        role = _role_for(manifest)
        depends_on: list[str] = []
        if role == "governance":
            depends_on = [
                keys[item.id] for item in ordered if _role_for(item) == "analysis"
            ]
        elif role == "content":
            if len(ordered) > 1:
                depends_on = list(prior_keys)
        elif role == "other":
            depends_on = [keys[item.id] for item in ordered if _role_for(item) == "analysis"]
        depends_on = [dep for dep in depends_on if dep != keys[manifest.id]]
        selection.append(
            {
                "key": keys[manifest.id],
                "agent_id": manifest.id,
                "depends_on": depends_on,
            }
        )
        prior_keys.append(keys[manifest.id])
    return selection, [], ""


def validate_plan(
    session: Session,
    *,
    project_id: str,
    task_id: str,
    objective: str,
    focus: str,
    tasks: list[dict[str, Any]],
    settings: Settings,
    registry: AgentRegistry,
    enforcer: PolicyEnforcer,
    allow_duplicate_agents: bool = False,
) -> dict[str, Any]:
    """Deterministic, closed validation of a proposed plan before it may execute."""
    errors: list[dict[str, str]] = []
    warnings: list[str] = []
    limits: list[dict[str, int]] = []

    def error(code: str, detail: str, *, task_key: str = "", field: str = "") -> None:
        errors.append({"code": code, "task_key": task_key, "field": field, "detail": detail[:400]})

    if not objective or not objective.strip():
        error("OBJECTIVE_REQUIRED", "The workflow objective must not be empty.", field="objective")
    elif len(objective) > 8000:
        error("OBJECTIVE_TOO_LONG", "The workflow objective is limited to 8000 characters.", field="objective")
    if len(focus) > 500:
        error("FOCUS_TOO_LONG", "The focus is limited to 500 characters.", field="focus")
    if not tasks:
        error("EMPTY_PLAN", "The plan has no tasks.", field="tasks")
    if len(tasks) > settings.orchestrator_max_tasks:
        error(
            "TOO_MANY_TASKS",
            f"A workflow is limited to {settings.orchestrator_max_tasks} tasks.",
            field="tasks",
        )

    task = session.get(Task, task_id)
    if task is None or task.project_id != project_id:
        error("INVALID_TASK_SCOPE", "The task does not belong to this project.", field="task_id")
    if not enforcer.can(Action.TASK_READ, project_id=project_id):
        error("PROJECT_SCOPE_DENIED", "The current principal cannot access this project.", field="project_id")

    keys: list[str] = []
    agents_seen: dict[str, str] = {}
    dependencies: dict[str, list[str]] = {}
    condition_map: dict[str, dict[str, Any]] = {}
    for task_spec in tasks:
        key = str(task_spec.get("key") or "")
        if not TASK_KEY_PATTERN.fullmatch(key):
            error("INVALID_TASK_KEY", f"Invalid task key {key!r}.", task_key=key, field="key")
        elif key in keys:
            error("DUPLICATE_TASK_KEY", f"Duplicate task key {key}.", task_key=key, field="key")
        keys.append(key)
        agent_id = str(task_spec.get("agent_id") or "")
        loaded = registry.get(agent_id)
        if loaded is None:
            error("AGENT_NOT_FOUND", f"Agent {agent_id!r} is not registered.", task_key=key, field="agent_id")
            dependencies[key] = [
                str(dep) for dep in (task_spec.get("depends_on") or []) if isinstance(dep, str)
            ]
            continue
        manifest = loaded.manifest
        if agent_id in agents_seen and not allow_duplicate_agents:
            error(
                "DUPLICATE_AGENT_TASK",
                f"Agent {agent_id} is already assigned to task {agents_seen[agent_id]}. Do not duplicate analysis steps.",
                task_key=key,
                field="agent_id",
            )
        agents_seen[agent_id] = key
        state = registry.state(agent_id)
        if state != "READY":
            error("AGENT_NOT_READY", f"Agent {agent_id} is {state} and cannot execute.", task_key=key, field="agent_id")
        planned_version = str(task_spec.get("agent_version") or manifest.version)
        if planned_version != manifest.version:
            error(
                "AGENT_VERSION_CHANGED",
                f"Task {key} was planned for {agent_id}@{planned_version}, but the registered version is {manifest.version}.",
                task_key=key,
                field="agent_version",
            )
        planned_skills = [str(item) for item in (task_spec.get("skills") or [])]
        all_skills = list(dict.fromkeys([*manifest.skills.required, *planned_skills]))
        for skill_id in all_skills:
            loaded_skill = registry.skills.get(skill_id)
            if loaded_skill is None:
                error("SKILL_NOT_FOUND", f"Skill {skill_id} is not registered.", task_key=key, field="skills")
                continue
            if registry.skills.state(skill_id) != "ACTIVE":
                error(
                    "SKILL_DISABLED",
                    f"Skill {skill_id} is {registry.skills.state(skill_id)}.",
                    task_key=key,
                    field="skills",
                )
                continue
            compatible, reason = registry.compatible(manifest, loaded_skill.manifest)
            if not compatible:
                error("SKILL_INCOMPATIBLE", reason, task_key=key, field="skills")
        for tool_id in manifest.tools:
            if registry.tools.get(tool_id) is None:
                error("TOOL_DENIED", f"Tool {tool_id} is not registered.", task_key=key, field="tools")
        for permission in manifest.governance.required_permissions:
            try:
                action = Action(permission)
            except ValueError:
                error("FORBIDDEN", f"Unknown permission {permission!r}.", task_key=key, field="permissions")
                continue
            if not enforcer.can(action, project_id=project_id):
                error("FORBIDDEN", f"The current principal lacks {permission}.", task_key=key, field="permissions")
        task_input = task_spec.get("input")
        if not isinstance(task_input, dict):
            error("INPUT_SCHEMA_INVALID", "Task input must be an object.", task_key=key, field="input")
        else:
            try:
                strict_validate(task_input, manifest.input_schema)
                if len(str(task_input.get("instruction") or "")) > MAX_TASK_INPUT_CHARS:
                    raise ManifestError("instruction exceeds 8000 characters", field="instruction")
            except ManifestError as exc:
                error("INPUT_SCHEMA_INVALID", exc.message, task_key=key, field="input")
        contract = task_spec.get("output_contract") or {}
        contract_schema = contract.get("schema")
        if contract_schema is not None and schema_key(contract_schema) != schema_key(manifest.output_schema):
            error(
                "OUTPUT_CONTRACT_MISMATCH",
                "The declared output schema does not match the agent contract.",
                task_key=key,
                field="output_contract",
            )
        if contract.get("require_citations") not in (None, manifest.quality.require_citations):
            error(
                "OUTPUT_CONTRACT_MISMATCH",
                "The declared citation requirement does not match the agent contract.",
                task_key=key,
                field="output_contract",
            )
        timeout = task_spec.get("timeout_seconds")
        max_timeout = min(int(manifest.limits.max_wall_clock_s), int(settings.orchestrator_task_timeout_seconds))
        if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout < 1:
            error("TIMEOUT_INVALID", "Timeout must be a positive integer of seconds.", task_key=key, field="timeout_seconds")
        elif timeout > max_timeout:
            error(
                "TIMEOUT_EXCEEDED",
                f"Timeout {timeout} s exceeds the allowed maximum of {max_timeout} s.",
                task_key=key,
                field="timeout_seconds",
            )
        retry_policy = task_spec.get("retry_policy") or {}
        attempts = retry_policy.get("max_attempts", settings.orchestrator_max_task_attempts)
        if not isinstance(attempts, int) or isinstance(attempts, bool) or attempts < 1:
            error("RETRY_LIMIT_INVALID", "Attempts must be a positive integer.", task_key=key, field="retry_policy")
        elif attempts > settings.orchestrator_max_task_attempts:
            error(
                "RETRY_LIMIT_EXCEEDED",
                f"Attempts {attempts} exceed the server limit of {settings.orchestrator_max_task_attempts}.",
                task_key=key,
                field="retry_policy",
            )
        if not isinstance(task_spec.get("required", True), bool):
            error("INVALID_REQUIRED_FLAG", "required must be true or false.", task_key=key, field="required")
        failure_policy = str(task_spec.get("on_dependency_failure") or "block")
        if failure_policy not in {"block", "skip"}:
            error(
                "INVALID_FAILURE_POLICY",
                "on_dependency_failure must be 'block' or 'skip'.",
                task_key=key,
                field="on_dependency_failure",
            )
        deps = task_spec.get("depends_on") or []
        if not isinstance(deps, list) or any(not isinstance(dep, str) for dep in deps):
            error("INVALID_DEPENDENCY", "depends_on must be a list of task keys.", task_key=key, field="depends_on")
            deps = []
        dependencies[key] = list(deps)
        condition = task_spec.get("condition") or {}
        if condition:
            if not isinstance(condition, dict):
                error("CONDITION_INVALID", "condition must be an object.", task_key=key, field="condition")
            else:
                extra = set(condition) - {"when_task", "status_in"}
                if extra:
                    error(
                        "CONDITION_INVALID",
                        f"Unsupported condition fields: {sorted(extra)}.",
                        task_key=key,
                        field="condition",
                    )
                when_task = condition.get("when_task")
                status_in = condition.get("status_in")
                if not isinstance(when_task, str) or not when_task:
                    error("CONDITION_INVALID", "condition.when_task must name a task.", task_key=key, field="condition")
                if (
                    not isinstance(status_in, list)
                    or not status_in
                    or any(item not in CONDITION_STATUSES for item in status_in)
                ):
                    error(
                        "CONDITION_INVALID",
                        "condition.status_in must list valid task states.",
                        task_key=key,
                        field="condition",
                    )
                condition_map[key] = condition

    for key, deps in dependencies.items():
        for dep in deps:
            if dep != key and dep in dependencies:
                required_flag = True
                for task_spec in tasks:
                    if str(task_spec.get("key")) == dep:
                        required_flag = bool(task_spec.get("required", True))
                        break
                if not required_flag and "OPTIONAL_DEPENDENCY_DECLARED" not in warnings:
                    warnings.append("OPTIONAL_DEPENDENCY_DECLARED")
    for key, condition in condition_map.items():
        when_task = str(condition.get("when_task") or "")
        if when_task and when_task not in dependencies:
            error("CONDITION_INVALID", f"condition task {when_task} does not exist.", task_key=key, field="condition")
        elif when_task and when_task not in dependencies.get(key, []):
            error(
                "CONDITION_INVALID",
                f"condition task {when_task} must also be a dependency of {key}.",
                task_key=key,
                field="condition",
            )
    for graph_error in validate_graph(dependencies):
        error(graph_error.code, graph_error.detail, task_key=graph_error.task_key, field="depends_on")

    if task is not None:
        sources = session.execute(
            select(func.count())
            .select_from(IngestionSource)
            .where(IngestionSource.task_id == task_id, IngestionSource.deleted_at.is_(None))
        ).scalar_one()
        if not sources:
            warnings.append("NO_SOURCE_MATERIAL")
    limits.append(
        {
            "max_tasks": int(settings.orchestrator_max_tasks),
            "max_parallel_tasks": int(settings.orchestrator_max_parallel_tasks),
            "max_attempts": int(settings.orchestrator_max_task_attempts),
            "task_timeout_seconds": int(settings.orchestrator_task_timeout_seconds),
        }
    )
    return {
        "valid": not errors,
        "errors": errors[:50],
        "warnings": warnings,
        "checks": {
            "agent_identity": "failed" if any(e["code"].startswith("AGENT_") for e in errors) else "passed",
            "skill_availability": "failed"
            if any(e["code"].startswith("SKILL_") for e in errors)
            else "passed",
            "tool_permissions": "failed"
            if any(e["code"] == "TOOL_DENIED" for e in errors)
            else "passed",
            "input_schema": "failed"
            if any(e["code"] == "INPUT_SCHEMA_INVALID" for e in errors)
            else "passed",
            "output_contract": "failed"
            if any(e["code"] == "OUTPUT_CONTRACT_MISMATCH" for e in errors)
            else "passed",
            "dependency_graph": "failed"
            if any(e["code"] in {"CYCLE_DETECTED", "UNKNOWN_DEPENDENCY", "SELF_DEPENDENCY"} for e in errors)
            else "passed",
            "project_scope": "failed"
            if any(e["code"] in {"PROJECT_SCOPE_DENIED", "INVALID_TASK_SCOPE"} for e in errors)
            else "passed",
            "resource_limits": "failed"
            if any(e["code"] in {"TOO_MANY_TASKS", "TIMEOUT_EXCEEDED", "RETRY_LIMIT_EXCEEDED"} for e in errors)
            else "passed",
            "source_references": "warning" if "NO_SOURCE_MATERIAL" in warnings else "passed",
        },
        "limits": limits[0],
    }


def approval_policy(
    tasks: list[dict[str, Any]],
    *,
    registry: AgentRegistry,
    require_approval_flag: bool,
    settings: Settings,
    sensitive_approval: bool = True,
) -> dict[str, Any]:
    reasons: list[str] = []
    if require_approval_flag:
        reasons.append("requested_by_user")
    model_tasks = 0
    for task_spec in tasks:
        loaded = registry.get(str(task_spec.get("agent_id") or ""))
        if loaded is None:
            continue
        manifest = loaded.manifest
        if manifest.governance.human_approval_required:
            reasons.append("agent_requires_approval")
        if sensitive_approval and any(
            item in SENSITIVE_CLASSIFICATIONS
            for item in manifest.context_permissions.allowed_classifications
        ):
            reasons.append("sensitive_classification_access")
        if manifest.model_requirements.capability:
            model_tasks += 1
    unique = list(dict.fromkeys(reasons))
    return {"required": bool(unique), "reason": ",".join(unique), "model_tasks": model_tasks}


def plan_limitations(
    tasks: list[dict[str, Any]],
    registry: AgentRegistry,
    unsupported: list[dict[str, str]],
) -> list[str]:
    lines: list[str] = []
    seen: set[str] = set()
    for task_spec in tasks:
        loaded = registry.get(str(task_spec.get("agent_id") or ""))
        if loaded is None:
            continue
        for limitation in loaded.manifest.limitations:
            text = _clip(limitation, 300)
            if text not in seen:
                seen.add(text)
                lines.append(text)
    for item in unsupported:
        lines.append(
            f"Unsupported request part was not planned: {item['operation']} ({item['matched']})."
        )
    lines.append("Internal validated analysis results only; no deliverable file is generated.")
    return lines[:40]


def build_plan_payload(
    *,
    version: int,
    objective: str,
    focus: str,
    planner_mode: str,
    planner_is_mock: bool,
    tasks: list[dict[str, Any]],
    validation: dict[str, Any],
    approval: dict[str, Any],
    limitations: list[str],
    unsupported_operations: list[dict[str, str]],
    max_parallelism: int,
    settings: Settings,
) -> dict[str, Any]:
    public_tasks = []
    for task_spec in tasks:
        public_tasks.append(
            {
                "key": task_spec["key"],
                "ordinal": task_spec.get("ordinal", 0),
                "title": task_spec.get("title", ""),
                "purpose": task_spec.get("purpose", ""),
                "agent_id": task_spec["agent_id"],
                "agent_version": task_spec["agent_version"],
                "required": task_spec.get("required", True),
                "skills": task_spec.get("skills", []),
                "optional_skills": task_spec.get("optional_skills", []),
                "tools": task_spec.get("tools", []),
                "depends_on": task_spec.get("depends_on", []),
                "condition": task_spec.get("condition") or {},
                "input_refs": task_spec.get("input_refs", []),
                "on_dependency_failure": task_spec.get("on_dependency_failure", "block"),
                "input": task_spec.get("input", {}),
                "output_contract": task_spec.get("output_contract", {}),
                "timeout_seconds": task_spec.get("timeout_seconds"),
                "retry_policy": task_spec.get("retry_policy", {}),
            }
        )
    return {
        "version": version,
        "objective": objective,
        "focus": focus,
        "planner_mode": planner_mode,
        "planner_is_mock": planner_is_mock,
        "tasks": public_tasks,
        "graph": graph_payload(public_tasks),
        "validation": validation,
        "approval": approval,
        "limitations": limitations,
        "unsupported_operations": unsupported_operations,
        "constraints": {
            "max_parallelism": max_parallelism,
            "max_tasks": int(settings.orchestrator_max_tasks),
            "max_parallel_tasks": int(settings.orchestrator_max_parallel_tasks),
            "max_attempts": int(settings.orchestrator_max_task_attempts),
            "task_timeout_seconds": int(settings.orchestrator_task_timeout_seconds),
            "result_kind": "internal_analysis",
        },
    }


def _plan_deliverable_tasks(
    session: Session,
    *,
    workflow: Workflow,
    registry: AgentRegistry,
    enforcer: PolicyEnforcer,
    settings: Settings,
    deliverable_tasks: Any,
    objective: str,
    focus: str,
    require_approval_flag: bool,
) -> PlannerResult:
    """Build backend-owned tasks for a Phase 09 transformation workflow.

    The transformation service supplies one task per requested deliverable. Each task
    runs the registered deliverable generation agent through the normal Phase 07 runtime
    and Phase 08 executor. No model chooses the task list; the plan is still validated
    deterministically against the agent registry, skills and limits.
    """
    agent_id = "content.deliverable_generation"
    loaded = registry.get(agent_id)
    warnings: list[str] = []
    if loaded is None or not registry.can_execute(agent_id):
        state = registry.state(agent_id)
        detail = (
            f"Deliverable generation capability is unavailable: agent {agent_id} is {state}."
            if loaded is not None
            else f"Deliverable generation capability is unavailable: agent {agent_id} is not registered."
        )
        validation = {
            "valid": False,
            "errors": [{"code": "MISSING_CAPABILITY", "task_key": "", "field": "agent_id", "detail": detail}],
            "warnings": [],
            "checks": {"capability_match": "failed"},
            "limits": {},
        }
        return PlannerResult(
            tasks=[],
            planner_mode="transformation",
            planner_is_mock=False,
            validation=validation,
            approval={"required": False, "reason": "", "model_tasks": 0},
            limitations=[detail],
            planner_notes=["deliverable_transformation"],
            missing_capability=detail,
        )
    if not isinstance(deliverable_tasks, list) or not deliverable_tasks:
        validation = {
            "valid": False,
            "errors": [{"code": "EMPTY_PLAN", "task_key": "", "field": "tasks", "detail": "No deliverables were requested."}],
            "warnings": [],
            "checks": {"input_schema": "failed"},
            "limits": {},
        }
        return PlannerResult(
            tasks=[],
            planner_mode="transformation",
            planner_is_mock=False,
            validation=validation,
            approval={"required": False, "reason": "", "model_tasks": 0},
            limitations=["No deliverables were requested."],
            planner_notes=["deliverable_transformation"],
        )
    tasks: list[dict[str, Any]] = []
    for index, spec in enumerate(deliverable_tasks, start=1):
        if not isinstance(spec, dict):
            continue
        key = str(spec.get("key") or f"t{index}")
        instruction = _clip(str(spec.get("instruction") or objective), MAX_TASK_INPUT_CHARS)
        task_focus = _clip(str(spec.get("focus") or focus), 500)
        tasks.append(
            _canonical_task(
                key=key,
                ordinal=index,
                agent_manifest=loaded.manifest,
                objective=instruction,
                focus=task_focus,
                depends_on=[],
                settings=settings,
                required=True,
            )
        )
    validation = validate_plan(
        session,
        project_id=workflow.project_id,
        task_id=workflow.task_id,
        objective=objective,
        focus=focus,
        tasks=tasks,
        settings=settings,
        registry=registry,
        enforcer=enforcer,
        # One task per deliverable reuses the same generation agent by design.
        allow_duplicate_agents=True,
    )
    result = _result(
        tasks,
        validation,
        planner_mode="transformation",
        planner_is_mock=False,
        warnings=warnings,
        registry=registry,
        require_approval_flag=require_approval_flag,
        settings=settings,
        unsupported=[],
        planner_notes=["deliverable_transformation"],
        objective=objective,
        focus=focus,
    )
    result.limitations = [
        "Structured deliverable content is generated by the Phase 07 agent runtime through the Phase 06 Model Router.",
        "Files are rendered by the Phase 09 renderer pipeline after the workflow finishes.",
        "Generation is not approval; human review and export remain a separate Phase 11 step.",
    ]
    return result


def plan_workflow(
    session: Session,
    *,
    workflow: Workflow,
    registry: AgentRegistry,
    enforcer: PolicyEnforcer,
    settings: Settings,
    router: Any | None = None,
) -> PlannerResult:
    objective = (workflow.objective or "").strip()
    focus = (workflow.focus or "").strip()
    constraints = json.loads(workflow.constraints_json or "{}")
    require_approval_flag = constraints.get("require_approval") is True
    if constraints.get("deliverable_tasks"):
        return _plan_deliverable_tasks(
            session,
            workflow=workflow,
            registry=registry,
            enforcer=enforcer,
            settings=settings,
            deliverable_tasks=constraints.get("deliverable_tasks"),
            objective=objective,
            focus=focus,
            require_approval_flag=require_approval_flag,
        )
    catalog = [loaded.manifest for loaded in registry.all()]
    warnings: list[str] = []
    planner_mode = "deterministic"
    planner_is_mock = False
    planner_notes: list[str] = []

    proposal: list[dict[str, Any]] | None = None
    if settings.orchestrator_planner == "auto" and objective:
        try:
            router_obj = router or providers.router_provider()
            proposal, meta, plan_error = _model_proposal(
                router_obj,
                objective=objective,
                focus=focus,
                registry=registry,
                settings=settings,
                project_id=workflow.project_id,
                task_id=workflow.task_id,
            )
            if proposal is not None:
                planner_is_mock = bool(meta.get("is_mock"))
                if planner_is_mock:
                    warnings.append("MOCK_PLANNER_USED")
                planner_notes.append(
                    f"model={meta.get('model_id') or 'unknown'} runtime={meta.get('runtime') or 'unknown'}"
                )
                candidate = _tasks_from_selection(
                    proposal, registry=registry, objective=objective, focus=focus, settings=settings
                )
                candidate_validation = validate_plan(
                    session,
                    project_id=workflow.project_id,
                    task_id=workflow.task_id,
                    objective=objective,
                    focus=focus,
                    tasks=candidate,
                    settings=settings,
                    registry=registry,
                    enforcer=enforcer,
                )
                if candidate_validation["valid"]:
                    planner_mode = "model"
                    return _result(
                        candidate,
                        candidate_validation,
                        planner_mode=planner_mode,
                        planner_is_mock=planner_is_mock,
                        warnings=warnings,
                        registry=registry,
                        require_approval_flag=require_approval_flag,
                        settings=settings,
                        unsupported=[],
                        planner_notes=planner_notes,
                        objective=objective,
                        focus=focus,
                    )
                first = candidate_validation["errors"][0]["code"] if candidate_validation["errors"] else "INVALID"
                warnings.append(f"MODEL_PLAN_REJECTED:{first}")
            elif plan_error:
                warnings.append(f"MODEL_PLANNER_UNAVAILABLE:{plan_error}" if plan_error in {"CAPABILITY_UNAVAILABLE", "NO_READY_AGENT"} else f"MODEL_PLANNER_INVALID:{plan_error}")
        except DynamismError as exc:
            warnings.append(f"MODEL_PLANNER_UNAVAILABLE:{exc.code.value}")
        except Exception as exc:  # noqa: BLE001 - a failed planner probe is reported, never hidden
            warnings.append(f"MODEL_PLANNER_FAILED:{type(exc).__name__}")
        if proposal is not None or warnings:
            warnings.append("DETERMINISTIC_FALLBACK")

    unsupported = _detect_unsupported(objective) if objective else []
    selection, missing, missing_detail = _deterministic_selection(objective, registry, catalog)
    if missing_detail and not selection:
        # No registered capability matched; no task is invented.
        planner_mode = "deterministic"
        validation = {
            "valid": False,
            "errors": [
                {
                    "code": "MISSING_CAPABILITY",
                    "task_key": "",
                    "field": "objective",
                    "detail": f"No registered agent can perform the requested operation: {missing_detail}.",
                }
            ],
            "warnings": warnings[:],
            "checks": {"capability_match": "failed"},
            "limits": {},
        }
        return PlannerResult(
            tasks=[],
            planner_mode=planner_mode,
            planner_is_mock=False,
            warnings=list(dict.fromkeys(warnings)),
            validation=validation,
            approval={"required": False, "reason": "", "model_tasks": 0},
            limitations=["No registered agent can perform the requested operation."],
            unsupported_operations=unsupported,
            planner_notes=planner_notes,
            missing_capability=str((validation["errors"][0])["detail"]),
        )

    if unsupported:
        names = ", ".join(item["operation"] for item in unsupported)
        warnings.append(f"UNSUPPORTED_OPERATION_NOT_PLANNED:{names}")
        for item in unsupported:
            planner_notes.append(f"unsupported:{item['operation']}")

    tasks = _tasks_from_selection(
        selection, registry=registry, objective=objective, focus=focus, settings=settings
    )
    validation = validate_plan(
        session,
        project_id=workflow.project_id,
        task_id=workflow.task_id,
        objective=objective,
        focus=focus,
        tasks=tasks,
        settings=settings,
        registry=registry,
        enforcer=enforcer,
    )
    return _result(
        tasks,
        validation,
        planner_mode="deterministic",
        planner_is_mock=False,
        warnings=warnings,
        registry=registry,
        require_approval_flag=require_approval_flag,
        settings=settings,
        unsupported=unsupported,
        planner_notes=planner_notes,
        objective=objective,
        focus=focus,
    )


def _result(
    tasks: list[dict[str, Any]],
    validation: dict[str, Any],
    *,
    planner_mode: str,
    planner_is_mock: bool,
    warnings: list[str],
    registry: AgentRegistry,
    require_approval_flag: bool,
    settings: Settings,
    unsupported: list[dict[str, str]],
    planner_notes: list[str],
    objective: str,
    focus: str,
) -> PlannerResult:
    approval = (
        approval_policy(
            tasks,
            registry=registry,
            require_approval_flag=require_approval_flag,
            settings=settings,
            # Transformation plans show the reasoning behind every deliverable, so the
            # confidential evidence grant alone does not require approval. The model
            # task limit (more than three deliverables) still does.
            sensitive_approval=planner_mode != "transformation",
        )
        if validation["valid"]
        else {"required": False, "reason": "", "model_tasks": 0}
    )
    limitations = plan_limitations(tasks, registry, unsupported)
    return PlannerResult(
        tasks=tasks,
        planner_mode=planner_mode,
        planner_is_mock=planner_is_mock,
        warnings=list(dict.fromkeys([*warnings, *validation.get("warnings", [])])),
        validation=validation,
        approval=approval,
        limitations=limitations,
        unsupported_operations=unsupported,
        planner_notes=planner_notes,
    )
