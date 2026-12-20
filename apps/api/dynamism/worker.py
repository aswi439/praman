"""Background worker entry point.

Run with ``python -m dynamism.worker``. It claims jobs from the SQLite job table, runs
the registered handler, writes a heartbeat, and repeats.
"""

from __future__ import annotations

import argparse
import json
import logging
import signal
import socket
import time
from datetime import UTC, datetime

from .config import load_settings
from .context import configure
from .db.bootstrap import ensure_database
from .db.models import AppConfig, Job
from .db.session import init_engine, transaction
from .errors import ErrorCode
from .ids import new_ulid
from .logging_config import configure_logging
from .services.events.service import EventType, emit
from .services.jobs import service as jobs
from .services.jobs.handlers import HANDLERS, HandlerError
from .services.metrics.service import collect_metrics, record_stage

log = logging.getLogger("dynamism.worker")
HEARTBEAT_KEY = "worker.heartbeat"
_stopping = False


def _heartbeat(worker_id: str, state: str) -> None:
    payload = {
        "worker_id": worker_id,
        "state": state,
        "at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    from sqlalchemy.exc import OperationalError

    try:
        with transaction() as session:
            row = session.get(AppConfig, HEARTBEAT_KEY)
            if row is None:
                session.add(AppConfig(key=HEARTBEAT_KEY, value_json=json.dumps(payload)))
            else:
                row.value_json = json.dumps(payload)
    except OperationalError:
        # A short SQLite write contention must not stop the worker loop.
        log.warning("worker heartbeat deferred: database busy", extra={"worker_id": worker_id})


def worker_health(session=None) -> dict[str, object]:
    if session is not None:
        row = session.get(AppConfig, HEARTBEAT_KEY)
    else:
        with transaction() as owned:
            row = owned.get(AppConfig, HEARTBEAT_KEY)
    if row is None:
        return {"status": "unavailable", "detail": "No worker has run yet."}
    payload = json.loads(row.value_json or "{}")
    seen = datetime.fromisoformat(payload.get("at", "1970-01-01T00:00:00+00:00"))
    age = (datetime.now(UTC) - seen).total_seconds()
    if age > 60:
        return {"status": "degraded", "detail": f"Last worker heartbeat was {int(age)} s ago.", **payload}
    return {"status": "ok", "detail": "Worker is active.", **payload}


def run_once(worker_id: str) -> bool:
    with transaction() as session:
        jobs.recover_expired_leases(session)
        job = jobs.claim_next(session, worker_id)
    if job is None:
        return False

    started = time.perf_counter()
    try:
        with collect_metrics(), transaction() as session:
            current = session.get(Job, job.id)
            if current is None:
                return True
            if current.status == "CANCELLED":
                return True
            handler = HANDLERS.get(current.type)
            if handler is None:
                raise HandlerError("HANDLER_MISSING", f"No handler for job type {current.type!r}.")
            result = handler(session, current)  # type: ignore[operator]
            # A handler can cancel its own job (for example a cancelled understanding run).
            # A terminal state set by the handler is never overwritten by success.
            if current.status != "CANCELLED":
                jobs.succeed(session, current, result if isinstance(result, dict) else {})
        log.info("job succeeded", extra={"job_id": job.id, "job_type": job.type})
    except HandlerError as exc:
        with transaction() as session:
            current = session.get(Job, job.id)
            if current is not None:
                if exc.code in {"TASK_CANCELLED", "INGESTION_CANCELLED"}:
                    if current.source_id is None:
                        current.status = "CANCELLED"
                    emit(session, EventType.TASK_CANCELLED, task_id=current.task_id, payload={"reason": exc.code})
                else:
                    jobs.fail(session, current, code=exc.code, detail=exc.detail, retryable=exc.retryable)
                    if current.source_id is not None:
                        from .services.ingestion.service import finalize_task

                        finalize_task(session, current.task_id or "")
                    elif current.status == "FAILED":
                        emit(
                            session,
                            EventType.TASK_FAILED,
                            task_id=current.task_id,
                            payload={"code": exc.code, "detail": exc.detail},
                        )
        log.warning("job failed", extra={"job_id": job.id, "code": exc.code})
    except Exception as exc:  # pragma: no cover - defensive
        with transaction() as session:
            current = session.get(Job, job.id)
            if current is not None:
                jobs.fail(session, current, code="UNEXPECTED_ERROR", detail=type(exc).__name__, retryable=True)
                if current.source_id:
                    from .db.models import IngestionSource
                    from .services.ingestion.service import fail_source, finalize_task
                    from .services.ingestion.types import IngestionFailure

                    source = session.get(IngestionSource, current.source_id)
                    if source is not None:
                        retry_scheduled = current.status == "QUEUED"
                        fail_source(
                            session,
                            source,
                            IngestionFailure(
                                ErrorCode.INTERNAL_ERROR,
                                f"Unexpected {type(exc).__name__} while processing this source.",
                            ),
                            retry_scheduled=retry_scheduled,
                        )
                    finalize_task(session, current.task_id or "")
        log.exception("job crashed", extra={"job_id": job.id})
    finally:
        # Release GPU weights held by worker-side adapters (Moondream 2) so the
        # Model Gateway has VRAM for the reasoning model on the same 8 GB GPU.
        try:
            from .services.understanding import vision as vision_service

            if vision_service.unload():
                log.info("vision model unloaded after job", extra={"job_id": job.id})
        except Exception:  # noqa: BLE001 - release is best effort
            pass
        record_stage("job.run", (time.perf_counter() - started) * 1000, task_id=job.task_id, job_id=job.id)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DYNAMISM background worker")
    parser.add_argument("--once", action="store_true", help="Drain the queue, then exit")
    parser.add_argument("--poll-interval", type=float, default=1.0)
    parser.add_argument("--worker-id", default=None)
    args = parser.parse_args(argv)

    settings = load_settings()
    configure(settings)
    configure_logging(settings.log_level, settings.logs_dir)
    init_engine(settings.effective_database_url)
    ensure_database(settings)
    worker_id = args.worker_id or f"{socket.gethostname()}-{new_ulid()[:8]}"

    def _stop(_signum, _frame):  # type: ignore[no-untyped-def]
        global _stopping
        _stopping = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    _heartbeat(worker_id, "starting")
    log.info("worker started", extra={"worker_id": worker_id})
    try:
        while not _stopping:
            worked = run_once(worker_id)
            _heartbeat(worker_id, "idle" if not worked else "working")
            if args.once and not worked:
                break
            if not worked:
                time.sleep(args.poll_interval)
    finally:
        _heartbeat(worker_id, "stopped")
        log.info("worker stopped", extra={"worker_id": worker_id})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
