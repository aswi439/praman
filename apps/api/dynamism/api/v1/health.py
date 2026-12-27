"""Health endpoints. Availability of the app is reported separately from each subsystem."""

from __future__ import annotations

import os
import shutil
import threading
import time
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from ...api.deps import db_session
from ...context import get_settings, get_store
from ...db.session import database_health
from ...services.models.client import ModelGatewayClient
from ...worker import worker_health

router = APIRouter(tags=["health"])

_HEALTH_LOCK = threading.Lock()
_STORAGE_USAGE_CACHE: dict[str, Any] = {"at": 0.0, "root": "", "usage": 0}
_MODEL_HEALTH_CACHE: dict[tuple[str, float], tuple[float, dict[str, object]]] = {}


def _cached_usage_bytes(store) -> int:
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return store.usage_bytes()
    now = time.monotonic()
    root = str(store.root)
    with _HEALTH_LOCK:
        if _STORAGE_USAGE_CACHE["root"] == root and (now - _STORAGE_USAGE_CACHE["at"]) < 30.0:
            return int(_STORAGE_USAGE_CACHE["usage"])
    usage = store.usage_bytes()
    with _HEALTH_LOCK:
        _STORAGE_USAGE_CACHE.update({"at": now, "root": root, "usage": usage})
    return usage


def _storage_health() -> dict[str, object]:
    store = get_store()
    try:
        probe = store.staging_root / ".health"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        usage = _cached_usage_bytes(store)
        free = shutil.disk_usage(store.root).free
        status = "ok" if free > 512 * 1024 * 1024 else "degraded"
        return {
            "status": status,
            "detail": "Storage is writable." if status == "ok" else "Free disk space is below 512 MB.",
            "usage_bytes": usage,
            "free_bytes": free,
        }
    except OSError as exc:
        return {"status": "unavailable", "detail": f"Storage is not writable ({type(exc).__name__})."}


def _database_health(session: Session) -> dict[str, object]:
    try:
        session.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - defensive
        return {"status": "unavailable", "detail": f"Database query failed ({type(exc).__name__})."}
    info = database_health(session)
    return {"status": "ok", "detail": "SQLite is reachable.", **info}


def _model_health(*, fresh: bool = False) -> dict[str, object]:
    settings = get_settings()
    key = (settings.gateway_url, settings.gateway_timeout_seconds)
    use_cache = not fresh and not os.environ.get("PYTEST_CURRENT_TEST")
    now = time.monotonic()
    if use_cache:
        with _HEALTH_LOCK:
            cached = _MODEL_HEALTH_CACHE.get(key)
            if cached is not None:
                ts, payload = cached
                ttl = 10.0 if payload.get("status") == "ok" else 1.5
                if (now - ts) < ttl:
                    return dict(payload)
    status = ModelGatewayClient(settings).status()
    payload: dict[str, object] = {"status": status.status, "detail": status.detail, "models": list(status.models)}
    if use_cache:
        with _HEALTH_LOCK:
            _MODEL_HEALTH_CACHE[key] = (time.monotonic(), payload)
    return dict(payload)


@router.get("/health/live")
async def health_live() -> dict[str, str]:
    """Instant event-loop liveness probe without touching DB or worker locks."""
    return {"status": "ok"}


@router.get("/health/ready")
def health_ready(response: Response, session: Session = Depends(db_session)) -> dict[str, object]:
    """Cheap readiness check for process supervision and start scripts.

    It checks only that the database answers and the data root accepts a write.
    It does not probe the model gateway or walk the blob tree, so it stays fast
    when the gateway is down. Deep /health stays available for diagnosis.
    """
    checks: dict[str, dict[str, Any]] = {}
    try:
        session.execute(text("SELECT 1"))
        checks["database"] = {"status": "ok"}
    except Exception as exc:  # pragma: no cover - defensive
        checks["database"] = {"status": "unavailable", "reason": type(exc).__name__}
    try:
        store = get_store()
        probe = store.staging_root / ".ready"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        free = shutil.disk_usage(store.root).free
        checks["storage"] = {"status": "ok" if free > 16 * 1024 * 1024 else "degraded", "free_bytes": free}
    except OSError as exc:
        checks["storage"] = {"status": "unavailable", "reason": type(exc).__name__}
    ready = all(item["status"] == "ok" for item in checks.values())
    response.status_code = 200 if ready else 503
    return {
        "status": "ready" if ready else "not_ready",
        "application": "available" if checks["database"]["status"] == "ok" else "unavailable",
        "checks": checks,
        "note": "Readiness only. Use /health for subsystem detail.",
    }


@router.get("/health")
def health(request: Request, session: Session = Depends(db_session)) -> dict[str, object]:
    components = {
        "database": _database_health(session),
        "storage": _storage_health(),
        "worker": worker_health(session),
        "models": _model_health(),
    }
    app_ok = components["database"]["status"] == "ok"
    degraded = any(component["status"] != "ok" for component in components.values())
    return {
        "status": "ok" if app_ok and not degraded else ("degraded" if app_ok else "unavailable"),
        "application": "available" if app_ok else "unavailable",
        "version": request.app.version,
        "phase": "11",
        "components": components,
        "note": "A subsystem that is not configured is reported as unavailable, never as working.",
    }


@router.get("/health/database")
def health_database(session: Session = Depends(db_session)) -> dict[str, object]:
    return _database_health(session)


@router.get("/health/storage")
def health_storage() -> dict[str, object]:
    return _storage_health()


@router.get("/health/worker")
def health_worker() -> dict[str, object]:
    return worker_health()


@router.get("/health/models")
def health_models() -> dict[str, object]:
    return _model_health()
