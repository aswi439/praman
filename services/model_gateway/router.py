"""The router: choose a model, run it, record what happened.

Order of work for one request:

1. Validate the request (caller side already did the shape; this checks policy).
2. Build the candidate list with deterministic filters, then rank it.
3. Admit the request through the scheduler.
4. Run it, with at most one retry on the same model and at most one fallback.
5. Validate structured output, if the caller declared a schema.
6. Record metadata only: hashes, tokens, timings. Never the text.

An AI answer is never reported as verified. ``is_mock`` marks test responses, and the
result carries the model, runtime and digest so a caller can record provenance.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from .adapters.base import AdapterError, Message, RuntimeAdapter
from .hardware import snapshot
from .metrics import RequestLog
from .registry import ModelEntry, Registry
from .scheduler import Cancelled, DeadlineExceeded, QueueFull, Scheduler
from .schemas import InferRequest, SchemaError, drop_undeclared_fields, validate_against_schema

DEFAULT_DEADLINES_MS = {"interactive": 90_000, "normal": 180_000, "batch": 600_000}
IDEMPOTENCY_SECONDS = 60.0
HEALTH_CACHE_SECONDS = 60.0
TRANSIENT_HEALTH_GRACE_SECONDS = 300.0
CONTEXT_MARGIN = 0.75
OLLAMA_CONTEXT_BUCKETS = (8192, 12288, 16384, 24576, 32768)


def _effective_context_tokens(
    entry: ModelEntry,
    *,
    prompt_tokens: int,
    output_tokens: int,
    context_budget: int | None,
) -> int:
    if context_budget is not None:
        return min(entry.context_window, context_budget)
    # Right-size Ollama context windows to the call so a 40k default never
    # allocates unnecessary KV cache in shared RAM when a smaller GPU-resident
    # window fits both the prompt and requested output.
    if entry.runtime == "ollama":
        for bucket in OLLAMA_CONTEXT_BUCKETS:
            if bucket >= entry.context_window:
                break
            if prompt_tokens <= int(bucket * CONTEXT_MARGIN) and prompt_tokens + max(0, output_tokens) <= bucket:
                return bucket
    return entry.context_window


class RouterError(Exception):
    def __init__(self, code: str, status: int, detail: str, *, extra: dict[str, Any] | None = None) -> None:
        super().__init__(detail)
        self.code = code
        self.status = status
        self.detail = detail
        self.extra = extra or {}


@dataclass
class Candidate:
    entry: ModelEntry
    adapter: RuntimeAdapter
    context_tokens: int
    reason: str

    def describe(self) -> dict[str, Any]:
        return {
            "model_id": self.entry.id,
            "name": self.entry.name,
            "runtime": self.entry.runtime,
            "reason": self.reason,
        }


def estimate_tokens(text: str) -> int:
    """A conservative character-based estimate. No tokenizer is loaded for this."""
    return max(1, int(len(text) / 3.5))


class Router:
    def __init__(
        self,
        registry: Registry,
        adapters: dict[str, RuntimeAdapter],
        *,
        log: RequestLog | None = None,
        allow_pending_licence: bool | None = None,
        max_concurrent: int | None = None,
        queue_depth: int | None = None,
    ) -> None:
        self.registry = registry
        self.adapters = adapters
        self.log = log or RequestLog()
        self.allow_pending_licence = (
            bool(allow_pending_licence)
            if allow_pending_licence is not None
            else os.environ.get("DYNAMISM_ROUTER_DEV_MODE") == "1"
        )
        self.scheduler = Scheduler(
            max_concurrent=max_concurrent or int(registry.limit("max_concurrent", 1)),
            queue_depth=queue_depth or int(registry.limit("queue_depth", 16)),
        )
        self._health: dict[str, tuple[float, dict[str, Any]]] = {}
        self._last_ok_health: dict[str, tuple[float, dict[str, Any]]] = {}
        self._health_locks: dict[str, threading.Lock] = {}
        self._health_meta_lock = threading.Lock()
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._busy: dict[str, int] = {}
        self._loaded_cache: dict[str, tuple[float, list[str]]] = {}

    def _runtime_lock(self, runtime: str) -> threading.Lock:
        with self._health_meta_lock:
            lock = self._health_locks.get(runtime)
            if lock is None:
                lock = threading.Lock()
                self._health_locks[runtime] = lock
            return lock

    # -- discovery ---------------------------------------------------------------
    def runtime_health(self, runtime: str, *, force: bool = False) -> dict[str, Any]:
        adapter = self.adapters.get(runtime)
        if adapter is None:
            return {"status": "unavailable", "detail": f"No adapter for runtime {runtime!r}.", "installed": []}
        now = time.monotonic()
        cached = self._health.get(runtime)
        cache_ttl = HEALTH_CACHE_SECONDS if (cached and cached[1].get("status") == "ok") else 2.0
        if cached and not force and now - cached[0] < cache_ttl:
            return cached[1]
        with self._runtime_lock(runtime):
            now = time.monotonic()
            cached = self._health.get(runtime)
            cache_ttl = HEALTH_CACHE_SECONDS if (cached and cached[1].get("status") == "ok") else 2.0
            if cached and not force and now - cached[0] < cache_ttl:
                return cached[1]
            try:
                value = adapter.health()
            except Exception as exc:  # noqa: BLE001 - a broken adapter must not crash the router
                value = {"status": "degraded", "detail": f"Health probe failed: {type(exc).__name__}.", "installed": []}
            if value.get("status") == "ok":
                self._last_ok_health[runtime] = (now, value)
                self._health[runtime] = (now, value)
                return value
            detail_text = str(value.get("detail") or "")
            is_hard_disconnect = "ConnectError" in detail_text
            last_ok = self._last_ok_health.get(runtime)
            if not force and not is_hard_disconnect and last_ok and (now - last_ok[0]) < TRANSIENT_HEALTH_GRACE_SECONDS:
                self._health[runtime] = (now, last_ok[1])
                return last_ok[1]
            self._health[runtime] = (now, value)
            return value

    def model_state(self, entry: ModelEntry, health: dict[str, Any] | None = None) -> str:
        if not entry.enabled:
            return "DISABLED"
        health = health if health is not None else self.runtime_health(entry.runtime)
        if health.get("status") != "ok":
            return "UNAVAILABLE"
        adapter = self.adapters.get(entry.runtime)
        installed = list(health.get("installed") or [])
        if adapter is not None and not self._installed(entry, adapter, installed):
            return "UNAVAILABLE"
        return "BUSY" if self._busy.get(entry.id) else "AVAILABLE"

    def _installed(self, entry: ModelEntry, adapter: RuntimeAdapter, installed: list[str]) -> bool:
        if entry.runtime == "transformers":
            try:
                return bool(entry.model_path or entry.runtime_ref) and self._transformers_present(entry)
            except AdapterError:
                return False
        reference = entry.runtime_ref or entry.name
        return any(name == reference or name.startswith(reference + ":") for name in installed)

    def _transformers_present(self, entry: ModelEntry) -> bool:
        from pathlib import Path

        root = Path(os.environ.get("DYNAMISM_MODELS_DIR", "models"))
        path = Path(entry.model_path) if entry.model_path else root / (entry.runtime_ref or entry.name)
        if not path.is_absolute():
            path = Path(os.environ.get("DYNAMISM_REPO_ROOT", ".")) / path
        return (path / "config.json").is_file()

    def _loaded_names(self, adapter: RuntimeAdapter) -> list[str]:
        """Names the runtime holds now. A small cache avoids one probe per request."""
        getter = getattr(adapter, "loaded", None)
        if getter is None:
            return []
        now = time.monotonic()
        cached = self._loaded_cache.get(adapter.name)
        if cached and now - cached[0] < 3.0:
            return cached[1]
        try:
            names = [str(name) for name in getter()]
        except Exception:  # noqa: BLE001 - a probe failure means "not loaded"
            names = []
        self._loaded_cache[adapter.name] = (now, names)
        return names

    def _evict_other_runtimes(self, active_runtime: str) -> None:
        """Unload models held by other local runtimes before a heavy call.

        The laptop has 8 GB VRAM. A cached reranker or vision model must not stay
        resident while the reasoning model loads, or the runtime spills to shared
        memory and inference slows down sharply. Requests are serialized, so an
        idle model is unloaded and reloaded lazily when its capability is needed.
        """
        for name, adapter in self.adapters.items():
            if name == active_runtime or not getattr(adapter, "supports_unload", False):
                continue
            getter = getattr(adapter, "loaded", None) or getattr(adapter, "installed", None)
            if getter is None:
                continue
            try:
                names = [str(item) for item in (getter() or []) if item]
            except Exception:  # noqa: BLE001 - eviction is best effort
                names = []
            for model_name in names:
                try:
                    adapter.unload(model_name)
                except Exception:  # noqa: BLE001
                    continue
            self._loaded_cache.pop(name, None)

    def _resource_reason(self, entry: ModelEntry, adapter: RuntimeAdapter) -> str | None:
        """Refuse a load only when memory is genuinely exhausted.

        The estimate is advisory: a runtime can hold a model that the estimate says is
        tight, and evicting it on an estimate would break a warm model for no reason. The
        router therefore blocks only when the model is not loaded, the runtime reports a
        GPU, and almost no VRAM is free.
        """
        reference = entry.runtime_ref or entry.name
        loaded = self._loaded_names(adapter)
        if any(name == reference or name.startswith(reference + ":") for name in loaded):
            return None
        resources = snapshot()
        gpu = resources.get("gpu")
        estimate_mb = float((entry.resources or {}).get("vram_gb_est") or 0) * 1024
        if gpu and estimate_mb:
            free = int(gpu.get("free_mb") or 0)
            if free < 256:
                return "insufficient_resources"
        return None

    def models(self) -> list[dict[str, Any]]:
        output: list[dict[str, Any]] = []
        for entry in self.registry.models:
            health = self.runtime_health(entry.runtime)
            item = entry.to_dict()
            item["state"] = self.model_state(entry, health)
            item["active_requests"] = self._busy.get(entry.id, 0)
            item["runtime_health"] = health.get("status")
            output.append(item)
        return output

    # -- planning ---------------------------------------------------------------
    def plan(
        self,
        capability: str,
        *,
        model_hint: str | None = None,
        exclude: list[str] | None = None,
        prompt_tokens: int = 0,
        output_tokens: int = 0,
        context_budget: int | None = None,
    ) -> tuple[list[Candidate], list[dict[str, str]]]:
        excluded = set(exclude or [])
        rejected: list[dict[str, str]] = []
        candidates: list[Candidate] = []
        for entry in self.registry.models:
            if entry.id in excluded:
                rejected.append({"model_id": entry.id, "reason": "excluded_by_request"})
                continue
            if capability not in entry.capabilities:
                rejected.append({"model_id": entry.id, "reason": "capability_not_declared"})
                continue
            if not entry.enabled:
                rejected.append({"model_id": entry.id, "reason": "disabled"})
                continue
            if entry.licence_review == "rejected":
                rejected.append({"model_id": entry.id, "reason": "licence_rejected"})
                continue
            if entry.licence_review == "pending" and not self.allow_pending_licence:
                rejected.append({"model_id": entry.id, "reason": "licence_pending"})
                continue
            adapter = self.adapters.get(entry.runtime)
            if adapter is None:
                rejected.append({"model_id": entry.id, "reason": "adapter_missing"})
                continue
            health = self.runtime_health(entry.runtime)
            if health.get("status") != "ok":
                rejected.append({"model_id": entry.id, "reason": f"runtime_{health.get('status')}"})
                continue
            if not self._installed(entry, adapter, list(health.get("installed") or [])):
                rejected.append({"model_id": entry.id, "reason": "not_installed"})
                continue
            context = _effective_context_tokens(
                entry,
                prompt_tokens=prompt_tokens,
                output_tokens=output_tokens,
                context_budget=context_budget,
            )
            if prompt_tokens > int(context * CONTEXT_MARGIN):
                rejected.append({"model_id": entry.id, "reason": "context_too_long"})
                continue
            resource_reason = self._resource_reason(entry, adapter)
            if resource_reason:
                rejected.append({"model_id": entry.id, "reason": resource_reason})
                continue
            reason = "explicit_hint" if model_hint and entry.id == model_hint else "eligible"
            candidates.append(Candidate(entry=entry, adapter=adapter, context_tokens=context, reason=reason))
        if model_hint:
            candidates.sort(key=lambda item: 0 if item.entry.id == model_hint else 1)
        return candidates, rejected

    def _require_candidates(self, candidates: list[Candidate], rejected: list[dict[str, str]], capability: str) -> None:
        if candidates:
            return
        codes = {item["reason"] for item in rejected}
        if "context_too_long" in codes:
            raise RouterError("CONTEXT_TOO_LONG", 413, "The prompt does not fit any eligible model window.")
        if "licence_pending" in codes:
            raise RouterError("POLICY_BLOCKED", 403, "The only model for this capability awaits licence review.")
        if "insufficient_resources" in codes:
            raise RouterError(
                "INSUFFICIENT_RESOURCES",
                503,
                "GPU memory is nearly exhausted and the model is not loaded. Unload a model first.",
                extra={"rejected": rejected},
            )
        if "not_installed" in codes:
            raise RouterError(
                "MODEL_NOT_INSTALLED",
                503,
                "A model is registered but not installed in its runtime.",
                extra={"rejected": rejected},
            )
        raise RouterError(
            "NO_CAPABLE_MODEL",
            503,
            f"No enabled, installed and approved local model provides {capability!r}.",
            extra={"rejected": rejected},
        )

    # -- execution --------------------------------------------------------------
    def _deadline(self, request: InferRequest) -> float:
        budget = request.constraints.deadline_ms or int(
            self.registry.limit(f"{request.priority}_deadline_ms", DEFAULT_DEADLINES_MS[request.priority])
        )
        return time.monotonic() + budget / 1000.0

    def _run(
        self,
        candidate: Candidate,
        request: InferRequest,
        *,
        deadline_at: float,
        cancel: Callable[[], bool] | None,
    ) -> dict[str, Any]:
        messages = [Message(role=item.role, content=item.content) for item in request.messages]
        remaining = max(0.05, deadline_at - time.monotonic())
        response_format: dict[str, Any] = {"type": request.response_format.type}
        if request.response_format.type == "json" and request.response_format.schema_:
            # Pass the full schema to runtimes that support grammar-constrained JSON
            # (Ollama structured outputs). Without it, small local models often add
            # fields that the strict validator rejects.
            response_format["schema"] = request.response_format.schema_
        self._busy[candidate.entry.id] = self._busy.get(candidate.entry.id, 0) + 1
        try:
            generation = candidate.adapter.generate(
                candidate.entry.runtime_ref or candidate.entry.name,
                messages,
                max_tokens=request.constraints.max_output_tokens,
                temperature=request.constraints.temperature,
                seed=request.constraints.seed,
                context_tokens=candidate.context_tokens,
                response_format=response_format,
                timeout=remaining,
                cancel=cancel,
            )
        finally:
            self._busy[candidate.entry.id] = max(0, self._busy.get(candidate.entry.id, 1) - 1)
        return {
            "content": generation.content,
            "prompt_tokens": generation.prompt_tokens,
            "completion_tokens": generation.completion_tokens,
            "model_digest": generation.model_digest,
            "finish_reason": generation.finish_reason,
            "first_token_ms": generation.first_token_ms,
        }

    def _repair(
        self,
        candidate: Candidate,
        request: InferRequest,
        invalid: str,
        error: str,
        *,
        deadline_at: float,
        cancel: Callable[[], bool] | None = None,
    ) -> dict[str, Any] | None:
        schema = request.response_format.schema_ or {}
        compact_schema = json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
        messages = [
            Message(
                role="system",
                content=(
                    "Return only compact, valid JSON matching this schema. No prose, no markdown, "
                    "and keep string values concise without repeating words or phrases.\n"
                    + compact_schema[:12000]
                ),
            ),
            Message(role="user", content=f"Previous output was invalid: {error}\nFix it cleanly.\n{invalid[:2500]}"),
        ]
        remaining = max(0.05, deadline_at - time.monotonic())
        try:
            generation = candidate.adapter.generate(
                candidate.entry.runtime_ref or candidate.entry.name,
                messages,
                max_tokens=max(1536, request.constraints.max_output_tokens),
                temperature=0.15,
                seed=request.constraints.seed,
                context_tokens=candidate.context_tokens,
                response_format={"type": "json"},
                timeout=remaining,
                cancel=cancel,
            )
        except AdapterError:
            return None
        return {"content": generation.content, "prompt_tokens": generation.prompt_tokens}

    def _structured(
        self,
        content: str,
        request: InferRequest,
        candidate: Candidate,
        deadline_at: float,
        *,
        cancel: Callable[[], bool] | None = None,
    ) -> Any:
        if request.response_format.type != "json":
            return None
        text = content.strip()
        if text.startswith("```"):
            text = text.strip("`")
            text = text.split("\n", 1)[1] if "\n" in text else text
            text = text.rsplit("```", 1)[0]
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
            error = "the output was not valid JSON"
        else:
            error = ""
        if parsed is not None:
            schema = request.response_format.schema_
            if not schema:
                return parsed
            parsed = drop_undeclared_fields(parsed, schema)
            try:
                validate_against_schema(parsed, schema)
            except SchemaError as exc:
                error = str(exc)
            else:
                return parsed
        if cancel is not None and cancel():
            raise RouterError("CANCELLED", 408, "The inference request was cancelled.")
        repaired = self._repair(candidate, request, text, error, deadline_at=deadline_at, cancel=cancel)
        if repaired is not None:
            try:
                candidate_parsed = json.loads(repaired["content"])
                if request.response_format.schema_:
                    candidate_parsed = drop_undeclared_fields(candidate_parsed, request.response_format.schema_)
                    validate_against_schema(candidate_parsed, request.response_format.schema_)
                return candidate_parsed
            except (ValueError, SchemaError):
                pass
        raise RouterError(
            "SCHEMA_INVALID_OUTPUT",
            422,
            "The model output did not match the declared JSON schema, and one repair attempt failed.",
        )

    def infer(
        self,
        request: InferRequest,
        *,
        cancel: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        cached = self._cache.get(request.request_id)
        if cached and time.monotonic() - cached[0] < IDEMPOTENCY_SECONDS:
            return cached[1]

        prompt_text = "\n".join(message.content for message in request.messages)
        prompt_tokens = estimate_tokens(prompt_text)
        candidates, rejected = self.plan(
            request.capability,
            model_hint=request.routing.model_hint,
            exclude=request.routing.exclude_models,
            prompt_tokens=prompt_tokens,
            output_tokens=request.constraints.max_output_tokens,
            context_budget=request.constraints.context_budget_tokens,
        )
        self._require_candidates(candidates, rejected, request.capability)

        deadline_at = self._deadline(request)
        queued_at = time.perf_counter()
        wait = self.scheduler.acquire(
            priority=request.priority, deadline_at=deadline_at, cancel=cancel
        )
        try:
            self._evict_other_runtimes(candidates[0].entry.runtime)
            errors: list[dict[str, Any]] = []
            for index, candidate in enumerate(candidates):
                if index > 0 and not request.routing.allow_fallback:
                    break
                attempts = 0
                while attempts < 2:
                    attempts += 1
                    started = time.perf_counter()
                    try:
                        result = self._run(candidate, request, deadline_at=deadline_at, cancel=cancel)
                    except AdapterError as exc:
                        errors.append({"model_id": candidate.entry.id, "code": exc.code, "detail": exc.detail})
                        if exc.code in {"TIMEOUT", "CANCELLED", "MODEL_NOT_INSTALLED", "UNSUPPORTED_OPERATION"}:
                            break
                        if exc.retryable and attempts < 2 and time.monotonic() < deadline_at:
                            time.sleep(0.2)
                            continue
                        break
                    parsed = self._structured(result["content"], request, candidate, deadline_at, cancel=cancel)
                    total_ms = (time.perf_counter() - started) * 1000
                    response = {
                        "request_id": request.request_id,
                        "status": "ok",
                        "output": {
                            "content": result["content"],
                            "parsed": parsed,
                            "format": request.response_format.type,
                        },
                        "model": {
                            "id": candidate.entry.id,
                            "name": candidate.entry.name,
                            "runtime": candidate.entry.runtime,
                            "version_digest": result.get("model_digest"),
                            "is_mock": candidate.entry.runtime == "mock",
                        },
                        "usage": {
                            "prompt_tokens": result.get("prompt_tokens"),
                            "completion_tokens": result.get("completion_tokens"),
                        },
                        "timing": {
                            "queue_ms": round(wait * 1000, 2),
                            "first_token_ms": result.get("first_token_ms"),
                            "total_ms": round(total_ms, 2),
                        },
                        "fallback_used": index > 0,
                        "warnings": (
                            ["Runtime failure, an approved fallback model answered."] if index > 0 else []
                        ),
                    }
                    self.log.record(
                        request_id=request.request_id,
                        capability=request.capability,
                        model_id=candidate.entry.id,
                        runtime=candidate.entry.runtime,
                        model_digest=result.get("model_digest"),
                        status="ok",
                        error_code=None,
                        prompt_text=prompt_text,
                        output_text=result["content"],
                        prompt_tokens=result.get("prompt_tokens"),
                        completion_tokens=result.get("completion_tokens"),
                        queue_ms=wait * 1000,
                        load_ms=None,
                        first_token_ms=result.get("first_token_ms"),
                        total_ms=total_ms + wait * 1000,
                        fallback_used=index > 0,
                        is_mock=candidate.entry.runtime == "mock",
                        priority=request.priority,
                        project_id=request.project_id,
                        task_id=request.task_id,
                    )
                    self._cache[request.request_id] = (time.monotonic(), response)
                    return response
        finally:
            self.scheduler.release()

        code = errors[0]["code"] if errors else "RUNTIME_ERROR"
        status = {
            "TIMEOUT": 504,
            "CANCELLED": 408,
            "MODEL_NOT_INSTALLED": 503,
            "RUNTIME_ERROR": 502,
            "UNSUPPORTED_OPERATION": 501,
        }.get(code, 502)
        self.log.record(
            request_id=request.request_id,
            capability=request.capability,
            model_id=candidates[0].entry.id if candidates else None,
            runtime=candidates[0].entry.runtime if candidates else None,
            model_digest=None,
            status="error",
            error_code=code,
            prompt_text=prompt_text,
            output_text="",
            prompt_tokens=None,
            completion_tokens=None,
            queue_ms=wait * 1000,
            load_ms=None,
            first_token_ms=None,
            total_ms=(time.perf_counter() - queued_at) * 1000,
            fallback_used=False,
            is_mock=False,
            priority=request.priority,
            project_id=request.project_id,
            task_id=request.task_id,
        )
        raise RouterError(code, status, errors[0]["detail"] if errors else "Inference failed.", extra={"attempts": errors})

    def stream(
        self,
        request: InferRequest,
        *,
        cancel: Callable[[], bool] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yield ``{"delta": str}`` then ``{"done": response}`` or ``{"error": {...}}``."""
        prompt_text = "\n".join(message.content for message in request.messages)
        prompt_tokens = estimate_tokens(prompt_text)
        candidates, rejected = self.plan(
            request.capability,
            model_hint=request.routing.model_hint,
            exclude=request.routing.exclude_models,
            prompt_tokens=prompt_tokens,
            output_tokens=request.constraints.max_output_tokens,
            context_budget=request.constraints.context_budget_tokens,
        )
        try:
            self._require_candidates(candidates, rejected, request.capability)
        except RouterError as exc:
            yield {"error": {"code": exc.code, "detail": exc.detail}}
            return
        candidate = candidates[0]
        deadline_at = self._deadline(request)
        try:
            wait = self.scheduler.acquire(priority=request.priority, deadline_at=deadline_at, cancel=cancel)
        except (QueueFull, DeadlineExceeded, Cancelled) as exc:
            yield {"error": {"code": _scheduler_code(exc), "detail": str(exc)}}
            return
        started = time.perf_counter()
        first_token_ms: float | None = None
        pieces: list[str] = []
        self._busy[candidate.entry.id] = self._busy.get(candidate.entry.id, 0) + 1
        try:
            self._evict_other_runtimes(candidate.entry.runtime)
            messages = [Message(role=item.role, content=item.content) for item in request.messages]
            for chunk in candidate.adapter.stream(
                candidate.entry.runtime_ref or candidate.entry.name,
                messages,
                max_tokens=request.constraints.max_output_tokens,
                temperature=request.constraints.temperature,
                seed=request.constraints.seed,
                context_tokens=candidate.context_tokens,
                timeout=max(1.0, deadline_at - time.monotonic()),
                cancel=cancel,
            ):
                if "delta" in chunk:
                    if first_token_ms is None:
                        first_token_ms = round((time.perf_counter() - started) * 1000, 2)
                    pieces.append(str(chunk["delta"]))
                    yield {"delta": chunk["delta"]}
                elif "usage" in chunk:
                    usage = chunk["usage"] or {}
                    total_ms = (time.perf_counter() - started) * 1000
                    content = "".join(pieces)
                    response = {
                        "request_id": request.request_id,
                        "status": "ok",
                        "output": {"content": content, "parsed": None, "format": "text"},
                        "model": {
                            "id": candidate.entry.id,
                            "name": candidate.entry.name,
                            "runtime": candidate.entry.runtime,
                            "version_digest": usage.get("model"),
                            "is_mock": candidate.entry.runtime == "mock",
                        },
                        "usage": {
                            "prompt_tokens": usage.get("prompt_tokens"),
                            "completion_tokens": usage.get("completion_tokens"),
                        },
                        "timing": {
                            "queue_ms": round(wait * 1000, 2),
                            "first_token_ms": first_token_ms,
                            "total_ms": round(total_ms, 2),
                        },
                        "fallback_used": False,
                        "warnings": [],
                    }
                    self.log.record(
                        request_id=request.request_id,
                        capability=request.capability,
                        model_id=candidate.entry.id,
                        runtime=candidate.entry.runtime,
                        model_digest=usage.get("model"),
                        status="ok",
                        error_code=None,
                        prompt_text=prompt_text,
                        output_text=content,
                        prompt_tokens=usage.get("prompt_tokens"),
                        completion_tokens=usage.get("completion_tokens"),
                        queue_ms=wait * 1000,
                        load_ms=None,
                        first_token_ms=first_token_ms,
                        total_ms=total_ms,
                        fallback_used=False,
                        is_mock=candidate.entry.runtime == "mock",
                        priority=request.priority,
                        project_id=request.project_id,
                        task_id=request.task_id,
                    )
                    yield {"done": response}
        except AdapterError as exc:
            self.log.record(
                request_id=request.request_id,
                capability=request.capability,
                model_id=candidate.entry.id,
                runtime=candidate.entry.runtime,
                model_digest=None,
                status="error",
                error_code=exc.code,
                prompt_text=prompt_text,
                output_text="".join(pieces),
                prompt_tokens=None,
                completion_tokens=None,
                queue_ms=wait * 1000,
                load_ms=None,
                first_token_ms=first_token_ms,
                total_ms=(time.perf_counter() - started) * 1000,
                fallback_used=False,
                is_mock=False,
                priority=request.priority,
                project_id=request.project_id,
                task_id=request.task_id,
            )
            yield {"error": {"code": exc.code, "detail": exc.detail}}
        finally:
            self._busy[candidate.entry.id] = max(0, self._busy.get(candidate.entry.id, 1) - 1)
            self.scheduler.release()

    def embed(self, request: Any) -> dict[str, Any]:
        """Embedding requests: text generation filters do not apply, capability does."""
        candidates, rejected = self.plan("embeddings", model_hint=request.routing.model_hint)
        self._require_candidates(candidates, rejected, "embeddings")
        candidate = candidates[0]
        self._evict_other_runtimes(candidate.entry.runtime)
        started = time.perf_counter()
        try:
            vectors = candidate.adapter.embed(
                candidate.entry.runtime_ref or candidate.entry.name,
                list(request.inputs),
                timeout=max(1.0, float(self.registry.limit("normal_deadline_ms", 180_000)) / 1000.0),
            )
        except AdapterError as exc:
            raise RouterError(exc.code, 502, exc.detail) from exc
        dimensions = sorted({len(vector) for vector in vectors})
        return {
            "request_id": request.request_id,
            "status": "ok",
            "model": {
                "id": candidate.entry.id,
                "name": candidate.entry.name,
                "runtime": candidate.entry.runtime,
                "version_digest": None,
            },
            "embeddings": vectors,
            "dimensions": dimensions,
            "usage": {"inputs": len(vectors)},
            "timing": {"total_ms": round((time.perf_counter() - started) * 1000, 2)},
            "warnings": [] if len(dimensions) == 1 else ["Embedding dimensions differ between inputs."],
        }

    def rerank(self, request: Any) -> dict[str, Any]:
        """Score every (query, document) pair with a registered reranker."""
        candidates, rejected = self.plan("reranking", model_hint=request.routing.model_hint)
        self._require_candidates(candidates, rejected, "reranking")
        candidate = candidates[0]
        method = getattr(candidate.adapter, "rerank", None)
        if method is None or not getattr(candidate.adapter, "supports_rerank", False):
            raise RouterError("UNSUPPORTED_OPERATION", 501, "The selected runtime cannot rerank.")
        self._evict_other_runtimes(candidate.entry.runtime)
        started = time.perf_counter()
        try:
            results = method(
                candidate.entry.runtime_ref or candidate.entry.name,
                request.query,
                list(request.documents),
                timeout=max(1.0, float(self.registry.limit("normal_deadline_ms", 180_000)) / 1000.0),
                top_n=request.top_n,
            )
        except AdapterError as exc:
            status = {"TIMEOUT": 504, "UNSUPPORTED_OPERATION": 501}.get(exc.code, 502)
            raise RouterError(exc.code, status, exc.detail) from exc
        total_ms = round((time.perf_counter() - started) * 1000, 2)
        self.log.record(
            request_id=request.request_id,
            capability="reranking",
            model_id=candidate.entry.id,
            runtime=candidate.entry.runtime,
            model_digest=None,
            status="ok",
            error_code=None,
            prompt_text=request.query,
            output_text="",
            prompt_tokens=None,
            completion_tokens=None,
            queue_ms=0.0,
            load_ms=None,
            first_token_ms=None,
            total_ms=total_ms,
            fallback_used=False,
            is_mock=False,
            priority="normal",
        )
        return {
            "request_id": request.request_id,
            "status": "ok",
            "model": {
                "id": candidate.entry.id,
                "name": candidate.entry.name,
                "runtime": candidate.entry.runtime,
            },
            "results": results,
            "usage": {"query": 1, "documents": len(request.documents)},
            "timing": {"total_ms": total_ms},
        }

    def ocr(self, request: Any) -> dict[str, Any]:
        """Run local OCR or document-structure extraction on one image."""
        candidates, rejected = self.plan("ocr", model_hint=request.routing.model_hint)
        self._require_candidates(candidates, rejected, "ocr")
        candidate = candidates[0]
        method = getattr(candidate.adapter, "ocr", None)
        if method is None or not getattr(candidate.adapter, "supports_ocr", False):
            raise RouterError("UNSUPPORTED_OPERATION", 501, "The selected runtime cannot run OCR.")
        self._evict_other_runtimes(candidate.entry.runtime)
        started = time.perf_counter()
        try:
            result = method(
                candidate.entry.runtime_ref or candidate.entry.name,
                request.image_base64,
                filename=request.filename,
                mode=request.mode,
                lang=request.lang,
                timeout=max(1.0, float(self.registry.limit("normal_deadline_ms", 180_000)) / 1000.0),
            )
        except AdapterError as exc:
            status = {"TIMEOUT": 504, "UNSUPPORTED_OPERATION": 501}.get(exc.code, 502)
            raise RouterError(exc.code, status, exc.detail) from exc
        total_ms = round((time.perf_counter() - started) * 1000, 2)
        self.log.record(
            request_id=request.request_id,
            capability="ocr",
            model_id=candidate.entry.id,
            runtime=candidate.entry.runtime,
            model_digest=None,
            status="ok",
            error_code=None,
            prompt_text=request.filename,
            output_text="",
            prompt_tokens=None,
            completion_tokens=None,
            queue_ms=0.0,
            load_ms=None,
            first_token_ms=None,
            total_ms=total_ms,
            fallback_used=False,
            is_mock=False,
            priority="normal",
        )
        return {
            "request_id": request.request_id,
            "status": "ok",
            "model": {
                "id": candidate.entry.id,
                "name": candidate.entry.name,
                "runtime": candidate.entry.runtime,
            },
            "result": result,
            "timing": {"total_ms": total_ms},
        }

    def metrics(self) -> dict[str, Any]:
        return {**self.log.summary(), "scheduler": self.scheduler.snapshot()}

    def reload(self) -> None:
        self.registry.load()
        self._cache.clear()
        self._health.clear()

    def unload(self, model_id: str) -> bool:
        entry = self.registry.get(model_id)
        if entry is None:
            raise KeyError(model_id)
        adapter = self.adapters.get(entry.runtime)
        if adapter is None or not getattr(adapter, "supports_unload", False):
            return False
        return adapter.unload(entry.runtime_ref or entry.name)


def _scheduler_code(exc: Exception) -> str:
    if isinstance(exc, QueueFull):
        return "QUEUE_FULL"
    if isinstance(exc, DeadlineExceeded):
        return "TIMEOUT"
    return "CANCELLED"
