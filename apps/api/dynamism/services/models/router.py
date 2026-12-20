"""The API's single inference entry point.

Every AI-enabled module builds a request here. The router signs it with a request id,
sends it to the gateway, maps gateway failures to problem-detail errors, and returns the
answer together with its provenance (model, runtime, digest, usage, timings).

Rules kept in this module:

* No model name is chosen by a caller unless it is a hint; the gateway decides.
* A missing or blocked model is an explicit error, never a silent fallback to a mock or
  to a remote service.
* Content is passed through, never logged here.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import httpx

from ...config import Settings
from ...errors import DynamismError, ErrorCode
from ...ids import new_id
from .client import GatewayError, ModelGatewayClient


def _as_error(exc: GatewayError) -> DynamismError:
    mapping = {
        "NO_CAPABLE_MODEL": (ErrorCode.CAPABILITY_UNAVAILABLE, 503),
        "MODEL_NOT_INSTALLED": (ErrorCode.MODEL_UNAVAILABLE, 503),
        "MODEL_UNAVAILABLE": (ErrorCode.MODEL_UNAVAILABLE, 503),
        "INSUFFICIENT_RESOURCES": (ErrorCode.MODEL_UNAVAILABLE, 503),
        "RUNTIME_ERROR": (ErrorCode.MODEL_UNAVAILABLE, 502),
        "RUNTIME_UNAVAILABLE": (ErrorCode.MODEL_UNAVAILABLE, 503),
        "CONTEXT_TOO_LONG": (ErrorCode.VALIDATION_FAILED, 413),
        "TIMEOUT": (ErrorCode.INFERENCE_TIMEOUT, 504),
        "CANCELLED": (ErrorCode.INFERENCE_CANCELLED, 408),
        "QUEUE_FULL": (ErrorCode.RATE_LIMITED, 429),
        "SCHEMA_INVALID_OUTPUT": (ErrorCode.SCHEMA_VALIDATION_FAILED, 422),
        "POLICY_BLOCKED": (ErrorCode.FORBIDDEN, 403),
        "ENDPOINT_NOT_ALLOWED": (ErrorCode.FORBIDDEN, 403),
        "UNAUTHORIZED": (ErrorCode.UNAUTHORIZED, 502),
        "MOCK_REFUSED": (ErrorCode.MODEL_UNAVAILABLE, 503),
    }
    code, status = mapping.get(exc.code, (ErrorCode.INTERNAL_ERROR, 502))
    return DynamismError(code, status, "Local inference failed", exc.detail)


class InferenceRouter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = ModelGatewayClient(settings)
        self.timeout = settings.inference_timeout_seconds

    # -- discovery ---------------------------------------------------------------
    def model_page(self) -> dict[str, Any]:
        """Registry, runtime health and metrics in the shape the model page needs."""
        try:
            health = self.client.health()
        except httpx.HTTPError as exc:
            return {
                "gateway": {"status": "unavailable", "detail": f"Gateway is not reachable ({type(exc).__name__})."},
                "models": [],
                "resources": None,
                "queue": None,
                "available": False,
            }
        except GatewayError as exc:
            return {
                "gateway": {"status": "unavailable", "detail": exc.detail},
                "models": [],
                "resources": None,
                "queue": None,
                "available": False,
            }
        return {
            "gateway": {
                "status": health.get("status"),
                "detail": health.get("detail"),
                "runtimes": health.get("runtimes"),
                "registered_models": health.get("registered_models"),
                "uptime_seconds": health.get("uptime_seconds"),
            },
            "models": health.get("models") or [],
            "resources": health.get("resources"),
            "queue": health.get("queue"),
            "available": health.get("status") == "ok",
        }

    def capabilities(self) -> dict[str, Any]:
        """Capabilities that a usable local model advertises right now."""
        return self._call(lambda: self.client.capabilities())

    def metrics(self) -> dict[str, Any]:
        return self._call(lambda: self.client.metrics())

    def requests(self, limit: int = 25) -> dict[str, Any]:
        return self._call(lambda: self.client.requests(limit))

    def set_enabled(self, model_id: str, enabled: bool) -> dict[str, Any]:
        return self._call(lambda: self.client.set_enabled(model_id, enabled))

    def unload(self, model_id: str) -> dict[str, Any]:
        return self._call(lambda: self.client.unload(model_id))

    def refresh(self) -> dict[str, Any]:
        return self._call(self.client.refresh)

    def cancel(self, request_id: str) -> None:
        self.client.cancel_request(request_id)

    # -- inference ---------------------------------------------------------------
    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        capability: str = "chat",
        priority: str = "normal",
        max_output_tokens: int | None = None,
        temperature: float = 0.2,
        response_format: dict[str, Any] | None = None,
        deadline_ms: int | None = None,
        project_id: str | None = None,
        task_id: str | None = None,
        conversation_id: str | None = None,
        model_hint: str | None = None,
        allow_fallback: bool = True,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        payload = self._payload(
            messages,
            capability=capability,
            priority=priority,
            max_output_tokens=max_output_tokens,
            temperature=temperature,
            response_format=response_format,
            deadline_ms=deadline_ms,
            project_id=project_id,
            task_id=task_id,
            conversation_id=conversation_id,
            model_hint=model_hint,
            allow_fallback=allow_fallback,
            request_id=request_id,
        )
        return self._call(lambda: self.client.infer(payload, timeout=self.timeout))

    def stream(
        self,
        messages: list[dict[str, str]],
        *,
        capability: str = "chat",
        priority: str = "interactive",
        max_output_tokens: int | None = None,
        temperature: float = 0.2,
        deadline_ms: int | None = None,
        project_id: str | None = None,
        conversation_id: str | None = None,
        model_hint: str | None = None,
        request_id: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        payload = self._payload(
            messages,
            capability=capability,
            priority=priority,
            max_output_tokens=max_output_tokens,
            temperature=temperature,
            response_format=None,
            deadline_ms=deadline_ms,
            project_id=project_id,
            task_id=None,
            conversation_id=conversation_id,
            model_hint=model_hint,
            allow_fallback=False,
            request_id=request_id,
        )
        try:
            yield from self.client.stream_infer(payload, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise DynamismError(
                ErrorCode.MODEL_UNAVAILABLE,
                503,
                "Local inference failed",
                f"The gateway stream failed ({type(exc).__name__}).",
            ) from exc
        except GatewayError as exc:
            raise _as_error(exc) from exc

    def embed(self, texts: list[str], *, request_id: str | None = None) -> dict[str, Any]:
        payload = {
            "request_id": request_id or new_id("inf"),
            "capability": "embeddings",
            "inputs": texts,
            "constraints": {"max_output_tokens": 1},
            "routing": {"allow_fallback": False},
        }
        return self._call(lambda: self.client.embed(payload, timeout=self.timeout))

    def rerank(
        self,
        query: str,
        documents: list[str],
        *,
        top_n: int | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "request_id": request_id or new_id("inf"),
            "capability": "reranking",
            "query": query,
            "documents": documents,
            "top_n": top_n,
            "routing": {"allow_fallback": False},
        }
        return self._call(lambda: self.client.rerank(payload, timeout=self.timeout))

    def ocr(
        self,
        image_bytes: bytes,
        *,
        filename: str = "image.png",
        mode: str = "ocr",
        lang: str = "en",
        request_id: str | None = None,
    ) -> dict[str, Any]:
        import base64

        payload = {
            "request_id": request_id or new_id("inf"),
            "capability": "ocr",
            "image_base64": base64.b64encode(image_bytes).decode("ascii"),
            "filename": filename,
            "mode": mode,
            "lang": lang,
            "routing": {"allow_fallback": False},
        }
        return self._call(lambda: self.client.ocr(payload, timeout=self.timeout))

    # -- helpers ----------------------------------------------------------------
    def _payload(
        self,
        messages: list[dict[str, str]],
        *,
        capability: str,
        priority: str,
        max_output_tokens: int | None,
        temperature: float,
        response_format: dict[str, Any] | None,
        deadline_ms: int | None,
        project_id: str | None,
        task_id: str | None,
        conversation_id: str | None,
        model_hint: str | None,
        allow_fallback: bool,
        request_id: str | None,
    ) -> dict[str, Any]:
        output_tokens = max_output_tokens or self.settings.assistant_max_output_tokens
        # Size the runtime context window to the call instead of loading the model's
        # full 40k window. Start at 8192 so 4B models fit 100% in 6 GB VRAM without
        # spilling KV cache into shared system RAM.
        prompt_chars = sum(len(str(item.get("content") or "")) for item in messages)
        prompt_est = int(prompt_chars / 3.5) + 128
        context_budget = None
        for bucket in (8192, 12288, 16384, 24576, 32768):
            if prompt_est <= int(bucket * 0.75) and prompt_est + int(output_tokens) <= bucket:
                context_budget = bucket
                break
        return {
            "request_id": request_id or new_id("inf"),
            "capability": capability,
            "priority": priority,
            "messages": messages,
            "response_format": response_format or {"type": "text"},
            "constraints": {
                "max_output_tokens": output_tokens,
                "temperature": temperature,
                "deadline_ms": deadline_ms,
                **(
                    {"context_budget_tokens": context_budget}
                    if context_budget is not None
                    else {}
                ),
            },
            "routing": {
                "model_hint": model_hint,
                "allow_fallback": allow_fallback,
                "exclude_models": [],
            },
            "project_id": project_id,
            "task_id": task_id,
            "conversation_id": conversation_id,
        }

    def _call(self, action):
        try:
            return action()
        except httpx.HTTPError as exc:
            raise DynamismError(
                ErrorCode.MODEL_UNAVAILABLE,
                503,
                "Local inference unavailable",
                (
                    "The Model Gateway is not reachable at "
                    f"{self.settings.gateway_url}. Start it with scripts\\dev.ps1."
                ),
            ) from exc
        except GatewayError as exc:
            raise _as_error(exc) from exc


def get_router(settings: Settings) -> InferenceRouter:
    return InferenceRouter(settings)
