"""Unit tests for registry validation, eligibility, scheduling and schema checks."""

from __future__ import annotations

from pathlib import Path

import pytest
from services.model_gateway.adapters.base import AdapterError
from services.model_gateway.adapters.mock import MockAdapter
from services.model_gateway.registry import Registry, RegistryError
from services.model_gateway.router import Router, RouterError, estimate_tokens
from services.model_gateway.scheduler import Cancelled, QueueFull, Scheduler
from services.model_gateway.schemas import SchemaError, drop_undeclared_fields, validate_against_schema

BASE = """
registry_version: 2
runtime:
  primary: ollama
  endpoint: http://127.0.0.1:11434
  approved_adapters: [mock, ollama]
limits:
  max_concurrent: 1
  queue_depth: 2
models:
  - id: {id}
    name: mock-instruct
    runtime: mock
    capabilities: [chat, embeddings]
    context_window: {context}
    licence: Apache-2.0
    licence_review: {review}
    enabled: {enabled}
    resources:
      vram_gb_est: 3.5
"""


def write_registry(tmp_path: Path, *, model_id="mdl_mock", context=8192, review="done", enabled="true") -> Path:
    path = tmp_path / "registry.yaml"
    path.write_text(
        BASE.format(id=model_id, context=context, review=review, enabled=enabled), encoding="utf-8"
    )
    return path


def test_registry_rejects_unknown_capability(tmp_path: Path) -> None:
    path = tmp_path / "r.yaml"
    path.write_text(
        BASE.format(id="mdl_x", context=1024, review="done", enabled="true").replace(
            "[chat, embeddings]", "[telepathy]"
        ),
        encoding="utf-8",
    )
    with pytest.raises(RegistryError):
        Registry(path)


def test_registry_rejects_unapproved_runtime(tmp_path: Path) -> None:
    path = write_registry(tmp_path)
    path.write_text(path.read_text(encoding="utf-8").replace("runtime: mock", "runtime: vllm"), encoding="utf-8")
    with pytest.raises(RegistryError):
        Registry(path)


def test_registry_rejects_duplicate_ids(tmp_path: Path) -> None:
    entry = BASE.format(id="mdl_dup", context=2048, review="done", enabled="true")
    block = entry.split("models:\n", 1)[1]
    path = tmp_path / "r.yaml"
    path.write_text(entry + block, encoding="utf-8")
    with pytest.raises(RegistryError):
        Registry(path)


def test_enable_state_is_persisted_outside_the_yaml(tmp_path: Path) -> None:
    path = write_registry(tmp_path)
    state = tmp_path / "state.json"
    registry = Registry(path, state_path=state)
    assert registry.get("mdl_mock").enabled is True
    registry.set_enabled("mdl_mock", False)
    assert "enabled: true" in path.read_text(encoding="utf-8")
    assert Registry(path, state_path=state).get("mdl_mock").enabled is False


def test_routing_respects_licence_pending(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    monkeypatch.delenv("DYNAMISM_ROUTER_DEV_MODE", raising=False)
    registry = Registry(write_registry(tmp_path, review="pending"))
    router = Router(registry, {"mock": MockAdapter()})
    candidates, rejected = router.plan("chat")
    assert candidates == []
    assert rejected[0]["reason"] == "licence_pending"
    with pytest.raises(RouterError) as excinfo:
        router._require_candidates(candidates, rejected, "chat")
    assert excinfo.value.code == "POLICY_BLOCKED"


def test_router_selects_only_a_declared_capability(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    registry = Registry(write_registry(tmp_path))
    router = Router(registry, {"mock": MockAdapter()})
    candidates, _ = router.plan("chat")
    assert [item.entry.id for item in candidates] == ["mdl_mock"]
    candidates, rejected = router.plan("vision")
    assert candidates == []
    assert rejected[0]["reason"] == "capability_not_declared"


def test_context_overflow_is_rejected_not_truncated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    registry = Registry(write_registry(tmp_path, context=2048))
    router = Router(registry, {"mock": MockAdapter()})
    candidates, rejected = router.plan("chat", prompt_tokens=4000)
    assert candidates == []
    assert rejected[0]["reason"] == "context_too_long"
    with pytest.raises(RouterError) as excinfo:
        router._require_candidates(candidates, rejected, "chat")
    assert excinfo.value.code == "CONTEXT_TOO_LONG"


def test_disabled_model_is_not_routable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    registry = Registry(write_registry(tmp_path, enabled="false"))
    router = Router(registry, {"mock": MockAdapter()})
    candidates, rejected = router.plan("chat")
    assert candidates == []
    assert rejected[0]["reason"] == "disabled"


class LoadedAdapter(MockAdapter):
    def loaded(self) -> list[str]:
        return ["mock-instruct"]


def test_unloaded_model_is_refused_when_vram_is_exhausted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    monkeypatch.setattr(
        "services.model_gateway.router.snapshot", lambda: {"gpu": {"free_mb": 12}, "ram_available_mb": 900}
    )
    registry = Registry(write_registry(tmp_path))
    router = Router(registry, {"mock": MockAdapter()})
    candidates, rejected = router.plan("chat")
    assert candidates == []
    assert rejected[0]["reason"] == "insufficient_resources"
    with pytest.raises(RouterError) as excinfo:
        router._require_candidates(candidates, rejected, "chat")
    assert excinfo.value.code == "INSUFFICIENT_RESOURCES"


def test_a_loaded_model_stays_routable_under_memory_pressure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    monkeypatch.setattr(
        "services.model_gateway.router.snapshot", lambda: {"gpu": {"free_mb": 12}, "ram_available_mb": 900}
    )
    registry = Registry(write_registry(tmp_path))
    router = Router(registry, {"mock": LoadedAdapter()})
    candidates, rejected = router.plan("chat")
    assert rejected == []
    assert [item.entry.id for item in candidates] == ["mdl_mock"]


def test_scheduler_enforces_queue_limit() -> None:
    import threading
    import time

    scheduler = Scheduler(max_concurrent=1, queue_depth=1)
    scheduler.acquire(priority="normal")
    started = threading.Event()

    def waiter() -> None:
        started.set()
        scheduler.acquire(priority="batch", deadline_at=time.monotonic() + 5)
        scheduler.release()

    thread = threading.Thread(target=waiter)
    thread.start()
    started.wait(timeout=2)
    time.sleep(0.15)
    with pytest.raises(QueueFull):
        scheduler.acquire(priority="batch", deadline_at=time.monotonic() + 5)
    scheduler.release()
    thread.join(timeout=5)


def test_scheduler_serves_interactive_before_batch() -> None:
    scheduler = Scheduler(max_concurrent=1, queue_depth=4)
    scheduler.acquire(priority="normal")
    order: list[str] = []

    import threading
    import time

    def waiter(priority: str) -> None:
        scheduler.acquire(priority=priority, deadline_at=time.monotonic() + 5)
        order.append(priority)
        time.sleep(0.01)
        scheduler.release()

    batch = threading.Thread(target=waiter, args=("batch",))
    batch.start()
    time.sleep(0.15)
    interactive = threading.Thread(target=waiter, args=("interactive",))
    interactive.start()
    time.sleep(0.15)
    scheduler.release()
    batch.join(timeout=5)
    interactive.join(timeout=5)
    assert order[0] == "interactive"


def test_scheduler_cancellation_removes_the_request() -> None:
    scheduler = Scheduler(max_concurrent=1, queue_depth=2)
    scheduler.acquire(priority="normal")
    with pytest.raises(Cancelled):
        scheduler.acquire(priority="normal", cancel=lambda: True)
    assert scheduler.snapshot()["waiting"] == 0
    scheduler.release()


def test_schema_validator_accepts_and_rejects() -> None:
    schema = {
        "type": "object",
        "required": ["ok"],
        "properties": {"ok": {"type": "boolean"}, "names": {"type": "array", "items": {"type": "string"}}},
        "additionalProperties": False,
    }
    validate_against_schema({"ok": True, "names": ["a"]}, schema)
    with pytest.raises(SchemaError):
        validate_against_schema({"names": ["a"]}, schema)
    with pytest.raises(SchemaError):
        validate_against_schema({"ok": "yes"}, schema)
    with pytest.raises(SchemaError):
        validate_against_schema({"ok": True, "extra": 1}, schema)


def test_drop_undeclared_fields_removes_only_extra_fields() -> None:
    schema = {
        "type": "object",
        "required": ["sections"],
        "properties": {
            "sections": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["id"],
                    "properties": {"id": {"type": "string"}, "blocks": {"type": "array"}},
                    "additionalProperties": False,
                },
            }
        },
        "additionalProperties": False,
    }
    payload = {
        "sections": [{"id": "script", "extra": "drop me"}],
        "references": ["Brief - E1"],
    }
    cleaned = drop_undeclared_fields(payload, schema)
    assert cleaned == {"sections": [{"id": "script"}]}
    validate_against_schema(cleaned, schema)
    open_schema = {"type": "object", "properties": {"id": {"type": "string"}}}
    assert drop_undeclared_fields({"id": "x", "other": 1}, open_schema) == {"id": "x", "other": 1}


def test_estimate_tokens_is_conservative() -> None:
    assert estimate_tokens("hello world") >= 3


def test_mock_adapter_refuses_without_the_test_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DYNAMISM_ALLOW_MOCK_ADAPTER", raising=False)
    adapter = MockAdapter()
    assert adapter.health()["status"] == "unavailable"
    assert adapter.installed() == []
    with pytest.raises(AdapterError) as excinfo:
        adapter.describe("mock-instruct")
    assert excinfo.value.code == "MOCK_REFUSED"


def test_ollama_context_window_is_right_sized_to_prevent_ram_offload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DYNAMISM_ALLOW_MOCK_ADAPTER", "1")
    path = tmp_path / "registry.yaml"
    path.write_text(
        BASE.format(id="mdl_ollama", context=40960, review="done", enabled="true").replace(
            "runtime: mock", "runtime: ollama"
        ),
        encoding="utf-8",
    )
    registry = Registry(path)

    class HealthyOllama(MockAdapter):
        name = "ollama"

    router = Router(registry, {"ollama": HealthyOllama()})
    small, _ = router.plan("chat", prompt_tokens=3000, output_tokens=2048)
    assert small[0].context_tokens == 8192

    medium, _ = router.plan("chat", prompt_tokens=7000, output_tokens=2048)
    assert medium[0].context_tokens == 12288

    explicit, _ = router.plan("chat", prompt_tokens=3000, context_budget=16384)
    assert explicit[0].context_tokens == 16384
