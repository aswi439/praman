"""Task endpoints: create, read, plan, start, cancel, events."""

from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...api.deps import db_session, policy
from ...db.models import Job, Task
from ...services.events.service import stream_events
from ...services.security.policy import Action, PolicyEnforcer
from ...services.tasks.service import (
    InputSpec,
    cancel_task,
    create_task,
    get_task,
    latest_job,
    list_tasks,
    start_task,
)
from .serializers import task_to_dict

router = APIRouter(tags=["tasks"], prefix="/tasks")


class InputIn(BaseModel):
    kind: Literal["prompt", "url", "file"]
    text: str | None = None
    text_role: Literal["instruction", "source"] = "instruction"
    url: str | None = None
    sha256: str | None = None
    filename: str | None = None
    mime_type: str | None = None
    size_bytes: int = 0


class TaskCreate(BaseModel):
    project_id: str
    title: str = Field(min_length=1, max_length=200)
    objective: str = Field(default="", max_length=8000)
    audience: str = Field(default="", max_length=120)
    tone: str = Field(default="professional", max_length=60)
    language: str = Field(default="en", max_length=40)
    detail_level: str = Field(default="standard", max_length=40)
    style: str = Field(default="neutral", max_length=60)
    output_format: str = Field(default="markdown", max_length=60)
    inputs: list[InputIn] = Field(min_length=1, max_length=50)


def _job_for(session: Session, task: Task):
    return latest_job(session, task.id)


@router.get("")
def list_all(
    project_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    compact: bool = Query(default=False),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.TASK_READ, project_id=project_id)
    tasks = list_tasks(session, project_id=project_id, limit=limit)
    jobs_by_task: dict[str, object] = {}
    if tasks:
        task_ids = [task.id for task in tasks]
        rows = session.execute(
            select(Job)
            .where(Job.task_id.in_(task_ids))
            .order_by(Job.created_at.desc(), Job.id.desc())
        ).scalars()
        for row in rows:
            if row.task_id and row.task_id not in jobs_by_task:
                jobs_by_task[row.task_id] = row
    return {
        "items": [
            task_to_dict(task, job=jobs_by_task.get(task.id), compact=compact)  # type: ignore[arg-type]
            for task in tasks
        ]
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create(
    body: TaskCreate,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, object]:
    enforcer.enforce(Action.TASK_WRITE, project_id=body.project_id)
    if idempotency_key:
        from ...db.models import IdempotencyKey

        existing = session.get(IdempotencyKey, idempotency_key)
        if existing:
            task = session.get(Task, existing.resource_id)
            if task:
                return task_to_dict(task, job=_job_for(session, task))
    task = create_task(
        session,
        project_id=body.project_id,
        title=body.title,
        objective=body.objective,
        audience=body.audience,
        tone=body.tone,
        language=body.language,
        detail_level=body.detail_level,
        style=body.style,
        output_format=body.output_format,
        inputs=[
            InputSpec(
                kind=item.kind,
                text=item.text,
                text_role=item.text_role,
                url=item.url,
                sha256=item.sha256,
                filename=item.filename,
                mime_type=item.mime_type,
                size_bytes=item.size_bytes,
            )
            for item in body.inputs
        ],
    )
    if idempotency_key:
        from ...db.models import IdempotencyKey

        session.add(IdempotencyKey(key=idempotency_key, scope="task.create", resource_id=task.id))
    return task_to_dict(task, job=_job_for(session, task))


@router.get("/{task_id}")
def read(
    task_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.TASK_READ, project_id=task.project_id)
    return task_to_dict(task, job=_job_for(session, task))


@router.get("/{task_id}/plan")
def plan(
    task_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.TASK_READ, project_id=task.project_id)
    return {
        "task_id": task.id,
        "status": task.status,
        "stages": json.loads(task.plan_json or "[]"),
        "note": "Stages are planned, not executed. Ingestion starts in Phase 03.",
    }


@router.post("/{task_id}/start", status_code=status.HTTP_202_ACCEPTED)
def start(
    task_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.TASK_START, project_id=task.project_id)
    result = start_task(session, task_id)
    return {**result, "task_id": task.id}


@router.post("/{task_id}/cancel")
def cancel(
    task_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.TASK_CANCEL, project_id=task.project_id)
    task = cancel_task(session, task_id)
    return {"task_id": task.id, "status": task.status}


@router.get("/{task_id}/events")
def events(
    task_id: str,
    request: Request,
    after: int = Query(default=0, ge=0),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> StreamingResponse:
    task = get_task(session, task_id)
    enforcer.enforce(Action.TASK_READ, project_id=task.project_id)
    last_event_id = request.headers.get("Last-Event-ID")
    after_seq = int(last_event_id) if last_event_id and last_event_id.isdigit() else after
    # End the request transaction and return the DB connection BEFORE the long-lived stream starts.
    session.commit()
    session.close()
    return StreamingResponse(
        stream_events(task_id=task.id, after_seq=after_seq),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )
