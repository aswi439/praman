"""FastAPI application factory and cross-cutting middleware."""

from __future__ import annotations

import hmac
import logging
import time
from collections.abc import Awaitable, Callable

import anyio
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import Settings, load_settings
from .context import configure, get_store
from .db.bootstrap import ensure_database
from .db.session import init_engine
from .errors import install_error_handlers
from .ids import new_request_id
from .logging_config import configure_logging
from .services.metrics.service import record_request
from .services.security.rate_limit import SlidingWindowRateLimiter
from .services.system import hardware

log = logging.getLogger("dynamism.api")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
SKIP_METRIC_PATHS = {"/api/v1/health", "/api/v1/system/health"}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure(settings)
    configure_logging(settings.log_level, settings.logs_dir)
    init_engine(settings.effective_database_url)
    ensure_database(settings)

    app = FastAPI(
        title="DYNAMISM API",
        version=settings.app_version,
        description=(
            "Local-first AI transformation workspace. Phase 10: security, privacy and "
            "verification over the Phase 03-09 architecture."
        ),
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    app.state.hardware = hardware.collect(settings.data_dir)
    get_store().sweep_staging()

    install_error_handlers(app)

    allowed_origins = {
        settings.web_origin,
        "http://localhost:3000",
        "http://localhost:3005",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3005",
    }
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-CSRF-Token",
            "X-Dynamism-Token",
            "X-Session-Token",
            "Last-Event-ID",
        ],
        expose_headers=["X-Request-Id", "Retry-After", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
    )

    rate_limiter = SlidingWindowRateLimiter(window_seconds=settings.rate_limit_window_seconds)
    app.state.rate_limiter = rate_limiter

    @app.middleware("http")
    async def request_context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        request_id = request.headers.get("X-Request-Id") or new_request_id()
        request.state.request_id = request_id
        started = time.perf_counter()

        # Sliding-window HTTP rate limiting (exempt health probes and CORS preflight).
        rate_headers: dict[str, str] = {}
        path = request.url.path
        is_health = path in {"/api/v1/health", "/api/v1/health/ready", "/api/v1/system/health"} or path.startswith(
            "/api/v1/health/"
        )
        if settings.rate_limit_enabled and request.method != "OPTIONS" and not is_health and path.startswith("/api/"):
            client_ip = request.client.host if request.client and request.client.host else "unknown"
            is_auth_login = path == "/api/v1/auth/login" and request.method == "POST"
            bucket = "auth_login" if is_auth_login else "api"
            limit = settings.rate_limit_auth_requests if is_auth_login else settings.rate_limit_requests
            decision = rate_limiter.check(client_ip, bucket, limit)
            rate_headers = {
                "X-RateLimit-Limit": str(decision.limit),
                "X-RateLimit-Remaining": str(decision.remaining),
            }
            if not decision.allowed:
                rate_headers["Retry-After"] = str(decision.retry_after)
                try:
                    from .db.session import transaction
                    from .services.events.service import emit

                    with transaction() as session:
                        emit(
                            session,
                            "security.rate_limited",
                            payload={
                                "action": "security.rate_limited",
                                "user_id": client_ip,
                                "role": "anonymous",
                                "bucket": bucket,
                                "path": path,
                                "limit": decision.limit,
                                "retry_after": decision.retry_after,
                            },
                        )
                except Exception:  # noqa: BLE001 - rate limit response must still return 429 cleanly
                    log.warning("failed to record rate limit event", extra={"request_id": request_id})
                return JSONResponse(
                    status_code=429,
                    content={
                        "type": "https://dynamism.local/errors/rate-limited",
                        "title": "Too many requests",
                        "status": 429,
                        "code": "RATE_LIMITED",
                        "detail": f"Rate limit exceeded for {bucket}. Retry after {decision.retry_after}s.",
                        "request_id": request_id,
                    },
                    headers={"X-Request-Id": request_id, **rate_headers},
                    media_type="application/problem+json",
                )

        # Local token gate (off by default for a single-user local install).
        if settings.local_token and not request.url.path.startswith("/api/v1/health"):
            supplied = request.headers.get("X-Dynamism-Token") or request.cookies.get("dynamism_token")
            if not supplied or not hmac.compare_digest(supplied, settings.local_token):
                return JSONResponse(
                    status_code=401,
                    content={
                        "type": "https://dynamism.local/errors/unauthorized",
                        "title": "Authentication required",
                        "status": 401,
                        "code": "UNAUTHORIZED",
                        "detail": "Set X-Dynamism-Token to the configured local token.",
                        "request_id": request_id,
                    },
                    media_type="application/problem+json",
                )

        # Origin check on state-changing requests (CSRF defence in depth).
        if request.method not in SAFE_METHODS:
            origin = request.headers.get("Origin")
            if origin and origin not in allowed_origins:
                return JSONResponse(
                    status_code=403,
                    content={
                        "type": "https://dynamism.local/errors/forbidden",
                        "title": "Origin rejected",
                        "status": 403,
                        "code": "FORBIDDEN",
                        "detail": "The request Origin is not allowed.",
                        "request_id": request_id,
                    },
                    media_type="application/problem+json",
                )

        response: Response
        try:
            response = await call_next(request)
        except Exception:
            duration = (time.perf_counter() - started) * 1000
            log.exception(
                "request failed",
                extra={"request_id": request_id, "method": request.method, "path": request.url.path, "duration_ms": round(duration, 2)},
            )
            raise
        duration = (time.perf_counter() - started) * 1000
        response.headers["X-Request-Id"] = request_id
        for hdr_key, hdr_val in rate_headers.items():
            response.headers[hdr_key] = hdr_val
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = response.headers.get("Cache-Control", "no-store")
        log.info(
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": round(duration, 2),
            },
        )
        if request.method != "OPTIONS" and request.url.path not in SKIP_METRIC_PATHS and not request.url.path.startswith("/api/v1/health/"):
            with anyio.move_on_after(1.0):
                await anyio.to_thread.run_sync(
                    record_request,
                    request.method,
                    request.url.path,
                    response.status_code,
                    duration,
                    request_id,
                )
        return response

    from .api.v1 import (
        agents,
        assistant,
        auth,
        conversions,
        deliverables,
        evaluations,
        events,
        evidence,
        health,
        ingestion,
        metrics,
        models,
        projects,
        rag,
        review,
        security,
        style_guides,
        supervisors,
        system,
        tasks,
        understanding,
        uploads,
        workflows,
    )

    for router in (
        health.router,
        auth.router,
        supervisors.router,
        projects.router,
        tasks.router,
        uploads.router,
        ingestion.router,
        understanding.router,
        conversions.router,
        rag.router,
        evidence.router,
        events.router,
        models.router,
        metrics.router,
        evaluations.router,
        system.router,
        assistant.router,
        agents.router,
        workflows.router,
        deliverables.router,
        review.router,
        security.router,
        style_guides.router,
    ):
        app.include_router(router, prefix="/api/v1")

    # Recovery: a workflow left RUNNING by a previous process resumes from its persisted
    # state. Completed tasks keep their validated executions and are not repeated.
    try:
        from .services.orchestration import executor as orchestration_executor

        resumed = orchestration_executor.recover_running_workflows()
        if resumed:
            log.info("resumed interrupted workflows", extra={"workflow_ids": resumed})
    except Exception:  # noqa: BLE001 - recovery must not stop the API from starting
        log.exception("workflow recovery check failed")
    try:
        from .services.deliverables import service as deliverable_service

        pending = deliverable_service.recover_pending_transformations()
        if pending:
            log.info("resumed pending transformations", extra={"transformation_ids": pending})
    except Exception:  # noqa: BLE001 - recovery must not stop the API from starting
        log.exception("transformation recovery check failed")

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {
            "name": "DYNAMISM API",
            "version": settings.app_version,
            "docs": "/api/docs",
            "phase": "11 — human review, approval, export and complete frontend",
        }

    return app


def __getattr__(name: str):  # pragma: no cover - convenience for `uvicorn dynamism.main:app`
    if name == "app":
        global app
        app = create_app()
        return app
    raise AttributeError(name)
