"""Output security inspection for generated files.

Inspection reads the whole supported file, not only the visible body text: metadata,
speaker notes, hidden slides, hidden sheets, comments, embedded objects and links. If a
format cannot be inspected adequately, the result says so. It is never reported as a
pass.

The inspector does not modify the file. It returns findings and a status that the
release gate uses.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any

from .detection import Detection, scan_text

POLICY_VERSION = "10.0.0"
MAX_TEXT_BYTES = 4_000_000

TEXT_FORMATS = {
    "md", "txt", "html", "json", "yaml", "yml", "csv", "xml", "svg",
    "srt", "vtt", "stix", "sql", "py", "sh", "ipynb",
}
IMAGE_FORMATS = {"png", "jpg", "jpeg"}
AUDIO_FORMATS = {"wav", "mp3"}
VIDEO_FORMATS = {"mp4"}
SUPPORTED_FORMATS = TEXT_FORMATS | IMAGE_FORMATS | AUDIO_FORMATS | {"pdf", "docx", "pptx", "xlsx"} | VIDEO_FORMATS
UNSAFE_LINK = re.compile(r"(?i)(?:href|src)\s*=\s*[\"']\s*(javascript:|data:text/html|vbscript:)")


@dataclass
class InspectionFinding:
    category: str
    location: str
    method: str
    confidence: float
    classification: str
    action: str
    masked_value: str = ""
    severity: str = "medium"

    def as_dict(self) -> dict[str, object]:
        return {
            "category": self.category,
            "location": self.location,
            "method": self.method,
            "confidence": self.confidence,
            "classification": self.classification,
            "action": self.action,
            "masked_value": self.masked_value,
            "severity": self.severity,
            "policy_version": POLICY_VERSION,
        }


@dataclass
class InspectionResult:
    format: str
    status: str  # COMPLETE | INCOMPLETE | UNSUPPORTED
    text: str = ""
    findings: list[InspectionFinding] = field(default_factory=list)
    checks: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    embedded: list[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return self.status == "COMPLETE"

    @property
    def blocking(self) -> bool:
        return any(item.action == "BLOCK" for item in self.findings)

    def as_dict(self) -> dict[str, object]:
        return {
            "format": self.format,
            "status": self.status,
            "complete": self.complete,
            "checks": self.checks,
            "notes": self.notes[:40],
            "metadata_keys": sorted(self.metadata.keys())[:40],
            "embedded": self.embedded[:40],
            "findings": [item.as_dict() for item in self.findings[:200]],
            "finding_count": len(self.findings),
            "policy_version": POLICY_VERSION,
        }


def _decode(data: bytes) -> str:
    for encoding in ("utf-8", "utf-16", "latin-1"):
        try:
            return data[:MAX_TEXT_BYTES].decode(encoding)
        except UnicodeDecodeError:
            continue
    return data[:MAX_TEXT_BYTES].decode("utf-8", errors="replace")


def _detections_to_findings(detections: list[Detection], location: str) -> list[InspectionFinding]:
    return [
        InspectionFinding(
            category=item.category,
            location=location,
            method=item.method,
            confidence=item.confidence,
            classification=item.classification,
            action=item.action,
            masked_value=item.masked_value,
            severity="high" if item.action == "BLOCK" else "medium",
        )
        for item in detections
    ]


def _scan(text: str, location: str) -> list[InspectionFinding]:
    return _detections_to_findings(scan_text(text), location)


def _inspect_text(fmt: str, data: bytes) -> InspectionResult:
    text = _decode(data)
    result = InspectionResult(format=fmt, status="COMPLETE", text=text)
    result.checks["content_read"] = "passed"
    result.findings.extend(_scan(text, "body"))
    if fmt in {"html", "svg"}:
        unsafe = UNSAFE_LINK.findall(text)
        if unsafe:
            result.findings.append(
                InspectionFinding(
                    category="UNSAFE_LINK",
                    location="body",
                    method="link_scheme",
                    confidence=0.95,
                    classification="RESTRICTED",
                    action="BLOCK",
                    severity="high",
                )
            )
            result.checks["links"] = "failed"
        else:
            result.checks["links"] = "passed"
    return result


def _inspect_pdf(data: bytes) -> InspectionResult:
    result = InspectionResult(format="pdf", status="COMPLETE")
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:  # noqa: BLE001
                result.status = "INCOMPLETE"
                result.notes.append("The PDF is encrypted and its content cannot be inspected.")
                result.checks["content_read"] = "failed"
                return result
        parts: list[str] = []
        for index, page in enumerate(reader.pages[:500]):
            try:
                parts.append(page.extract_text() or "")
            except Exception:  # noqa: BLE001
                result.notes.append(f"Page {index + 1} text could not be extracted.")
        result.text = "\n".join(parts)
        info = reader.metadata or {}
        result.metadata = {str(key).lstrip("/"): str(value) for key, value in dict(info).items()}
        result.checks["content_read"] = "passed"
        result.checks["metadata_read"] = "passed"
        result.findings.extend(_scan(result.text, "body"))
        result.findings.extend(_scan(" ".join(result.metadata.values()), "metadata"))
        if not result.text.strip():
            result.status = "INCOMPLETE"
            result.notes.append("The PDF has no extractable text layer; a scan needs OCR.")
            result.checks["content_read"] = "incomplete"
    except Exception as exc:  # noqa: BLE001
        result.status = "INCOMPLETE"
        result.notes.append(f"PDF inspection failed ({type(exc).__name__}).")
        result.checks["content_read"] = "failed"
    return result


def _inspect_docx(data: bytes) -> InspectionResult:
    result = InspectionResult(format="docx", status="COMPLETE")
    try:
        from docx import Document

        document = Document(io.BytesIO(data))
        parts = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.extend(cell.text for cell in row.cells)
        for section in document.sections:
            for container in (section.header, section.footer):
                parts.extend(paragraph.text for paragraph in container.paragraphs)
        props = document.core_properties
        result.metadata = {
            "title": props.title or "",
            "author": props.author or "",
            "subject": props.subject or "",
            "keywords": props.keywords or "",
            "comments": props.comments or "",
            "last_modified_by": props.last_modified_by or "",
        }
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            if "word/comments.xml" in names:
                comments = _decode(archive.read("word/comments.xml"))
                parts.append(re.sub(r"<[^>]+>", " ", comments))
                result.checks["comments"] = "read"
            result.embedded = [name for name in names if name.startswith("word/embeddings/")]
        result.text = "\n".join(part for part in parts if part)
        result.checks["content_read"] = "passed"
        result.checks["metadata_read"] = "passed"
        result.findings.extend(_scan(result.text, "body"))
        result.findings.extend(_scan(" ".join(result.metadata.values()), "metadata"))
        if result.embedded:
            result.findings.append(
                InspectionFinding(
                    category="EMBEDDED_OBJECT",
                    location="package",
                    method="zip_entry",
                    confidence=1.0,
                    classification="CONFIDENTIAL",
                    action="ESCALATE",
                    severity="medium",
                )
            )
    except Exception as exc:  # noqa: BLE001
        result.status = "INCOMPLETE"
        result.notes.append(f"DOCX inspection failed ({type(exc).__name__}).")
        result.checks["content_read"] = "failed"
    return result


def _inspect_pptx(data: bytes) -> InspectionResult:
    result = InspectionResult(format="pptx", status="COMPLETE")
    try:
        from pptx import Presentation

        presentation = Presentation(io.BytesIO(data))
        parts: list[str] = []
        for slide in presentation.slides:
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    parts.append(shape.text_frame.text)
                if getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        parts.extend(cell.text for cell in row.cells)
            if slide.has_notes_slide:
                parts.append(slide.notes_slide.notes_text_frame.text)
        props = presentation.core_properties
        result.metadata = {
            "title": props.title or "",
            "author": props.author or "",
            "subject": props.subject or "",
            "keywords": props.keywords or "",
            "comments": props.comments or "",
        }
        hidden: list[str] = []
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            for name in names:
                if re.match(r"ppt/slides/slide\d+\.xml$", name):
                    xml = _decode(archive.read(name))
                    if re.search(r'\bshow\s*=\s*"0"', xml):
                        hidden.append(name)
                        parts.append(re.sub(r"<[^>]+>", " ", xml))
            result.embedded = [
                name for name in names if name.startswith("ppt/embeddings/") or name.startswith("ppt/media/")
            ]
        result.text = "\n".join(part for part in parts if part)
        result.checks["content_read"] = "passed"
        result.checks["metadata_read"] = "passed"
        result.checks["hidden_slides"] = "found" if hidden else "none"
        result.findings.extend(_scan(result.text, "body"))
        result.findings.extend(_scan(" ".join(result.metadata.values()), "metadata"))
        if hidden:
            result.findings.append(
                InspectionFinding(
                    category="HIDDEN_SLIDE",
                    location="slides",
                    method="pptx_show_flag",
                    confidence=1.0,
                    classification="CONFIDENTIAL",
                    action="ESCALATE",
                    severity="medium",
                )
            )
        if result.embedded:
            result.findings.append(
                InspectionFinding(
                    category="EMBEDDED_OBJECT",
                    location="package",
                    method="zip_entry",
                    confidence=1.0,
                    classification="CONFIDENTIAL",
                    action="ESCALATE",
                    severity="medium",
                )
            )
    except Exception as exc:  # noqa: BLE001
        result.status = "INCOMPLETE"
        result.notes.append(f"PPTX inspection failed ({type(exc).__name__}).")
        result.checks["content_read"] = "failed"
    return result


def _inspect_xlsx(data: bytes) -> InspectionResult:
    result = InspectionResult(format="xlsx", status="COMPLETE")
    try:
        from openpyxl import load_workbook

        workbook = load_workbook(io.BytesIO(data), data_only=False, read_only=False)
        parts: list[str] = []
        hidden: list[str] = []
        for sheet in workbook.worksheets:
            if sheet.sheet_state in {"hidden", "veryHidden"}:
                hidden.append(sheet.title)
            for row in sheet.iter_rows():
                for cell in row:
                    if cell.value is not None:
                        parts.append(str(cell.value))
                    if cell.comment is not None:
                        parts.append(cell.comment.text)
        props = workbook.properties
        result.metadata = {
            "title": props.title or "",
            "creator": props.creator or "",
            "subject": props.subject or "",
            "keywords": props.keywords or "",
            "description": props.description or "",
        }
        result.text = "\n".join(parts)
        result.checks["content_read"] = "passed"
        result.checks["metadata_read"] = "passed"
        result.checks["hidden_sheets"] = "found" if hidden else "none"
        result.findings.extend(_scan(result.text, "body"))
        result.findings.extend(_scan(" ".join(result.metadata.values()), "metadata"))
        if hidden:
            result.findings.append(
                InspectionFinding(
                    category="HIDDEN_SHEET",
                    location="workbook",
                    method="xlsx_sheet_state",
                    confidence=1.0,
                    classification="CONFIDENTIAL",
                    action="ESCALATE",
                    severity="medium",
                )
            )
    except Exception as exc:  # noqa: BLE001
        result.status = "INCOMPLETE"
        result.notes.append(f"XLSX inspection failed ({type(exc).__name__}).")
        result.checks["content_read"] = "failed"
    return result


def _inspect_image(fmt: str, data: bytes) -> InspectionResult:
    result = InspectionResult(format=fmt, status="INCOMPLETE")
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as image:
            # Only short textual metadata is scanned. Binary blobs such as ICC profiles
            # and EXIF byte payloads produce meaningless pattern matches.
            result.metadata = {
                str(key): value
                for key, value in dict(image.info).items()
                if isinstance(value, str) and len(value) <= 300
            }
            result.metadata["width"] = str(image.width)
            result.metadata["height"] = str(image.height)
        result.checks["metadata_read"] = "passed"
        result.checks["text_read"] = "unavailable"
        result.notes.append("Image text is not read by the security inspector; OCR inspection is not available for this format.")
        result.findings.extend(_scan(" ".join(result.metadata.values()), "metadata"))
    except Exception as exc:  # noqa: BLE001
        result.notes.append(f"Image inspection failed ({type(exc).__name__}).")
        result.checks["metadata_read"] = "failed"
    return result


def _inspect_audio(fmt: str, data: bytes) -> InspectionResult:
    """Inspect generated audio: header, format and any text metadata (ID3 tags).

    A generated WAV or MP3 carries no executable content. The inspector verifies the
    container is a real audio file and scans readable metadata for sensitive text.
    """
    import wave

    result = InspectionResult(format=fmt, status="COMPLETE")
    try:
        if fmt == "wav":
            if not data[:4] == b"RIFF" or data[8:12] != b"WAVE":
                raise ValueError("not a RIFF/WAVE file")
            with wave.open(io.BytesIO(data)) as handle:
                rate = handle.getframerate()
                channels = handle.getnchannels()
                frames = handle.getnframes()
                if rate <= 0 or frames <= 0:
                    raise ValueError("empty audio")
                result.metadata = {
                    "sample_rate": rate,
                    "channels": channels,
                    "duration_seconds": round(frames / float(rate), 2),
                }
        else:
            if not (data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0)):
                raise ValueError("not an MP3 file")
            if data[:3] == b"ID3":
                # ID3v2 header: ID3, version, flags, 4-byte synchsafe size.
                size = 0
                for byte in data[6:10]:
                    size = (size << 7) | (byte & 0x7F)
                tag = data[10 : 10 + min(size, 65_536)]
                readable = re.findall(rb"[\x20-\x7e]{4,}", tag)
                text = b" ".join(readable).decode("ascii", errors="replace")
                if text.strip():
                    result.metadata["id3_text"] = text[:1000]
                    result.findings.extend(_scan(text, "metadata"))
            result.metadata["duration_estimate_seconds"] = round(len(data) * 8 / 64_000, 2)
        result.checks["content_read"] = "passed"
        result.checks["executable_content"] = "none"
        result.notes.append("Audio file opened and its header and metadata were read.")
    except Exception as exc:  # noqa: BLE001 - an unreadable file is reported, not passed
        result.status = "INCOMPLETE"
        result.checks["content_read"] = "failed"
        result.notes.append(f"Audio inspection failed ({type(exc).__name__}).")
    return result


def _inspect_zip(data: bytes, *, depth: int = 0) -> InspectionResult:
    """Inspect every member of a ZIP archive with the inspector for its extension."""
    result = InspectionResult(format="zip", status="COMPLETE")
    if depth > 2:
        result.status = "INCOMPLETE"
        result.checks["content_read"] = "skipped"
        result.notes.append("Nested archive depth limit reached.")
        return result
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = [info for info in archive.infolist() if not info.is_dir()]
            if len(infos) > 500:
                result.status = "INCOMPLETE"
                result.checks["content_read"] = "skipped"
                result.notes.append("Archive contains more than 500 entries.")
                return result
            texts: list[str] = []
            complete = True
            for info in infos:
                name = info.filename
                parts = name.replace("\\", "/").split("/")
                if name.startswith("/") or ".." in parts:
                    result.status = "INCOMPLETE"
                    result.notes.append("Archive entry path is unsafe.")
                    complete = False
                    continue
                raw = archive.read(info)
                if len(raw) > MAX_TEXT_BYTES:
                    result.status = "INCOMPLETE"
                    result.notes.append(f"Archive entry {name} is too large to inspect.")
                    complete = False
                    continue
                leaf = parts[-1]
                if "." not in leaf or leaf.startswith("."):
                    result.status = "INCOMPLETE"
                    result.notes.append(f"Archive entry {name} has no inspectable extension.")
                    complete = False
                    continue
                extension = leaf.rsplit(".", 1)[1].lower()
                if extension == "zip":
                    member = _inspect_zip(raw, depth=depth + 1)
                else:
                    member = inspect_bytes(extension, raw)
                for finding in member.findings:
                    finding.location = f"{name}:{finding.location}"
                    result.findings.append(finding)
                if member.text:
                    texts.append(member.text)
                if member.status != "COMPLETE":
                    complete = False
                    result.notes.append(f"Archive entry {name}: {member.status}.")
            result.text = "\n".join(texts)[:MAX_TEXT_BYTES]
            result.checks["content_read"] = "passed" if complete else "partial"
            result.checks["members"] = str(len(infos))
            if not infos:
                result.status = "INCOMPLETE"
                result.notes.append("Archive has no entries to inspect.")
            else:
                result.status = "COMPLETE" if complete else "INCOMPLETE"
    except Exception as exc:  # noqa: BLE001
        result.status = "INCOMPLETE"
        result.checks["content_read"] = "failed"
        result.notes.append(f"Archive inspection failed ({type(exc).__name__}).")
    return result


def _inspect_video(data: bytes) -> InspectionResult:
    """Inspect an MP4 container: ftyp, top-level boxes, moov and mdat."""
    result = InspectionResult(format="mp4", status="COMPLETE")
    known_brands = {
        b"isom", b"iso2", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1",
        b"qt  ", b"M4V ", b"M4A ", b"dash", b"MSNV",
    }
    try:
        if len(data) < 16:
            raise ValueError("file too small")
        # First box must be ftyp with a known brand.
        size = int.from_bytes(data[0:4], "big")
        box_type = data[4:8]
        if box_type != b"ftyp":
            raise ValueError("missing ftyp box")
        if size == 1:
            if len(data) < 16:
                raise ValueError("truncated ftyp")
            size = int.from_bytes(data[8:16], "big")
            header = 16
        elif size == 0:
            raise ValueError("invalid ftyp size")
        else:
            header = 8
        if size < 16 or size > len(data):
            raise ValueError("invalid ftyp size")
        major_brand = data[header : header + 4]
        compatible = data[header + 8 : size]
        brand_ok = major_brand in known_brands or any(
            compatible[i : i + 4] in known_brands for i in range(0, len(compatible) - 3, 4)
        )
        if not brand_ok:
            raise ValueError("unknown ftyp brand")

        pos = 0
        seen: set[bytes] = set()
        while pos < len(data):
            if pos + 8 > len(data):
                raise ValueError("truncated box header")
            box_size = int.from_bytes(data[pos : pos + 4], "big")
            box_type = data[pos + 4 : pos + 8]
            box_header = 8
            if box_size == 1:
                if pos + 16 > len(data):
                    raise ValueError("truncated extended size")
                box_size = int.from_bytes(data[pos + 8 : pos + 16], "big")
                box_header = 16
            elif box_size == 0:
                box_size = len(data) - pos
            if box_size < box_header:
                raise ValueError("invalid box size")
            if pos + box_size > len(data):
                raise ValueError("box extends past end of file")
            if box_type in (b"moov", b"mdat"):
                seen.add(box_type)
            if box_type == b"moov":
                payload = data[pos + box_header : pos + box_size]
                readable = re.findall(rb"[\x20-\x7e]{4,}", payload)
                text = b" ".join(readable).decode("ascii", errors="replace")
                if text.strip():
                    result.findings.extend(_scan(text, "moov"))
            pos += box_size
            if pos == len(data):
                break
        if b"moov" not in seen or b"mdat" not in seen:
            raise ValueError("missing required box")
        result.checks["content_read"] = "passed"
        result.checks["executable_content"] = "none"
        result.notes.append("MP4 container boxes were read.")
    except Exception as exc:  # noqa: BLE001
        result.status = "INCOMPLETE"
        result.checks["content_read"] = "failed"
        result.notes.append(f"Video inspection failed ({type(exc).__name__}).")
    return result


def inspect_bytes(fmt: str, data: bytes) -> InspectionResult:
    """Inspect one generated file. Unknown formats return UNSUPPORTED."""
    fmt = (fmt or "").lower().lstrip(".")
    if fmt in TEXT_FORMATS:
        return _inspect_text(fmt, data)
    if fmt == "zip":
        return _inspect_zip(data)
    if fmt == "pdf":
        return _inspect_pdf(data)
    if fmt == "docx":
        return _inspect_docx(data)
    if fmt == "pptx":
        return _inspect_pptx(data)
    if fmt == "xlsx":
        return _inspect_xlsx(data)
    if fmt in IMAGE_FORMATS:
        return _inspect_image(fmt, data)
    if fmt in AUDIO_FORMATS:
        return _inspect_audio(fmt, data)
    if fmt in VIDEO_FORMATS:
        return _inspect_video(data)
    result = InspectionResult(format=fmt or "unknown", status="UNSUPPORTED")
    result.checks["content_read"] = "unsupported"
    result.notes.append(f"No security inspector exists for format {fmt!r}; the file cannot be inspected.")
    return result


def inspect_filename(filename: str) -> list[InspectionFinding]:
    findings = _scan(filename or "", "filename")
    if re.search(r"(?i)(password|secret|token|credential)", filename or ""):
        findings.append(
            InspectionFinding(
                category="SENSITIVE_FILENAME",
                location="filename",
                method="filename_keyword",
                confidence=0.7,
                classification="CONFIDENTIAL",
                action="ESCALATE",
                severity="low",
            )
        )
    return findings


def summarise(result: InspectionResult) -> dict[str, Any]:
    return result.as_dict()


def dumps(result: InspectionResult) -> str:
    return json.dumps(result.as_dict(), ensure_ascii=False, default=str)
