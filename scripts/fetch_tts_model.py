"""Download the local text-to-speech models once, on purpose.

The application never downloads model weights by itself. Run this when you want local
audio output:

    .venv/Scripts/python.exe scripts/fetch_tts_model.py            # English (Kokoro)
    .venv/Scripts/python.exe scripts/fetch_tts_model.py --indian   # Hindi + Tamil

English uses Kokoro-82M (Apache-2.0) through sherpa-onnx. Hindi and Tamil use Indic
Tiny TTS (CC-BY-4.0 weights, MIT code, ONNX Runtime only) with a female and a male voice.
Nothing is sent to a vendor after download. Everything runs on this machine.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
KOKORO_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"
    "kokoro-int8-multi-lang-v1_0.tar.bz2"
)
INDIAN_MODELS = {
    "hi": "sulabhkatiyar/indic-tiny-tts-hindi",
    "ta": "sulabhkatiyar/indic-tiny-tts-tamil",
}
SKIP_PATTERNS = ["*.safetensors", "samples/*", "assets/*", ".gitattributes"]


def _models_dir() -> Path:
    override = os.environ.get("DYNAMISM_MODELS_DIR", "").strip()
    if override:
        path = Path(override).expanduser()
        return path.resolve() if path.is_absolute() else (REPO_ROOT / path).resolve()
    return REPO_ROOT / "models"


def _kokoro_dir() -> Path:
    tts_root = _models_dir() / "tts"
    for name in ("kokoro", "kokoro-int8-multi-lang-v1_0", "kokoro-int8-multi-lang-v1_1"):
        candidate = tts_root / name
        if (candidate / "model.int8.onnx").is_file():
            return candidate
    return tts_root / "kokoro"


def fetch_kokoro(*, keep_archive: bool = False) -> int:
    kokoro_dir = _kokoro_dir()
    if (kokoro_dir / "model.int8.onnx").is_file():
        print(f"Kokoro already installed at {kokoro_dir}")
        return 0
    kokoro_dir.parent.mkdir(parents=True, exist_ok=True)
    archive = kokoro_dir.parent / "kokoro-int8-multi-lang-v1_0.tar.bz2"
    if not archive.is_file():
        print(f"Downloading Kokoro from {KOKORO_URL} ...")
        part = archive.with_suffix(archive.suffix + ".part")
        with urllib.request.urlopen(KOKORO_URL) as response, part.open("wb") as target:  # noqa: S310
            shutil.copyfileobj(response, target)
        part.replace(archive)
    print("Extracting ...")
    with tarfile.open(archive, "r:bz2") as tar:
        tar.extractall(kokoro_dir.parent, filter="data")
    extracted = kokoro_dir.parent / "kokoro-int8-multi-lang-v1_0"
    if extracted.is_dir():
        if kokoro_dir.exists():
            shutil.rmtree(kokoro_dir)
        extracted.rename(kokoro_dir)
    if not keep_archive:
        archive.unlink(missing_ok=True)
    print(f"Done. Kokoro is at {kokoro_dir}")
    return 0


def fetch_indian(languages: list[str]) -> int:
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        print("huggingface_hub is not installed. Run: pip install huggingface_hub", file=sys.stderr)
        return 1
    tts_root = _models_dir() / "tts"
    for code in languages:
        repo = INDIAN_MODELS[code]
        target = tts_root / f"indic-tiny-{code}"
        if (target / "onnx" / "text_encoder.onnx").is_file() and (target / "indic_tiny_tts").is_dir():
            print(f"Indic Tiny TTS ({code}) already installed at {target}")
            continue
        target.mkdir(parents=True, exist_ok=True)
        print(f"Downloading {repo} into {target} ...")
        snapshot_download(repo_id=repo, local_dir=str(target), ignore_patterns=SKIP_PATTERNS)
        print(f"Done. {code} is at {target}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download local text-to-speech models")
    parser.add_argument("--indian", action="store_true", help="Also fetch Hindi and Tamil (Indic Tiny TTS)")
    parser.add_argument("--only-indian", action="store_true", help="Fetch only Hindi and Tamil")
    parser.add_argument("--keep-archive", action="store_true", help="Keep the downloaded .tar.bz2 archive")
    args = parser.parse_args(argv)
    status = 0
    if not args.only_indian:
        status = fetch_kokoro(keep_archive=args.keep_archive)
    if args.indian or args.only_indian:
        status = status or fetch_indian(["hi", "ta"])
    if not args.indian and not args.only_indian:
        print("Add --indian to fetch the Hindi and Tamil voices too.")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
