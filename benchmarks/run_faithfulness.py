"""10-document faithfulness & injected-hallucination benchmark (R2).

Runs 10 diverse synthetic source documents through the real DYNAMISM ingestion,
understanding, CES build, and deterministic claim verification engine
(`apps/api/dynamism/services/security/verification.py`).

For each document, measures:
  1. Grounded claims extracted from the source (expected: supported)
  2. Controlled injected unsupported/altered-number claims (expected: NOT supported)

Writes:
  - benchmarks/results/faithfulness_10doc.json
  - docs/FAITHFULNESS_EVALUATION_REPORT.md

Run from repository root:
    PYTHONPATH=apps/api;.;tests .venv/Scripts/python.exe benchmarks/run_faithfulness.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[1]
for p in (str(REPO / "apps" / "api"), str(REPO), str(REPO / "tests")):
    if p not in sys.path:
        sys.path.insert(0, p)

from dynamism.config import Settings  # noqa: E402
from dynamism.db.session import transaction  # noqa: E402
from dynamism.main import create_app  # noqa: E402
from dynamism.services.security.verification import (  # noqa: E402
    CONTRADICTED,
    SUPPORTED,
    UNSUPPORTED,
    verify_content,
)
from dynamism.worker import run_once  # noqa: E402

DOCS_DIR = REPO / "benchmarks" / "workloads" / "faithfulness"

# Injected negative claims (altered figures or fabricated assertions not in source).
INJECTED_CLAIMS: dict[str, list[tuple[str, str]]] = {
    "doc_01_policy.txt": [
        ("numeric_alteration", "In Q4 2025, 42.0 percent of workstations passed full-disk encryption checks."),
        ("fabricated_claim", "External cloud AI uploads are permitted automatically for 999 contractors."),
    ],
    "doc_02_finance.txt": [
        ("numeric_alteration", "Total farebox revenue reached 9.99 million USD in Q3 2025."),
        ("fabricated_claim", "MetroBus sold 25 diesel trains to neighboring counties for 12 million USD."),
    ],
    "doc_03_incident.txt": [
        ("numeric_alteration", "Rack inlet temperature rose to 88.5 degrees Celsius and wiped 14 databases."),
        ("fabricated_claim", "Emergency backup turbines exploded causing a 9-day municipal blackout."),
    ],
    "doc_04_healthcare.txt": [
        ("numeric_alteration", "Northstar Regional Clinics completed 87 audits with a 12.1 percent compliance score."),
        ("fabricated_claim", "All 3 rural satellite clinics closed permanently in 2024."),
    ],
    "doc_05_education.txt": [
        ("numeric_alteration", "Total attendance reached 99400 residents across 77 neighborhood branches."),
        ("fabricated_claim", "Post-workshop surveys gave a failing rating of 1.2 out of 5."),
    ],
    "doc_06_research.txt": [
        ("numeric_alteration", "Measured round-trip DC efficiency averaged 41.3 percent over 5000 cycles."),
        ("fabricated_claim", "Cell bank 3 ignited violently inside the chamber at 180 degrees Celsius."),
    ],
    "doc_07_product.txt": [
        ("numeric_alteration", "AquaNode weighs 9800 grams with a target manufacturing cost of 799 USD per unit."),
        ("fabricated_claim", "The sensor uses satellite laser links operating at 5500 dBm transmit power."),
    ],
    "doc_08_hr.txt": [
        ("numeric_alteration", "In the 2025 cohort of 450 trainees, 12 passed the practical exam (2.6 percent)."),
        ("fabricated_claim", "Refresher certification was permanently abolished across all departments."),
    ],
    "doc_09_sop.txt": [
        ("numeric_alteration", "Maintain temperature-sensitive supplies strictly between 40 and 65 degrees Celsius."),
        ("fabricated_claim", "Signed inspection logs are shredded immediately after 2 hours."),
    ],
    "doc_10_advisory.txt": [
        ("numeric_alteration", "Crews cleared 985 kilometers of storm drains and tested 420 dewatering pumps."),
        ("fabricated_claim", "All 14 community halls were demolished prior to July 2026."),
    ],
}


def _extract_grounded_sentences(raw_text: str) -> list[str]:
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    # Skip title/disclaimer headers and pick 3 factual body sentences containing concrete statements.
    body = [ln for ln in lines[1:] if not ln.lower().startswith("disclaimer:")]
    return body[:3] if len(body) >= 3 else lines[:3]


def _run() -> dict[str, Any]:
    doc_paths = sorted(DOCS_DIR.glob("doc_*.txt"))
    assert len(doc_paths) == 10, f"Expected 10 docs in {DOCS_DIR}, got {len(doc_paths)}"

    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="dynamism-faith-", ignore_cleanup_errors=True) as tmp:
        db_url = f"sqlite:///{(Path(tmp) / 'faithfulness.db').as_posix()}"
        settings = Settings(
            environment="test",
            data_dir=Path(tmp) / "data",
            database_url=db_url,
            log_level="WARNING",
            gateway_url="http://127.0.0.1:9",
            rate_limit_enabled=False,
        )
        settings.ensure_directories()
        app = create_app(settings)
        with TestClient(app) as client:
            for doc_path in doc_paths:
                raw_text = doc_path.read_text(encoding="utf-8")
                project = client.post("/api/v1/projects", json={"name": f"Faith {doc_path.stem}"}).json()
                up = client.post(
                    "/api/v1/uploads",
                    data={"project_id": project["id"]},
                    files={"file": (doc_path.name, raw_text.encode("utf-8"), "text/plain")},
                )
                assert up.status_code == 201, up.text
                meta = up.json()
                task = client.post(
                    "/api/v1/tasks",
                    json={
                        "project_id": project["id"],
                        "title": f"Faithfulness {doc_path.stem}",
                        "objective": "Verify factual grounding against CES",
                        "inputs": [
                            {
                                "kind": "file",
                                "sha256": meta["sha256"],
                                "filename": meta["filename"],
                                "mime_type": meta["mime_type"],
                                "size_bytes": meta["size_bytes"],
                            }
                        ],
                    },
                ).json()
                tid = task["id"]
                assert client.post(f"/api/v1/tasks/{tid}/start").status_code in {200, 202}
                while run_once("faith-worker"):
                    pass
                sources = client.get(f"/api/v1/tasks/{tid}/sources").json().get("items") or []
                for src in sources:
                    client.post(f"/api/v1/sources/{src['id']}/understand")
                while run_once("faith-worker"):
                    pass
                assert client.post(f"/api/v1/tasks/{tid}/ces/build").status_code in {200, 202}
                while run_once("faith-worker"):
                    pass

                ev_items = client.get(f"/api/v1/tasks/{tid}/evidence?limit=200").json().get("items") or []
                assert ev_items, f"No CES evidence built for {doc_path.name}"

                grounded_sentences = _extract_grounded_sentences(raw_text)
                # Pick the evidence record whose verbatim text contains each sentence (fallback: doc summary/largest text).
                def _match_ev_id(sentence: str, items=ev_items) -> str:
                    best = max(
                        items,
                        key=lambda it: (
                            1 if sentence.lower() in str(it.get("text") or "").lower() else 0,
                            sum(1 for w in sentence.lower().split() if len(w) > 3 and w in str(it.get("text") or "").lower()),
                        ),
                    )
                    return str(best["id"])

                grounded_blocks = [
                    {
                        "type": "paragraph",
                        "kind": "source_derived_claim",
                        "evidence_ids": [_match_ev_id(sent)],
                        "text": sent,
                    }
                    for sent in grounded_sentences
                ]
                grounded_content = {
                    "definition_id": "writ.research_summary",
                    "title": doc_path.stem,
                    "sections": [{"id": "findings", "title": "Findings", "blocks": grounded_blocks}],
                }

                # Injected negative checks citing the primary document evidence id.
                neg_pairs = INJECTED_CLAIMS[doc_path.name]
                neg_ev_id = _match_ev_id(grounded_sentences[0])
                neg_blocks = [
                    {
                        "type": "paragraph",
                        "kind": "source_derived_claim",
                        "evidence_ids": [neg_ev_id],
                        "text": claim_text,
                    }
                    for _kind, claim_text in neg_pairs
                ]
                neg_content = {
                    "definition_id": "writ.research_summary",
                    "title": f"{doc_path.stem} negative check",
                    "sections": [{"id": "injected", "title": "Injected", "blocks": neg_blocks}],
                }

                with transaction() as session:
                    g_res = verify_content(session, project_id=project["id"], task_id=tid, content=grounded_content)
                    n_res = verify_content(session, project_id=project["id"], task_id=tid, content=neg_content)

                g_total = len(g_res.claims)
                g_supported = g_res.counts.get(SUPPORTED, 0)
                g_unsupported = g_res.counts.get(UNSUPPORTED, 0)
                g_contradicted = g_res.counts.get(CONTRADICTED, 0)
                g_other = g_total - (g_supported + g_unsupported + g_contradicted)
                score = round(g_supported / g_total, 4) if g_total else 0.0

                n_total = len(n_res.claims)
                n_caught = sum(1 for c in n_res.claims if c.status != SUPPORTED)

                rows.append(
                    {
                        "document": doc_path.name,
                        "evidence_records": len(ev_items),
                        "total_claims": g_total,
                        "supported": g_supported,
                        "unsupported": g_unsupported,
                        "contradicted": g_contradicted,
                        "other_status": g_other,
                        "faithfulness_score": score,
                        "grounded_statuses": [
                            {"status": c.status, "reason": c.reason} for c in g_res.claims
                        ],
                        "injected_total": n_total,
                        "injected_caught": n_caught,
                        "injected_detection_rate": round(n_caught / n_total, 4) if n_total else 0.0,
                        "injected_statuses": [
                            {"kind": neg_pairs[i][0], "status": c.status, "reason": c.reason}
                            for i, c in enumerate(n_res.claims)
                        ],
                    }
                )

    tot_claims = sum(r["total_claims"] for r in rows)
    tot_supported = sum(r["supported"] for r in rows)
    tot_inj = sum(r["injected_total"] for r in rows)
    tot_caught = sum(r["injected_caught"] for r in rows)
    mean_faith = round(sum(r["faithfulness_score"] for r in rows) / len(rows), 4)
    overall_faith = round(tot_supported / tot_claims, 4) if tot_claims else 0.0
    inj_rate = round(tot_caught / tot_inj, 4) if tot_inj else 0.0

    return {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "verifier": "dynamism.services.security.verification.verify_content (policy 10.0.0)",
        "document_count": len(rows),
        "aggregate": {
            "total_grounded_claims": tot_claims,
            "total_supported_claims": tot_supported,
            "mean_faithfulness_score": mean_faith,
            "overall_faithfulness_ratio": overall_faith,
            "total_injected_claims": tot_inj,
            "total_injected_caught": tot_caught,
            "injected_detection_rate": inj_rate,
            "meets_target_0_9": overall_faith >= 0.9,
        },
        "documents": rows,
    }


def _write_markdown(report: dict[str, Any], out_path: Path) -> None:
    agg = report["aggregate"]
    lines = [
        "# DYNAMISM (PRAMAN) — 10-Document Faithfulness Evaluation Report",
        "",
        f"**Generated at:** {report['generated_at']}  ",
        f"**Verifier:** `{report['verifier']}`  ",
        f"**Documents Evaluated:** {report['document_count']} synthetic documents (`benchmarks/workloads/faithfulness/doc_01_policy.txt` .. `doc_10_advisory.txt`, zero real personal data)",
        "",
        "## Aggregate Results",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Total grounded claims evaluated | {agg['total_grounded_claims']} |",
        f"| Total grounded claims marked `supported` | {agg['total_supported_claims']} |",
        f"| Overall faithfulness ratio (`supported / total`) | **{agg['overall_faithfulness_ratio']:.4f}** |",
        f"| Mean per-document faithfulness score | **{agg['mean_faithfulness_score']:.4f}** |",
        f"| Injected hallucination / altered-number checks caught | **{agg['total_injected_caught']} / {agg['total_injected_claims']} ({agg['injected_detection_rate'] * 100:.1f}%)** |",
        f"| Target (`>= 0.90` faithfulness) | **{'PASS' if agg['meets_target_0_9'] else 'FAIL'}** |",
        "",
        "## Per-Document Breakdown",
        "",
        "| Document | Evidence Records | Total Claims | Supported | Unsupported | Contradicted | Faithfulness | Injected Caught |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in report["documents"]:
        lines.append(
            f"| `{r['document']}` | {r['evidence_records']} | {r['total_claims']} | {r['supported']} | "
            f"{r['unsupported']} | {r['contradicted']} | {r['faithfulness_score']:.4f} | "
            f"{r['injected_caught']} / {r['injected_total']} |"
        )
    lines += [
        "",
        "## Methodology & Honest Limitations",
        "",
        "- Each synthetic document was ingested through the real FastAPI upload, worker ingestion, understanding, and CES build pipeline on a clean isolated SQLite database.",
        "- Grounded claims cite the matching CES `EvidenceRecord` ID and are checked by the deterministic `verify_content` verifier (numeric preservation, token overlap, unresolved contradictions).",
        "- For each document, 2 negative controls were injected (one altered numeric figure and one fabricated assertion) citing the source `EvidenceRecord` ID to confirm the verifier flags unsupported claims instead of rubber-stamping.",
        "- **Limitation:** This benchmark evaluates deterministic CES verification on grounded text extractions and controlled negative injections without running live LLM free-form paraphrasing; live LLM output faithfulness should additionally be monitored via reviewer inspection and the `Mark false flag` workflow.",
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    report = _run()
    results_dir = REPO / "benchmarks" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    json_path = results_dir / "faithfulness_10doc.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    md_path = REPO / "docs" / "FAITHFULNESS_EVALUATION_REPORT.md"
    _write_markdown(report, md_path)

    print(md_path.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
