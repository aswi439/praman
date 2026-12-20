"""Document figures and captions.

Figures are counted from the container itself: PDF page images, DOCX inline shapes and
PPTX picture shapes. Captions are the text blocks that start with a figure or table label
("Figure 2", "Table 1", "Chart 3"). A caption and a figure on the same page or slide are
paired as a candidate association, never as a proven link.

No image is rendered or interpreted here. Image meaning belongs to the vision adapter.
"""

from __future__ import annotations

import re
from typing import Any

from ...context import get_store
from ..security.untrusted import scan_instruction_signals
from .types import Observation, SourceBundle

ADAPTER_ID = "document.structure"
VERSION = "1.1"

_CAPTION = re.compile(
    r"^(figure|fig\.|table|chart|exhibit|diagram)\s*([0-9]+[a-z]?)?\s*[.:\-–—]?\s*(.*)$",
    re.IGNORECASE,
)
_EMU_PER_PIXEL = 9525  # 914400 EMU per inch at 96 dpi


def _caption_observations(segments: list[Any], max_captions: int = 40) -> list[Observation]:
    observations: list[Observation] = []
    for seg in segments:
        text = (seg.text or "").strip()
        if not text or len(text) > 400:
            continue
        match = _CAPTION.match(text)
        if not match:
            continue
        kind = match.group(1).lower().replace("fig.", "figure")
        number = match.group(2)
        rest = (match.group(3) or "").strip()
        if not number and not rest:
            continue
        observations.append(
            Observation(
                modality="document",
                observation_type="document_caption",
                label=f"{kind.title()} {number}".strip(),
                text=text[:400],
                structured={
                    "caption_kind": kind,
                    "caption_number": number,
                    "caption_text": rest[:300],
                    "untrusted_content": True,
                    "instruction_signals": scan_instruction_signals(text),
                },
                locator={
                    "scope": "document",
                    "page_number": getattr(seg, "page_number", None),
                    "slide_number": getattr(seg, "slide_number", None),
                    "section_path": getattr(seg, "section_path", None),
                    "ordinal": getattr(seg, "ordinal", None),
                },
                evidence_class="extracted",
                extraction_method="caption label pattern",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
                validation_status="candidate",
                uncertainty="A caption label match. The pairing with a figure is a guess from order.",
            )
        )
        if len(observations) >= max_captions:
            break
    return observations


def _pdf_figures(path: Any, max_pages: int = 50, max_images: int = 40) -> tuple[list[Observation], list[str]]:
    from pypdf import PdfReader

    observations: list[Observation] = []
    warnings: list[str] = []
    reader = PdfReader(str(path))
    total = len(reader.pages)
    for page_index, page in enumerate(reader.pages[:max_pages], start=1):
        try:
            images = list(page.images)
        except Exception as exc:  # noqa: BLE001 - one bad page must not stop the rest
            warnings.append(f"Page {page_index} image list failed safely ({type(exc).__name__}).")
            continue
        for image_index, image in enumerate(images[:5]):
            width = height = None
            try:
                size = getattr(getattr(image, "image", None), "size", None)
                if size:
                    width, height = int(size[0]), int(size[1])
            except Exception:  # noqa: BLE001 - size is optional
                width = height = None
            observations.append(
                Observation(
                    modality="document",
                    observation_type="document_figure",
                    label=f"Figure on page {page_index}",
                    structured={
                        "page_number": page_index,
                        "image_index": image_index,
                        "name": str(getattr(image, "name", ""))[:120] or None,
                        "width": width,
                        "height": height,
                        "pixel_area": (width * height) if width and height else None,
                        "note": "Container image. It has not been interpreted.",
                    },
                    locator={
                        "scope": "document",
                        "page_number": page_index,
                        "figure_index": image_index,
                    },
                    evidence_class="deterministic",
                    extraction_method="pypdf page image list",
                    adapter_id=ADAPTER_ID,
                    adapter_version=VERSION,
                )
            )
            if len(observations) >= max_images:
                warnings.append(f"Figure limit {max_images} reached.")
                return observations, warnings
    if total > max_pages:
        warnings.append(f"Figure scan stopped after {max_pages} pages of {total}.")
    return observations, warnings


def _docx_figures(path: Any, max_figures: int = 40) -> tuple[list[Observation], list[str]]:
    from docx import Document

    document = Document(str(path))
    observations: list[Observation] = []
    for index, shape in enumerate(document.inline_shapes):
        if index >= max_figures:
            break
        width = int(getattr(shape, "width", 0) or 0) // _EMU_PER_PIXEL
        height = int(getattr(shape, "height", 0) or 0) // _EMU_PER_PIXEL
        observations.append(
            Observation(
                modality="document",
                observation_type="document_figure",
                label=f"Inline figure {index + 1}",
                structured={
                    "figure_index": index,
                    "shape_type": str(getattr(shape, "type", ""))[:40] or None,
                    "width": width or None,
                    "height": height or None,
                    "note": "DOCX has no page layout here; the figure has no page number.",
                },
                locator={"scope": "document", "figure_index": index},
                evidence_class="deterministic",
                extraction_method="python-docx inline shape list",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
            )
        )
    return observations, []


def _pptx_figures(path: Any, max_figures: int = 40) -> tuple[list[Observation], list[str]]:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    presentation = Presentation(str(path))
    observations: list[Observation] = []
    for slide_number, slide in enumerate(presentation.slides, start=1):
        pictures = [shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE]
        for image_index, picture in enumerate(pictures):
            if len(observations) >= max_figures:
                return observations, [f"Figure limit {max_figures} reached."]
            observations.append(
                Observation(
                    modality="document",
                    observation_type="document_figure",
                    label=f"Figure on slide {slide_number}",
                    structured={
                        "slide_number": slide_number,
                        "figure_index": image_index,
                        "name": str(getattr(picture, "name", ""))[:120] or None,
                        "width": int(getattr(picture, "width", 0) or 0) // _EMU_PER_PIXEL or None,
                        "height": int(getattr(picture, "height", 0) or 0) // _EMU_PER_PIXEL or None,
                        "note": "Slide picture shape. It has not been interpreted.",
                    },
                    locator={
                        "scope": "document",
                        "slide_number": slide_number,
                        "figure_index": image_index,
                    },
                    evidence_class="deterministic",
                    extraction_method="python-pptx picture shape list",
                    adapter_id=ADAPTER_ID,
                    adapter_version=VERSION,
                )
            )
    return observations, []


def extract(bundle: SourceBundle, settings: Any) -> tuple[list[Observation], list[str], dict[str, Any]]:
    """Return (figure and caption observations, warnings, metadata)."""
    fmt = bundle.fmt
    observations: list[Observation] = []
    warnings: list[str] = []
    meta: dict[str, Any] = {"figure_count": 0, "caption_count": 0}
    try:
        path = get_store().blob_path(bundle.source.content_hash) if fmt in {"pdf", "docx", "pptx"} else None
        if fmt == "pdf" and path is not None:
            figures, figure_warnings = _pdf_figures(path)
        elif fmt == "docx" and path is not None:
            figures, figure_warnings = _docx_figures(path)
        elif fmt == "pptx" and path is not None:
            figures, figure_warnings = _pptx_figures(path)
        else:
            figures, figure_warnings = [], []
    except Exception as exc:  # noqa: BLE001 - a figure scan must not fail the document
        warnings.append(f"Figure scan failed safely ({type(exc).__name__}).")
        figures, figure_warnings = [], []

    captions = _caption_observations(bundle.segments)
    observations.extend(figures)
    observations.extend(captions)

    # Pair a caption with a figure on the same page or slide, in order. This is a candidate
    # association, not a measured link.
    pending: dict[tuple[str, Any], list[int]] = {}
    for index, observation in enumerate(observations):
        if observation.observation_type != "document_figure":
            continue
        key = (
            "page" if observation.structured.get("page_number") else "slide",
            observation.structured.get("page_number") or observation.structured.get("slide_number"),
        )
        pending.setdefault(key, []).append(index)
    paired = 0
    for observation in observations:
        if observation.observation_type != "document_caption":
            continue
        key = (
            "page" if observation.locator.get("page_number") else "slide",
            observation.locator.get("page_number") or observation.locator.get("slide_number"),
        )
        queue = pending.get(key)
        if not queue:
            continue
        figure_index = queue.pop(0)
        figure = observations[figure_index]
        figure.structured["caption"] = observation.text
        figure.structured["caption_source"] = "same page or slide, reading order"
        observation.structured["paired_figure"] = figure.structured.get("figure_index")
        paired += 1

    meta["figure_count"] = len(figures)
    meta["caption_count"] = len(captions)
    meta["paired"] = paired
    warnings.extend(figure_warnings)
    return observations, warnings, meta
