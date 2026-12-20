"""Phase-2 multi-output performance benchmark (R1: 5 deliverables in one batch, NFR < 30s).

Measures real wall-clock latency across all 5 required deliverables:
  1. Summary      -> writ.research_summary (pdf, md)
  2. FAQ          -> writ.faq_document (md, html)
  3. Slides       -> pres.pitch_deck (pptx)
  4. Email letter -> writ.management_memo (pdf)
  5. Social post  -> soc.linkedin_post (txt)

Supports:
  --mode deterministic  (default) Uses labelled deterministic stub router (is_mock=True) to measure
                        real FastAPI, CES, orchestration, validation, rendering, security and SQLite latency.
  --mode local          Probes the configured local Model Gateway / Ollama endpoint and runs live inference;
                        if unavailable, records unavailability honestly instead of fabricating numbers.

Run from the repository root:
    PYTHONPATH=apps/api;.;tests .venv/Scripts/python.exe benchmarks/run_phase2_perf.py --mode deterministic
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[1]
for path in (str(REPO / "apps" / "api"), str(REPO), str(REPO / "tests")):
    if path not in sys.path:
        sys.path.insert(0, path)

from dynamism.config import Settings  # noqa: E402
from dynamism.main import create_app  # noqa: E402
from dynamism.paths import repo_root  # noqa: E402
from dynamism.services.deliverables.registry import load_deliverable_registry  # noqa: E402
from dynamism.services.models.client import GatewayError, ModelGatewayClient  # noqa: E402
from phase08_helpers import patched_router  # noqa: E402
from phase09_helpers import (  # noqa: E402
    DeliverableRouter,
    default_content,
    submit_transformation,
    wait_for,
)

FIVE_OUTPUT_FORMATS: dict[str, list[str]] = {
    "writ.research_summary": ["pdf", "md"],
    "writ.faq_document": ["md", "html"],
    "pres.pitch_deck": ["pptx"],
    "writ.management_memo": ["pdf"],
    "soc.linkedin_post": ["txt"],
}

SAMPLE_DOCUMENT = """\
Title: Northstar Clinic Q4 Regional Readiness Brief
Summary: Northstar Clinic completed 12 regional readiness audits during Q4 2025 with a 96.4% compliance rate.
Findings: Average patient intake wait time fell from 18 minutes to 11 minutes across 4 clinics after adopting local scheduling workflows.
Finance: Operational cost savings reached 142000 USD in Q4 2025 while emergency backup power tests passed 100% of checks.
Security: Zero external patient records left the local facility network during the audit window, and role-based access reviews completed for all 38 staff members.
Recommendations: Expand local triage templates to 3 rural satellite clinics in Q1 2026 and schedule monthly citation checks.
Limitations: Rural clinic broadband uptime metrics cover only 60 days of observation and require follow-up validation.
"""


def make_synthetic_pdf(num_pages: int = 50) -> bytes:
    """Build a valid multi-page PDF with real extractable text per page using zero external deps."""
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pages_id = add_obj(b"")  # placeholder
    page_ids: list[int] = []
    for p in range(1, num_pages + 1):
        text = (
            f"Page {p} of {num_pages}: Northstar Audit Section {p}. "
            f"Compliance rate recorded as 96.4 percent with {100 + p} verified items in batch {p}."
        )
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 11 Tf 48 740 Td ({safe}) Tj ET".encode("latin-1")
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
    offsets: list[int] = [0]
    for idx, body in enumerate(objects, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii"))
        buf.extend(body)
        buf.extend(b"\nendobj\n")
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(buf)


def _seed_pdf50_task(client: TestClient) -> tuple[dict[str, Any], float]:
    from dynamism.worker import run_once

    t0 = time.perf_counter()
    project = client.post("/api/v1/projects", json={"name": "Phase-2 Perf Benchmark"}).json()
    pdf_bytes = make_synthetic_pdf(50)
    up = client.post(
        "/api/v1/uploads",
        data={"project_id": project["id"]},
        files={"file": ("synthetic_50_pages.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 201, up.text
    uploaded = up.json()

    task_resp = client.post(
        "/api/v1/tasks",
        json={
            "project_id": project["id"],
            "title": "50-page PDF + 5-output batch",
            "objective": "Generate Summary, FAQ, Slides, Email and Social post",
            "inputs": [
                {
                    "kind": "file",
                    "sha256": uploaded["sha256"],
                    "filename": uploaded["filename"],
                    "mime_type": uploaded["mime_type"],
                    "size_bytes": uploaded["size_bytes"],
                }
            ],
        },
    )
    assert task_resp.status_code == 201, task_resp.text
    task = task_resp.json()

    start_resp = client.post(f"/api/v1/tasks/{task['id']}/start")
    assert start_resp.status_code in {200, 202}, start_resp.text
    for _ in range(50):
        if not run_once("bench-worker"):
            break

    sources = client.get(f"/api/v1/tasks/{task['id']}/sources").json().get("items") or []
    for src in sources:
        client.post(f"/api/v1/sources/{src['id']}/understand")
    for _ in range(50):
        if not run_once("bench-worker"):
            break

    ces_build = client.post(f"/api/v1/tasks/{task['id']}/ces/build")
    assert ces_build.status_code in {200, 202}, ces_build.text
    for _ in range(50):
        if not run_once("bench-worker"):
            break
    ev_items: list[dict[str, Any]] = []
    cursor: str | None = None
    for _ in range(5):
        url = f"/api/v1/tasks/{task['id']}/evidence?limit=200" + (f"&cursor={cursor}" if cursor else "")
        body = client.get(url).json()
        ev_items.extend(body.get("items") or [])
        cursor = body.get("next_cursor")
        if not cursor:
            break
    ev_ids = [item["id"] for item in ev_items]
    grounded = next(
        (it for it in ev_items if "Northstar Audit" in str(it.get("text") or "") and it.get("evidence_kind") == "QUOTE"),
        ev_items[0] if ev_items else {},
    )
    ingest_ms = (time.perf_counter() - t0) * 1000
    assert ev_ids, "Expected CES evidence records from 50-page PDF"
    return (
        {
            "project_id": project["id"],
            "task_id": task["id"],
            "evidence_ids": ev_ids,
            "evidence_id": grounded.get("id", ev_ids[0]),
            "evidence_text": str(grounded.get("text") or "Page 1 of 50: Northstar Audit Section 1.").strip(),
            "evidence_count": len(ev_ids),
            "pdf_pages": 50,
            "pdf_bytes": len(pdf_bytes),
        },
        ingest_ms,
    )


def _run_mode(mode: str, gateway_url: str) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="dynamism-p2-perf-", ignore_cleanup_errors=True) as tmp:
        settings = Settings(
            environment="test",
            data_dir=Path(tmp) / "data",
            database_url=f"sqlite:///{(Path(tmp) / 'phase2_perf.db').as_posix()}",
            log_level="WARNING",
            gateway_url=gateway_url if mode == "local" else "http://127.0.0.1:9",
            rate_limit_enabled=False,
        )
        settings.ensure_directories()
        if mode == "local":
            try:
                status_info = ModelGatewayClient(gateway_url, timeout_seconds=3.0).health()
                if not status_info:
                    return {"mode": "local", "available": False, "error": "Gateway returned empty health response."}
            except (GatewayError, Exception) as exc:  # noqa: BLE001
                return {
                    "mode": "local",
                    "available": False,
                    "error": f"Local gateway/Ollama unreachable at {gateway_url}: {type(exc).__name__}: {exc}",
                }

        app = create_app(settings)
        registry = load_deliverable_registry(repo_root())
        with TestClient(app) as client:
            fixture, pdf50_ingest_ms = _seed_pdf50_task(client)
            evidence_id = fixture["evidence_id"]
            evidence_text = fixture["evidence_text"]
            if mode == "deterministic":
                contents: dict[str, dict[str, Any]] = {}
                for def_id in FIVE_OUTPUT_FORMATS:
                    c = default_content(registry.get(def_id).definition, evidence_id)
                    for sec in c["sections"]:
                        for blk in sec["blocks"]:
                            if blk.get("type") == "paragraph":
                                blk["text"] = evidence_text
                            elif blk.get("type") == "list":
                                blk["items"] = [
                                    {
                                        "text": evidence_text,
                                        "evidence_ids": [evidence_id],
                                        "kind": "direct_observation",
                                    }
                                ]
                    contents[def_id] = c
                router = DeliverableRouter(registry, contents, evidence_id=evidence_id)
                t0 = time.perf_counter()
                with patched_router(router):
                    resp = submit_transformation(
                        client,
                        fixture,
                        request_text="Generate Summary, FAQ, Slides, Email and Social post.",
                        deliverable_ids=list(FIVE_OUTPUT_FORMATS),
                        formats=FIVE_OUTPUT_FORMATS,
                        config={
                            "audience": "MANAGEMENT",
                            "tone": "professional",
                            "detail": "standard",
                            "language": "en",
                            "objective": "inform",
                            "style": "neutral",
                        },
                    )
                    assert resp.status_code == 201, resp.text
                    created = resp.json()
                    if created["status"] == "AWAITING_APPROVAL":
                        appr = client.post(f"/api/v1/transformations/{created['id']}/approve")
                        assert appr.status_code == 200, appr.text
                    final = wait_for(client, created["id"], timeout=90)
                total_wall_ms = (time.perf_counter() - t0) * 1000
            else:
                t0 = time.perf_counter()
                resp = submit_transformation(
                    client,
                    fixture,
                    request_text="Generate Summary, FAQ, Slides, Email and Social post.",
                    deliverable_ids=list(FIVE_OUTPUT_FORMATS),
                    formats=FIVE_OUTPUT_FORMATS,
                )
                assert resp.status_code == 201, resp.text
                created = resp.json()
                if created["status"] == "AWAITING_APPROVAL":
                    appr = client.post(f"/api/v1/transformations/{created['id']}/approve")
                    assert appr.status_code == 200, appr.text
                final = wait_for(client, created["id"], timeout=180)
                total_wall_ms = (time.perf_counter() - t0) * 1000

            per_output: list[dict[str, Any]] = []
            for out in final.get("outputs") or []:
                timings = out.get("timings") or {}
                per_output.append(
                    {
                        "deliverable_id": out.get("deliverable_id"),
                        "status": out.get("status"),
                        "formats": [a.get("format") for a in out.get("artifacts") or []],
                        "artifact_count": len(out.get("artifacts") or []),
                        "total_ms": timings.get("total_ms"),
                        "rendering_ms": timings.get("rendering_ms"),
                        "content_validation_ms": timings.get("content_validation_ms"),
                        "artifact_validation_ms": timings.get("artifact_validation_ms"),
                    }
                )
            total_s = round(total_wall_ms / 1000.0, 3)
            return {
                "mode": mode,
                "is_mock_router": mode == "deterministic",
                "available": True,
                "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "source_pdf_pages": fixture["pdf_pages"],
                "source_pdf_bytes": fixture["pdf_bytes"],
                "source_evidence_count": fixture["evidence_count"],
                "pdf50_ingest_and_ces_ms": round(pdf50_ingest_ms, 1),
                "transformation_status": final.get("status"),
                "output_count": final.get("output_count"),
                "artifact_count": final.get("artifact_count"),
                "total_wall_ms": round(total_wall_ms, 1),
                "total_wall_seconds": total_s,
                "pipeline_timings_ms": final.get("timings") or {},
                "per_output": per_output,
                "targets": {
                    "nfr_under_30s": total_s < 30.0,
                    "r1_under_60s": total_s < 60.0,
                },
            }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase-2 5-output performance benchmark")
    parser.add_argument("--mode", choices=["deterministic", "local"], default="deterministic")
    parser.add_argument("--gateway-url", default="http://127.0.0.1:8100")
    args = parser.parse_args(argv)

    result = _run_mode(args.mode, args.gateway_url)
    out_dir = REPO / "benchmarks" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "phase2_perf.json"
    out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print(f"Saved: {out_path}")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
