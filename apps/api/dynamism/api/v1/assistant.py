"""Assistant endpoints: conversations, messages, streaming transport.

Every answer comes from the configured provider. In Phase 06 the default provider is the
local Model Router, so a reply is real local inference or an explicit error. The ``mock``
provider still exists for tests and always labels itself.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...api.deps import db_session, policy
from ...context import get_agent_registry, get_registries, get_settings
from ...db.session import transaction
from ...errors import DynamismError, ErrorCode
from ...ids import new_id
from ...services.agents.runtime import execute_agent, execution_to_dict
from ...services.assistant.provider import get_provider, provider_names
from ...services.assistant.service import (
    begin_turn,
    create_conversation,
    finish_turn,
    get_conversation,
    history_for,
    list_conversations,
    post_message,
)
from ...services.events.service import stream_events
from ...services.models.router import InferenceRouter
from ...services.orchestration import executor as orchestration_executor
from ...services.orchestration import service as orchestration_service
from ...services.security.policy import Action, PolicyEnforcer
from .serializers import conversation_to_dict, message_to_dict

router = APIRouter(tags=["assistant"], prefix="/assistant")


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=8000)


class AgentRunCreate(BaseModel):
    project_id: str = Field(min_length=3, max_length=40)
    task_id: str = Field(min_length=3, max_length=40)
    instruction: str = Field(min_length=1, max_length=8000)
    focus: str | None = Field(default=None, max_length=500)
    skills: list[str] = Field(default_factory=list, max_length=8)
    auto_add_skills: bool = False


class WorkflowRunCreate(BaseModel):
    project_id: str = Field(min_length=3, max_length=40)
    task_id: str = Field(min_length=3, max_length=40)
    objective: str = Field(min_length=1, max_length=8000)
    focus: str | None = Field(default=None, max_length=500)
    require_approval: bool = False
    max_parallelism: int | None = Field(default=None, ge=1, le=8)
    auto_start: bool = False


@router.get("/conversations")
def conversations(
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.ASSISTANT_READ)
    items = list_conversations(session, limit=limit)
    return {"items": [conversation_to_dict(item) for item in items]}


@router.post("/conversations")
def new_conversation(
    body: ConversationCreate,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.ASSISTANT_WRITE)
    conversation = create_conversation(session, title=body.title)
    return conversation_to_dict(conversation)


@router.get("/conversations/{conversation_id}")
def conversation(
    conversation_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.ASSISTANT_READ)
    item = get_conversation(session, conversation_id)
    return {**conversation_to_dict(item), "messages": [message_to_dict(m) for m in item.messages]}


@router.get("/providers")
def providers(enforcer: PolicyEnforcer = Depends(policy)) -> dict[str, object]:
    enforcer.enforce(Action.ASSISTANT_READ)
    settings = get_settings()
    return {
        "active": settings.assistant_provider,
        "available": provider_names(),
        "note": "The router provider uses local inference only. The mock provider never runs a model.",
    }


@router.post("/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: str,
    body: MessageCreate,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.ASSISTANT_WRITE)
    provider_name = get_settings().assistant_provider
    user_message, assistant_message = post_message(
        session,
        conversation_id=conversation_id,
        user_message=body.content,
        provider_name=provider_name,
        registries=get_registries(),
    )
    return {
        "user": message_to_dict(user_message),
        "assistant": message_to_dict(assistant_message),
        "provider": assistant_message.provider,
        "is_mock": assistant_message.is_mock,
        "notice": (
            "Deterministic mock provider. No AI model is running."
            if assistant_message.is_mock
            else "Local model reply through the Model Router."
        ),
    }


@router.post("/conversations/{conversation_id}/messages/stream")
def stream_message(
    conversation_id: str,
    body: MessageCreate,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> StreamingResponse:
    """Persist the user turn, stream the reply, then persist the assistant turn.

    Token frames come from the Model Router when the provider supports streaming. A
    failure ends the stream with an explicit ``message.error`` frame, and no partial text
    is stored as a finished reply.
    """
    enforcer.enforce(Action.ASSISTANT_WRITE)
    settings = get_settings()
    provider = get_provider(settings.assistant_provider)
    user_record = begin_turn(session, conversation_id=conversation_id, user_message=body.content)
    history = history_for(session, conversation_id, exclude_message_id=user_record.id)
    session.commit()
    session.close()

    provider_name = provider.name
    is_mock = bool(provider.is_mock)
    supports_stream = bool(getattr(provider, "supports_stream", False))
    message_id = new_id("msg")
    prompt = user_record.content
    registries = get_registries()

    def frames() -> Iterator[str]:
        collected: list[str] = []
        model_meta: dict[str, object] = {}
        yield (
            "event: message.start\ndata: "
            + json.dumps({"message_id": message_id, "provider": provider_name, "is_mock": is_mock})
            + "\n\n"
        )
        try:
            if supports_stream:
                for chunk in provider.stream(user_message=prompt, history=history, registries=registries):
                    if "delta" in chunk:
                        delta = str(chunk["delta"])
                        collected.append(delta)
                        yield f"event: message.delta\ndata: {json.dumps({'message_id': message_id, 'delta': delta})}\n\n"
                    elif "done" in chunk:
                        model_meta = dict((chunk["done"] or {}).get("model") or {})
            else:
                reply = provider.reply(user_message=prompt, history=history, registries=registries)
                model_meta = dict(reply.model or {})
                for index in range(0, len(reply.content), 48):
                    delta = reply.content[index : index + 48]
                    collected.append(delta)
                    yield f"event: message.delta\ndata: {json.dumps({'message_id': message_id, 'delta': delta})}\n\n"
        except DynamismError as exc:
            yield f"event: message.error\ndata: {json.dumps({'code': exc.code.value, 'detail': exc.detail})}\n\n"
            return
        except Exception as exc:  # noqa: BLE001 - a failed stream must end with a typed error
            yield f"event: message.error\ndata: {json.dumps({'code': 'MODEL_UNAVAILABLE', 'detail': type(exc).__name__})}\n\n"
            return

        content = "".join(collected)
        try:
            with transaction() as db:
                finish_turn(
                    db,
                    conversation_id=conversation_id,
                    content=content,
                    provider=provider_name,
                    is_mock=is_mock,
                    model=model_meta or None,
                    message_id=message_id,
                )
        except DynamismError:
            yield "event: message.error\ndata: " + json.dumps({"code": "INTERNAL_ERROR", "detail": "The turn was not stored."}) + "\n\n"
            return
        yield (
            "event: message.done\ndata: "
            + json.dumps(
                {
                    "message_id": message_id,
                    "content": content,
                    "is_mock": is_mock,
                    "provider": provider_name,
                    "model": model_meta or None,
                }
            )
            + "\n\n"
        )

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/conversations/{conversation_id}/agents/{agent_id}/executions")
def chat_agent_execution(
    conversation_id: str,
    agent_id: str,
    body: AgentRunCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=80),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    """Run one individual agent from an explicit chat choice.

    The chat is only the request surface. Execution uses the same runtime and checks
    ``agent:run``; the language model never triggers an agent or a tool on its own.
    """
    enforcer.enforce(Action.ASSISTANT_WRITE)
    get_conversation(session, conversation_id)
    registry = get_agent_registry()
    loaded = registry.get(agent_id)
    if loaded is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Agent not found", "No such registered agent.")
    user_record = begin_turn(
        session,
        conversation_id=conversation_id,
        user_message=f"[Agent {loaded.manifest.name}] {body.instruction}",
    )
    execution = execute_agent(
        session,
        registry,
        agent_id=agent_id,
        project_id=body.project_id,
        task_id=body.task_id,
        instruction=body.instruction,
        focus=body.focus,
        manual_skills=body.skills,
        auto_add=body.auto_add_skills,
        exclude_skills=[],
        enforcer=enforcer,
        router=InferenceRouter(get_settings()),
        request_id=new_id("req"),
        idempotency_key=idempotency_key,
    )
    payload = execution_to_dict(execution)
    if execution.status in {"SUCCEEDED", "PARTIAL"}:
        note = "" if execution.status == "SUCCEEDED" else " The result is partial; read the warnings."
        content = (
            f"Agent {loaded.manifest.name} v{loaded.manifest.version}: {execution.status}.{note}\n\n"
            f"{json.dumps(payload['output'], indent=2, ensure_ascii=False)}"
        )
    else:
        content = (
            f"Agent {loaded.manifest.name} v{loaded.manifest.version}: {execution.status}. "
            f"{execution.error_code or 'EXECUTION_NOT_COMPLETED'}: "
            f"{execution.error_detail or 'The agent did not complete.'}"
        )
    assistant_record = finish_turn(
        session,
        conversation_id=conversation_id,
        content=content,
        provider="agent",
        is_mock=bool(payload["is_mock"]),
        suggested_actions=[
            {
                "type": "navigate",
                "route_id": "agents.list",
                "path": "/agents",
            }
        ],
    )
    return {
        "user": message_to_dict(user_record),
        "assistant": message_to_dict(assistant_record),
        "execution": payload,
        "agent": {
            "id": loaded.manifest.id,
            "name": loaded.manifest.name,
            "version": loaded.manifest.version,
        },
    }


def _workflow_plan_message(workflow, plan: dict, *, started: bool) -> str:
    status = workflow.status
    lines: list[str] = []
    if status in {"AWAITING_APPROVAL", "READY"}:
        lines.append(f"Workflow plan v{workflow.plan_version} is ready ({status}).")
    elif status == "BLOCKED":
        lines.append(f"Workflow planning is BLOCKED: {workflow.error_code or 'MISSING_CAPABILITY'} — {workflow.error_detail or 'no detail'}.")
    else:
        lines.append(f"Workflow planning did not produce an executable plan ({status}): {workflow.error_code or 'PLAN_VALIDATION_FAILED'} — {workflow.error_detail or 'no detail'}.")
    if workflow.planner_is_mock:
        lines.append("Planner runtime: labelled mock provider. No real AI model ran.")
    else:
        lines.append(f"Planner mode: {workflow.planner_mode or 'deterministic'} through the local Model Router.")
    tasks = plan.get("tasks") or []
    if tasks:
        lines.append("Plan tasks:")
        for task in tasks[:8]:
            deps = ", ".join(task.get("depends_on") or []) or "none"
            role = "mandatory" if task.get("required", True) else "optional"
            lines.append(f"- {task['key']}: {task['agent_id']}@{task.get('agent_version', '?')} ({role}, depends on: {deps})")
        graph = plan.get("graph") or {}
        groups = graph.get("parallel_groups") or []
        if groups:
            lines.append("Parallel waves: " + " | ".join(", ".join(group) for group in groups))
    warnings = plan.get("warnings") or []
    if warnings:
        lines.append("Planner warnings: " + "; ".join(str(item) for item in warnings[:4]))
    limitations = plan.get("limitations") or []
    if limitations:
        lines.append("Limitations: " + "; ".join(str(item) for item in limitations[:3]))
    if status == "AWAITING_APPROVAL":
        lines.append(
            f"Approval is required ({workflow.approval_reason or 'policy'}). No task has run. "
            "Open Workflows to approve, revise or reject the plan."
        )
    elif status == "READY" and started:
        lines.append("Execution started in the background. Follow the live task states in Workflows.")
    elif status == "READY":
        lines.append("No approval is required. Open Workflows to start execution.")
    else:
        lines.append("No task ran.")
    lines.append("Results are internal validated analysis only; no deliverable file is generated.")
    return "\n".join(lines)


@router.post("/conversations/{conversation_id}/workflows")
def chat_workflow(
    conversation_id: str,
    body: WorkflowRunCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=80),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    """Submit a multi-agent workflow from chat.

    Chat is only the request surface: the same policy checks, untrusted planner and
    backend approval gate apply. The model never approves or runs a workflow by itself.
    """
    enforcer.enforce(Action.ASSISTANT_WRITE)
    get_conversation(session, conversation_id)
    user_record = begin_turn(
        session,
        conversation_id=conversation_id,
        user_message=f"[Workflow] {body.objective}",
    )
    session.commit()
    workflow, _created = orchestration_service.create_workflow(
        session,
        project_id=body.project_id,
        task_id=body.task_id,
        objective=body.objective,
        focus=body.focus,
        conversation_id=conversation_id,
        require_approval=body.require_approval,
        max_parallelism=body.max_parallelism,
        idempotency_key=idempotency_key,
        enforcer=enforcer,
    )
    workflow_id = workflow.id
    session.commit()
    if int(workflow.plan_version or 0) == 0 and workflow.status not in orchestration_service.WORKFLOW_TERMINAL:
        orchestration_service.plan_workflow_run(workflow_id)
    started = False
    with transaction() as db:
        current = db.get(type(workflow), workflow_id)
        if body.auto_start and current is not None and current.status == "READY" and not current.approval_required:
            orchestration_service.prepare_execute(db, workflow_id, enforcer)
            started = True
    if started:
        orchestration_executor.start_workflow_execution(workflow_id)
    session.expire_all()
    current = session.get(type(workflow), workflow_id)
    plan_row = orchestration_service.latest_plan(session, workflow_id)
    plan = orchestration_service.plan_to_dict(plan_row) or {}
    assistant_record = finish_turn(
        session,
        conversation_id=conversation_id,
        content=_workflow_plan_message(current, plan, started=started),
        provider="workflow",
        is_mock=bool(current.planner_is_mock),
        suggested_actions=[{"type": "navigate", "route_id": "workflows.list", "path": "/workflows"}],
    )
    return {
        "user": message_to_dict(user_record),
        "assistant": message_to_dict(assistant_record),
        "workflow": orchestration_service.workflow_to_dict(session, current, include_tasks=True),
        "started": started,
    }


class ChatTransformationCreate(BaseModel):
    project_id: str = Field(min_length=3, max_length=40)
    task_id: str = Field(min_length=3, max_length=40)
    request: str = Field(min_length=1, max_length=4000)
    deliverable_ids: list[str] | None = Field(default=None, max_length=8)
    formats: list[str] | None = Field(default=None, max_length=12)
    audience: str = Field(default="MANAGEMENT", max_length=40)
    tone: str = Field(default="professional", max_length=40)
    language: str = Field(default="en", max_length=20)
    detail_level: str = Field(default="standard", max_length=40)
    objective: str = Field(default="inform", max_length=40)
    style: str = Field(default="neutral", max_length=40)


@router.post("/conversations/{conversation_id}/transformations")
def chat_transformation(
    conversation_id: str,
    body: ChatTransformationCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=80),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    """Start a real deliverable transformation from the chat workspace.

    The chat is only the request surface. The same transformation service, Phase 08
    orchestrator, Phase 07 runtime and Phase 06 router are used. The language model
    cannot start a transformation on its own.
    """
    from ...services.assistant.service import begin_turn, finish_turn, get_conversation, message_to_dict
    from ...services.deliverables import service as deliverable_service

    enforcer.enforce(Action.ASSISTANT_WRITE)
    get_conversation(session, conversation_id)
    user_record = begin_turn(
        session,
        conversation_id=conversation_id,
        user_message=f"[Transform] {body.request}",
    )
    try:
        request, _created = deliverable_service.create_transformation(
            session,
            project_id=body.project_id,
            task_id=body.task_id,
            request_text=body.request,
            deliverable_ids=body.deliverable_ids,
            formats=body.formats,
            deliverable_formats=None,
            config_values={
                "audience": body.audience,
                "tone": body.tone,
                "language": body.language,
                "detail_level": body.detail_level,
                "objective": body.objective,
                "style": body.style,
            },
            instructions="",
            exclusions="",
            output_constraints=None,
            conversation_id=conversation_id,
            idempotency_key=idempotency_key,
            enforcer=enforcer,
        )
    except DynamismError as exc:
        assistant_record = finish_turn(
            session,
            conversation_id=conversation_id,
            content=(
                f"I could not start that transformation ({exc.code.value}): {exc.detail}"
            ),
            provider="transformation",
            is_mock=False,
            suggested_actions=[{"type": "navigate", "route_id": "deliverables.list", "path": "/deliverables"}],
        )
        return {
            "user": message_to_dict(user_record),
            "assistant": message_to_dict(assistant_record),
            "transformation": None,
            "accepted": False,
            "error": {"code": exc.code.value, "detail": exc.detail},
        }
    session.expire_all()
    refreshed = session.get(type(request), request.id)
    payload = deliverable_service.request_to_dict(session, refreshed or request)
    artifacts = [
        f"- {artifact['filename']} ({artifact['format']}, {artifact['size_bytes']} bytes)"
        for output in payload.get("outputs", [])
        for artifact in output.get("artifacts", [])
    ]
    lines = [
        f"Transformation request {payload['id']} is {payload['status']}.",
        "Deliverables: " + ", ".join(payload.get("deliverable_ids") or []),
    ]
    if payload["status"] == "AWAITING_APPROVAL":
        lines.append("The bounded multi-deliverable plan needs your approval before tasks run. Open Deliverables to approve it.")
    elif artifacts:
        lines.append("Generated files:")
        lines.extend(artifacts)
    elif payload.get("error_detail"):
        lines.append(f"Error: {payload.get('error_code')} — {payload.get('error_detail')}")
    else:
        lines.append(f"Workflow {payload.get('workflow_id')} is running. Open Deliverables to follow progress and retrieve files.")
    lines.append("Generation is not approval or export.")
    assistant_record = finish_turn(
        session,
        conversation_id=conversation_id,
        content="\n".join(lines),
        provider="transformation",
        is_mock=False,
        suggested_actions=[{"type": "navigate", "route_id": "deliverables.list", "path": "/deliverables"}],
    )
    return {
        "user": message_to_dict(user_record),
        "assistant": message_to_dict(assistant_record),
        "transformation": payload,
        "accepted": True,
    }


@router.get("/conversations/{conversation_id}/events")
def conversation_events(
    conversation_id: str,
    request: Request,
    after: int = Query(default=0, ge=0),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> StreamingResponse:
    enforcer.enforce(Action.ASSISTANT_READ)
    get_conversation(session, conversation_id)
    last_event_id = request.headers.get("Last-Event-ID")
    after_seq = int(last_event_id) if last_event_id and last_event_id.isdigit() else after
    # End the request transaction and return the DB connection BEFORE the long-lived stream starts.
    session.commit()
    session.close()
    return StreamingResponse(
        stream_events(conversation_id=conversation_id, after_seq=after_seq, max_seconds=10),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


__all__ = ["router", "time"]
