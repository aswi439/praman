"""Event stream endpoint (SSE)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ...api.deps import db_session, policy
from ...services.events.service import stream_events
from ...services.security.policy import Action, PolicyEnforcer

router = APIRouter(tags=["events"], prefix="/events")


@router.get("")
def events(
    request: Request,
    task_id: str | None = None,
    conversation_id: str | None = None,
    after: int = Query(default=0, ge=0),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> StreamingResponse:
    if task_id:
        from ...db.models import Task

        task = session.get(Task, task_id)
        if task is not None:
            enforcer.enforce(Action.TASK_READ, project_id=task.project_id)
    if conversation_id:
        enforcer.enforce(Action.ASSISTANT_READ)
    last_event_id = request.headers.get("Last-Event-ID")
    after_seq = int(last_event_id) if last_event_id and last_event_id.isdigit() else after
    # End the request transaction and return the DB connection BEFORE the long-lived stream starts.
    session.commit()
    session.close()
    return StreamingResponse(
        stream_events(task_id=task_id, conversation_id=conversation_id, after_seq=after_seq),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )
