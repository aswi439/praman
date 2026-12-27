"""Download the local speaker diarization models once, on purpose.

The application never downloads model weights by itself. Run this script when you want
speaker diarization:

    .venv/Scripts/python.exe scripts/fetch_diarization_models.py

The files land in ``models/diarization``. Set ``DYNAMISM_DIARIZATION_DIR`` to use another
directory.

Models and licences:

* ``sherpa-onnx-pyannote-segmentation-3-0`` — converted from ``pyannote/segmentation-3.0``
  (MIT). Speaker change segmentation.
* ``3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx`` — 3D-Speaker CAM++ English
  speaker-embedding model (Apache-2.0).

Runtime: sherpa-onnx (Apache-2.0) on ONNX Runtime. All inference is local and on CPU.
"""

from __future__ import annotations

import argparse
import os
import sys
import tarfile
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
SEGMENTATION = f"{BASE}/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2"
EMBEDDING = f"{BASE}/speaker-recongition-models/3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx"
SEGMENTATION_DIR_NAME = "sherpa-onnx-pyannote-segmentation-3-0"


def _default_models_dir() -> Path:
    override = os.environ.get("DYNAMISM_MODELS_DIR", "").strip()
    if override:
        path = Path(override).expanduser()
        return path.resolve() if path.is_absolute() else (REPO_ROOT / path).resolve()
    return REPO_ROOT / "models"


def _download(url: str, target: Path) -> None:
    print(f"Downloading {url} ...")
    part = target.with_suffix(target.suffix + ".part")
    with urllib.request.urlopen(url, timeout=120) as response, part.open("wb") as handle:  # noqa: S310
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            handle.write(chunk)
    part.replace(target)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download local speaker diarization models")
    parser.add_argument("--output", default=None, help="Target directory (default: <models_dir>/diarization)")
    args = parser.parse_args(argv)

    env_dir = os.environ.get("DYNAMISM_DIARIZATION_DIR", "").strip()
    if args.output:
        target = Path(args.output).expanduser()
    elif env_dir:
        candidate = Path(env_dir).expanduser()
        target = candidate if candidate.is_absolute() else (REPO_ROOT / candidate)
    else:
        target = _default_models_dir() / "diarization"
    target.mkdir(parents=True, exist_ok=True)

    segment_dir = target / SEGMENTATION_DIR_NAME
    if (segment_dir / "model.onnx").is_file():
        print(f"Segmentation model already present in {segment_dir}.")
    else:
        archive = target / "segmentation.tar.bz2"
        try:
            _download(SEGMENTATION, archive)
        except OSError as exc:
            print(f"Download failed: {exc}", file=sys.stderr)
            return 1
        with tarfile.open(archive, "r:bz2") as handle:
            handle.extractall(target, filter="data")
        archive.unlink(missing_ok=True)

    embedding = target / "3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx"
    if embedding.is_file():
        print(f"Embedding model already present at {embedding}.")
    else:
        try:
            _download(EMBEDDING, embedding)
        except OSError as exc:
            print(f"Download failed: {exc}", file=sys.stderr)
            return 1

    print("Done. The understanding engine will report diarization as available on the next probe.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
