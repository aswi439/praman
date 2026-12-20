"""Step 1 tests: 50-page PDF caps, audio/video upload handling, and 5-output edit isolation."""

from __future__ import annotations

import inspect
import io
import math
import struct
import wave
from pathlib import Path

from dynamism.config import Settings
from dynamism.paths import repo_root
from dynamism.services.deliverables.registry import load_deliverable_registry
from dynamism.services.understanding import figures
from phase08_helpers import patched_router
from phase09_helpers import DeliverableRouter, default_content, submit_transformation, wait_for

FIVE_FORMATS = {
    "writ.research_summary": ["pdf", "md"],
    "writ.faq_document": ["md", "html"],
    "pres.pitch_deck": ["pptx"],
    "writ.management_memo": ["pdf"],
    "soc.linkedin_post": ["txt"],
}


def _make_pdf(num_pages: int) -> bytes:
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pages_id = add_obj(b"")
    page_ids: list[int] = []
    for p in range(1, num_pages + 1):
        text = f"Page {p} of {num_pages}: Audit metric {100 + p} verified locally."
        stream = f"BT /F1 11 Tf 48 740 Td ({text}) Tj ET".encode("latin-1")
        content_id = add_obj(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(page_id)
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii"))
    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for idx, body in enumerate(objects, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii"))
        buf.extend(body)
        buf.extend(b"\nendobj\n")
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(buf)


def _make_wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        frames = bytearray()
        for i in range(4000):
            sample = int(8000 * math.sin(2 * math.pi * 440 * i / 8000))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def _make_minimal_mp4() -> bytes:
    # Minimal valid ISO BMFF ftyp header for video upload acceptance testing.
    ftyp = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2mp41"
    mdat = b"\x00\x00\x00\x10mdat" + b"\x00" * 8
    return ftyp + mdat


def test_pdf_page_caps_are_raised_to_50(tmp_path: Path) -> None:
    assert Settings().max_ocr_pdf_pages == 50
    sig = inspect.signature(figures._pdf_figures)
    assert sig.parameters["max_pages"].default == 50
    assert sig.parameters["max_images"].default == 40

    pdf_path = tmp_path / "fifty.pdf"
    pdf_path.write_bytes(_make_pdf(50))
    obs, warnings = figures._pdf_figures(pdf_path)
    assert isinstance(obs, list)
    assert not any("stopped after" in w for w in warnings), warnings


def test_50_page_pdf_audio_video_and_single_output_edit_isolation(client) -> None:
    from dynamism.worker import run_once

    project = client.post("/api/v1/projects", json={"name": "Phase-2 Step 1 Project"}).json()

    # 1. Upload 50-page PDF, audio (.wav), and video (.mp4).
    pdf_up = client.post(
        "/api/v1/uploads",
        data={"project_id": project["id"]},
        files={"file": ("report_50_pages.pdf", _make_pdf(50), "application/pdf")},
    )
    assert pdf_up.status_code == 201, pdf_up.text
    pdf_meta = pdf_up.json()

    wav_up = client.post(
        "/api/v1/uploads",
        data={"project_id": project["id"]},
        files={"file": ("briefing.wav", _make_wav(), "audio/wav")},
    )
    assert wav_up.status_code == 201, wav_up.text
    wav_meta = wav_up.json()

    mp4_up = client.post(
        "/api/v1/uploads",
        data={"project_id": project["id"]},
        files={"file": ("clip.mp4", _make_minimal_mp4(), "video/mp4")},
    )
    assert mp4_up.status_code == 201, mp4_up.text
    mp4_meta = mp4_up.json()

    task_resp = client.post(
        "/api/v1/tasks",
        json={
            "project_id": project["id"],
            "title": "50p + media + 5 outputs",
            "objective": "Test Step 1",
            "inputs": [
                {
                    "kind": "file",
                    "sha256": m["sha256"],
                    "filename": m["filename"],
                    "mime_type": m["mime_type"],
                    "size_bytes": m["size_bytes"],
                }
                for m in (pdf_meta, wav_meta, mp4_meta)
            ],
        },
    )
    assert task_resp.status_code == 201, task_resp.text
    task_id = task_resp.json()["id"]

    # 2. Start ingestion & drain worker queue, then build CES evidence.
    start_resp = client.post(f"/api/v1/tasks/{task_id}/start")
    assert start_resp.status_code in {200, 202}, start_resp.text
    for _ in range(50):
        if not run_once("test-worker"):
            break

    sources_resp = client.get(f"/api/v1/tasks/{task_id}/sources")
    assert sources_resp.status_code == 200, sources_resp.text
    source_items = sources_resp.json().get("items", [])
    source_names = {item.get("original_filename") or item.get("source_name") for item in source_items}
    assert any("report_50_pages.pdf" in str(n) for n in source_names), source_names
    assert any("briefing.wav" in str(n) for n in source_names), source_names
    assert any("clip.mp4" in str(n) for n in source_names), source_names

    for src in source_items:
        client.post(f"/api/v1/sources/{src['id']}/understand")
    for _ in range(50):
        if not run_once("test-worker"):
            break

    ces_resp = client.post(f"/api/v1/tasks/{task_id}/ces/build")
    assert ces_resp.status_code in {200, 202}, ces_resp.text
    for _ in range(50):
        if not run_once("test-worker"):
            break
    # Check page 50 text survived extraction and CES (walk pagination if >200 records).
    items = []
    cursor: str | None = None
    for _ in range(5):
        url = f"/api/v1/tasks/{task_id}/evidence?limit=200" + (f"&cursor={cursor}" if cursor else "")
        ev_resp = client.get(url)
        assert ev_resp.status_code == 200, ev_resp.text
        body = ev_resp.json()
        items.extend(body.get("items") or [])
        cursor = body.get("next_cursor")
        if not cursor:
            break
    ev_ids = [it["id"] for it in items]
    assert ev_ids, "Expected CES evidence records from 50-page PDF"
    all_ev_texts = " ".join(str(it.get("verbatim_text") or it.get("excerpt") or it.get("text") or "") for it in items)
    assert "Page 50 of 50" in all_ev_texts or "Audit metric 150" in all_ev_texts, all_ev_texts[-400:]

    # 3. Generate all 5 required deliverables grounded on a real extracted PDF evidence record.
    grounded_item = next(
        (it for it in items if "Audit metric" in str(it.get("text") or "") and it.get("evidence_kind") == "QUOTE"),
        items[0],
    )
    evidence_id = grounded_item["id"]
    evidence_text = str(grounded_item.get("text") or "Page 1 of 50: Audit metric 101 verified locally.").strip()
    registry = load_deliverable_registry(repo_root())
    contents: dict[str, dict[str, object]] = {}
    for def_id in FIVE_FORMATS:
        c = default_content(registry.get(def_id).definition, evidence_id)
        for sec in c["sections"]:  # type: ignore[index]
            for blk in sec["blocks"]:
                if blk.get("type") == "paragraph":
                    blk["text"] = evidence_text
                elif blk.get("type") == "list":
                    blk["items"] = [{"text": evidence_text, "evidence_ids": [evidence_id], "kind": "direct_observation"}]
        contents[def_id] = c
    router = DeliverableRouter(registry, contents, evidence_id=evidence_id)
    with patched_router(router):
        created_resp = submit_transformation(
            client,
            {"project_id": project["id"], "task_id": task_id, "evidence_ids": ev_ids},
            request_text="Generate Summary, FAQ, Slides, Email and Social post",
            deliverable_ids=list(FIVE_FORMATS),
            formats=FIVE_FORMATS,
        )
        assert created_resp.status_code == 201, created_resp.text
        created = created_resp.json()
        if created["status"] == "AWAITING_APPROVAL":
            assert client.post(f"/api/v1/transformations/{created['id']}/approve").status_code == 200
        final = wait_for(client, created["id"], timeout=90)

    assert final["status"] in {"GENERATED", "GENERATED_WITH_WARNINGS"}, final
    assert final["output_count"] == 5
    before_versions: dict[str, dict[str, object]] = {}
    for out in final["outputs"]:
        vid = out["content_version_id"]
        ver_resp = client.get(f"/api/v1/deliverables/versions/{vid}")
        assert ver_resp.status_code == 200, f"{vid}: {ver_resp.status_code} {ver_resp.text}"
        ver = ver_resp.json()
        before_versions[out["deliverable_id"]] = {
            "version_id": vid,
            "version_number": ver["version_number"],
            "content_hash": ver["content_hash"],
            "content": ver["content"],
        }

    # 4. Edit ONE output (soc.linkedin_post) and verify the other 4 stay untouched.
    target_id = "soc.linkedin_post"
    target = before_versions[target_id]
    edited_content = dict(target["content"])  # type: ignore[arg-type]
    edited_content["title"] = "Updated Social Post Title"
    edit_resp = client.post(
        f"/api/v1/reviews/{target['version_id']}/edit",
        json={"content": edited_content, "change_summary": "Update headline only"},
    )
    assert edit_resp.status_code in {200, 201}, edit_resp.text
    edit_body = edit_resp.json()
    new_vid = edit_body.get("version_id") or (edit_body.get("version") or {}).get("id")
    assert new_vid and new_vid != target["version_id"]

    # Confirm the other 4 deliverables kept the exact same version_id, version_number, and hash.
    after_tr = client.get(f"/api/v1/transformations/{created['id']}").json()
    for out in after_tr["outputs"]:
        did = out["deliverable_id"]
        if did == target_id:
            continue
        vid = out["content_version_id"]
        ver = client.get(f"/api/v1/deliverables/versions/{vid}").json()
        assert vid == before_versions[did]["version_id"], f"{did} version_id changed unexpectedly"
        assert ver["version_number"] == before_versions[did]["version_number"]
        assert ver["content_hash"] == before_versions[did]["content_hash"]
