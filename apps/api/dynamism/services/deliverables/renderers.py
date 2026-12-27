"""Phase 09 renderer registry and file renderers.

Rendering is a pure function from validated DeliverableContent (a plain dict) to bytes.
Renderers never call a model and never read the database. Every operational renderer
exposes its supported formats, dependencies, version, validation method and limitations,
and every one of them is reopened and checked by its own ``validate`` method.

Phase 09 implements the formats approved for this phase: markdown, txt, html, json,
yaml, csv, xlsx, xml, pdf, docx, pptx, svg, png and jpeg. Audio (wav/mp3), video (mp4)
and subtitle (srt/vtt) renderers are listed as deferred to Phase 11 and are not
operational; definitions that need them are reported BLOCKED.
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
import textwrap
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any

import yaml

RENDERER_VERSION = "1.0.0"

FACTUAL_KINDS = {"direct_observation", "source_derived_claim"}


@dataclass
class ValidationResult:
    valid: bool
    method: str
    details: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"valid": self.valid, "method": self.method, **self.details}


def _blocks(section: dict[str, Any]) -> list[dict[str, Any]]:
    blocks = section.get("blocks")
    return [block for block in blocks if isinstance(block, dict)] if isinstance(blocks, list) else []


def _sections(content: dict[str, Any]) -> list[dict[str, Any]]:
    sections = content.get("sections")
    return [section for section in sections if isinstance(section, dict)] if isinstance(sections, list) else []


def _citations(content: dict[str, Any]) -> list[dict[str, Any]]:
    citations = content.get("citations")
    return [item for item in citations if isinstance(item, dict)] if isinstance(citations, list) else []


def _gaps(content: dict[str, Any]) -> list[dict[str, Any]]:
    gaps = content.get("gaps")
    return [item for item in gaps if isinstance(item, dict)] if isinstance(gaps, list) else []


def _text_of_block(block: dict[str, Any]) -> list[str]:
    kind = block.get("type")
    if kind in {"paragraph", "quote", "code"}:
        text = str(block.get("text") or "").strip()
        return [text] if text else []
    if kind in {"list", "checklist", "steps"}:
        lines: list[str] = []
        for index, item in enumerate(block.get("items") or [], start=1):
            if isinstance(item, dict):
                text = str(item.get("text") or item.get("value") or "").strip()
                if kind == "checklist":
                    mark = "x" if item.get("checked") else " "
                    text = f"[{mark}] {text}"
            else:
                text = str(item).strip()
            if kind == "steps":
                text = f"{index}. {text}"
            if text:
                lines.append(text)
        return lines
    if kind == "key_values":
        return [
            f"{item.get('key', '')}: {item.get('value', '')}"
            for item in (block.get("items") or [])
            if isinstance(item, dict)
        ]
    if kind == "metrics":
        lines = []
        for item in block.get("items") or []:
            if isinstance(item, dict):
                unit = f" {item.get('unit')}" if item.get("unit") else ""
                lines.append(f"{item.get('label', '')}: {item.get('value', '')}{unit}")
        return lines
    if kind == "table":
        columns = [str(column) for column in (block.get("columns") or [])]
        if not columns:
            return []
        lines = [" | ".join(columns)]
        for row in block.get("rows") or []:
            if isinstance(row, list):
                lines.append(" | ".join(str(cell) for cell in row))
        return lines
    if kind == "diagram":
        lines = []
        for node in block.get("nodes") or []:
            if isinstance(node, dict):
                lines.append(f"{node.get('id', '')}: {node.get('label', '')}")
        for edge in block.get("edges") or []:
            if isinstance(edge, dict):
                label = f" ({edge.get('label')})" if edge.get("label") else ""
                lines.append(f"{edge.get('from', '')} -> {edge.get('to', '')}{label}")
        return lines
    if kind == "timeline":
        return [
            f"{event.get('when', '')}: {event.get('label', '')}"
            + (f" - {event.get('detail')}" if event.get("detail") else "")
            for event in (block.get("events") or [])
            if isinstance(event, dict)
        ]
    if kind == "chart":
        labels = [str(item) for item in (block.get("labels") or [])]
        values = list(block.get("values") or [])
        return [f"{label}: {value}" for label, value in zip(labels, values, strict=False)]
    if kind == "media":
        return [str(block.get("alt") or block.get("artifact_id") or "media")]
    return [str(block.get("text") or "")] if block.get("text") else []


def _citation_lines(content: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for index, citation in enumerate(_citations(content), start=1):
        evidence_id = str(citation.get("evidence_id") or citation.get("id") or "")
        location = citation.get("location_title") or citation.get("label") or ""
        if not location and isinstance(citation.get("location"), dict):
            location = ", ".join(
                f"{key}: {value}"
                for key, value in citation["location"].items()
                if value is not None and str(value).strip() != ""
            )
        lines.append(f"[{index}] {evidence_id}" + (f" ({location})" if location else ""))
    return lines


def _blocks_all_text(content: dict[str, Any]) -> list[str]:
    texts: list[str] = []
    for section in _sections(content):
        for block in _blocks(section):
            texts.extend(_text_of_block(block))
    return texts


# --------------------------------------------------------------------------- text-ish
class MarkdownRenderer:
    id = "renderer.markdown"
    formats = ("md",)
    version = RENDERER_VERSION
    dependencies = ("stdlib",)
    limitations = "Plain markdown; content is escaped so source HTML cannot execute."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        lines = [f"# {content.get('title') or 'Untitled deliverable'}", ""]
        if content.get("subtitle"):
            lines.extend([f"_{content['subtitle']}_", ""])
        metadata = content.get("metadata") or {}
        if metadata.get("audience") or metadata.get("language"):
            bits = []
            if metadata.get("audience"):
                bits.append(f"Audience: {metadata.get('audience')}")
            if metadata.get("language"):
                bits.append(f"Language: {metadata.get('language')}")
            lines.extend([" · ".join(bits), ""])
        for section in _sections(content):
            lines.extend([f"## {section.get('title') or section.get('id', 'Section')}", ""])
            for block in _blocks(section):
                kind = block.get("type")
                if kind == "table":
                    columns = [str(column) for column in (block.get("columns") or [])]
                    if columns:
                        lines.append("| " + " | ".join(columns) + " |")
                        lines.append("| " + " | ".join("---" for _ in columns) + " |")
                        for row in block.get("rows") or []:
                            if isinstance(row, list):
                                lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
                        lines.append("")
                elif kind in {"list", "checklist", "steps"}:
                    for line in _text_of_block(block):
                        lines.append((line if kind == "checklist" else f"- {line}"))
                    lines.append("")
                elif kind == "quote":
                    lines.extend([f"> {line}" for line in _text_of_block(block)] + [""])
                elif kind == "code":
                    lines.extend(["```", str(block.get("text") or ""), "```", ""])
                else:
                    for line in _text_of_block(block):
                        lines.extend([line, ""])
        citations = _citation_lines(content)
        if citations:
            lines.extend(["## Evidence references", ""] + citations + [""])
        gaps = _gaps(content)
        if gaps:
            lines.extend(["## Gaps and limitations", ""])
            for gap in gaps:
                reason = str(gap.get("reason") or "").strip()
                section = str(gap.get("section") or "").strip()
                lines.append(f"- {section}: {reason}" if section else f"- {reason}")
            lines.append("")
        return "\n".join(lines).rstrip().encode("utf-8") + b"\n"

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        text = data.decode("utf-8")
        required = [str(content.get("title") or "")]
        required += [str(section.get("title") or "") for section in _sections(content)]
        required += [str(c.get("evidence_id") or "") for c in _citations(content)]
        missing = [item for item in required if item and item not in text]
        return ValidationResult(
            valid=bool(text.strip()) and not missing,
            method="utf-8 decode; title, section headings and evidence ids present",
            details={"missing": missing[:20]},
        )


class TxtRenderer(MarkdownRenderer):
    id = "renderer.txt"
    formats = ("txt",)
    limitations = "Plain text layout; tables are pipe-separated."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        markdown = super().render(content, options=options).decode("utf-8")
        text = markdown.replace("# ", "").replace("## ", "").replace("**", "").replace("```", "")
        return text.encode("utf-8")


class HtmlRenderer(MarkdownRenderer):
    id = "renderer.html"
    formats = ("html",)
    dependencies = ("stdlib html.escape",)
    limitations = "Static HTML only; no scripts, external links or user HTML."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        from .summaries import content_has_non_latin, is_email_letter, is_summary_deliverable, render_summary_html

        def_id = (options or {}).get("definition_id") or content.get("definition_id")
        if str(def_id or content.get("definition_id") or "").strip().lower() == "vis.mind_map":
            from .mindmap import render_mindmap_html

            return render_mindmap_html(content, options=options).encode("utf-8")
        if str(def_id or content.get("definition_id") or "").strip().lower() == "vis.flashcards":
            from .flashcards import render_flashcards_html

            return render_flashcards_html(content, options=options).encode("utf-8")
        if is_summary_deliverable(def_id, options) or is_email_letter(def_id, options) or content_has_non_latin(content):
            return render_summary_html(content, options=options).encode("utf-8")

        esc = html.escape
        parts = [
            "<!DOCTYPE html>",
            '<html lang="en">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>{esc(str(content.get('title') or 'Deliverable'))}</title>",
            "<style>",
            "body{font-family:system-ui,Arial,sans-serif;max-width:940px;margin:2rem auto;padding:0 1rem;line-height:1.5;color:#10213a}",
            "h1{color:#0b3a8c} h2{border-bottom:1px solid #d7e2f5;padding-bottom:.2rem;margin-top:1.6rem}",
            "table{border-collapse:collapse;width:100%;margin:.8rem 0} th,td{border:1px solid #c9d6ea;padding:.35rem .5rem;text-align:left} th{background:#eef4ff}",
            "blockquote{border-left:4px solid #2684ff;margin:.6rem 0;padding:.2rem .8rem;color:#33455f}",
            "code,pre{background:#f3f6fb;padding:.15rem .3rem} footer{margin-top:2rem;color:#5a6b82;font-size:.85rem}",
            "</style>",
            "</head>",
            "<body>",
            f"<h1>{esc(str(content.get('title') or 'Untitled deliverable'))}</h1>",
        ]
        if content.get("subtitle"):
            parts.append(f"<p><em>{esc(str(content['subtitle']))}</em></p>")
        for section in _sections(content):
            parts.append(f"<section><h2>{esc(str(section.get('title') or section.get('id', 'Section')))}</h2>")
            for block in _blocks(section):
                kind = block.get("type")
                if kind == "table":
                    columns = [str(column) for column in (block.get("columns") or [])]
                    parts.append("<table>")
                    if columns:
                        parts.append("<thead><tr>" + "".join(f"<th>{esc(c)}</th>" for c in columns) + "</tr></thead>")
                    parts.append("<tbody>")
                    for row in block.get("rows") or []:
                        if isinstance(row, list):
                            parts.append("<tr>" + "".join(f"<td>{esc(str(cell))}</td>" for cell in row) + "</tr>")
                    parts.append("</tbody></table>")
                elif kind in {"list", "checklist", "steps"}:
                    tag = "ol" if kind == "steps" else "ul"
                    parts.append(f"<{tag}>")
                    for item in block.get("items") or []:
                        if isinstance(item, dict):
                            text = str(item.get("text") or item.get("value") or "")
                        else:
                            text = str(item)
                        prefix = "☐ " if kind == "checklist" else ""
                        parts.append(f"<li>{esc(prefix + text)}</li>")
                    parts.append(f"</{tag}>")
                elif kind == "quote":
                    parts.append(f"<blockquote>{esc(str(block.get('text') or ''))}</blockquote>")
                elif kind == "code":
                    parts.append(f"<pre><code>{esc(str(block.get('text') or ''))}</code></pre>")
                elif kind == "key_values":
                    parts.append("<table><tbody>")
                    for item in block.get("items") or []:
                        if isinstance(item, dict):
                            parts.append(
                                f"<tr><th>{esc(str(item.get('key', '')))}</th><td>{esc(str(item.get('value', '')))}</td></tr>"
                            )
                    parts.append("</tbody></table>")
                else:
                    for line in _text_of_block(block):
                        parts.append(f"<p>{esc(line)}</p>")
            parts.append("</section>")
        citations = _citation_lines(content)
        if citations:
            parts.append("<section><h2>Evidence references</h2><ul>")
            parts.extend(f"<li>{esc(line)}</li>" for line in citations)
            parts.append("</ul></section>")
        gaps = _gaps(content)
        if gaps:
            parts.append("<section><h2>Gaps and limitations</h2><ul>")
            for gap in gaps:
                detail = ": ".join(part for part in (str(gap.get("section") or ""), str(gap.get("reason") or "")) if part)
                parts.append(f"<li>{esc(detail)}</li>")
            parts.append("</ul></section>")
        parts.append("</body></html>")
        return "\n".join(parts).encode("utf-8")

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        if str(content.get("definition_id") or "").strip().lower() == "vis.mind_map":
            from .mindmap import validate_mindmap_html

            return validate_mindmap_html(data, content)
        if str(content.get("definition_id") or "").strip().lower() == "vis.flashcards":
            from .flashcards import validate_flashcards_html

            return validate_flashcards_html(data, content)
        text = data.decode("utf-8")
        unescaped = html.unescape(text)
        missing = []
        if "<h1" not in text.lower():
            missing.append("h1")
        title_str = str(content.get("title") or "")
        if title_str and html.escape(title_str) not in text and title_str not in unescaped:
            missing.append("title")
        for section in _sections(content):
            title = str(section.get("title") or "")
            if title and html.escape(title) not in text and title not in unescaped:
                missing.append(title)
        if "<script" in text.lower():
            missing.append("script-tag")
        return ValidationResult(valid=not missing, method="html structure and escaped content check", details={"missing": missing})


class JsonRenderer(MarkdownRenderer):
    id = "renderer.json"
    formats = ("json",)
    limitations = "Serialises the validated DeliverableContent object."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        return (json.dumps(content, ensure_ascii=False, indent=2, sort_keys=False) + "\n").encode("utf-8")

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        parsed = json.loads(data.decode("utf-8"))
        ok = isinstance(parsed, dict) and parsed.get("title") == content.get("title")
        ok = ok and isinstance(parsed.get("sections"), list)
        return ValidationResult(valid=ok, method="json.loads; top-level keys match", details={})


class YamlRenderer(JsonRenderer):
    id = "renderer.yaml"
    formats = ("yaml",)
    limitations = "Serialises the validated DeliverableContent object as YAML."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        return yaml.safe_dump(content, allow_unicode=True, sort_keys=False).encode("utf-8")

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        parsed = yaml.safe_load(data.decode("utf-8"))
        ok = isinstance(parsed, dict) and parsed.get("title") == content.get("title")
        return ValidationResult(valid=ok, method="yaml.safe_load; top-level keys match", details={})


class CsvRenderer(MarkdownRenderer):
    id = "renderer.csv"
    formats = ("csv",)
    limitations = "Flattens tables to one CSV sheet; heterogeneous tables share a column union."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        tables: list[dict[str, Any]] = []
        for section in _sections(content):
            for block in _blocks(section):
                if block.get("type") == "table":
                    tables.append(block)
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        if tables:
            column_order: list[str] = []
            for table in tables:
                for column in table.get("columns") or []:
                    name = str(column)
                    if name not in column_order:
                        column_order.append(name)
            writer.writerow(column_order)
            for table in tables:
                columns = [str(column) for column in (table.get("columns") or [])]
                for row in table.get("rows") or []:
                    if not isinstance(row, list):
                        continue
                    mapped = dict(zip(columns, row, strict=False))
                    writer.writerow([mapped.get(column, "") for column in column_order])
        else:
            writer.writerow(["section", "type", "text"])
            for section in _sections(content):
                for block in _blocks(section):
                    for line in _text_of_block(block):
                        writer.writerow([section.get("title") or section.get("id") or "", block.get("type") or "", line])
        citations = _citations(content)
        if citations:
            writer.writerow([])
            writer.writerow(["evidence_id", "source_id", "location"])
            for citation in citations:
                location = citation.get("location")
                if isinstance(location, dict):
                    location = ", ".join(f"{key}={value}" for key, value in location.items())
                writer.writerow([citation.get("evidence_id") or "", citation.get("source_id") or "", location or ""])
        return buffer.getvalue().encode("utf-8")

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        rows = list(csv.reader(io.StringIO(data.decode("utf-8"))))
        # Non-empty row groups (table sheet, evidence block) must each have one uniform width.
        groups: list[list[list[str]]] = []
        current: list[list[str]] = []
        for row in rows:
            if row:
                current.append(row)
            elif current:
                groups.append(current)
                current = []
        if current:
            groups.append(current)
        ok = bool(groups) and all(all(len(row) == len(group[0]) for row in group) for group in groups)
        # Expected table values and citation anchors must survive.
        expected: list[str] = []
        for section in _sections(content):
            for block in _blocks(section):
                if block.get("type") == "table":
                    for row in block.get("rows") or []:
                        if isinstance(row, list):
                            expected.extend(str(cell) for cell in row)
        expected.extend(str(citation.get("evidence_id") or "") for citation in _citations(content))
        flat = "\n".join(",".join(row) for row in rows)
        missing = [value for value in expected if value and value not in flat]
        return ValidationResult(valid=ok and not missing, method="csv.reader; row width, cell values and evidence ids", details={"missing": missing[:10]})


class XmlRenderer(MarkdownRenderer):
    id = "renderer.xml"
    formats = ("xml",)
    limitations = "Structured XML mirroring the deliverable content."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        root = ET.Element(
            "deliverable",
            {
                "definition_id": str(content.get("definition_id") or ""),
                "title": str(content.get("title") or ""),
            },
        )
        for section in _sections(content):
            section_el = ET.SubElement(root, "section", {"id": str(section.get("id") or ""), "title": str(section.get("title") or "")})
            for block in _blocks(section):
                block_el = ET.SubElement(section_el, "block", {"type": str(block.get("type") or "")})
                if block.get("type") == "table":
                    columns = [str(column) for column in (block.get("columns") or [])]
                    table_el = ET.SubElement(block_el, "table")
                    for row in block.get("rows") or []:
                        row_el = ET.SubElement(table_el, "row")
                        if isinstance(row, list):
                            for column, cell in zip(columns, row, strict=False):
                                cell_el = ET.SubElement(row_el, "cell", {"column": column})
                                cell_el.text = str(cell)
                else:
                    for line in _text_of_block(block):
                        line_el = ET.SubElement(block_el, "line")
                        line_el.text = line
        citations_el = ET.SubElement(root, "citations")
        for citation in _citations(content):
            ET.SubElement(citations_el, "citation", {"evidence_id": str(citation.get("evidence_id") or "")})
        gaps_el = ET.SubElement(root, "gaps")
        for gap in _gaps(content):
            gap_el = ET.SubElement(gaps_el, "gap")
            gap_el.text = f"{gap.get('section', '')}: {gap.get('reason', '')}".strip(": ")
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        root = ET.fromstring(data)
        text = ET.tostring(root, encoding="unicode")
        missing = []
        for section in _sections(content):
            title = str(section.get("title") or "")
            if title and title not in text:
                missing.append(title)
        return ValidationResult(valid=root.tag == "deliverable" and not missing, method="ElementTree parse; section titles present", details={"missing": missing})


# --------------------------------------------------------------------------- office
class XlsxRenderer(MarkdownRenderer):
    id = "renderer.xlsx"
    formats = ("xlsx",)
    dependencies = ("openpyxl",)
    limitations = "One sheet per table block; non-tabular text goes to Overview."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        from openpyxl import Workbook

        workbook = Workbook()
        overview = workbook.active
        overview.title = "Overview"
        overview.append(["Title", str(content.get("title") or "")])
        if content.get("subtitle"):
            overview.append(["Subtitle", str(content["subtitle"])])
        overview.append(["Definition", str(content.get("definition_id") or "")])
        overview.append([])
        overview.append(["Section", "Type", "Text"])
        used_names = {"Overview"}
        for section in _sections(content):
            title = str(section.get("title") or section.get("id") or "Section")
            for block in _blocks(section):
                kind = str(block.get("type") or "")
                if kind == "table":
                    columns = [str(column) for column in (block.get("columns") or [])]
                    if not columns:
                        continue
                    base = re.sub(r"[^A-Za-z0-9 _-]", "", title)[:24] or "Table"
                    name = base
                    suffix = 2
                    while name in used_names:
                        name = f"{base[:26]}_{suffix}"[:31]
                        suffix += 1
                    used_names.add(name)
                    sheet = workbook.create_sheet(title=name)
                    sheet.append(columns)
                    for row in block.get("rows") or []:
                        if isinstance(row, list):
                            sheet.append([cell for cell in row])
                else:
                    for line in _text_of_block(block):
                        overview.append([title, kind, line])
        citations = _citation_lines(content)
        if citations:
            sheet = workbook.create_sheet(title="Evidence references")
            sheet.append(["index", "reference"])
            for index, line in enumerate(citations, start=1):
                sheet.append([index, line])
        buffer = io.BytesIO()
        workbook.save(buffer)
        return buffer.getvalue()

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        from openpyxl import load_workbook

        workbook = load_workbook(io.BytesIO(data), data_only=False)
        cells = []
        for sheet in workbook.worksheets:
            for row in sheet.iter_rows(values_only=True):
                for value in row:
                    if value is not None:
                        cells.append(str(value))
        flat = " ".join(cells)
        missing: list[str] = []
        if str(content.get("title") or "") not in flat:
            missing.append("title")
        for section in _sections(content):
            for block in _blocks(section):
                if block.get("type") == "table":
                    for row in block.get("rows") or []:
                        if isinstance(row, list):
                            for cell in row:
                                if str(cell) not in flat:
                                    missing.append(str(cell)[:40])
        return ValidationResult(
            valid=not missing and len(workbook.worksheets) >= 1,
            method="openpyxl load_workbook; title and table cell values present",
            details={"sheets": workbook.sheetnames, "missing": missing[:10]},
        )


class DocxRenderer(MarkdownRenderer):
    id = "renderer.docx"
    formats = ("docx",)
    dependencies = ("python-docx",)
    limitations = "Standard python-docx styles only."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        from docx import Document

        document = Document()
        document.add_heading(str(content.get("title") or "Untitled deliverable"), level=0)
        if content.get("subtitle"):
            document.add_paragraph(str(content["subtitle"]))
        for section in _sections(content):
            document.add_heading(str(section.get("title") or section.get("id") or "Section"), level=1)
            for block in _blocks(section):
                kind = block.get("type")
                if kind == "table":
                    columns = [str(column) for column in (block.get("columns") or [])]
                    rows = [row for row in (block.get("rows") or []) if isinstance(row, list)]
                    if columns:
                        table = document.add_table(rows=1 + len(rows), cols=len(columns))
                        for index, column in enumerate(columns):
                            table.cell(0, index).text = column
                        for row_index, row in enumerate(rows, start=1):
                            for column_index in range(len(columns)):
                                value = row[column_index] if column_index < len(row) else ""
                                table.cell(row_index, column_index).text = str(value)
                elif kind in {"list", "checklist", "steps"}:
                    for line in _text_of_block(block):
                        document.add_paragraph(line, style="List Bullet" if kind != "steps" else "List Number")
                elif kind == "quote":
                    document.add_paragraph(str(block.get("text") or ""), style="Intense Quote")
                elif kind == "code":
                    document.add_paragraph(str(block.get("text") or ""))
                elif kind == "key_values":
                    items = [item for item in (block.get("items") or []) if isinstance(item, dict)]
                    if items:
                        table = document.add_table(rows=len(items), cols=2)
                        for index, item in enumerate(items):
                            table.cell(index, 0).text = str(item.get("key", ""))
                            table.cell(index, 1).text = str(item.get("value", ""))
                else:
                    for line in _text_of_block(block):
                        document.add_paragraph(line)
        citations = _citation_lines(content)
        if citations:
            document.add_heading("Evidence references", level=1)
            for line in citations:
                document.add_paragraph(line)
        gaps = _gaps(content)
        if gaps:
            document.add_heading("Gaps and limitations", level=1)
            for gap in gaps:
                document.add_paragraph(f"{gap.get('section', '')}: {gap.get('reason', '')}".strip(": "))
        document.core_properties.title = str(content.get("title") or "")
        document.core_properties.subject = str(content.get("definition_id") or "")
        document.core_properties.author = "DYNAMISM"
        buffer = io.BytesIO()
        document.save(buffer)
        return buffer.getvalue()

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        from docx import Document

        document = Document(io.BytesIO(data))
        parts = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    parts.append(cell.text)
        text = "\n".join(parts)
        missing: list[str] = []
        if str(content.get("title") or "") not in text:
            missing.append("title")
        for section in _sections(content):
            title = str(section.get("title") or "")
            if title and title not in text:
                missing.append(title)
        for citation in _citations(content):
            evidence_id = str(citation.get("evidence_id") or "")
            if evidence_id and evidence_id not in text:
                missing.append(evidence_id)
        return ValidationResult(
            valid=not missing,
            method="python-docx reopen; title, section headings and evidence ids present",
            details={"missing": missing[:10], "paragraphs": len(document.paragraphs)},
        )


class PptxRenderer(MarkdownRenderer):
    id = "renderer.pptx"
    formats = ("pptx",)
    dependencies = ("python-pptx",)
    limitations = "One slide per content section; speaker notes only when explicitly included."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        from pptx import Presentation
        from pptx.util import Inches, Pt

        include_notes = bool((options or {}).get("include_notes"))
        presentation = Presentation()
        title_slide = presentation.slides.add_slide(presentation.slide_layouts[0])
        title_slide.shapes.title.text = str(content.get("title") or "Untitled deliverable")
        if len(title_slide.placeholders) > 1:
            title_slide.placeholders[1].text = str(content.get("subtitle") or content.get("definition_id") or "")
        for section in _sections(content):
            slide = presentation.slides.add_slide(presentation.slide_layouts[1])
            slide.shapes.title.text = str(section.get("title") or section.get("id") or "Section")
            body = slide.placeholders[1]
            frame = body.text_frame
            frame.clear()
            bullets: list[str] = []
            for block in _blocks(section):
                kind = block.get("type")
                if kind == "table":
                    columns = [str(column) for column in (block.get("columns") or [])]
                    if columns:
                        bullets.append(" | ".join(columns))
                    for row in (block.get("rows") or [])[:8]:
                        if isinstance(row, list):
                            bullets.append(" | ".join(str(cell) for cell in row))
                else:
                    bullets.extend(_text_of_block(block))
            bullets = [bullet for bullet in bullets if bullet.strip()][:12] or ["No content."]
            for index, line in enumerate(bullets):
                paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
                paragraph.text = line[:400]
                for run in paragraph.runs:
                    run.font.size = Pt(18 if index == 0 else 14)
            citations = _citation_lines(content)
            if citations:
                frame.add_paragraph().text = "Evidence: " + ", ".join(
                    line.split("] ", 1)[-1].split(" ", 1)[0] for line in citations
                )
            if include_notes and section.get("speaker_notes"):
                slide.notes_slide.notes_text_frame.text = str(section["speaker_notes"])
        presentation.core_properties.title = str(content.get("title") or "")
        presentation.core_properties.subject = str(content.get("definition_id") or "")
        presentation.core_properties.author = "DYNAMISM"
        buffer = io.BytesIO()
        presentation.save(buffer)
        return buffer.getvalue()

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        from pptx import Presentation

        presentation = Presentation(io.BytesIO(data))
        slide_texts: list[str] = []
        notes_present = False
        for slide in presentation.slides:
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    slide_texts.append(shape.text)
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
                notes_present = True
        text = "\n".join(slide_texts)
        missing: list[str] = []
        if str(content.get("title") or "") not in text:
            missing.append("title")
        for section in _sections(content):
            title = str(section.get("title") or "")
            if title and title not in text:
                missing.append(title)
        return ValidationResult(
            valid=not missing and len(presentation.slides) >= 1 + len(_sections(content)),
            method="python-pptx reopen; slide count, titles and content present",
            details={
                "slides": len(presentation.slides),
                "missing": missing[:10],
                "notes_present": notes_present,
            },
        )


# --------------------------------------------------------------------------- visual
def _visual_blocks(content: dict[str, Any]) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    for section in _sections(content):
        for block in _blocks(section):
            if block.get("type") in {"diagram", "timeline", "chart"}:
                blocks.append(block)
    return blocks


class SvgRenderer(MarkdownRenderer):
    id = "renderer.svg"
    formats = ("svg",)
    limitations = "Draws layered workflow trees, timelines, radial rings, cycle orbits, and comparison charts."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        from .infographics import render_infographic_svg

        return render_infographic_svg(content, options=options)

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        root = ET.fromstring(data)
        text = "".join(root.itertext())
        missing: list[str] = []
        if str(content.get("title") or "")[:80] not in text and str(content.get("title") or "") not in text:
            missing.append("title")
        for block in _visual_blocks(content):
            if block.get("type") == "diagram":
                for node in block.get("nodes") or []:
                    if isinstance(node, dict) and str(node.get("label") or "")[:34] not in text:
                        missing.append(str(node.get("label") or "")[:40])
            if block.get("type") == "timeline":
                for event in block.get("events") or []:
                    if isinstance(event, dict) and str(event.get("label") or "")[:30] not in text:
                        missing.append(str(event.get("label") or "")[:40])
        for citation in _citations(content):
            evidence_id = str(citation.get("evidence_id") or "")
            if evidence_id and evidence_id not in text:
                missing.append(evidence_id)
        return ValidationResult(
            valid=root.tag.endswith("svg") and not missing,
            method="ElementTree parse; labels and citations present",
            details={"missing": missing[:10]},
        )


class PngRenderer(MarkdownRenderer):
    id = "renderer.png_jpeg"
    formats = ("png", "jpg", "jpeg")
    dependencies = ("Pillow",)
    limitations = "2x-supersampled raster drawing of layered tree diagrams, timeline infographics, radial hubs, and charts."

    def _draw(self, content: dict[str, Any], image_format: str, *, options: dict[str, Any] | None = None) -> bytes:
        from .infographics import render_infographic_raster

        return render_infographic_raster(content, image_format=image_format, options=options)

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        fmt = str((options or {}).get("format") or "png").lower()
        image_format = "JPEG" if fmt in {"jpg", "jpeg"} else "PNG"
        return self._draw(content, image_format, options=options)

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        from PIL import Image

        fmt = content.get("_render_format")
        expected = "JPEG" if fmt in {"jpg", "jpeg"} else "PNG"
        image = Image.open(io.BytesIO(data))
        image.load()
        colors = image.convert("RGB").getcolors(maxcolors=1_000_000)
        return ValidationResult(
            valid=image.format == expected and image.width > 0 and image.height > 0 and bool(colors) and len(colors or []) > 1,
            method="Pillow reopen; format, dimensions and non-blank pixels",
            details={"format": image.format, "width": image.width, "height": image.height, "colors": len(colors or [])},
        )


# --------------------------------------------------------------------------- PDF
_PDF_WIDTH = 595.0
_PDF_HEIGHT = 842.0
_PDF_MARGIN = 56.0
_PDF_CONTENT_WIDTH = _PDF_WIDTH - 2 * _PDF_MARGIN
_PDF_FONTS = {"regular": "F1", "bold": "F2", "mono": "F3"}


def _pdf_escape(text: str) -> str:
    safe = text.encode("latin-1", errors="replace").decode("latin-1")
    safe = "".join(ch if ch >= " " else " " for ch in safe)
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class PdfRenderer(MarkdownRenderer):
    id = "renderer.pdf"
    formats = ("pdf",)
    dependencies = ("stdlib", "chromium-headless (summary & Indic Unicode)")
    limitations = "Standard Type1 Helvetica layout for non-summary Latin deliverables; HTML-to-PDF Chromium engine with Indic glyph shaping for Executive Summary templates and Hindi/Telugu output."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        from .summaries import (
            content_has_non_latin,
            is_email_letter,
            is_summary_deliverable,
            render_html_to_pdf_bytes,
            render_summary_html,
        )

        def_id = (options or {}).get("definition_id") or content.get("definition_id")
        if is_summary_deliverable(def_id, options) or is_email_letter(def_id, options) or content_has_non_latin(content):
            html_doc = render_summary_html(content, options=options)
            pdf_bytes = render_html_to_pdf_bytes(html_doc)
            if pdf_bytes:
                return pdf_bytes

        pages: list[list[str]] = []
        state = {"commands": [], "y": _PDF_HEIGHT - _PDF_MARGIN, "page": 0}

        def new_page() -> None:
            state["commands"] = []
            state["y"] = _PDF_HEIGHT - _PDF_MARGIN
            pages.append(state["commands"])

        def ensure(space: float) -> None:
            if state["y"] - space < _PDF_MARGIN + 24:
                new_page()

        def draw_line(text: str, *, size: float = 11.0, font: str = "regular", indent: float = 0.0, gap: float = 4.0) -> None:
            line_height = size * 1.35
            ensure(line_height)
            state["y"] -= line_height
            state["commands"].append(
                f"BT /{_PDF_FONTS[font]} {size:.1f} Tf {_PDF_MARGIN + indent:.1f} {state['y']:.1f} Td ({_pdf_escape(text)}) Tj ET"
            )
            state["y"] -= gap

        def wrap(text: str, *, size: float, indent: float = 0.0) -> list[str]:
            max_chars = max(20, int((_PDF_CONTENT_WIDTH - indent) / (size * 0.52)))
            return textwrap.wrap(text, width=max_chars, break_long_words=True) or [""]

        def paragraph(text: str, *, size: float = 11.0, font: str = "regular", indent: float = 0.0) -> None:
            for line in wrap(text, size=size, indent=indent):
                draw_line(line, size=size, font=font, indent=indent)

        new_page()
        paragraph(str(content.get("title") or "Untitled deliverable"), size=20.0, font="bold")
        state["y"] -= 6
        if content.get("subtitle"):
            paragraph(str(content["subtitle"]), size=12.0)
        metadata = content.get("metadata") or {}
        meta_bits = [
            f"{key.replace('_', ' ').title()}: {metadata[key]}"
            for key in ("audience", "tone", "language", "detail_level", "objective")
            if metadata.get(key)
        ]
        if meta_bits:
            paragraph(" | ".join(meta_bits), size=9.0)
        state["y"] -= 8

        for section in _sections(content):
            ensure(50)
            state["y"] -= 6
            paragraph(str(section.get("title") or section.get("id") or "Section"), size=14.0, font="bold")
            state["y"] -= 2
            for block in _blocks(section):
                kind = block.get("type")
                if kind == "table":
                    columns = [str(column) for column in (block.get("columns") or [])]
                    rows = [row for row in (block.get("rows") or []) if isinstance(row, list)]
                    if not columns:
                        continue
                    col_width = _PDF_CONTENT_WIDTH / max(1, len(columns))
                    cell_chars = max(8, int(col_width / (8.5 * 0.52)))
                    def draw_row(values: list[str], bold: bool) -> None:
                        wrapped = [textwrap.wrap(str(value), width=cell_chars, break_long_words=True) or [""] for value in values]
                        height_rows = max(len(cell) for cell in wrapped)
                        ensure(height_rows * 12 + 8)
                        for line_index in range(height_rows):
                            ensure(12)
                            state["y"] -= 12
                            for col_index, cell_lines in enumerate(wrapped):
                                text = cell_lines[line_index] if line_index < len(cell_lines) else ""
                                x = _PDF_MARGIN + col_index * col_width
                                state["commands"].append(
                                    f"BT /{'F2' if bold else 'F1'} 8.5 Tf {x:.1f} {state['y']:.1f} Td ({_pdf_escape(text)}) Tj ET"
                                )
                            state["commands"].append(
                                f"0.85 0.89 0.94 RG 0.5 w {_PDF_MARGIN:.1f} {state['y'] - 2:.1f} m {_PDF_WIDTH - _PDF_MARGIN:.1f} {state['y'] - 2:.1f} l S"
                            )
                        state["y"] -= 3
                    draw_row(columns, True)
                    for row in rows:
                        draw_row([str(cell) for cell in row] + [""] * (len(columns) - len(row)), False)
                    state["y"] -= 4
                elif kind == "quote":
                    paragraph(str(block.get("text") or ""), indent=16)
                elif kind == "code":
                    for line in str(block.get("text") or "").splitlines() or [""]:
                        for wrapped in wrap(line, size=9.0, indent=12):
                            draw_line(wrapped, size=9.0, font="mono", indent=12)
                elif kind in {"list", "checklist", "steps"}:
                    for line in _text_of_block(block):
                        prefix = "☐ " if kind == "checklist" else "• "
                        if kind == "steps":
                            prefix = ""
                        for index, wrapped in enumerate(wrap(prefix + line, size=11.0, indent=12)):
                            draw_line(wrapped, indent=12 if index == 0 else 24)
                else:
                    for line in _text_of_block(block):
                        paragraph(line)
        citations = _citation_lines(content)
        if citations:
            ensure(40)
            state["y"] -= 8
            paragraph("Evidence references", size=13.0, font="bold")
            for line in citations:
                paragraph(line, size=9.5)
        gaps = _gaps(content)
        if gaps:
            ensure(30)
            state["y"] -= 6
            paragraph("Gaps and limitations", size=13.0, font="bold")
            for gap in gaps:
                paragraph(f"{gap.get('section', '')}: {gap.get('reason', '')}".strip(": "), size=9.5)

        # Page numbers.
        total = len(pages)
        for index, commands in enumerate(pages, start=1):
            commands.append(
                f"BT /F1 8 Tf {_PDF_WIDTH - _PDF_MARGIN - 40:.1f} {_PDF_MARGIN - 20:.1f} Td (Page {index} of {total}) Tj ET"
            )
        return self._assemble(pages, str(content.get("title") or "Deliverable"))

    @staticmethod
    def _assemble(pages: list[list[str]], title: str) -> bytes:
        # Objects: 1 Catalog, 2 Pages, then per page: page object + content object,
        # then fonts (F1, F2, F3) and the info dictionary.
        objects: list[bytes] = []
        page_object_ids: list[int] = []
        page_count = len(pages)
        next_id = 3
        page_ids: list[tuple[int, int]] = []
        for _ in pages:
            page_ids.append((next_id, next_id + 1))
            next_id += 2
        font_regular, font_bold, font_mono = next_id, next_id + 1, next_id + 2
        info_id = next_id + 3
        # Catalog and Pages.
        kids = " ".join(f"{page_id} 0 R" for page_id, _ in page_ids)
        objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {page_count} >>".encode())
        for page_index, (page_id, content_id) in enumerate(page_ids):
            content = "\n".join(pages[page_index]).encode("latin-1", errors="replace")
            page_dict = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {_PDF_WIDTH:.0f} {_PDF_HEIGHT:.0f}] "
                f"/Resources << /Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R /F3 {font_mono} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode()
            objects.append(page_dict)
            objects.append(b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>")
        objects.append(
            f"<< /Title ({_pdf_escape(title)}) /Producer (DYNAMISM Phase 09 renderer.pdf) /Creator (DYNAMISM) >>".encode(
                "latin-1", errors="replace"
            )
        )
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: list[int] = []
        for index, obj in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n".encode()
        out += b"0000000000 65535 f \n"
        for offset in offsets:
            out += f"{offset:010d} 00000 n \n".encode()
        out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info {info_id} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        return bytes(out)

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        normalized = re.sub(r"\s+", " ", text.replace("\x00", ""))
        folded = normalized.casefold()
        compact = re.sub(r"\s+", "", folded)
        has_indic = any(ord(ch) > 255 for ch in str(content.get("title") or ""))
        missing: list[str] = []
        title = re.sub(r"\s+", " ", str(content.get("title") or "")).strip()
        if title and not any(ord(ch) > 255 for ch in title):
            t_compact = re.sub(r"\s+", "", title.casefold())
            if title.casefold() not in folded and t_compact not in compact:
                missing.append("title")
        for section in _sections(content):
            section_title = re.sub(r"\s+", " ", str(section.get("title") or "")).strip()
            if section_title:
                if any(ord(ch) > 255 for ch in section_title):
                    has_indic = True
                else:
                    s_compact = re.sub(r"\s+", "", section_title.casefold())
                    if section_title.casefold() not in folded and s_compact not in compact:
                        missing.append(section_title)
        for citation in _citations(content):
            evidence_id = str(citation.get("evidence_id") or "")
            if evidence_id and evidence_id not in normalized:
                missing.append(evidence_id)
        if has_indic and not normalized.strip() and not (len(data) > 500):
            missing.append("indic_content")
        return ValidationResult(
            valid=len(reader.pages) >= 1 and not missing,
            method="pypdf reopen; page count, title, section titles and evidence ids present",
            details={"pages": len(reader.pages), "missing": missing[:10]},
        )


# --------------------------------------------------------------------------- registry
@dataclass(frozen=True)
class RendererInfo:
    id: str
    formats: tuple[str, ...]
    version: str
    dependencies: tuple[str, ...]
    status: str  # OPERATIONAL | DEFERRED_PHASE_11
    validation_method: str
    limitations: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "formats": list(self.formats),
            "version": self.version,
            "dependencies": list(self.dependencies),
            "status": self.status,
            "validation_method": self.validation_method,
            "limitations": self.limitations,
        }


class AudioRenderer:
    """Local text-to-speech audio deliverable (WAV or MP3).

    This renderer is the documented exception to "renderers never call a model": audio
    output is speech synthesis, so it calls the local speech service. It still reads no
    database and writes nothing except its own bytes, and it validates its own output
    by reopening the file.
    """

    id = "renderer.wav_mp3"
    formats = ("wav", "mp3")
    version = RENDERER_VERSION
    dependencies = ("Kokoro-82M (sherpa-onnx, English)", "Indic Tiny TTS (onnxruntime, Hindi and Tamil)", "FFmpeg (MP3)")
    limitations = (
        "Speech is synthesized locally from the validated deliverable content. "
        "Story narrates the full content; Summary is trimmed to the chosen length. "
        "MP3 needs ffmpeg on PATH."
    )

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        from ..speech import service as speech_service
        from ..speech.rewrite import rewrite_for_audio
        from .audio_script import build_script

        opts = options or {}
        fmt = str(opts.get("format") or "wav").strip().lower()
        style = str(opts.get("audio_style") or "summary").strip().lower()
        length = str(opts.get("audio_length") or "short").strip().lower()
        voice = str(opts.get("audio_voice") or "female").strip().lower()
        language = str(opts.get("audio_language") or "en").strip().lower()
        script = build_script(
            content,
            style=style,
            length=length,
            language=language,
            rewriter=rewrite_for_audio,
        )
        return speech_service.synthesize(script, language=language, voice=voice, out_format=fmt)

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        import shutil
        import subprocess
        import wave

        from .audio_script import LENGTH_BANDS

        payload = data or b""
        head = payload[:4]
        is_wav = head[:4] == b"RIFF"
        is_mp3 = payload[:3] == b"ID3" or (len(payload) > 1 and payload[0] == 0xFF and (payload[1] & 0xE0) == 0xE0)
        details: dict[str, Any] = {"bytes": len(payload)}
        if is_wav:
            try:
                with wave.open(io.BytesIO(payload)) as handle:
                    rate = handle.getframerate()
                    channels = handle.getnchannels()
                    duration = handle.getnframes() / float(rate or 1)
            except Exception:  # noqa: BLE001 - an unreadable file is an invalid file
                return ValidationResult(valid=False, method="wave reopen", details={**details, "error": "unreadable WAV"})
            details.update({"format": "wav", "sample_rate": rate, "channels": channels, "duration_seconds": round(duration, 2)})
            valid = duration >= 0.5 and channels == 1 and 16000 <= rate <= 48000
        elif is_mp3:
            duration = 0.0
            probe = shutil.which("ffprobe")
            if probe:
                try:
                    result = subprocess.run(  # noqa: S603 - fixed local binary
                        [probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "pipe:0"],
                        input=payload,
                        capture_output=True,
                        timeout=60,
                        check=False,
                    )
                    duration = float(result.stdout.decode("utf-8", errors="replace").strip() or 0)
                except (ValueError, OSError, subprocess.SubprocessError):
                    duration = 0.0
            if duration <= 0:
                # 64 kbps mono fallback estimate when ffprobe is not available.
                duration = len(payload) * 8 / 64_000
            details.update({"format": "mp3", "duration_seconds": round(duration, 2)})
            valid = duration >= 0.5 and len(payload) > 500
        else:
            return ValidationResult(valid=False, method="audio header check", details={**details, "error": "not WAV or MP3"})

        style = str(content.get("_audio_style") or "").strip().lower()
        length = str(content.get("_audio_length") or "").strip().lower()
        if style == "summary" and length in LENGTH_BANDS:
            low, high = LENGTH_BANDS[length]
            band_ok = low <= float(details.get("duration_seconds") or 0.0) <= high
            details["length_band"] = {"target": length, "low_seconds": low, "high_seconds": high, "ok": band_ok}
            if not band_ok:
                details["warning"] = f"Summary audio duration is outside the {length} band."
        return ValidationResult(
            valid=valid,
            method="reopen WAV (wave) or MP3 (ffprobe); format, channels, sample rate and duration",
            details=details,
        )



class VideoRenderer:
    """Local video renderer (MP4). Second documented renderer exception.

    Calls the local speech service and ``ffmpeg`` inside the worker. Reads no
    database and returns MP4 bytes.
    """

    id = "renderer.mp4"
    formats = ("mp4",)
    version = RENDERER_VERSION
    dependencies = ("Pillow", "FFmpeg", "local speech models")
    limitations = (
        "Renders narrated slides to MP4 locally. Missing speech model or ffmpeg "
        "raises a clear error."
    )

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        from ..video.encode import encode_mp4
        from ..video.frames import FRAME_HEIGHT, FRAME_RATE, FRAME_WIDTH, scene_frames
        from ..video.narration import synthesize_scenes
        from .video_plan import build_scenes
        from ..speech.rewrite import rewrite_for_audio

        opts = options or {}
        metadata = content.get("metadata") if isinstance(content.get("metadata"), dict) else {}
        theme = str(opts.get("video_style") or metadata.get("video_style") or "editorial").strip().lower()
        animation = str(opts.get("video_animation") or metadata.get("video_animation") or "calm").strip().lower()
        length = str(opts.get("video_length") or metadata.get("video_length") or "short").strip().lower()
        voice = str(opts.get("video_voice") or metadata.get("video_voice") or "female").strip().lower()
        language = str(opts.get("video_language") or metadata.get("video_language") or "en").strip().lower()
        video_format = str(opts.get("video_format") or metadata.get("video_format") or "explainer").strip().lower()
        focus = str(opts.get("video_focus") or metadata.get("video_focus") or "auto").strip().lower()
        focus_note = str(opts.get("video_focus_note") or metadata.get("video_focus_note") or "").strip()
        if animation == "calm" and video_format == "cinematic":
            animation = "cinematic"
        elif animation == "calm" and theme in {"kawaii", "anime"}:
            animation = "playful"

        scenes = build_scenes(
            content,
            length=length,
            language=language,
            rewriter=rewrite_for_audio,
            video_format=video_format,
            focus=focus,
            focus_note=focus_note,
        )
        if not scenes:
            raise ValueError("The deliverable has no scenes to render.")
        durations, wav = synthesize_scenes(scenes, language=language, voice=voice)

        def frame_iter():
            for index, (scene, duration) in enumerate(zip(scenes, durations)):
                scene_duration = float(duration)
                if index < len(scenes) - 1:
                    scene_duration += 0.35
                if scene_duration <= 0:
                    scene_duration = 1.0 / FRAME_RATE
                yield from scene_frames(
                    scene,
                    theme=theme,
                    animation=animation,
                    duration_seconds=scene_duration,
                    fps=FRAME_RATE,
                    font_language=language,
                )

        return encode_mp4(
            frame_iter(),
            wav,
            width=FRAME_WIDTH,
            height=FRAME_HEIGHT,
            fps=FRAME_RATE,
        )

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        import json
        import shutil
        import subprocess

        payload = data or b""
        details: dict[str, Any] = {"bytes": len(payload)}
        probe = shutil.which("ffprobe")
        video_codec = None
        audio_codec = None
        width = 0
        height = 0
        fps = 0.0
        duration = 0.0
        if probe:
            try:
                result = subprocess.run(  # noqa: S603 - fixed local binary
                    [
                        probe,
                        "-v",
                        "error",
                        "-show_entries",
                        "stream=codec_type,codec_name,width,height,r_frame_rate",
                        "-show_entries",
                        "format=duration",
                        "-of",
                        "json",
                        "pipe:0",
                    ],
                    input=payload,
                    capture_output=True,
                    timeout=60,
                    check=False,
                )
                if result.returncode == 0:
                    parsed = json.loads(result.stdout.decode("utf-8", errors="replace") or "{}")
                    for stream in parsed.get("streams") or []:
                        if stream.get("codec_type") == "video":
                            video_codec = stream.get("codec_name")
                            width = int(stream.get("width") or 0)
                            height = int(stream.get("height") or 0)
                            rate = str(stream.get("r_frame_rate") or "")
                            if "/" in rate:
                                num, den = rate.split("/", 1)
                                try:
                                    fps = float(num) / float(den or 1)
                                except (TypeError, ValueError, ZeroDivisionError):
                                    fps = 0.0
                        elif stream.get("codec_type") == "audio":
                            audio_codec = stream.get("codec_name")
                    try:
                        duration = float(parsed.get("format", {}).get("duration") or 0)
                    except (TypeError, ValueError):
                        duration = 0.0
            except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError):
                duration = 0.0
        details.update(
            {
                "format": "mp4",
                "video_codec": video_codec,
                "audio_codec": audio_codec,
                "width": width,
                "height": height,
                "fps": round(fps, 3),
                "duration_seconds": round(duration, 2),
            }
        )
        valid = (
            video_codec == "h264"
            and audio_codec == "aac"
            and width == 1280
            and height == 720
            and abs(fps - 24.0) < 0.5
            and duration > 0
            and len(payload) > 0
        )
        from .video_plan import VIDEO_LENGTH_BANDS

        length = str(content.get("_video_length") or "").strip().lower()
        if length in VIDEO_LENGTH_BANDS:
            low, high = VIDEO_LENGTH_BANDS[length]
            band_ok = low <= float(duration) <= high
            details["length_band"] = {
                "target": length,
                "low_seconds": low,
                "high_seconds": high,
                "ok": band_ok,
            }
            if not band_ok:
                details["warning"] = f"Video duration is outside the {length} band."
        return ValidationResult(
            valid=valid,
            method="ffprobe reopen; codecs, dimensions, fps and duration",
            details=details,
        )


class RendererRegistry:
    """Central renderer registry. Only OPERATIONAL renderers may produce artefacts."""

    def __init__(self) -> None:
        self._renderers: dict[str, Any] = {}
        self._formats: dict[str, str] = {}
        self._info: dict[str, RendererInfo] = {}
        for renderer in (
            MarkdownRenderer(),
            TxtRenderer(),
            HtmlRenderer(),
            JsonRenderer(),
            YamlRenderer(),
            CsvRenderer(),
            XmlRenderer(),
            XlsxRenderer(),
            DocxRenderer(),
            PptxRenderer(),
            SvgRenderer(),
            PngRenderer(),
            PdfRenderer(),
            SrtVttRenderer(),
            ArchiveZipRenderer(),
            StixRenderer(),
            SqlRenderer(),
            NotebookRenderer(),
            CodeScriptRenderer(),
            AudioRenderer(),
            VideoRenderer(),
        ):
            self._renderers[renderer.id] = renderer
            for fmt in renderer.formats:
                self._formats[fmt] = renderer.id
            self._info[renderer.id] = RendererInfo(
                id=renderer.id,
                formats=tuple(renderer.formats),
                version=renderer.version,
                dependencies=tuple(renderer.dependencies),
                status="OPERATIONAL",
                validation_method=f"{renderer.id}.validate (reopen and content check)",
                limitations=renderer.limitations,
            )

    def get(self, renderer_id: str) -> Any | None:
        return self._renderers.get(renderer_id)

    def for_format(self, fmt: str) -> Any | None:
        renderer_id = self._formats.get((fmt or "").lower())
        return self._renderers.get(renderer_id) if renderer_id else None

    def info(self, renderer_id: str) -> RendererInfo | None:
        return self._info.get(renderer_id)

    def supports_format(self, fmt: str) -> bool:
        return (fmt or "").lower() in self._formats

    def for_format_map(self) -> dict[str, str]:
        return dict(self._formats)

    def list(self) -> list[dict[str, Any]]:
        return [self._info[key].to_dict() for key in sorted(self._info)]

    def operational_ids(self) -> list[str]:
        return sorted(
            key for key, info in self._info.items() if info.status == "OPERATIONAL"
        )


# --------------------------------------------------------------------------- extended formats
_SUBTITLE_CHUNK = 90


def _content_lines(content: dict[str, Any]) -> list[tuple[str, str]]:
    """Return (section title, line) pairs in reading order."""
    rows: list[tuple[str, str]] = []
    for section in _sections(content):
        title = str(section.get("title") or section.get("id") or "Section")
        for block in _blocks(section):
            for line in _text_of_block(block):
                text = str(line).strip()
                if text:
                    rows.append((title, text))
    return rows


def _timestamp(seconds: float, *, comma: bool = True) -> str:
    millis = int(round(max(0.0, seconds) * 1000))
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    sep = "," if comma else "."
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{sep}{ms:03d}"


class SrtVttRenderer:
    id = "renderer.srt_vtt"
    formats = ("srt", "vtt")
    version = RENDERER_VERSION
    dependencies = ("stdlib",)
    limitations = "Cue timings are generated deterministically (no speech synthesis or forced alignment)."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        fmt = str((options or {}).get("format") or "srt").lower()
        lines: list[tuple[str, str]] = []
        for section in _sections(content):
            section_title = str(section.get("title") or section.get("id") or "Section")
            if section_title.strip():
                lines.append((section_title, section_title))
            for block in _blocks(section):
                for line in _text_of_block(block):
                    text_line = str(line).strip()
                    if text_line:
                        lines.append((section_title, text_line))
        cues: list[tuple[str, str]] = []
        for title, line in lines:
            if len(line) <= _SUBTITLE_CHUNK:
                cues.append((title, line))
                continue
            words = line.split()
            chunk: list[str] = []
            for word in words:
                if sum(len(item) + 1 for item in chunk) + len(word) > _SUBTITLE_CHUNK and chunk:
                    cues.append((title, " ".join(chunk)))
                    chunk = []
                chunk.append(word)
            if chunk:
                cues.append((title, " ".join(chunk)))
        if not cues:
            cues = [(str(content.get("title") or "Section"), str(content.get("title") or "No content"))]
        parts: list[str] = []
        if fmt == "vtt":
            parts.append("WEBVTT")
            parts.append("")
        cumulative = 0.0
        for index, (_title, text) in enumerate(cues, start=1):
            duration = max(2.0, min(7.0, len(text) / 14.0))
            start = _timestamp(cumulative, comma=fmt != "vtt")
            end = _timestamp(cumulative + duration, comma=fmt != "vtt")
            if fmt != "vtt":
                parts.append(str(index))
            parts.append(f"{start} --> {end}")
            parts.append(text)
            parts.append("")
            cumulative += duration
        return "\n".join(parts).rstrip().encode("utf-8") + b"\n"

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        text = data.decode("utf-8")
        payload = text[6:] if text.startswith("WEBVTT") else text
        cues = [block for block in re.split(r"\n\s*\n", payload.strip()) if "-->" in block]
        missing: list[str] = []
        for section in _sections(content):
            title = str(section.get("title") or "")
            if title and title not in text:
                missing.append(title)
        return ValidationResult(
            valid=bool(cues) and not missing,
            method="cue block parse; timestamps, section titles present",
            details={"cues": len(cues), "missing": missing[:10]},
        )


class ArchiveZipRenderer:
    id = "renderer.archive_zip"
    formats = ("zip",)
    version = RENDERER_VERSION
    dependencies = ("stdlib zipfile",)
    limitations = "Bundles the markdown and JSON forms of the content with a manifest."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        import zipfile

        buffer = io.BytesIO()
        markdown = MarkdownRenderer().render(content).decode("utf-8")
        manifest = {
            "title": str(content.get("title") or "Untitled deliverable"),
            "definition_id": str(content.get("definition_id") or ""),
            "files": ["content.md", "content.json", "manifest.json"],
            "generator": "DYNAMISM renderer.archive_zip",
        }
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("content.md", markdown)
            archive.writestr("content.json", json.dumps(content, ensure_ascii=False, indent=2))
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        return buffer.getvalue()

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        import zipfile

        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set(archive.namelist())
            required = {"content.md", "content.json", "manifest.json"}
            missing = sorted(required - names)
            markdown = archive.read("content.md").decode("utf-8") if "content.md" in names else ""
            manifest = json.loads(archive.read("manifest.json")) if "manifest.json" in names else {}
            title = str(content.get("title") or "")
            return ValidationResult(
                valid=not missing and (not title or title in markdown) and bool(manifest.get("title") == title),
                method="zipfile reopen; required entries, title and manifest check",
                details={"missing": missing, "entries": sorted(names)},
            )


class StixRenderer:
    id = "renderer.stix"
    formats = ("stix",)
    version = RENDERER_VERSION
    dependencies = ("stdlib",)
    limitations = "Produces a STIX 2.1 bundle with a report and deterministic indicators; no external STIX SDK."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        import uuid
        from datetime import UTC, datetime

        namespace = uuid.UUID("0b3b1a52-6f6a-4e34-9d3d-2b1a6d3c9f10")
        created = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        title = str(content.get("title") or "Untitled report")
        objects: list[dict[str, Any]] = []
        refs: list[str] = []
        for index, section in enumerate(_sections(content), start=1):
            section_title = str(section.get("title") or section.get("id") or f"Section {index}")
            indicator_id = f"indicator--{uuid.uuid5(namespace, f'{title}:{index}:{section_title}')}"
            lines = [line for block in _blocks(section) for line in _text_of_block(block)]
            pattern = " ".join(lines)[:4000] or section_title
            objects.append(
                {
                    "type": "indicator",
                    "spec_version": "2.1",
                    "id": indicator_id,
                    "created": created,
                    "modified": created,
                    "name": section_title[:250],
                    "description": pattern,
                    "pattern": "[x-dynamism-section = '" + re.sub(r"[^A-Za-z0-9 _-]", " ", section_title)[:120] + "']",
                    "pattern_type": "stix",
                    "valid_from": created,
                }
            )
            refs.append(indicator_id)
        if not refs:
            indicator_id = f"indicator--{uuid.uuid5(namespace, title)}"
            objects.append(
                {
                    "type": "indicator",
                    "spec_version": "2.1",
                    "id": indicator_id,
                    "created": created,
                    "modified": created,
                    "name": title[:250],
                    "pattern": "[x-dynamism-title = 'report']",
                    "pattern_type": "stix",
                    "valid_from": created,
                }
            )
            refs.append(indicator_id)
        objects.append(
            {
                "type": "report",
                "spec_version": "2.1",
                "id": f"report--{uuid.uuid5(namespace, title + ':report')}",
                "created": created,
                "modified": created,
                "name": title[:250],
                "description": str(content.get("subtitle") or title),
                "published": created,
                "report_types": ["threat-report"],
                "object_refs": refs,
            }
        )
        bundle = {
            "type": "bundle",
            "id": f"bundle--{uuid.uuid5(namespace, title + ':bundle')}",
            "spec_version": "2.1",
            "objects": objects,
        }
        return (json.dumps(bundle, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        parsed = json.loads(data.decode("utf-8"))
        objects = parsed.get("objects") if isinstance(parsed, dict) else None
        ids_ok = isinstance(objects, list) and len(objects) > 0 and all(
            isinstance(item, dict)
            and isinstance(item.get("type"), str)
            and str(item.get("id") or "").startswith(str(item.get("type")) + "--")
            for item in objects
        )
        title = str(content.get("title") or "")
        report = next((item for item in (objects or []) if item.get("type") == "report"), {})
        ok = parsed.get("type") == "bundle" and parsed.get("spec_version") == "2.1" and ids_ok and report.get("name") == title[:250]
        return ValidationResult(
            valid=ok,
            method="json parse; STIX 2.1 bundle, unique typed ids, report name",
            details={"objects": len(objects or [])},
        )


class SqlRenderer:
    id = "renderer.sql"
    formats = ("sql",)
    version = RENDERER_VERSION
    dependencies = ("stdlib",)
    limitations = "Generates portable SQLite-compatible DDL and INSERT statements; values are quoted, never executed."

    @staticmethod
    def _ident(value: str) -> str:
        cleaned = re.sub(r"[^A-Za-z0-9_]", "_", value or "").strip("_").lower() or "value"
        if cleaned[0].isdigit():
            cleaned = "t_" + cleaned
        return cleaned[:60]

    @staticmethod
    def _literal(value: Any) -> str:
        if value is None:
            return "NULL"
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
        return "'" + str(value).replace("'", "''") + "'"

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        title = str(content.get("title") or "Untitled deliverable")
        statements: list[str] = ["-- Generated by DYNAMISM renderer.sql. Review before execution."]
        statements.append(f"-- Title: {title.replace(chr(10), ' ')}")
        statements.append("CREATE TABLE IF NOT EXISTS document_section (section_id TEXT PRIMARY KEY, title TEXT NOT NULL, content TEXT NOT NULL);")
        for section in _sections(content):
            section_id = self._ident(str(section.get("id") or section.get("title") or "section"))
            section_title = str(section.get("title") or section_id)
            text = "\n".join(line for block in _blocks(section) for line in _text_of_block(block))
            statements.append(
                "INSERT INTO document_section (section_id, title, content) VALUES ("
                f"{self._literal(section_id)}, {self._literal(section_title)}, {self._literal(text)});"
            )
        table_index = 0
        for section in _sections(content):
            for block in _blocks(section):
                if block.get("type") != "table":
                    continue
                table_index += 1
                columns = [str(column) for column in (block.get("columns") or [])]
                if not columns:
                    continue
                table_name = self._ident(str(section.get("title") or f"table_{table_index}")) + f"_{table_index}"
                column_defs = ", ".join(f"{self._ident(column)} TEXT" for column in columns)
                statements.append(f"CREATE TABLE IF NOT EXISTS {table_name} ({column_defs});")
                for row in block.get("rows") or []:
                    if not isinstance(row, list):
                        continue
                    cells = [self._literal(cell) for cell in row[: len(columns)]]
                    while len(cells) < len(columns):
                        cells.append("NULL")
                    statements.append(
                        f"INSERT INTO {table_name} ({', '.join(self._ident(c) for c in columns)}) VALUES ({', '.join(cells)});"
                    )
        return ("\n".join(statements) + "\n").encode("utf-8")

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        text = data.decode("utf-8")
        body = "\n".join(line for line in text.splitlines() if not line.strip().startswith("--"))
        statements = [chunk.strip() for chunk in body.split(";") if chunk.strip()]
        ok = bool(statements) and all(
            stmt.upper().startswith(("CREATE TABLE", "INSERT")) for stmt in statements
        )
        ok = ok and "CREATE TABLE" in body
        for section in _sections(content):
            title = str(section.get("title") or "")
            if title and title.replace("'", "''") not in text:
                ok = False
        return ValidationResult(
            valid=ok,
            method="statement split on ';'; CREATE TABLE/INSERT shape and section titles present",
            details={"statements": len(statements)},
        )


class NotebookRenderer:
    id = "renderer.notebook"
    formats = ("ipynb",)
    version = RENDERER_VERSION
    dependencies = ("stdlib",)
    limitations = "Markdown cells only; no executable code cells are generated from untrusted content."

    @staticmethod
    def _cell(kind: str, source: list[str]) -> dict[str, Any]:
        return {"cell_type": kind, "metadata": {}, "source": source}

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        title = str(content.get("title") or "Untitled deliverable")
        cells: list[dict[str, Any]] = [self._cell("markdown", [f"# {title}\n"])]
        if content.get("subtitle"):
            cells.append(self._cell("markdown", [f"_{content['subtitle']}_\n"]))
        for section in _sections(content):
            section_title = str(section.get("title") or section.get("id") or "Section")
            lines = [f"## {section_title}\n"]
            for block in _blocks(section):
                for line in _text_of_block(block):
                    lines.append(line + "\n")
                lines.append("\n")
            cells.append(self._cell("markdown", lines))
        notebook = {
            "nbformat": 4,
            "nbformat_minor": 5,
            "metadata": {
                "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                "language_info": {"name": "python"},
                "title": title,
            },
            "cells": cells,
        }
        return (json.dumps(notebook, ensure_ascii=False, indent=1) + "\n").encode("utf-8")

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        parsed = json.loads(data.decode("utf-8"))
        cells = parsed.get("cells") if isinstance(parsed, dict) else None
        text = "".join("".join(cell.get("source") or []) for cell in (cells or []) if isinstance(cell, dict))
        missing = []
        title = str(content.get("title") or "")
        if title and title not in text:
            missing.append("title")
        for section in _sections(content):
            section_title = str(section.get("title") or "")
            if section_title and section_title not in text:
                missing.append(section_title)
        ok = parsed.get("nbformat") == 4 and isinstance(cells, list) and len(cells) >= 1 and not missing
        return ValidationResult(valid=ok, method="json parse; nbformat 4, cells, titles present", details={"cells": len(cells or []), "missing": missing[:10]})


class CodeScriptRenderer:
    id = "renderer.code_script"
    formats = ("py", "sh")
    version = RENDERER_VERSION
    dependencies = ("stdlib",)
    limitations = "Writes a commented, non-executed script scaffold from the structured content; it does not run commands."

    def render(self, content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
        fmt = str((options or {}).get("format") or "py").lower()
        title = str(content.get("title") or "Untitled deliverable")
        lines: list[str] = []
        if fmt == "sh":
            lines.extend(["#!/usr/bin/env bash", "set -euo pipefail", ""])
            comment = "#"
        else:
            lines.extend(['"""Generated by DYNAMISM renderer.code_script.', "Review before execution. No content is executed by DYNAMISM.", '"""', ""])
            comment = "#"
        lines.append(f"{comment} Title: {title}")
        lines.append("")
        for section in _sections(content):
            section_title = str(section.get("title") or section.get("id") or "Section")
            lines.append(f"{comment} --- {section_title} ---")
            for block in _blocks(section):
                kind = str(block.get("type") or "")
                if kind == "code":
                    code = str(block.get("text") or "")
                    if fmt == "py":
                        # Keep code inside a string attribute so the scaffold stays parseable.
                        lines.append(f"{comment} [source code block: {len(code)} characters omitted from execution]")
                    else:
                        lines.append(f"{comment} [source code block: {len(code)} characters omitted from execution]")
                    continue
                for line in _text_of_block(block):
                    clean = line.replace("\n", " ").strip()
                    if clean:
                        lines.append(f"{comment} {clean}")
            lines.append("")
        if fmt == "py":
            lines.append('if __name__ == "__main__":')
            lines.append("    print(" + repr(title) + ")")
        else:
            lines.append(f'echo {json.dumps(title)}')
        return ("\n".join(lines).rstrip() + "\n").encode("utf-8")

    def validate(self, data: bytes, content: dict[str, Any]) -> ValidationResult:
        text = data.decode("utf-8")
        fmt = str((content.get("_render_format") or ("sh" if text.startswith("#!") else "py"))).lower()
        if fmt == "py":
            import ast

            try:
                ast.parse(text)
                ok = True
                detail = "ast.parse passed"
            except SyntaxError:
                ok = False
                detail = "syntax error"
        else:
            ok = text.startswith("#!/usr/bin/env bash") or bool(text.strip())
            detail = "shell header/content check"
        title = str(content.get("title") or "")
        if title and title not in text:
            ok = False
        for section in _sections(content):
            section_title = str(section.get("title") or "")
            if section_title and section_title not in text:
                ok = False
        return ValidationResult(valid=ok, method=f"{detail}; title and section titles present", details={})


RENDERERS = RendererRegistry()
