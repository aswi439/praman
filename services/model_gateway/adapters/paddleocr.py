"""PaddleOCR adapter: the router's gateway to the isolated PaddleOCR environment.

PaddleOCR 3.8 needs PaddlePaddle, whose dependency tree conflicts with the API
environment. It therefore lives in ``.venv-paddle`` and runs through a worker script
(``scripts/paddle_ocr_worker.py``). This adapter starts that worker per request and
never contacts a network service: the worker resolves model files from the local
PaddleX cache under ``models/paddleocr``.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from .base import AdapterError

DEFAULT_REF = "paddleocr-ppocrv5"


def _repo_root() -> Path:
    override = os.environ.get("DYNAMISM_REPO_ROOT")
    if override:
        return Path(override).resolve()
    here = Path(__file__).resolve()
    for parent in [here, *here.parents]:
        if (parent / "models" / "registry.yaml").exists():
            return parent
    return here.parents[3]


class PaddleOCRAdapter:
    name = "paddleocr"
    supports_generate = False
    supports_stream = False
    supports_embed = False
    supports_rerank = False
    supports_ocr = True
    supports_unload = False

    def __init__(
        self,
        *,
        python: Path | None = None,
        worker: Path | None = None,
        cache_home: Path | None = None,
        health_ttl: float = 1800.0,
    ) -> None:
        root = _repo_root()
        env_python = os.environ.get("DYNAMISM_PADDLE_PYTHON")
        if python is None:
            if env_python:
                python = Path(env_python)
            elif sys.platform.startswith("win"):
                python = root / ".venv-paddle" / "Scripts" / "python.exe"
            else:
                python = root / ".venv-paddle" / "bin" / "python"
        self.python = python
        self.worker = worker or root / "scripts" / "paddle_ocr_worker.py"
        if cache_home is None:
            models_override = os.environ.get("DYNAMISM_MODELS_DIR", "").strip()
            if models_override:
                base = Path(models_override).expanduser()
                if not base.is_absolute():
                    base = root / base
                self.cache_home = base.resolve() / "paddleocr"
            else:
                self.cache_home = root / "models" / "paddleocr"
        else:
            self.cache_home = cache_home
        self.health_ttl = health_ttl
        self._health_cache: tuple[float, dict[str, Any]] | None = None

    def _env(self) -> dict[str, str]:
        env = dict(os.environ)
        env["PADDLE_PDX_CACHE_HOME"] = str(self.cache_home)
        env.setdefault("PADDLE_PDX_MODEL_SOURCE", env.get("DYNAMISM_PADDLE_MODEL_SOURCE", "huggingface"))
        env.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
        return env

    def _available_locally(self) -> bool:
        return self.python.is_file() and self.worker.is_file()

    def health(self, *, force: bool = False) -> dict[str, Any]:
        now = time.monotonic()
        if not force and self._health_cache:
            cached_at, cached_payload = self._health_cache
            effective_ttl = self.health_ttl if cached_payload.get("status") == "ok" else min(self.health_ttl, 30.0)
            if (now - cached_at) < effective_ttl and (
                cached_payload.get("status") != "ok" or self._available_locally()
            ):
                return cached_payload
        if not self._available_locally():
            payload = {
                "status": "unavailable",
                "detail": "The isolated PaddleOCR environment (.venv-paddle) or worker script is missing.",
                "installed": [],
            }
        else:
            try:
                completed = subprocess.run(
                    [str(self.python), str(self.worker), "--health"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30,
                    env=self._env(),
                )
                body = json.loads((completed.stdout or "").strip().splitlines()[-1]) if completed.stdout.strip() else {}
                if completed.returncode == 0 and body.get("status") == "ok":
                    payload = {
                        "status": "ok",
                        "detail": f"PaddleOCR {body.get('versions', {}).get('paddleocr', '?')} ready on CPU.",
                        "installed": list(body.get("installed") or [DEFAULT_REF]),
                        "versions": body.get("versions"),
                        "cached_models": body.get("cached_models") or [],
                    }
                else:
                    payload = {
                        "status": "unavailable",
                        "detail": str(body.get("detail") or f"PaddleOCR health failed (exit {completed.returncode}).")[:300],
                        "installed": [],
                    }
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                payload = {
                    "status": "unavailable",
                    "detail": f"PaddleOCR worker could not start ({type(exc).__name__}).",
                    "installed": [],
                }
        self._health_cache = (now, payload)
        return payload

    def installed(self) -> list[str]:
        return list(self.health().get("installed") or [])

    def describe(self, model_name: str) -> dict[str, Any]:
        health = self.health()
        return {
            "digest": None,
            "family": "paddleocr",
            "quantization": "fp32",
            "context_window": None,
            "licence": "Apache-2.0",
            "capabilities": ["ocr"],
            "versions": health.get("versions"),
        }

    def ocr(
        self,
        model: str,
        image_base64: str,
        *,
        filename: str = "image.png",
        mode: str = "ocr",
        lang: str = "en",
        timeout: float = 180.0,
    ) -> dict[str, Any]:
        if not self._available_locally():
            raise AdapterError("RUNTIME_UNAVAILABLE", "The isolated PaddleOCR environment is not installed.")
        if not (self.cache_home / "official_models").is_dir():
            offline = os.environ.get("DYNAMISM_OFFLINE_MODE", "").strip().lower() in {"1", "true", "yes"}
            if offline:
                raise AdapterError(
                    "MODEL_NOT_INSTALLED",
                    f"PaddleOCR models are missing at {self.cache_home} and DYNAMISM_OFFLINE_MODE is enabled. "
                    "Provision models first with: python scripts/artifacts.py fetch --only paddleocr",
                )
            cached = False
        else:
            cached = True
        job = {
            "image_base64": image_base64,
            "filename": filename,
            "mode": mode if mode in {"ocr", "structure"} else "ocr",
            "lang": lang or "en",
            "cache_home": str(self.cache_home),
        }
        started = time.perf_counter()
        try:
            completed = subprocess.run(
                [str(self.python), str(self.worker)],
                input=json.dumps(job),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=self._env(),
            )
        except subprocess.TimeoutExpired as exc:
            raise AdapterError("TIMEOUT", f"PaddleOCR exceeded {int(timeout)} s.") from exc
        except OSError as exc:
            raise AdapterError("RUNTIME_UNAVAILABLE", f"PaddleOCR worker could not start ({type(exc).__name__}).") from exc
        stdout = (completed.stdout or "").strip()
        try:
            body = json.loads(stdout.splitlines()[-1]) if stdout else {}
        except ValueError as exc:
            raise AdapterError("RUNTIME_ERROR", "PaddleOCR worker returned unreadable output.") from exc
        if completed.returncode != 0 or "error" in body:
            detail = str(body.get("error") or (completed.stderr or "").strip()[-300:] or "PaddleOCR failed.")
            raise AdapterError("RUNTIME_ERROR", detail[:300], retryable=True)
        body["model_ref"] = model or DEFAULT_REF
        body["cache_present_before_request"] = cached
        body["worker_wall_ms"] = int((time.perf_counter() - started) * 1000)
        return body


__all__ = ["PaddleOCRAdapter", "DEFAULT_REF", "base64"]
