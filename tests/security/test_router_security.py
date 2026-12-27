"""Security tests for the Phase 06 inference boundary."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from services.model_gateway.adapters.base import AdapterError
from services.model_gateway.adapters.ollama import OllamaAdapter


def test_remote_inference_endpoint_is_refused() -> None:
    for endpoint in (
        "http://api.example.com:11434",
        "https://inference.vendor.ai",
        "http://10.0.0.5:11434",
    ):
        with pytest.raises(AdapterError) as excinfo:
            OllamaAdapter(endpoint)
        assert excinfo.value.code == "ENDPOINT_NOT_ALLOWED"


def test_loopback_endpoint_is_accepted() -> None:
    assert OllamaAdapter("http://127.0.0.1:11434").endpoint == "http://127.0.0.1:11434"
    assert OllamaAdapter("http://localhost:11434").endpoint == "http://localhost:11434"


def test_no_cloud_sdk_or_hosted_endpoint_anywhere() -> None:
    root = Path(__file__).resolve().parents[2]
    offenders: list[str] = []
    patterns = (
        re.compile(r"^\s*(import|from)\s+(openai|anthropic|google\.generativeai)\b", re.M),
        re.compile(r"api\.openai\.com|api\.anthropic\.com|generativelanguage\.googleapis\.com"),
    )
    for path in list(root.rglob("*.py")):
        if any(
            part in {".venv", ".venv-paddle", ".git", "node_modules", "__pycache__", "models", "dist-offline"}
            for part in path.parts
        ):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if any(pattern.search(text) for pattern in patterns):
            offenders.append(str(path.relative_to(root)))
    assert offenders == []


def test_gateway_binds_loopback_only() -> None:
    source = (Path(__file__).resolve().parents[2] / "services" / "model_gateway" / "app.py").read_text(
        encoding="utf-8"
    )
    assert 'DYNAMISM_GATEWAY_HOST", "127.0.0.1"' in source
    assert "Refusing to start" in source


def test_mock_runtime_is_refused_outside_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    from services.model_gateway.adapters.base import AdapterError as Error
    from services.model_gateway.adapters.mock import MockAdapter

    monkeypatch.delenv("DYNAMISM_ALLOW_MOCK_ADAPTER", raising=False)
    with pytest.raises(Error) as excinfo:
        MockAdapter().generate(
            "mock-instruct",
            [],
            max_tokens=8,
            temperature=0.0,
            seed=None,
            context_tokens=512,
            response_format=None,
            timeout=5,
        )
    assert excinfo.value.code == "MOCK_REFUSED"


def test_malformed_request_is_rejected_by_the_gateway(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient
    from services.model_gateway.adapters.mock import MockAdapter
    from services.model_gateway.app import create_app

    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    registry = tmp_path / "registry.yaml"
    registry.write_text(
        "registry_version: 2\nruntime:\n  approved_adapters: [mock]\nmodels:\n"
        "  - id: mdl_mock\n    name: mock-instruct\n    runtime: mock\n"
        "    capabilities: [chat]\n    context_window: 2048\n"
        '    licence: "test"\n    licence_review: done\n',
        encoding="utf-8",
    )
    app = create_app(
        registry_path=registry,
        state_path=tmp_path / "s.json",
        adapters={"mock": MockAdapter()},
        log_path=tmp_path / "l.jsonl",
    )
    with TestClient(app) as client:
        bad = client.post("/v1/infer", json={"capability": "chat"})
        assert bad.status_code == 422
        huge = client.post(
            "/v1/infer",
            json={
                "request_id": "inf_big",
                "capability": "chat",
                "messages": [{"role": "user", "content": "x" * 200_001}],
            },
        )
        assert huge.status_code == 422
        unknown = client.post("/v1/infer", json={"request_id": "inf_x", "capability": "telepathy",
                                                  "messages": [{"role": "user", "content": "hi"}]})
        assert unknown.status_code == 422


def test_log_file_holds_hashes_not_content(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient
    from services.model_gateway.adapters.mock import MockAdapter
    from services.model_gateway.app import create_app

    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    registry = tmp_path / "registry.yaml"
    registry.write_text(
        "registry_version: 2\nruntime:\n  approved_adapters: [mock]\nmodels:\n"
        "  - id: mdl_mock\n    name: mock-instruct\n    runtime: mock\n"
        "    capabilities: [chat]\n    context_window: 2048\n"
        '    licence: "test"\n    licence_review: done\n',
        encoding="utf-8",
    )
    log = tmp_path / "log.jsonl"
    app = create_app(registry_path=registry, state_path=tmp_path / "s.json", adapters={"mock": MockAdapter()}, log_path=log)
    canary = "CONFIDENTIAL-DOCUMENT-EXCERPT-4f11"
    with TestClient(app) as client:
        client.post(
            "/v1/infer",
            json={
                "request_id": "inf_canary",
                "capability": "chat",
                "messages": [{"role": "user", "content": canary}],
            },
        )
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert rows and canary not in log.read_text(encoding="utf-8")
    assert set(rows[0]) >= {"prompt_sha256", "prompt_chars", "total_ms", "model_id"}
    assert "prompt" not in rows[0]
