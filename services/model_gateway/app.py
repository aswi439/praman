"""Model Gateway — the single entry point for local inference.

This process is separate from the API (ADR-004) so a model crash cannot take the API down,
and so one allow-list holds every runtime endpoint. It never contacts a non-loopback
address for inference: the Ollama adapter refuses one, and no other inference adapter
exists.

Run: ``python -m services.model_gateway.app`` (uvicorn on 127.0.0.1:8100).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
import time
from contextlib import suppress
from pathlib import Path
from typing import Any

import anyio
import uvicorn
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from .adapters.mock import MockAdapter
from .adapters.ollama import OllamaAdapter
from .adapters.paddleocr import PaddleOCRAdapter
from .adapters.transformers_local import TransformersAdapter
from .hardware import snapshot
from .metrics import RequestLog
from .registry import Registry, RegistryError
from .router import Router, RouterError
from .schemas import ChatRequest, EmbedRequest, EnabledRequest, InferRequest, OcrRequest, RerankRequest

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def repo_root() -> Path:
    override = os.environ.get("DYNAMISM_REPO_ROOT")
    if override:
        return Path(override).resolve()
    here = Path(__file__).resolve()
    for parent in [here, *here.parents]:
        if (parent / "models" / "registry.yaml").exists():
            return parent
    return here.parents[2]


def data_dir() -> Path:
    override = os.environ.get("DYNAMISM_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".local" / "share" / "dynamism"


def build_adapters(registry: Registry) -> dict[str, Any]:
    adapters: dict[str, Any] = {}
    endpoint = registry.endpoint()
    if "ollama" in (registry.runtime.get("approved_adapters") or []):
        with suppress(Exception):
            # An invalid endpoint is reported by health, not a crash.
            adapters["ollama"] = OllamaAdapter(endpoint, probe_timeout=registry.probe_timeout())
    adapters["transformers"] = TransformersAdapter(
        device=os.environ.get("DYNAMISM_TRANSFORMERS_DEVICE", "auto"),
        models_root=Path(os.environ.get("DYNAMISM_MODELS_DIR", str(repo_root() / "models"))),
    )
    if "paddleocr" in (registry.runtime.get("approved_adapters") or []):
        adapter = PaddleOCRAdapter()
        if adapter.health().get("status") == "ok":
            adapters["paddleocr"] = adapter
    if os.environ.get("DYNAMISM_ALLOW_MOCK_ADAPTER") == "1":
        adapters["mock"] = MockAdapter()
    return adapters


def create_app(
    *,
    registry_path: Path | None = None,
    state_path: Path | None = None,
    adapters: dict[str, Any] | None = None,
    log_path: Path | None = None,
) -> FastAPI:
    path = registry_path or (repo_root() / "models" / "registry.yaml")
    state = state_path if state_path is not None else data_dir() / "router_state.json"
    try:
        registry = Registry(path, state_path=state)
    except RegistryError as exc:
        raise RuntimeError(f"Model registry is invalid: {exc}") from exc
    chosen = adapters if adapters is not None else build_adapters(registry)
    log = RequestLog(log_path or (data_dir() / "logs" / "router_requests.jsonl"))
    router = Router(registry, chosen, log=log)

    app = FastAPI(title="DYNAMISM Model Gateway", version="0.6.0")
    app.state.router = router
    app.state.registry = registry
    app.state.started_at = time.time()

    def _check_token(authorization: str | None) -> None:
        expected = os.environ.get("DYNAMISM_GATEWAY_TOKEN")
        if not expected:
            return
        if authorization != f"Bearer {expected}":
            raise HTTPException(status_code=401, detail={"code": "UNAUTHORIZED", "message": "Gateway token required."})

    def _error(exc: RouterError) -> HTTPException:
        detail = {"code": exc.code, "message": exc.detail, **exc.extra}
        return HTTPException(status_code=exc.status, detail=detail)

    cancelled_requests: dict[str, float] = {}
    cancel_lock = threading.Lock()

    def _prune_cancelled(now: float) -> None:
        stale = [key for key, expires in cancelled_requests.items() if expires <= now]
        for key in stale:
            cancelled_requests.pop(key, None)

    def _mark_cancelled(request_id: str) -> None:
        now = time.monotonic()
        with cancel_lock:
            _prune_cancelled(now)
            cancelled_requests[request_id] = now + 600.0

    def _is_cancelled_id(request_id: str) -> bool:
        now = time.monotonic()
        with cancel_lock:
            expires = cancelled_requests.get(request_id)
            if expires is None:
                return False
            if expires <= now:
                cancelled_requests.pop(request_id, None)
                return False
            return True

    @app.get("/health")
    def health() -> dict[str, Any]:
        models = router.models()
        runtimes = {
            name: router.runtime_health(name)
            for name in dict.fromkeys(entry["runtime"] for entry in models) or {"ollama": None}
        }
        ready = [item for item in models if item["state"] in {"AVAILABLE", "BUSY"}]
        if not runtimes:
            status, detail = "unavailable", "No runtime adapter is configured."
        elif all(value.get("status") != "ok" for value in runtimes.values()):
            status, detail = "unavailable", "No inference runtime is reachable."
        elif not ready:
            status, detail = "unavailable", "A runtime is reachable but no registered model is usable."
        else:
            status, detail = "ok", f"{len(ready)} registered model(s) usable."
        return {
            "status": status,
            "detail": detail,
            "registered_models": len(models),
            "models": models,
            "runtimes": runtimes,
            "resources": snapshot(),
            "queue": router.scheduler.snapshot(),
            "requests": log.summary()["sample_size"],
            "uptime_seconds": round(time.time() - app.state.started_at, 1),
            "note": "Local inference only. No model is downloaded by this process.",
        }

    @app.get("/v1/models")
    def list_models(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        _check_token(authorization)
        return {
            "models": router.models(),
            "installed_but_unregistered": _installed_unregistered(router),
            "note": "A model is routable only when it is enabled, licence-reviewed and installed.",
        }

    def _installed_unregistered(instance: Router) -> list[str]:
        listed: list[str] = []
        for adapter in instance.adapters.values():
            try:
                listed.extend(adapter.installed())
            except Exception:  # noqa: BLE001 - a probe failure is reported elsewhere
                continue
        registered = {entry.runtime_ref or entry.name for entry in instance.registry.models}
        return [name for name in dict.fromkeys(listed) if name not in registered]

    @app.get("/v1/capabilities")
    def capabilities(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        _check_token(authorization)
        available: dict[str, list[str]] = {}
        for model in router.models():
            if model["state"] not in {"AVAILABLE", "BUSY"}:
                continue
            for capability in model["capabilities"]:
                available.setdefault(capability, []).append(model["id"])
        return {"capabilities": available, "models": len(available)}

    @app.post("/v1/route")
    def route(request: ChatRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        _check_token(authorization)
        candidates, rejected = router.plan(
            request.capability, model_hint=request.model, prompt_tokens=sum(len(m.get("content", "")) for m in request.messages) // 4
        )
        if not candidates:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "NO_CAPABLE_MODEL",
                    "message": f"No eligible local model provides {request.capability!r}.",
                    "rejected": rejected,
                },
            )
        return {
            "selected": candidates[0].describe(),
            "candidates": [item.describe() for item in candidates],
            "rejected": rejected,
            "policy": "deterministic_filters_then_registry_order",
        }

    @app.post("/v1/infer")
    async def infer(
        request: InferRequest,
        http_request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        _check_token(authorization)
        disconnected = False

        async def _watch_disconnect() -> None:
            nonlocal disconnected
            try:
                while not disconnected:
                    if await http_request.is_disconnected():
                        disconnected = True
                        break
                    await asyncio.sleep(0.25)
            except asyncio.CancelledError:
                pass
            except Exception:  # noqa: BLE001 - best-effort disconnect detection
                pass

        watcher = asyncio.create_task(_watch_disconnect())
        try:
            return await anyio.to_thread.run_sync(
                lambda: router.infer(
                    request,
                    cancel=lambda: disconnected or _is_cancelled_id(request.request_id),
                )
            )
        except RouterError as exc:
            raise _error(exc) from exc
        finally:
            watcher.cancel()
            with suppress(asyncio.CancelledError):
                await watcher

    @app.post("/v1/requests/{request_id}/cancel")
    def cancel_request(request_id: str, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        _check_token(authorization)
        _mark_cancelled(request_id)
        return {"request_id": request_id, "cancelled": True}

    @app.post("/v1/infer/stream")
    def infer_stream(request: InferRequest, http_request: Request) -> StreamingResponse:
        _check_token(http_request.headers.get("Authorization"))
        cancelled = {"value": False}

        def frames():
            try:
                for event in router.stream(
                    request,
                    cancel=lambda: cancelled["value"] or _disconnected(http_request) or _is_cancelled_id(request.request_id),
                ):
                    if "delta" in event:
                        yield f"event: token\ndata: {json.dumps({'delta': event['delta']})}\n\n"
                    elif "done" in event:
                        yield f"event: done\ndata: {json.dumps(event['done'])}\n\n"
                    elif "error" in event:
                        yield f"event: error\ndata: {json.dumps(event['error'])}\n\n"
            except Exception as exc:  # noqa: BLE001 - an SSE stream must end with a typed error
                yield f"event: error\ndata: {json.dumps({'code': 'RUNTIME_ERROR', 'detail': type(exc).__name__})}\n\n"
            finally:
                cancelled["value"] = True

        return StreamingResponse(
            frames(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.post("/v1/embed")
    def embed(request: EmbedRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        _check_token(authorization)
        try:
            return router.embed(request)
        except RouterError as exc:
            raise _error(exc) from exc

    @app.post("/v1/rerank")
    def rerank(request: RerankRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        _check_token(authorization)
        try:
            return router.rerank(request)
        except RouterError as exc:
            raise _error(exc) from exc

    @app.post("/v1/ocr")
    def ocr(request: OcrRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        _check_token(authorization)
        try:
            return router.ocr(request)
        except RouterError as exc:
            raise _error(exc) from exc

    @app.get("/v1/metrics")
    def metrics(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        _check_token(authorization)
        return {**router.metrics(), "resources": snapshot(), "registry_version": registry.version}

    @app.get("/v1/requests")
    def requests(
        limit: int = Query(default=25, ge=1, le=200),
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        _check_token(authorization)
        return {
            "items": log.recent(limit),
            "note": "Metadata only: hashes, lengths, tokens and timings. No prompt or output text.",
        }

    @app.post("/v1/models/{model_id}/enabled")
    def set_enabled(model_id: str, body: EnabledRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        _check_token(authorization)
        try:
            entry = registry.set_enabled(model_id, body.enabled)
        except KeyError:
            raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Unknown model id."}) from None
        except RegistryError as exc:
            raise HTTPException(status_code=409, detail={"code": "REGISTRY_ERROR", "message": str(exc)}) from exc
        return {"model": next(item for item in router.models() if item["id"] == entry.id)}

    @app.post("/v1/models/{model_id}/unload")
    def unload(model_id: str, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        _check_token(authorization)
        try:
            unloaded = router.unload(model_id)
        except KeyError:
            raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Unknown model id."}) from None
        return {"model_id": model_id, "unloaded": unloaded}

    @app.post("/v1/refresh")
    def refresh(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        _check_token(authorization)
        try:
            registry.load()
        except RegistryError as exc:
            raise HTTPException(status_code=409, detail={"code": "REGISTRY_ERROR", "message": str(exc)}) from exc
        router._health.clear()
        return {"refreshed": True, "models": len(router.models())}

    @app.post("/v1/chat")
    def chat(request: ChatRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        _check_token(authorization)
        forward = InferRequest(
            request_id=f"legacy_{int(time.time() * 1000)}",
            capability="chat",
            priority="interactive",
            messages=[{"role": item.get("role", "user"), "content": item.get("content", "")} for item in request.messages],
            constraints={
                "max_output_tokens": request.max_tokens,
                "temperature": request.temperature,
            },
            routing={"model_hint": request.model, "allow_fallback": True},
        )
        try:
            return router.infer(forward)
        except RouterError as exc:
            raise _error(exc) from exc

    return app


def _disconnected(request: Request) -> bool:
    return bool(getattr(request, "client", None) is None)


def main() -> int:
    host = os.environ.get("DYNAMISM_GATEWAY_HOST", "127.0.0.1")
    port = int(os.environ.get("DYNAMISM_GATEWAY_PORT", "8100"))
    if host not in LOOPBACK:
        print("Refusing to start: the gateway binds to loopback only.", file=sys.stderr)
        return 2
    uvicorn.run(create_app(), host=host, port=port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
