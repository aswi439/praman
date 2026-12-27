"""Transformers adapter: an in-process runtime for local model directories.

This exists so a model that is already on disk (for example the local vision-language
model) can be served through the router without a second runtime. Weights are loaded
with ``local_files_only=True``: the adapter never reaches a model hub, so it cannot
silently download anything.

Text generation uses the model's chat template. Embeddings use mean pooling over the
last hidden state. Only one model stays loaded at a time; a second load unloads the
first, which keeps memory predictable on an 8 GB GPU.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from .base import AdapterError, Generation, Message


class TransformersAdapter:
    name = "transformers"
    supports_generate = True
    supports_stream = True
    supports_embed = True
    supports_rerank = True
    supports_unload = True

    def __init__(self, *, device: str = "auto", models_root: Path | None = None) -> None:
        self.device = device
        self.models_root = models_root
        self._lock = threading.Lock()
        self._loaded: dict[str, Any] = {}
        self._loaded_name: str | None = None
        self._health_cache: tuple[bool, str] | None = None

    def _torch(self):
        try:
            import torch  # noqa: F401
        except Exception as exc:  # noqa: BLE001 - absence is the reported reason
            raise AdapterError("RUNTIME_UNAVAILABLE", "PyTorch is not installed.") from exc
        return torch

    def _resolve_device(self) -> str:
        try:
            import torch

            if self.device == "cuda" and torch.cuda.is_available():
                return "cuda"
            if self.device == "auto":
                return "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:  # noqa: BLE001
            return "cpu"
        return "cpu"

    def health(self) -> dict[str, Any]:
        if self._health_cache is None:
            try:
                import transformers  # noqa: F401
            except Exception as exc:  # noqa: BLE001
                return {
                    "status": "unavailable",
                    "detail": f"Transformers is not installed ({type(exc).__name__}).",
                    "installed": [],
                }
            self._health_cache = (True, self._resolve_device())
        _, device_name = self._health_cache
        return {
            "status": "ok",
            "detail": f"In-process Transformers runtime ready on {device_name}.",
            "installed": [self._loaded_name] if self._loaded_name else [],
        }

    def installed(self) -> list[str]:
        return [self._loaded_name] if self._loaded_name else []

    def loaded(self) -> list[str]:
        """Names the adapter currently holds in memory (one model at a time)."""
        return [self._loaded_name] if self._loaded_name else []

    def describe(self, model_name: str) -> dict[str, Any]:
        path = self._path(model_name)
        if not (path / "config.json").is_file():
            raise AdapterError("MODEL_NOT_INSTALLED", f"No local model directory at {path.name}.")
        import json

        config = json.loads((path / "config.json").read_text(encoding="utf-8"))
        return {
            "digest": None,
            "family": config.get("model_type"),
            "quantization": "local files",
            "context_window": config.get("max_position_embeddings"),
            "licence": None,
            "capabilities": [],
        }

    def _path(self, model_name: str) -> Path:
        root = self.models_root or Path.cwd() / "models"
        candidate = (root / model_name).resolve()
        if root.resolve() not in candidate.parents and candidate != root.resolve():
            raise AdapterError("MODEL_NOT_INSTALLED", "Model path escapes the models directory.")
        return candidate

    def _load(self, model_name: str, *, embeddings: bool = False, rerank: bool = False) -> tuple[Any, Any]:
        self._torch()
        from transformers import (
            AutoModel,
            AutoModelForCausalLM,
            AutoModelForSequenceClassification,
            AutoTokenizer,
        )

        with self._lock:
            key = f"{model_name}:{'rerank' if rerank else ('embed' if embeddings else 'gen')}"
            if key in self._loaded:
                return self._loaded[key]
            if self._loaded_name and self._loaded_name != model_name:
                self._loaded.clear()
                self._loaded_name = None
            path = self._path(model_name)
            if not path.is_dir():
                raise AdapterError("MODEL_NOT_INSTALLED", f"No local model directory at {path.name}.")
            device = self._resolve_device()
            load_started = time.perf_counter()
            try:
                tokenizer = AutoTokenizer.from_pretrained(str(path), local_files_only=True)
                dtype = None
                if device == "cuda":
                    import torch

                    dtype = torch.float16
                loader = AutoModelForSequenceClassification if rerank else (AutoModel if embeddings else AutoModelForCausalLM)
                model = loader.from_pretrained(str(path), local_files_only=True, dtype=dtype).eval()
                model.to(device)
            except (OSError, ValueError) as exc:
                raise AdapterError("MODEL_LOAD_FAILED", f"Local model could not be loaded: {type(exc).__name__}.") from exc
            self._loaded[key] = (model, tokenizer)
            self._loaded_name = model_name
            self._loaded["load_ms"] = int((time.perf_counter() - load_started) * 1000)
            return self._loaded[key]

    def _prompt(self, tokenizer: Any, messages: list[Message]) -> str:
        payload = [message.to_dict() for message in messages]
        if getattr(tokenizer, "chat_template", None):
            return tokenizer.apply_chat_template(payload, tokenize=False, add_generation_prompt=True)
        return "\n".join(f"{message.role}: {message.content}" for message in messages) + "\nassistant:"

    def generate(
        self,
        model: str,
        messages: list[Message],
        *,
        max_tokens: int,
        temperature: float,
        seed: int | None,
        context_tokens: int,
        response_format: dict[str, Any] | None,
        timeout: float,
        cancel: Callable[[], bool] | None = None,
    ) -> Generation:
        torch = self._torch()
        model_obj, tokenizer = self._load(model)
        prompt = self._prompt(tokenizer, messages)
        encoded = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=context_tokens)
        encoded = {key: value.to(self._resolve_device()) for key, value in encoded.items()}
        if seed is not None:
            torch.manual_seed(seed)
        kwargs: dict[str, Any] = {
            "max_new_tokens": max_tokens,
            "do_sample": temperature > 0,
            "temperature": max(temperature, 0.01),
            "pad_token_id": tokenizer.pad_token_id or tokenizer.eos_token_id,
        }
        started = time.perf_counter()
        try:
            with torch.inference_mode():
                output = model_obj.generate(**encoded, **kwargs)
        except Exception as exc:  # noqa: BLE001 - a runtime fault must be reported, not hidden
            raise AdapterError("RUNTIME_ERROR", f"Generation failed: {type(exc).__name__}.", retryable=True) from exc
        generated = output[0][encoded["input_ids"].shape[-1] :]
        content = tokenizer.decode(generated, skip_special_tokens=True).strip()
        return Generation(
            content=content,
            prompt_tokens=int(encoded["input_ids"].shape[-1]),
            completion_tokens=int(generated.shape[-1]),
            finish_reason="stop",
            extra={"duration_ms": int((time.perf_counter() - started) * 1000)},
        )

    def stream(
        self,
        model: str,
        messages: list[Message],
        *,
        max_tokens: int,
        temperature: float,
        seed: int | None,
        context_tokens: int,
        timeout: float,
        cancel: Callable[[], bool] | None = None,
    ) -> Iterator[dict[str, Any]]:
        from transformers import TextIteratorStreamer

        self._torch()
        model_obj, tokenizer = self._load(model)
        prompt = self._prompt(tokenizer, messages)
        encoded = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=context_tokens)
        encoded = {key: value.to(self._resolve_device()) for key, value in encoded.items()}
        streamer = TextIteratorStreamer(tokenizer, skip_prompt=True, skip_special_tokens=True)
        kwargs: dict[str, Any] = {
            **encoded,
            "max_new_tokens": max_tokens,
            "do_sample": temperature > 0,
            "temperature": max(temperature, 0.01),
            "streamer": streamer,
            "pad_token_id": tokenizer.pad_token_id or tokenizer.eos_token_id,
        }
        thread = threading.Thread(target=model_obj.generate, kwargs=kwargs, daemon=True)
        thread.start()
        pieces = 0
        try:
            for chunk in streamer:
                if cancel is not None and cancel():
                    raise AdapterError("CANCELLED", "The request was cancelled.")
                if chunk:
                    pieces += 1
                    yield {"delta": chunk}
        finally:
            thread.join(timeout=1.0)
        yield {"usage": {"completion_tokens": pieces}}

    def rerank(
        self,
        model: str,
        query: str,
        documents: list[str],
        *,
        timeout: float,
        top_n: int | None = None,
    ) -> list[dict[str, Any]]:
        """Cross-encoder relevance scores for (query, document) pairs.

        BGE-style rerankers emit one logit per pair; the score is the sigmoid of that
        logit. Documents are trimmed so a long chunk cannot exceed the 512-token window.
        """
        import math

        torch = self._torch()
        if not documents:
            return []
        model_obj, tokenizer = self._load(model, rerank=True)
        device = self._resolve_device()
        pairs = [(query[:2000], document[:4000]) for document in documents]
        logits: list[float] = []
        batch_size = 8
        with torch.inference_mode():
            for start in range(0, len(pairs), batch_size):
                batch = pairs[start : start + batch_size]
                encoded = tokenizer(
                    [item[0] for item in batch],
                    [item[1] for item in batch],
                    padding=True,
                    truncation=True,
                    max_length=512,
                    return_tensors="pt",
                )
                encoded = {key: value.to(device) for key, value in encoded.items()}
                values = model_obj(**encoded).logits.view(-1).float().cpu().tolist()
                logits.extend(float(value) for value in values)
        results = [
            {
                "index": index,
                "logit": round(logit, 4),
                "score": round(1.0 / (1.0 + math.exp(-logit)), 6),
            }
            for index, logit in enumerate(logits)
        ]
        results.sort(key=lambda item: (-item["score"], item["index"]))
        if top_n:
            results = results[:top_n]
        return results

    def embed(self, model: str, texts: list[str], *, timeout: float) -> list[list[float]]:
        torch = self._torch()
        model_obj, tokenizer = self._load(model, embeddings=True)
        vectors: list[list[float]] = []
        with torch.inference_mode():
            for text in texts:
                encoded = tokenizer(text, return_tensors="pt", truncation=True, max_length=8192)
                encoded = {key: value.to(self._resolve_device()) for key, value in encoded.items()}
                output = model_obj(**encoded)
                hidden = output.last_hidden_state.mean(dim=1)[0]
                vectors.append([float(value) for value in hidden.tolist()])
        return vectors

    def unload(self, model_name: str) -> bool:
        with self._lock:
            if self._loaded_name != model_name:
                return False
            self._loaded.clear()
            self._loaded_name = None
        try:
            import gc

            import torch

            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001 - unloading is best effort
            pass
        return True
