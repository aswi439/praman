"""Local speaker diarization through sherpa-onnx.

Segmentation comes from pyannote/segmentation-3.0 (MIT, converted to ONNX) and speaker
embeddings from 3D-Speaker CAM++ English (Apache-2.0). Both run on CPU through
sherpa-onnx. No audio leaves this machine and no speaker name is invented: turns carry
``speaker_1``, ``speaker_2`` and so on, which are cluster labels, not identities.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ...context import get_store
from ...paths import models_dir, resolve_model_path
from .types import SourceBundle

ADAPTER_ID = "audio.diarization"
VERSION = "1.0"
MODEL_ID = "pyannote-segmentation-3.0+3dspeaker-campplus-en"
SEGMENTATION_DIR = "sherpa-onnx-pyannote-segmentation-3-0"
SEGMENTATION_FILE = "model.onnx"
EMBEDDING_FILE = "3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx"

_SYSTEMS: dict[tuple[str, str, int, float], Any] = {}


def resolve_dir(settings: Any) -> Path:
    configured = str(getattr(settings, "diarization_dir", "") or "").strip()
    if configured:
        return resolve_model_path(configured)
    return models_dir() / "diarization"


def model_paths(settings: Any) -> tuple[Path, Path]:
    base = resolve_dir(settings)
    return base / SEGMENTATION_DIR / SEGMENTATION_FILE, base / EMBEDDING_FILE


def model_available(settings: Any) -> tuple[bool, str | None]:
    """Return (available, reason). A path without weights is not a model."""
    try:
        import sherpa_onnx  # noqa: F401
    except Exception:  # noqa: BLE001 - import failure is the unavailable reason
        return False, "sherpa-onnx is not installed."
    if not bool(getattr(settings, "diarization_enabled", True)):
        return False, "Speaker diarization is disabled by configuration."
    segmentation, embedding = model_paths(settings)
    if not segmentation.is_file() or not embedding.is_file():
        return False, (
            "No diarization model is installed. Run scripts/fetch_diarization_models.py to add one."
        )
    return True, None


def _load(settings: Any) -> Any:
    import sherpa_onnx

    segmentation, embedding = model_paths(settings)
    num_speakers = int(getattr(settings, "diarization_num_speakers", -1) or -1)
    threshold = float(getattr(settings, "diarization_cluster_threshold", 0.5) or 0.5)
    key = (str(segmentation), str(embedding), num_speakers, threshold)
    if key not in _SYSTEMS:
        config = sherpa_onnx.OfflineSpeakerDiarizationConfig(
            segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
                pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(
                    model=str(segmentation), window_shift_ratio=0.1
                ),
                num_threads=max(1, min(4, (getattr(settings, "worker_concurrency", 2) or 2) + 1)),
            ),
            embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(embedding), num_threads=2),
            clustering=sherpa_onnx.FastClusteringConfig(num_clusters=num_speakers, threshold=threshold),
            min_duration_on=0.3,
            min_duration_off=0.5,
        )
        if not config.validate():
            raise RuntimeError("Diarization configuration is invalid.")
        _SYSTEMS[key] = sherpa_onnx.OfflineSpeakerDiarization(config)
    return _SYSTEMS[key]


def reset_cache() -> None:
    _SYSTEMS.clear()


def _decode(path: Path, max_seconds: int) -> Any:
    """Decode any supported container to 16 kHz mono float32 through local ffmpeg (av)."""
    from faster_whisper.audio import decode_audio

    audio = decode_audio(str(path), sampling_rate=16_000)
    limit = int(max_seconds * 16_000)
    if audio.shape[0] > limit:
        audio = audio[:limit]
    return audio


def diarize(
    bundle: SourceBundle, settings: Any, *, max_seconds: int | None = None
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    """Return (turns, warnings, metadata). Each turn is a real model result."""
    ok, reason = model_available(settings)
    if not ok:
        return [], [str(reason)], {"available": False, "reason": reason}

    limit = int(max_seconds or getattr(settings, "diarization_max_seconds", 1800))
    path = get_store().blob_path(bundle.source.content_hash)
    warnings: list[str] = []
    try:
        audio = _decode(path, limit)
        if audio.size < 16_000 // 2:
            return [], ["Audio is too short for speaker diarization."], {"available": False, "reason": "too_short"}
        system = _load(settings)
        if int(system.sample_rate) != 16_000:
            warnings.append(f"Diarization model expects {system.sample_rate} Hz audio.")
        result = system.process(audio).sort_by_start_time()
    except Exception as exc:  # noqa: BLE001 - a model failure must not erase the transcript
        warnings.append(f"Speaker diarization failed safely: {type(exc).__name__}.")
        return [], warnings, {"available": True, "error": type(exc).__name__}

    turns: list[dict[str, Any]] = []
    for index, item in enumerate(result):
        if index >= 400:
            warnings.append("Speaker turn limit 400 reached.")
            break
        start_ms = int(round(float(item.start) * 1000))
        end_ms = int(round(float(item.end) * 1000))
        if end_ms <= start_ms:
            continue
        turns.append(
            {
                "speaker": f"speaker_{int(item.speaker) + 1}",
                "speaker_index": int(item.speaker),
                "start_ms": start_ms,
                "end_ms": end_ms,
                "duration_ms": end_ms - start_ms,
                "turn_index": len(turns),
            }
        )
    meta = {
        "available": True,
        "turns": len(turns),
        "speakers": len({turn["speaker"] for turn in turns}),
        "model": MODEL_ID,
        "max_seconds": limit,
    }
    if not turns:
        warnings.append("Diarization found no speaker turns.")
    return turns, warnings, meta


def speaker_for_span(turns: list[dict[str, Any]], start_ms: int, end_ms: int) -> tuple[str | None, float]:
    """Assign the speaker with the largest time overlap with a transcript segment."""
    best: str | None = None
    best_overlap = 0.0
    for turn in turns:
        overlap = min(end_ms, turn["end_ms"]) - max(start_ms, turn["start_ms"])
        if overlap > best_overlap:
            best_overlap = float(overlap)
            best = str(turn["speaker"])
    span = max(1, end_ms - start_ms)
    return best, round(best_overlap / span, 3)


def segment_transcript(turns: list[dict[str, Any]], segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group consecutive transcript segments that share a speaker into speaker turns."""
    grouped: list[dict[str, Any]] = []
    for segment in segments:
        speaker = segment.get("speaker")
        text = str(segment.get("text") or "").strip()
        if not text:
            continue
        if grouped and grouped[-1]["speaker"] == speaker and segment["start_ms"] - grouped[-1]["end_ms"] <= 2000:
            grouped[-1]["text"] = f"{grouped[-1]['text']} {text}".strip()
            grouped[-1]["end_ms"] = segment["end_ms"]
            grouped[-1]["segment_count"] += 1
            continue
        grouped.append(
            {
                "speaker": speaker,
                "start_ms": segment["start_ms"],
                "end_ms": segment["end_ms"],
                "text": text,
                "segment_count": 1,
            }
        )
    return grouped
