"""Download the local vision-language model once, on purpose.

The application never downloads model weights by itself. Run this script when you want
local image, diagram and chart interpretation:

    .venv/Scripts/python.exe scripts/fetch_vision_model.py

The files land in ``models/vision/moondream2``. Set ``DYNAMISM_VLM_MODEL_DIR`` to use
another directory.

Model: Moondream 2 (vikhyatk/moondream2), revision 2025-06-21. Licence: Apache-2.0.
Runtime: PyTorch (BSD-3-Clause) and Hugging Face Transformers (Apache-2.0). The model runs
on this machine only. No image or question is sent to a vendor.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPO = "vikhyatk/moondream2"
DEFAULT_REVISION = "2025-06-21"


def _default_models_dir() -> Path:
    override = os.environ.get("DYNAMISM_MODELS_DIR", "").strip()
    if override:
        path = Path(override).expanduser()
        return path.resolve() if path.is_absolute() else (REPO_ROOT / path).resolve()
    return REPO_ROOT / "models"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download the local Moondream 2 vision-language model")
    parser.add_argument("--repo", default=DEFAULT_REPO, help="Hugging Face repository id")
    parser.add_argument("--revision", default=DEFAULT_REVISION, help="Pinned revision tag")
    parser.add_argument("--output", default=None, help="Target directory (default: <models_dir>/vision/moondream2)")
    args = parser.parse_args(argv)

    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        print("huggingface_hub is not installed. Install the media requirements first:", file=sys.stderr)
        print("  .venv/Scripts/python.exe -m pip install -r apps/api/requirements-media.txt", file=sys.stderr)
        return 1

    env_dir = os.environ.get("DYNAMISM_VLM_MODEL_DIR", "").strip()
    if args.output:
        target = Path(args.output).expanduser()
    elif env_dir:
        candidate = Path(env_dir).expanduser()
        target = candidate if candidate.is_absolute() else (REPO_ROOT / candidate)
    else:
        target = _default_models_dir() / "vision" / "moondream2"
    target.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {args.repo}@{args.revision} into {target} ...")
    snapshot_download(
        repo_id=args.repo,
        revision=args.revision,
        local_dir=str(target),
        allow_patterns=[
            "*.json",
            "*.py",
            "*.safetensors",
            "*.txt",
            "*.model",
        ],
        ignore_patterns=["*.ckpt", "*.pth", "*.bin"],
    )
    print("Done. The understanding engine will report visual semantics as available on the next probe.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
