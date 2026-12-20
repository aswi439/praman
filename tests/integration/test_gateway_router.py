"""Gateway and router integration tests.

These exercise the real gateway application, the real scheduler, the real request log and
the real SSE transport. The runtime is the deterministic mock adapter, so nothing here
claims production inference: every response is labelled ``is_mock``.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from services.model_gateway.adapters.base import AdapterError, Generation
from services.model_gateway.adapters.mock import MockAdapter
from services.model_gateway.app import create_app

REGISTRY = """
registry_version: 2
runtime:
  primary: mock
  endpoint: http://127.0.0.1:11434
  approved_adapters: [mock]
limits:
  max_concurrent: 1
  queue_depth: 1
  interactive_deadline_ms: 5000
models:
  - id: mdl_mock
    name: mock-instruct
    runtime: mock
    capabilities: [chat, embeddings, information_extraction]
    context_window: 8192
    licence: "test"
    licence_review: done
  - id: mdl_broken
    name: broken-model
    runtime: mock
    capabilities: [chat]
    context_window: 8192
    licence: "test"
    licence_review: done
"""


REGISTRY_FALLBACK = REGISTRY.replace(
    """  - id: mdl_mock
    name: mock-instruct
    runtime: mock
    capabilities: [chat, embeddings, information_extraction]
    context_window: 8192
    licence: "test"
    licence_review: done
  - id: mdl_broken
    name: broken-model
    runtime: mock
    capabilities: [chat]
    context_window: 8192
    licence: "test"
    licence_review: done
""",
    """  - id: mdl_broken
    name: broken-model
    runtime: mock
    capabilities: [chat]
    context_window: 8192
    licence: "test"
    licence_review: done
  - id: mdl_mock
    name: mock-instruct
    runtime: mock
    capabilities: [chat, embeddings, information_extraction]
    context_window: 8192
    licence: "test"
    licence_review: done
""",
)


class BrokenAdapter(MockAdapter):
    """Fails on one model name only, so fallback can be tested deterministically."""

    def installed(self) -> list[str]:
        return ["mock-instruct", "broken-model", "mock-digest"]

    def health(self):
        base = super().health()
        base["installed"] = ["mock-instruct", "broken-model"]
        return base

    def generate(self, model, messages, **kwargs):
        if model == "broken-model":
            raise AdapterError("RUNTIME_ERROR", "The model crashed.", retryable=False)
        return super().generate(model, messages, **kwargs)


class SlowAdapter(MockAdapter):
    def installed(self) -> list[str]:
        return ["mock-instruct", "broken-model"]

    def health(self):
        base = super().health()
        base["installed"] = ["mock-instruct", "broken-model"]
        return base

    def generate(self, model, messages, **kwargs):
        # A real runtime stops at the deadline; this one reports the same typed failure.
        if float(kwargs.get("timeout", 0)) < 1.0:
            raise AdapterError("TIMEOUT", "Inference exceeded the deadline.")
        time.sleep(0.05)
        return Generation(content="slow", prompt_tokens=1, completion_tokens=1)


@pytest.fixture()
def gateway(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    registry = tmp_path / "registry.yaml"
    registry.write_text(REGISTRY, encoding="utf-8")
    app = create_app(
        registry_path=registry,
        state_path=tmp_path / "state.json",
        adapters={"mock": MockAdapter()},
        log_path=tmp_path / "requests.jsonl",
    )
    with TestClient(app) as client:
        yield client, app, tmp_path / "requests.jsonl"


def payload(**overrides) -> dict:
    body = {
        "request_id": "inf_test_0001",
        "capability": "chat",
        "priority": "normal",
        "messages": [{"role": "user", "content": "Say hello."}],
        "constraints": {"max_output_tokens": 64},
    }
    body.update(overrides)
    return body


def test_health_lists_states_and_resources(gateway) -> None:
    client, _, _ = gateway
    body = client.get("/health").json()
    assert body["status"] == "ok"
    states = {item["id"]: item["state"] for item in body["models"]}
    assert states["mdl_mock"] == "AVAILABLE"
    assert body["resources"]["ram_total_mb"] > 0


def test_infer_returns_text_with_provenance_and_is_mock(gateway) -> None:
    client, _, _ = gateway
    response = client.post("/v1/infer", json=payload())
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ok"
    assert "Say hello." in body["output"]["content"]
    assert body["model"]["id"] == "mdl_mock"
    assert body["model"]["is_mock"] is True
    assert body["timing"]["total_ms"] >= 0


def test_same_request_id_runs_the_model_once(gateway) -> None:
    client, _, log_path = gateway
    first = client.post("/v1/infer", json=payload()).json()
    second = client.post("/v1/infer", json=payload()).json()
    assert first == second
    rows = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1


def test_structured_output_is_validated(gateway) -> None:
    client, _, _ = gateway
    schema = {"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}
    ok = client.post(
        "/v1/infer",
        json=payload(
            request_id="inf_json_ok",
            response_format={"type": "json", "schema": schema},
        ),
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["output"]["parsed"] == {"ok": True, "echo": ok.json()["output"]["parsed"]["echo"]}

    strict = {"type": "object", "required": ["value"], "properties": {"value": {"type": "integer"}}}
    bad = client.post(
        "/v1/infer",
        json=payload(request_id="inf_json_bad", response_format={"type": "json", "schema": strict}),
    )
    assert bad.status_code == 422
    assert bad.json()["detail"]["code"] == "SCHEMA_INVALID_OUTPUT"


def test_full_schema_is_passed_to_runtime_adapter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression: Ollama needs the full schema in `format` to constrain JSON decoding."""
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    schema = {
        "type": "object",
        "required": ["ok"],
        "properties": {"ok": {"type": "boolean"}, "echo": {"type": "string"}},
        "additionalProperties": False,
    }
    captured: list[dict | None] = []

    class CaptureAdapter(MockAdapter):
        def generate(self, model, messages, **kwargs):
            captured.append(kwargs.get("response_format"))
            return super().generate(model, messages, **kwargs)

    registry = tmp_path / "registry.yaml"
    registry.write_text(REGISTRY, encoding="utf-8")
    app = create_app(
        registry_path=registry,
        state_path=tmp_path / "state.json",
        adapters={"mock": CaptureAdapter()},
        log_path=tmp_path / "requests.jsonl",
    )
    with TestClient(app) as client:
        response = client.post(
            "/v1/infer",
            json=payload(request_id="inf_schema_forward", response_format={"type": "json", "schema": schema}),
        )
    assert response.status_code == 200, response.text
    assert captured and captured[0] == {"type": "json", "schema": schema}


def test_stream_emits_tokens_then_done(gateway) -> None:
    client, _, _ = gateway
    with client.stream("POST", "/v1/infer/stream", json=payload(request_id="inf_stream")) as response:
        assert response.status_code == 200
        events = [
            line
            for line in response.iter_lines()
            if line.startswith("event:") or line.startswith("data:")
        ]
    names = [line.split(":", 1)[1].strip() for line in events if line.startswith("event:")]
    assert names[0] == "token"
    assert names[-1] == "done"
    data_lines = [line.split(":", 1)[1].strip() for line in events if line.startswith("data:")]
    done = json.loads(next(line for line in reversed(data_lines) if line))
    assert done["status"] == "ok"


def test_fallback_is_used_and_recorded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    registry = tmp_path / "registry.yaml"
    registry.write_text(REGISTRY_FALLBACK, encoding="utf-8")
    app = create_app(
        registry_path=registry,
        state_path=tmp_path / "state.json",
        adapters={"mock": BrokenAdapter()},
        log_path=tmp_path / "log.jsonl",
    )
    with TestClient(app) as client:
        body = client.post("/v1/infer", json=payload(request_id="inf_fallback")).json()
    assert body["status"] == "ok"
    assert body["fallback_used"] is True
    assert body["model"]["id"] == "mdl_mock"


def test_timeout_releases_the_slot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    registry = tmp_path / "registry.yaml"
    registry.write_text(REGISTRY, encoding="utf-8")
    app = create_app(
        registry_path=registry,
        state_path=tmp_path / "state.json",
        adapters={"mock": SlowAdapter()},
        log_path=tmp_path / "log.jsonl",
    )
    with TestClient(app) as client:
        started = time.monotonic()
        response = client.post("/v1/infer", json=payload(request_id="inf_slow", constraints={"deadline_ms": 200}))
        assert response.status_code == 504
        assert time.monotonic() - started < 3
        assert client.get("/health").json()["queue"]["active"] == 0


def test_disabled_model_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    registry = tmp_path / "registry.yaml"
    registry.write_text(REGISTRY, encoding="utf-8")
    app = create_app(
        registry_path=registry,
        state_path=tmp_path / "state.json",
        adapters={"mock": MockAdapter()},
        log_path=tmp_path / "log.jsonl",
    )
    with TestClient(app) as client:
        assert client.post("/v1/models/mdl_mock/enabled", json={"enabled": False}).status_code == 200
        denied = client.post("/v1/infer", json=payload(request_id="inf_off"))
    assert denied.status_code == 503
    assert denied.json()["detail"]["code"] in {"NO_CAPABLE_MODEL", "MODEL_NOT_INSTALLED"}


def test_unknown_model_id_is_404(gateway) -> None:
    client, _, _ = gateway
    response = client.post("/v1/models/mdl_missing/enabled", json={"enabled": True})
    assert response.status_code == 404


def test_log_and_metrics_never_contain_prompt_text(gateway) -> None:
    client, _, log_path = gateway
    canary = "CANARY-7f2a-secret-brief"
    client.post("/v1/infer", json=payload(request_id="inf_canary", messages=[{"role": "user", "content": canary}]))
    assert canary not in log_path.read_text(encoding="utf-8")
    assert canary not in json.dumps(client.get("/v1/requests").json())
    assert canary not in json.dumps(client.get("/v1/metrics").json())
    row = json.loads(log_path.read_text(encoding="utf-8").splitlines()[0])
    assert row["prompt_chars"] == len(canary)
    assert len(row["prompt_sha256"]) == 64


def test_token_gate_rejects_missing_bearer(gateway, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _, _ = gateway
    monkeypatch.setenv("DYNAMISM_GATEWAY_TOKEN", "s3cret")
    assert client.post("/v1/infer", json=payload()).status_code == 401
    ok = client.post("/v1/infer", json=payload(request_id="inf_auth"), headers={"Authorization": "Bearer s3cret"})
    assert ok.status_code == 200


def test_embeddings_return_fixed_dimensions(gateway) -> None:
    client, _, _ = gateway
    body = client.post(
        "/v1/embed",
        json={"request_id": "inf_embed", "capability": "embeddings", "inputs": ["alpha", "beta"]},
    ).json()
    assert len(body["embeddings"]) == 2
    assert body["dimensions"] == [8]


def test_capability_without_a_model_is_explicit(gateway) -> None:
    client, _, _ = gateway
    denied = client.post(
        "/v1/infer",
        json=payload(request_id="inf_vision", capability="vision"),
    )
    assert denied.status_code == 503
    assert denied.json()["detail"]["code"] == "NO_CAPABLE_MODEL"


def test_cancel_endpoint_marks_request_and_aborts_adapter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    registry = tmp_path / "registry.yaml"
    registry.write_text(REGISTRY, encoding="utf-8")

    class CancellableAdapter(MockAdapter):
        def generate(self, model, messages, **kwargs):
            cancel = kwargs.get("cancel")
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                if callable(cancel) and cancel():
                    raise AdapterError("CANCELLED", "Aborted on request.", retryable=False)
                time.sleep(0.02)
            return super().generate(model, messages, **kwargs)

    app = create_app(
        registry_path=registry,
        state_path=tmp_path / "state.json",
        adapters={"mock": CancellableAdapter()},
        log_path=tmp_path / "requests.jsonl",
    )
    import threading

    with TestClient(app) as client:
        holder: dict[str, int] = {}

        def _call() -> None:
            resp = client.post("/v1/infer", json=payload(request_id="inf_cancel_me"))
            holder["status"] = resp.status_code
            holder["code"] = resp.json()["detail"]["code"]

        worker = threading.Thread(target=_call)
        worker.start()
        time.sleep(0.15)
        cancel_resp = client.post("/v1/requests/inf_cancel_me/cancel")
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["cancelled"] is True
        worker.join(timeout=3.0)
        assert not worker.is_alive()
        assert holder == {"status": 408, "code": "CANCELLED"}
