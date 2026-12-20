"""Workflow orchestration API: submit, inspect plan, approve, execute, control, results.

Every route enforces policy and project scope. The AI planner never approves or starts a
workflow; approval and execution are explicit human API actions.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...api.deps import db_session, policy
from ...context import get_settings
from ...db.models import Workflow
from ...errors import DynamismError, ErrorCode
from ...services.events.service import stream_events
from ...services.orchestration import executor, service
from ...services.orchestration.contracts import WORKFLOW_TERMINAL
from ...services.security.policy import Action, PolicyEnforcer

router = APIRouter(tags=["workflows"])


class WorkflowCreate(BaseModel):
    project_id: str = Field(min_length=3, max_length=40)
    task_id: str = Field(min_length=3, max_length=40)
    objective: str = Field(min_length=1, max_length=8000)
    focus: str | None = Field(default=None, max_length=500)
    require_approval: bool = False
    max_parallelism: int | None = Field(default=None, ge=1, le=8)


class WorkflowRevise(BaseModel):
    objective: str | None = Field(default=None, min_length=1, max_length=8000)
    focus: str | None = Field(default=None, max_length=500)
    require_approval: bool | None = None


def _serialize(session: Session, workflow: Workflow, *, include_tasks: bool = False) -> dict[str, object]:
    return service.workflow_to_dict(session, workflow, include_tasks=include_tasks)


def _refresh(session: Session, workflow_id: str) -> Workflow:
    session.expire_all()
    workflow = session.get(Workflow, workflow_id)
    if workflow is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Workflow not found", "No such workflow.")
    return workflow


@router.post("/workflows")
def create_workflow(
    body: WorkflowCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=80),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    workflow, created = service.create_workflow(
        session,
        project_id=body.project_id,
        task_id=body.task_id,
        objective=body.objective,
        focus=body.focus,
        require_approval=body.require_approval,
        max_parallelism=body.max_parallelism,
        idempotency_key=idempotency_key,
        enforcer=enforcer,
    )
    workflow_id = workflow.id
    already_planned = int(workflow.plan_version or 0) > 0 or workflow.status in WORKFLOW_TERMINAL
    session.commit()
    if created or not already_planned:
        service.plan_workflow_run(workflow_id)
    workflow = _refresh(session, workflow_id)
    response.status_code = 201 if created else 200
    return _serialize(session, workflow, include_tasks=True)


@router.get("/workflows")
def list_workflows(
    project_id: str | None = Query(default=None, max_length=40),
    task_id: str | None = Query(default=None, max_length=40),
    status: str | None = Query(default=None, max_length=30),
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.WORKFLOW_READ)
    items = service.list_workflows(
        session, enforcer, project_id=project_id, task_id=task_id, status=status, limit=limit
    )
    return {
        "items": [service.workflow_to_dict(session, item) for item in items],
        "count": len(items),
        "note": "Workflows are internal validated analyses. No deliverable file is generated.",
    }


@router.get("/workflows/{workflow_id}")
def read_workflow(
    workflow_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    workflow = service.require_workflow(session, workflow_id, enforcer)
    return _serialize(session, workflow, include_tasks=True)


@router.get("/workflows/{workflow_id}/plan")
def read_plan(
    workflow_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    workflow = service.require_workflow(session, workflow_id, enforcer)
    plan_row = service.latest_plan(session, workflow.id)
    return {
        "workflow_id": workflow.id,
        "plan_version": workflow.plan_version,
        "status": workflow.status,
        "approval_required": bool(workflow.approval_required),
        "approval_state": workflow.approval_state,
        "approval_reason": workflow.approval_reason,
        "planner_mode": workflow.planner_mode,
        "planner_is_mock": bool(workflow.planner_is_mock),
        "planner_warnings": service._loads(workflow.planner_warnings_json, []),
        "error_code": workflow.error_code,
        "error_detail": workflow.error_detail,
        "plan": service.plan_to_dict(plan_row),
    }


@router.get("/workflows/{workflow_id}/tasks")
def list_tasks(
    workflow_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    workflow = service.require_workflow(session, workflow_id, enforcer)
    tasks = sorted(workflow.tasks, key=lambda item: item.ordinal)
    return {"items": [service.task_to_dict(task) for task in tasks], "count": len(tasks)}


@router.get("/workflows/{workflow_id}/tasks/{task_key}")
def read_task(
    workflow_id: str,
    task_key: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    workflow = service.require_workflow(session, workflow_id, enforcer)
    task = next((item for item in workflow.tasks if item.task_key == task_key), None)
    if task is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Task not found", "No such task in this workflow.")
    return service.task_to_dict(task)


@router.get("/workflows/{workflow_id}/result")
def read_result(
    workflow_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.result_for(session, workflow_id, enforcer)


@router.get("/workflows/{workflow_id}/checkpoints")
def list_checkpoints(
    workflow_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    checkpoints = service.checkpoints_for(session, workflow_id, enforcer)
    return {
        "items": [service.checkpoint_to_dict(item) for item in checkpoints],
        "count": len(checkpoints),
        "note": "Checkpoints store keys, states, references and hashes only; never source text.",
    }


@router.post("/workflows/{workflow_id}/approve")
def approve_workflow(
    workflow_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    actor = enforcer.principal.id
    workflow = service.approve_workflow(session, workflow_id, enforcer, actor=actor)
    session.flush()
    return _serialize(session, workflow, include_tasks=True)


@router.post("/workflows/{workflow_id}/reject")
def reject_workflow(
    workflow_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    actor = enforcer.principal.id
    workflow = service.reject_workflow(session, workflow_id, enforcer, actor=actor)
    session.flush()
    return _serialize(session, workflow, include_tasks=True)


@router.post("/workflows/{workflow_id}/revise")
def revise_workflow(
    workflow_id: str,
    body: WorkflowRevise,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    service.revise_workflow(
        session,
        workflow_id,
        enforcer,
        objective=body.objective,
        focus=body.focus,
        require_approval=body.require_approval,
    )
    session.commit()
    service.plan_workflow_run(workflow_id, revision=True)
    workflow = _refresh(session, workflow_id)
    return _serialize(session, workflow, include_tasks=True)


@router.post("/workflows/{workflow_id}/execute")
def execute_workflow(
    workflow_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    workflow = service.prepare_execute(session, workflow_id, enforcer)
    session.commit()
    executor.start_workflow_execution(workflow_id)
    workflow = _refresh(session, workflow_id)
    return _serialize(session, workflow, include_tasks=True)


@router.post("/workflows/{workflow_id}/pause")
def pause_workflow(
    workflow_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    service.pause_workflow(session, workflow_id, enforcer)
    session.commit()
    workflow = _refresh(session, workflow_id)
    return _serialize(session, workflow, include_tasks=True)


@router.post("/workflows/{workflow_id}/resume")
def resume_workflow(
    workflow_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    service.resume_workflow(session, workflow_id, enforcer)
    session.commit()
    executor.start_workflow_execution(workflow_id)
    workflow = _refresh(session, workflow_id)
    return _serialize(session, workflow, include_tasks=True)


@router.post("/workflows/{workflow_id}/cancel")
def cancel_workflow(
    workflow_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    workflow = service.cancel_workflow(session, workflow_id, enforcer)
    terminal_before = workflow.status in WORKFLOW_TERMINAL
    session.commit()
    if not terminal_before and not executor.is_running(workflow_id):
        executor.cancel_without_runner(workflow_id)
    workflow = _refresh(session, workflow_id)
    return _serialize(session, workflow, include_tasks=True)


@router.get("/workflows/{workflow_id}/events")
def workflow_events(
    workflow_id: str,
    request: Request,
    after: int = Query(default=0, ge=0),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> StreamingResponse:
    workflow = service.require_workflow(session, workflow_id, enforcer)
    last_event_id = request.headers.get("Last-Event-ID")
    after_seq = int(last_event_id) if last_event_id and last_event_id.isdigit() else after
    settings = get_settings()
    max_seconds = 10.0 if settings.environment == "test" else 30.0
    # End the request transaction and return the DB connection BEFORE the long-lived stream starts.
    session.commit()
    session.close()
    return StreamingResponse(
        stream_events(
            workflow_id=workflow.id,
            task_id=workflow.task_id,
            after_seq=after_seq,
            max_seconds=max_seconds,
            poll_seconds=0.2 if settings.environment == "test" else 0.4,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


__all__ = ["router"]
