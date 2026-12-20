# DYNAMISM (PRAMAN) — 10-Document Faithfulness Evaluation Report

**Generated at:** 2026-12-20T08:58:44Z  
**Verifier:** `dynamism.services.security.verification.verify_content (policy 10.0.0)`  
**Documents Evaluated:** 10 synthetic documents (`benchmarks/workloads/faithfulness/doc_01_policy.txt` .. `doc_10_advisory.txt`, zero real personal data)

## Aggregate Results

| Metric | Value |
|---|---:|
| Total grounded claims evaluated | 30 |
| Total grounded claims marked `supported` | 30 |
| Overall faithfulness ratio (`supported / total`) | **1.0000** |
| Mean per-document faithfulness score | **1.0000** |
| Injected hallucination / altered-number checks caught | **20 / 20 (100.0%)** |
| Target (`>= 0.90` faithfulness) | **PASS** |

## Per-Document Breakdown

| Document | Evidence Records | Total Claims | Supported | Unsupported | Contradicted | Faithfulness | Injected Caught |
|---|---:|---:|---:|---:|---:|---:|---:|
| `doc_01_policy.txt` | 12 | 3 | 3 | 0 | 0 | 1.0000 | 2 / 2 |
| `doc_02_finance.txt` | 14 | 3 | 3 | 0 | 0 | 1.0000 | 2 / 2 |
| `doc_03_incident.txt` | 18 | 3 | 3 | 0 | 0 | 1.0000 | 2 / 2 |
| `doc_04_healthcare.txt` | 15 | 3 | 3 | 0 | 0 | 1.0000 | 2 / 2 |
| `doc_05_education.txt` | 15 | 3 | 3 | 0 | 0 | 1.0000 | 2 / 2 |
| `doc_06_research.txt` | 15 | 3 | 3 | 0 | 0 | 1.0000 | 2 / 2 |
| `doc_07_product.txt` | 14 | 3 | 3 | 0 | 0 | 1.0000 | 2 / 2 |
| `doc_08_hr.txt` | 14 | 3 | 3 | 0 | 0 | 1.0000 | 2 / 2 |
| `doc_09_sop.txt` | 9 | 3 | 3 | 0 | 0 | 1.0000 | 2 / 2 |
| `doc_10_advisory.txt` | 16 | 3 | 3 | 0 | 0 | 1.0000 | 2 / 2 |

## Methodology & Honest Limitations

- Each synthetic document was ingested through the real FastAPI upload, worker ingestion, understanding, and CES build pipeline on a clean isolated SQLite database.
- Grounded claims cite the matching CES `EvidenceRecord` ID and are checked by the deterministic `verify_content` verifier (numeric preservation, token overlap, unresolved contradictions).
- For each document, 2 negative controls were injected (one altered numeric figure and one fabricated assertion) citing the source `EvidenceRecord` ID to confirm the verifier flags unsupported claims instead of rubber-stamping.
- **Limitation:** This benchmark evaluates deterministic CES verification on grounded text extractions and controlled negative injections without running live LLM free-form paraphrasing; live LLM output faithfulness should additionally be monitored via reviewer inspection and the `Mark false flag` workflow.
