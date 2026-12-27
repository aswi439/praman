"""Client for the Model Gateway. The only code path in the API that can ask for inference.

If the gateway is not running, or has no usable model, the answer is an honest
``unavailable`` state, never a fabricated one. No other module in the API may call a
runtime: reads and writes go through this client.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from typing import Any

import httpx

from ...config import Settings


@dataclass(frozen=True)
class GatewayStatus:
    status: str  # ok | degraded | unavailable
    detail: str
    models: tuple[str, ...] = ()
    runtime: str | None = None


class GatewayError(Exception):
    """A gateway response that is not a success, with its stable code."""

    def __init__(self, status_code: int, code: str, detail: str, *, extra: dict[str, Any] | None = None) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.extra = extra or {}


class ModelGatewayClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.base_url = settings.gateway_url.rstrip("/")

    def _headers(self) -> dict[str, str]:
        if self.settings.gateway_token:
            return {"Authorization": f"Bearer {self.settings.gateway_token}"}
        return {}

    def _timeout(self, timeout: float | None = None) -> httpx.Timeout:
        base = float(timeout or self.settings.gateway_timeout_seconds)
        return httpx.Timeout(connect=min(3.0, base), read=max(30.0, base), write=base, pool=base)

    def _get(self, path: str, *, timeout: float | None = None) -> dict[str, Any]:
        # Local gateway is loopback-only; ignore host HTTP(S)_PROXY env vars.
        with httpx.Client(timeout=self._timeout(timeout), trust_env=False) as client:
            response = client.get(f"{self.base_url}{path}", headers=self._headers())
        return self._parse(response)

    def _post(self, path: str, payload: dict[str, Any] | None = None, *, timeout: float | None = None) -> dict[str, Any]:
        with httpx.Client(timeout=self._timeout(timeout), trust_env=False) as client:
            response = client.post(f"{self.base_url}{path}", headers=self._headers(), json=payload or {})
        return self._parse(response)

    @staticmethod
    def _parse(response: httpx.Response) -> dict[str, Any]:
        if response.status_code >= 400:
            code, detail, extra = "RUNTIME_ERROR", f"Gateway returned HTTP {response.status_code}.", {}
            try:
                body = response.json()
            except ValueError:
                body = {}
            nested = body.get("detail") if isinstance(body, dict) else None
            if isinstance(nested, dict):
                code = str(nested.get("code") or code)
                detail = str(nested.get("message") or detail)
                extra = {key: value for key, value in nested.items() if key not in {"code", "message"}}
            elif isinstance(nested, str):
                detail = nested
            raise GatewayError(response.status_code, code, detail, extra=extra)
        try:
            return dict(response.json())
        except ValueError as exc:
            raise GatewayError(502, "RUNTIME_ERROR", "Gateway returned unreadable JSON.") from exc

    # -- discovery ---------------------------------------------------------------
    def status(self) -> GatewayStatus:
        try:
            body = self._get("/health")
        except (httpx.HTTPError, GatewayError) as exc:
            return GatewayStatus("unavailable", f"Gateway is not reachable ({type(exc).__name__}).")
        models = tuple(entry.get("id", "") for entry in body.get("models", []) if entry.get("id"))
        usable = [entry for entry in body.get("models", []) if entry.get("state") in {"AVAILABLE", "BUSY"}]
        runtime = next(iter((body.get("runtimes") or {}).keys()), None)
        if body.get("status") != "ok" or not usable:
            return GatewayStatus(
                "unavailable",
                str(body.get("detail") or "The gateway has no usable model. No inference will be attempted."),
                models=models,
                runtime=runtime,
            )
        return GatewayStatus("ok", str(body.get("detail") or "Gateway ready."), models, runtime)

    def health(self) -> dict[str, Any]:
        return self._get("/health")

    def list_models(self) -> list[dict[str, Any]]:
        try:
            return list(self._get("/v1/models").get("models", []))
        except (httpx.HTTPError, GatewayError):
            return []

    def models_payload(self) -> dict[str, Any]:
        return self._get("/v1/models")

    def capabilities(self) -> dict[str, Any]:
        return self._get("/v1/capabilities")

    def metrics(self) -> dict[str, Any]:
        return self._get("/v1/metrics")

    def requests(self, limit: int = 25) -> dict[str, Any]:
        return self._get(f"/v1/requests?limit={int(limit)}")

    def set_enabled(self, model_id: str, enabled: bool) -> dict[str, Any]:
        return self._post(f"/v1/models/{model_id}/enabled", {"enabled": enabled})

    def unload(self, model_id: str) -> dict[str, Any]:
        return self._post(f"/v1/models/{model_id}/unload")

    def refresh(self) -> dict[str, Any]:
        return self._post("/v1/refresh")

    # -- inference ---------------------------------------------------------------
    def infer(self, payload: dict[str, Any], *, timeout: float | None = None) -> dict[str, Any]:
        return self._post("/v1/infer", payload, timeout=timeout)

    def cancel_request(self, request_id: str) -> None:
        """Best-effort abort for an active gateway inference call."""
        try:
            with httpx.Client(timeout=min(1.5, float(self.settings.gateway_timeout_seconds)), trust_env=False) as client:
                client.post(f"{self.base_url}/v1/requests/{request_id}/cancel", headers=self._headers())
        except httpx.HTTPError:
            return

    def embed(self, payload: dict[str, Any], *, timeout: float | None = None) -> dict[str, Any]:
        return self._post("/v1/embed", payload, timeout=timeout)

    def rerank(self, payload: dict[str, Any], *, timeout: float | None = None) -> dict[str, Any]:
        return self._post("/v1/rerank", payload, timeout=timeout)

    def ocr(self, payload: dict[str, Any], *, timeout: float | None = None) -> dict[str, Any]:
        return self._post("/v1/ocr", payload, timeout=timeout)

    def stream_infer(self, payload: dict[str, Any], *, timeout: float | None = None) -> Iterator[dict[str, Any]]:
        """Yield ``{"event": token|done|error, "data": {...}}`` from the gateway SSE stream."""
        with (
            httpx.Client(timeout=timeout or self.settings.inference_timeout_seconds, trust_env=False) as client,
            client.stream(
                "POST",
                f"{self.base_url}/v1/infer/stream",
                headers=self._headers(),
                json=payload,
            ) as response,
        ):
                if response.status_code >= 400:
                    body = response.read().decode("utf-8", errors="replace")
                    try:
                        nested = json.loads(body).get("detail") or {}
                    except ValueError:
                        nested = {}
                    raise GatewayError(
                        response.status_code,
                        str(nested.get("code") or "RUNTIME_ERROR"),
                        str(nested.get("message") or "The gateway refused the stream."),
                    )
                event = "message"
                for line in response.iter_lines():
                    if line.startswith("event:"):
                        event = line.split(":", 1)[1].strip()
                    elif line.startswith("data:"):
                        raw = line.split(":", 1)[1].strip()
                        try:
                            data = json.loads(raw)
                        except ValueError:
                            data = {"detail": raw}
                        yield {"event": event, "data": data}

    def chat(self, request: dict[str, Any]) -> dict[str, Any]:
        """Legacy chat call. Kept for the Phase 02 model page."""
        return self._post("/v1/chat", request)


def status_dict(status: GatewayStatus) -> dict[str, Any]:
    return asdict(status)
