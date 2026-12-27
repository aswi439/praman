"""Local speech-to-text through faster-whisper, with local speaker diarization.

A Whisper model is loaded from a local directory. No audio leaves this machine. If the
runtime or the model is absent, the adapter says so and never invents transcript text.

Timestamps come from the model's own segment boundaries. They are ASR output, not
verified alignment, and every segment carries a confidence basis that says so.

Speaker labels come from local sherpa-onnx diarization. They are cluster labels
(``speaker_1``, ``speaker_2``), not identities, and the adapter never names a person.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from ...context import get_store
from ...paths import models_dir, resolve_model_path
from ..security.untrusted import scan_instruction_signals
from . import diarization
from .types import Observation, SourceBundle

ADAPTER_ID = "audio.asr"
VERSION = "1.1"
MODEL_ID = "faster-whisper-tiny.en"

_MODELS: dict[tuple[str, str, str], Any] = {}

_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "you", "are", "was", "were", "have", "has",
    "had", "but", "not", "from", "they", "them", "their", "there", "here", "what", "when",
    "which", "who", "will", "would", "could", "should", "can", "our", "your", "its", "it's",
    "about", "into", "than", "then", "also", "just", "like", "some", "more", "very", "well",
    "okay", "yeah", "right", "going", "want", "think", "know", "really", "because", "been",
}

_ACTION_PATTERNS = (
    "will ",
    "we'll ",
    "i'll ",
    "let's ",
    "need to",
    "needs to",
    "have to",
    "must ",
    "should ",
    "follow up",
    "action item",
    "next step",
    "deadline",
    "by monday",
    "by tuesday",
    "by wednesday",
    "by thursday",
    "by friday",
    "assign",
)


def default_model_dir() -> Path:
    import os

    override = os.environ.get("DYNAMISM_ASR_MODEL_DIR")
    if override:
        return Path(override).expanduser()
    return models_dir() / "whisper" / "tiny.en"


def resolve_model_dir(settings: Any) -> Path:
    configured = str(getattr(settings, "asr_model_dir", "") or "").strip()
    if configured:
        return resolve_model_path(configured)
    return default_model_dir()


def model_available(settings: Any) -> tuple[bool, str | None]:
    """Return (available, reason). A directory without weights is not a model."""
    try:
        import faster_whisper  # noqa: F401
    except Exception:  # noqa: BLE001 - import failure is the unavailable reason
        return False, "faster-whisper is not installed."
    path = resolve_model_dir(settings)
    if not (path / "model.bin").is_file():
        return False, f"No speech model is installed at {path.name}. Run scripts/fetch_asr_model.py to add one."
    return True, None


def _load(settings: Any) -> Any:
    from faster_whisper import WhisperModel

    path = resolve_model_dir(settings)
    device = str(getattr(settings, "asr_device", "cpu") or "cpu")
    compute = str(getattr(settings, "asr_compute_type", "int8") or "int8")
    key = (str(path), device, compute)
    if key not in _MODELS:
        _MODELS[key] = WhisperModel(str(path), device=device, compute_type=compute)
    return _MODELS[key]


def reset_cache() -> None:
    _MODELS.clear()


def _version() -> str | None:
    from importlib import metadata

    try:
        return metadata.version("faster-whisper")
    except metadata.PackageNotFoundError:
        return None


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [part.strip() for part in parts if len(part.strip()) > 3]


def insights(text: str, segments: list[dict[str, Any]]) -> dict[str, Any]:
    """Deterministic, extractive transcript insights. Nothing here is generated text."""
    sentences = _sentences(text)
    words = [word for word in re.findall(r"[a-z']{4,}", text.lower()) if word not in _STOPWORDS]
    counts = Counter(words)
    topics = [word for word, _count in counts.most_common(10)]
    scored = []
    for index, sentence in enumerate(sentences):
        tokens = [word for word in re.findall(r"[a-z']{4,}", sentence.lower()) if word not in _STOPWORDS]
        score = sum(counts[token] for token in tokens) / max(1, len(tokens))
        scored.append((score, index, sentence))
    summary = [sentence for _score, _index, sentence in sorted(scored, reverse=True)[:4]]
    summary = [sentence for _score, _index, sentence in sorted(
        ((score, index, sentence) for score, index, sentence in scored if sentence in summary), key=lambda item: item[1]
    )]
    actions = [
        sentence
        for sentence in sentences
        if any(pattern in sentence.lower() for pattern in _ACTION_PATTERNS)
    ][:8]
    speakers = sorted({segment["speaker"] for segment in segments if segment.get("speaker")})
    return {
        "summary_sentences": summary[:4],
        "topics": topics,
        "action_candidates": actions,
        "sentence_count": len(sentences),
        "speakers": speakers,
        "method": "frequency-weighted extractive selection and action phrases",
    }


def transcribe(
    bundle: SourceBundle, settings: Any, *, modality: str
) -> tuple[list[Observation], list[str], dict[str, Any]]:
    observations: list[Observation] = []
    warnings: list[str] = []
    meta: dict[str, Any] = {"transcribed": False}
    ok, reason = model_available(settings)
    if not ok:
        observations.append(
            Observation(
                modality=modality,
                observation_type="transcription_unavailable",
                label="Speech transcription unavailable",
                structured={
                    "reason": reason,
                    "language_identification": "unavailable",
                    "diarization": "unavailable",
                },
                locator={"scope": "audio"},
                evidence_class="unavailable",
                extraction_method="local capability probe",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
                validation_status="unavailable",
            )
        )
        warnings.append(str(reason))
        return observations, warnings, meta

    path = get_store().blob_path(bundle.source.content_hash)
    max_seconds = int(getattr(settings, "asr_max_seconds", 1800))
    max_segments = int(getattr(settings, "max_understanding_observations", 300))
    try:
        model = _load(settings)
        segments, info = model.transcribe(
            str(path),
            beam_size=int(getattr(settings, "asr_beam_size", 1)),
            vad_filter=bool(getattr(settings, "asr_vad", True)),
            condition_on_previous_text=False,
        )
    except Exception as exc:  # noqa: BLE001 - decode or model failure must stay local
        observations.append(
            Observation(
                modality=modality,
                observation_type="transcription_unavailable",
                label="Speech transcription failed",
                structured={"reason": f"{type(exc).__name__}: {exc}"[:300]},
                locator={"scope": "audio"},
                evidence_class="unavailable",
                extraction_method="faster-whisper",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
                validation_status="unavailable",
            )
        )
        warnings.append(f"Speech transcription failed safely: {type(exc).__name__}.")
        return observations, warnings, meta

    raw: list[dict[str, Any]] = []
    for segment in segments:
        text = str(segment.text or "").strip()
        if not text:
            continue
        start_ms = int(round(float(segment.start) * 1000))
        end_ms = int(round(float(segment.end) * 1000))
        if start_ms > max_seconds * 1000:
            warnings.append(f"Transcription stopped at the {max_seconds} s limit.")
            break
        if len(raw) >= max_segments:
            warnings.append(f"Transcript stopped at the {max_segments}-segment limit.")
            break
        raw.append(
            {
                "index": len(raw),
                "text": text[:2000],
                "start_ms": start_ms,
                "end_ms": end_ms,
                "no_speech_probability": round(float(getattr(segment, "no_speech_prob", 0.0) or 0.0), 4),
                "avg_logprob": float(segment.avg_logprob or -1.0),
            }
        )

    turns, diarization_warnings, diarization_meta = diarization.diarize(
        bundle, settings, max_seconds=max_seconds
    )
    warnings.extend(diarization_warnings)

    for turn in turns[:200]:
        observations.append(
            Observation(
                modality=modality,
                observation_type="speaker_turn",
                label=f"{turn['speaker']} {turn['start_ms'] / 1000:.1f}s–{turn['end_ms'] / 1000:.1f}s",
                structured=dict(turn),
                locator={
                    "scope": "audio",
                    "start_ms": turn["start_ms"],
                    "end_ms": turn["end_ms"],
                    "speaker": turn["speaker"],
                },
                confidence=None,
                confidence_basis="not_applicable",
                uncertainty=(
                    "Speaker labels are clusters from a local model, not identities. "
                    "Overlapping speech and noise can split or merge a speaker."
                ),
                evidence_class="model",
                extraction_method="local sherpa-onnx diarization",
                adapter_id=diarization.ADAPTER_ID,
                adapter_version=diarization.VERSION,
                model_id=diarization.MODEL_ID,
                model_version=_sherpa_version(),
                validation_status="unvalidated",
            )
        )

    count = 0
    for item in raw:
        speaker, coverage = (
            diarization.speaker_for_span(turns, item["start_ms"], item["end_ms"]) if turns else (None, 0.0)
        )
        item["speaker"] = speaker
        item["speaker_coverage"] = coverage
        count += 1
        structured = {
            "segment_index": item["index"],
            "start_ms": item["start_ms"],
            "end_ms": item["end_ms"],
            "no_speech_probability": item["no_speech_probability"],
            "untrusted_content": True,
            "instruction_signals": scan_instruction_signals(item["text"]),
        }
        if speaker:
            structured["speaker"] = speaker
            structured["speaker_overlap_ratio"] = coverage
        locator: dict[str, Any] = {
            "scope": "audio",
            "start_ms": item["start_ms"],
            "end_ms": item["end_ms"],
            "segment_index": item["index"],
        }
        if speaker:
            locator["speaker"] = speaker
        observations.append(
            Observation(
                modality=modality,
                observation_type="transcript_segment",
                label=(
                    f"{speaker.replace('_', ' ').title() if speaker else 'Speech'} "
                    f"{item['start_ms'] / 1000:.1f}s–{item['end_ms'] / 1000:.1f}s"
                ),
                text=item["text"],
                structured=structured,
                locator=locator,
                confidence=round(max(0.0, min(1.0, math.exp(item["avg_logprob"]))), 4),
                confidence_basis="asr_avg_logprob",
                uncertainty="Automatic speech recognition: wording and word timing may be approximate.",
                evidence_class="model",
                extraction_method="local Whisper transcription",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
                model_id=MODEL_ID,
                model_version=_version(),
                validation_status="unvalidated",
            )
        )

    language = str(getattr(info, "language", "") or "")
    combined = " ".join(item["text"] for item in raw).strip()
    meta = {
        "transcribed": True,
        "language": language or None,
        "language_probability": round(float(getattr(info, "language_probability", 0.0) or 0.0), 4),
        "duration_seconds": round(float(getattr(info, "duration", 0.0) or 0.0), 3),
        "segments": count,
        "speakers": diarization_meta.get("speakers"),
        "speaker_turns": diarization_meta.get("turns"),
        "model": MODEL_ID,
    }
    if count:
        observations.append(
            Observation(
                modality=modality,
                observation_type="transcript",
                label="Speech transcript",
                text=combined[:8000],
                structured={
                    "language": language or None,
                    "segment_count": count,
                    "speaker_count": diarization_meta.get("speakers"),
                    "model": MODEL_ID,
                    "untrusted_content": True,
                    "instruction_signals": scan_instruction_signals(combined),
                },
                locator={
                    "scope": "audio",
                    "start_ms": 0,
                    "end_ms": int(round(float(getattr(info, "duration", 0.0) or 0.0) * 1000)),
                },
                evidence_class="model",
                extraction_method="local Whisper transcription",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
                model_id=MODEL_ID,
                model_version=_version(),
                validation_status="unvalidated",
                uncertainty="Transcript text is model output and may contain recognition errors.",
            )
        )
        grouped = diarization.segment_transcript(turns, raw) if turns else []
        for turn_index, group in enumerate(grouped[:200]):
            observations.append(
                Observation(
                    modality=modality,
                    observation_type="speaker_segment",
                    label=(
                        f"{str(group['speaker'] or 'speech').replace('_', ' ').title()} "
                        f"{group['start_ms'] / 1000:.1f}s–{group['end_ms'] / 1000:.1f}s"
                    ),
                    text=str(group["text"])[:4000],
                    structured={
                        "speaker": group["speaker"],
                        "start_ms": group["start_ms"],
                        "end_ms": group["end_ms"],
                        "segment_count": group["segment_count"],
                        "turn_index": turn_index,
                        "untrusted_content": True,
                        "instruction_signals": scan_instruction_signals(str(group["text"])),
                    },
                    locator={
                        "scope": "audio",
                        "start_ms": group["start_ms"],
                        "end_ms": group["end_ms"],
                        "speaker": group["speaker"],
                    },
                    evidence_class="model",
                    extraction_method="diarization aligned to transcript segments",
                    adapter_id=ADAPTER_ID,
                    adapter_version=VERSION,
                    model_id=diarization.MODEL_ID,
                    model_version=_sherpa_version(),
                    validation_status="unvalidated",
                    uncertainty="Speaker turns follow model cluster labels and ASR segment boundaries.",
                )
            )
        details = insights(combined, raw)
        observations.append(
            Observation(
                modality=modality,
                observation_type="transcript_insights",
                label="Extractive transcript summary",
                text=" ".join(details["summary_sentences"])[:4000],
                structured={
                    **details,
                    "untrusted_content": True,
                    "instruction_signals": scan_instruction_signals(
                        " ".join(details["summary_sentences"])
                    ),
                },
                locator={"scope": "audio"},
                evidence_class="heuristic",
                extraction_method="extractive frequency scoring over transcript segments",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
                validation_status="candidate",
                uncertainty=(
                    "Extractive selection only. Topics and action candidates are keyword and phrase "
                    "matches, not an interpretation of intent."
                ),
            )
        )
    else:
        warnings.append("No speech was detected in the audio.")
        observations.append(
            Observation(
                modality=modality,
                observation_type="transcript_empty",
                label="No speech detected",
                structured={"language": language or None, "model": MODEL_ID},
                locator={"scope": "audio"},
                evidence_class="model",
                extraction_method="local Whisper transcription with voice activity filter",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
                model_id=MODEL_ID,
                model_version=_version(),
                validation_status="unvalidated",
                uncertainty="Silence or noise only; this is not proof that the file has no speech.",
            )
        )

    if diarization_meta.get("available"):
        observations.append(
            Observation(
                modality=modality,
                observation_type="diarization",
                label="Speaker diarization",
                structured={
                    "speaker_count": diarization_meta.get("speakers"),
                    "turn_count": diarization_meta.get("turns"),
                    "model": diarization.MODEL_ID,
                    "speakers": sorted({turn["speaker"] for turn in turns}),
                },
                locator={"scope": "audio"},
                evidence_class="model",
                extraction_method="local sherpa-onnx diarization",
                adapter_id=diarization.ADAPTER_ID,
                adapter_version=diarization.VERSION,
                model_id=diarization.MODEL_ID,
                model_version=_sherpa_version(),
                validation_status="unvalidated",
                uncertainty="Speaker count is a clustering result and can be wrong for short or noisy clips.",
            )
        )
    else:
        observations.append(
            Observation(
                modality=modality,
                observation_type="diarization_unavailable",
                label="Speaker diarization unavailable",
                structured={
                    "reason": diarization_meta.get("reason") or "No local diarization model is installed.",
                    "transcript_available": bool(count),
                },
                locator={"scope": "audio"},
                evidence_class="unavailable",
                extraction_method="local capability probe",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
                validation_status="unavailable",
            )
        )
    return observations, warnings, meta


def _sherpa_version() -> str | None:
    from importlib import metadata

    try:
        return metadata.version("sherpa-onnx")
    except metadata.PackageNotFoundError:
        return None
