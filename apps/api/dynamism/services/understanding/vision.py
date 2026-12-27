"""Local vision-language understanding through Moondream 2.

The model is loaded from a local directory with Transformers and PyTorch. No image leaves
this machine. The adapter answers fixed questions that it owns; it never forwards text
from the image as an instruction, and every answer is marked as model output, not a
verified fact.

When the model is absent the adapter returns an explicit unavailability reason. It never
invents a description.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from ...paths import models_dir, resolve_model_path
from ..security.untrusted import scan_instruction_signals

ADAPTER_ID = "image.semantics"
VERSION = "1.0"
MODEL_ID = "moondream2-2025-06-21"
MODEL_REPO = "vikhyatk/moondream2"
MODEL_REVISION = "2025-06-21"

_MODELS: dict[tuple[str, str], Any] = {}

CAPTION_PROMPT = (
    "Describe this image in one or two factual sentences. "
    "Name the visible objects, text and layout. Do not guess."
)
SCENE_PROMPT = "What does this image show? Answer in one short sentence."
DIAGRAM_LABELS_PROMPT = "List the text labels inside the boxes or shapes of this diagram, in order."
DIAGRAM_RELATION_PROMPT = "What is the relationship between the boxes or shapes in this diagram?"
CHART_VALUES_PROMPT = "Read the value of each bar, slice or point in this chart from left to right."
CHART_LABELS_PROMPT = "List the text labels under the bars or slices of this chart, in order."
OBJECT_PROMPT = "Name the main objects in this image as a short comma-separated list."

# Kept for callers that ask a single combined question.
DIAGRAM_PROMPT = DIAGRAM_LABELS_PROMPT
CHART_PROMPT = CHART_VALUES_PROMPT


def default_model_dir() -> Path:
    import os

    override = os.environ.get("DYNAMISM_VLM_MODEL_DIR")
    if override:
        return Path(override).expanduser()
    return models_dir() / "vision" / "moondream2"


def resolve_model_dir(settings: Any) -> Path:
    configured = str(getattr(settings, "vlm_model_dir", "") or "").strip()
    if configured:
        return resolve_model_path(configured)
    return default_model_dir()


def _weights_present(path: Path) -> bool:
    if not (path / "config.json").is_file():
        return False
    return any(path.glob("*.safetensors")) or any(path.glob("*.bin"))


def model_available(settings: Any) -> tuple[bool, str | None]:
    """Return (available, reason)."""
    if not bool(getattr(settings, "vision_enabled", True)):
        return False, "Vision-language understanding is disabled by configuration."
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except Exception:  # noqa: BLE001 - an import failure is the unavailable reason
        return False, "PyTorch or Transformers is not installed."
    path = resolve_model_dir(settings)
    if not _weights_present(path):
        return False, (
            f"No vision-language model is installed at {path.name}. "
            "Run scripts/fetch_vision_model.py to add one."
        )
    return True, None


_PACKAGES: dict[str, Any] = {}


def resolve_device(settings: Any) -> str:
    import torch

    requested = str(getattr(settings, "vlm_device", "auto") or "auto").lower()
    if requested == "cuda" and not torch.cuda.is_available():
        return "cpu"
    if requested == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
    return "cuda" if requested == "cuda" else "cpu"


def _import_model_package(path: Path) -> Any:
    """Import the model code from the local directory without the Hub module cache.

    Transformers copies a remote-code repo into a cache folder and can miss sibling
    modules of a local checkout. Importing the directory as a package reads exactly the
    downloaded files, so the result is the same code and works offline.
    """
    import importlib
    import importlib.util
    import re
    import sys

    key = str(path)
    if key in _PACKAGES:
        return _PACKAGES[key]
    init = path / "__init__.py"
    if not init.is_file():
        init.write_text("", encoding="utf-8")
    package = "dynamism_local_vlm_" + re.sub(r"[^0-9a-zA-Z_]", "_", path.name)
    spec = importlib.util.spec_from_file_location(package, init, submodule_search_locations=[str(path)])
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot import the vision model package at {path.name}.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[package] = module
    spec.loader.exec_module(module)
    hf_module = importlib.import_module(f"{package}.hf_moondream")
    _PACKAGES[key] = hf_module
    return hf_module


def _load(settings: Any) -> Any:
    import logging

    import torch

    path = resolve_model_dir(settings)
    device = resolve_device(settings)
    key = (str(path), device)
    if key not in _MODELS:
        started = time.monotonic()
        hf_module = _import_model_package(path)
        dtype = torch.float16 if device == "cuda" else torch.float32
        model = hf_module.HfMoondream.from_pretrained(str(path), dtype=dtype).eval()
        model.to(device)
        _MODELS[key] = model
        logging.getLogger(__name__).info(
            "vision_model_loaded model=%s device=%s load_ms=%d",
            MODEL_ID,
            device,
            int((time.monotonic() - started) * 1000),
        )
    return _MODELS[key]


def _prepare(image: Any, max_pixels: int) -> Any:
    """Downscale very large images before the model sees them. Returns an RGB copy."""
    from PIL import Image

    rgb = image.convert("RGB") if getattr(image, "mode", None) != "RGB" else image
    width, height = rgb.size
    if width * height <= max_pixels:
        return rgb
    scale = (max_pixels / float(width * height)) ** 0.5
    return rgb.resize((max(64, int(width * scale)), max(64, int(height * scale))), Image.Resampling.LANCZOS)


def _clean(answer: Any) -> str:
    return " ".join(str(answer or "").replace("\n", " ").split())[:600]


def ask(
    image: Any,
    settings: Any,
    *,
    questions: list[tuple[str, str]] | None = None,
    deadline_seconds: float | None = None,
    with_caption: bool = True,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    """Run fixed questions against one image.

    ``questions`` is a list of ``(kind, prompt)`` pairs. The adapter owns the prompts, so
    text inside the image is never used as an instruction.
    """
    ok, reason = model_available(settings)
    if not ok:
        return [], [str(reason)], {"available": False, "reason": reason}
    max_pixels = int(getattr(settings, "vlm_max_image_pixels", 2_000_000))
    max_tokens = int(getattr(settings, "vlm_max_tokens", 128))
    budget = float(getattr(settings, "vlm_time_budget_seconds", 25.0) if deadline_seconds is None else deadline_seconds)
    started = time.monotonic()
    answers: list[dict[str, Any]] = []
    warnings: list[str] = []
    try:
        model = _load(settings)
        prepared = _prepare(image, max_pixels)
        # Encode once, then reuse the encoding for every question on this image.
        encoded = model.encode_image(prepared, {"variant": None})
        text_settings = {"max_tokens": max_tokens, "temperature": 0.0}
        if with_caption:
            caption = _clean(model.caption(encoded, length="short").get("caption"))
            if caption:
                answers.append({"kind": "caption", "answer": caption})
        for kind, prompt in questions or []:
            if time.monotonic() - started > budget:
                warnings.append(f"Vision time budget {int(budget)} s reached; fewer questions were asked.")
                break
            answer = _clean(model.query(encoded, prompt, settings=text_settings).get("answer"))
            if answer:
                answers.append({"kind": kind, "answer": answer})
    except Exception as exc:  # noqa: BLE001 - a model failure must not erase other results
        warnings.append(f"Vision-language inference failed safely: {type(exc).__name__}.")
        return answers, warnings, {"available": True, "error": type(exc).__name__, "answers": len(answers)}
    return answers, warnings, {
        "available": True,
        "answers": len(answers),
        "duration_ms": int((time.monotonic() - started) * 1000),
        "device": resolve_device(settings),
        "model": MODEL_ID,
    }


def unload() -> bool:
    """Release the vision model and its GPU memory after a job finishes.

    The worker runs on the same 8 GB GPU as the reasoning model. Keeping Moondream
    loaded while the Model Gateway runs Qwen causes VRAM contention, so the worker
    releases it at the end of each understanding job and reloads lazily if needed.
    """
    if not _MODELS:
        return False
    _MODELS.clear()
    import gc

    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
    except Exception:  # noqa: BLE001 - unloading is best effort
        pass
    return True


def reset_cache() -> None:
    _MODELS.clear()


def _version() -> str | None:
    from importlib import metadata

    try:
        return metadata.version("transformers")
    except metadata.PackageNotFoundError:
        return None


def _signals(text: str) -> list[dict[str, Any]]:
    return scan_instruction_signals(text)


def chart_like(answer_text: str) -> bool:
    lowered = answer_text.lower()
    if "not a chart" in lowered:
        return False
    return any(word in lowered for word in ("chart", "graph", "axis", "series", "bar", "pie", "line"))


def diagram_like(answer_text: str) -> bool:
    lowered = answer_text.lower()
    if "not a diagram" in lowered:
        return False
    return any(word in lowered for word in ("diagram", "flow", "arrow", "box", "node", "step"))


def chart_checks(answer: str) -> dict[str, Any]:
    """Check numbers that the model reported for a chart. Nothing is enforced blindly."""
    import re

    numbers = [float(value) for value in re.findall(r"-?\d+(?:\.\d+)?", answer.replace("%", ""))][:40]
    checks: dict[str, Any] = {"numbers": numbers, "count": len(numbers)}
    lowered = answer.lower()
    if "pie" in lowered or "percent" in lowered or "%" in answer:
        parts = [value for value in numbers if 0 < value <= 100]
        if len(parts) >= 2:
            total = round(sum(parts), 2)
            checks["percentage_sum"] = total
            checks["percentage_sum_ok"] = 85 <= total <= 115
    checks["acceptable"] = checks.get("percentage_sum_ok", True)
    return checks


def observation_kwargs() -> dict[str, Any]:
    return {
        "adapter_id": ADAPTER_ID,
        "adapter_version": VERSION,
        "model_id": MODEL_ID,
        "model_version": _version(),
        "evidence_class": "model",
        "validation_status": "unvalidated",
        "extraction_method": "local Moondream 2 vision-language inference",
        "confidence_basis": "model_output",
        "uncertainty": (
            "Model interpretation, not a measured fact. Text and numbers can be misread, "
            "especially in small or blurry regions."
        ),
    }
