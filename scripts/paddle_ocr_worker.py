"""Isolated PaddleOCR worker.

Runs inside ``.venv-paddle`` so PaddlePaddle's dependency tree stays separate from the
API environment. It reads one JSON job on stdin and writes one JSON result on stdout.
No network call is made when the model files are already present: PaddleOCR resolves
models from the local cache directory named by ``PADDLE_PDX_CACHE_HOME``.

Request:  {"image_base64": "...", "filename": "page.png", "mode": "ocr"|"structure",
           "lang": "en", "cache_home": "..."}
Response: {"engine": "...", "version": "...", "mode": "...", "blocks": [...],
           "layout": [...], "tables": [...], "text": "...", "warnings": [...]}
"""

from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ENGINE = "PaddleOCR"
INSTALLED_REF = "paddleocr-ppocrv5"
def _default_cache() -> Path:
    override = os.environ.get("DYNAMISM_MODELS_DIR", "").strip()
    if override:
        base = Path(override).expanduser()
        if not base.is_absolute():
            base = Path(__file__).resolve().parents[1] / base
        return base.resolve() / "paddleocr"
    return Path(__file__).resolve().parents[1] / "models" / "paddleocr"


DEFAULT_CACHE = _default_cache()


def _configure(cache_home: str | None) -> None:
    cache = Path(cache_home) if cache_home else DEFAULT_CACHE
    cache.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(cache))
    # Model source only matters when a model is missing. With a populated cache,
    # PaddleOCR loads from disk. Offline environments can set PADDLE_PDX_MODEL_SOURCE.
    os.environ.setdefault("PADDLE_PDX_MODEL_SOURCE", os.environ.get("DYNAMISM_PADDLE_MODEL_SOURCE", "huggingface"))
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")


def _version() -> dict[str, str]:
    from importlib.metadata import version

    return {
        "paddleocr": version("paddleocr"),
        "paddlepaddle": version("paddlepaddle"),
        "paddlex": version("paddlex"),
    }


def _health() -> dict[str, object]:
    _configure(None)
    versions = _version()
    from paddleocr import PaddleOCR  # noqa: F401

    cache = Path(os.environ["PADDLE_PDX_CACHE_HOME"])
    models = sorted(p.name for p in cache.glob("*") if p.is_dir())
    return {
        "status": "ok",
        "engine": ENGINE,
        "installed": [INSTALLED_REF],
        "versions": versions,
        "cache_home": str(cache),
        "cached_models": models,
    }


def _clean_box(points: object) -> list[list[float]]:
    box: list[list[float]] = []
    try:
        values = list(points)  # type: ignore[arg-type]
        if len(values) == 4 and all(isinstance(item, int | float) for item in values):
            x1, y1, x2, y2 = (float(item) for item in values)
            return [[round(x1, 1), round(y1, 1)], [round(x2, 1), round(y1, 1)], [round(x2, 1), round(y2, 1)], [round(x1, 1), round(y2, 1)]]
        for point in values:
            box.append([round(float(point[0]), 1), round(float(point[1]), 1)])
    except (TypeError, IndexError, ValueError):
        return box
    return box


def _run_ocr(image_path: str, lang: str) -> dict[str, object]:
    from paddleocr import PaddleOCR

    started = time.perf_counter()
    pipeline = PaddleOCR(
        lang=lang or "en",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device="cpu",
        enable_mkldnn=False,
        enable_hpi=False,
    )
    results = pipeline.predict(image_path)
    blocks: list[dict[str, object]] = []
    for result in results:
        data = dict(result) if hasattr(result, "keys") else {}
        texts = list(data.get("rec_texts") or [])
        scores = list(data.get("rec_scores") or [])
        polys = list(data.get("rec_polys") or data.get("dt_polys") or [])
        for index, text in enumerate(texts):
            score = float(scores[index]) if index < len(scores) else None
            box = _clean_box(polys[index]) if index < len(polys) else []
            blocks.append(
                {
                    "text": str(text),
                    "score": round(score, 4) if score is not None else None,
                    "box": box,
                    "order": len(blocks),
                    "element_type": "text",
                }
            )
    text = "\n".join(str(block["text"]) for block in blocks)
    return {
        "engine": ENGINE,
        "mode": "ocr",
        "pipeline": "PP-OCRv6 (PaddleOCR PP-OCR pipeline)",
        "blocks": blocks,
        "layout": [],
        "tables": [],
        "text": text,
        "warnings": [],
        "timing_ms": int((time.perf_counter() - started) * 1000),
    }


def _run_structure(image_path: str, lang: str) -> dict[str, object]:
    from paddleocr import PPStructureV3

    started = time.perf_counter()
    pipeline = PPStructureV3(
        lang=lang or "en",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        use_seal_recognition=False,
        use_formula_recognition=False,
        use_chart_recognition=False,
        device="cpu",
        enable_mkldnn=False,
        enable_hpi=False,
    )
    results = pipeline.predict(image_path)
    blocks: list[dict[str, object]] = []
    layout: list[dict[str, object]] = []
    tables: list[dict[str, object]] = []
    warnings: list[str] = []
    for result in results:
        # PP-StructureV3 exposes a fully serialisable view through ``result.json``.
        data = (result.json or {}).get("res") if hasattr(result, "json") else {}
        if not isinstance(data, dict):
            data = {}
        ocr = data.get("overall_ocr_res") or {}
        texts = list(ocr.get("rec_texts") or [])
        scores = list(ocr.get("rec_scores") or [])
        polys = list(ocr.get("rec_polys") or ocr.get("dt_polys") or [])
        for index, text in enumerate(texts):
            score = float(scores[index]) if index < len(scores) else None
            box = _clean_box(polys[index]) if index < len(polys) else []
            blocks.append(
                {
                    "text": str(text),
                    "score": round(score, 4) if score is not None else None,
                    "box": box,
                    "order": len(blocks),
                    "element_type": "text",
                }
            )
        layout_res = data.get("layout_det_res") or {}
        raw_regions = list(layout_res.get("boxes") or []) if isinstance(layout_res, dict) else []
        for index, region in enumerate(raw_regions):
            if not isinstance(region, dict):
                continue
            label = str(region.get("label") or "region")
            coord = region.get("coordinate") or []
            layout.append(
                {
                    "order": index,
                    "element_type": label,
                    "score": round(float(region.get("score") or 0.0), 4),
                    "box": _clean_box(coord),
                }
            )
        parsing = data.get("parsing_res_list") or []
        if isinstance(parsing, list) and parsing:
            # Reading order from PP-StructureV3: each block already carries its label
            # and content (paragraph, title, table HTML, figure caption).
            ordered_blocks: list[dict[str, object]] = []
            for index, block in enumerate(parsing):
                if not isinstance(block, dict):
                    continue
                content = str(block.get("block_content") or "").strip()
                if not content:
                    continue
                ordered_blocks.append(
                    {
                        "text": content,
                        "score": None,
                        "box": _clean_box(block.get("block_bbox") or []),
                        "order": index,
                        "element_type": str(block.get("block_label") or "text").lower(),
                    }
                )
            if ordered_blocks:
                blocks = ordered_blocks
        table_items = list(data.get("table_res_list") or [])
        for index, table in enumerate(table_items):
            if not isinstance(table, dict):
                continue
            html = table.get("pred_html") or table.get("html") or ""
            tables.append(
                {
                    "index": index,
                    "html": str(html),
                    "box": _clean_box(table.get("table_bbox") or []),
                }
            )
    if blocks and not layout:
        warnings.append("Layout model returned no regions; text blocks are still available.")
    text = "\n".join(str(block["text"]) for block in blocks)
    return {
        "engine": ENGINE,
        "mode": "structure",
        "pipeline": "PP-StructureV3 + PP-DocLayout",
        "blocks": blocks,
        "layout": layout,
        "tables": tables,
        "text": text,
        "warnings": warnings,
        "timing_ms": int((time.perf_counter() - started) * 1000),
    }


def run_job(job: dict[str, object]) -> dict[str, object]:
    _configure(str(job.get("cache_home") or "") or None)
    mode = str(job.get("mode") or "ocr")
    lang = str(job.get("lang") or "en")
    raw = base64.b64decode(str(job.get("image_base64") or ""))
    suffix = Path(str(job.get("filename") or "image.png")).suffix or ".png"
    with tempfile.TemporaryDirectory(prefix="dynamism-paddle-") as directory:
        path = Path(directory) / f"page{suffix}"
        path.write_bytes(raw)
        if mode == "structure":
            try:
                payload = _run_structure(str(path), lang)
            except Exception as exc:  # noqa: BLE001 - structure may be unavailable; fall back to OCR
                fallback = _run_ocr(str(path), lang)
                fallback["warnings"] = list(fallback.get("warnings") or []) + [
                    f"PP-StructureV3 unavailable ({type(exc).__name__}); used PP-OCRv5 text detection."
                ]
                payload = fallback
        else:
            payload = _run_ocr(str(path), lang)
    payload["versions"] = _version()
    return payload


def main() -> int:
    if "--health" in sys.argv:
        try:
            payload = _health()
        except Exception as exc:  # noqa: BLE001 - health reports its own failure
            print(json.dumps({"status": "unavailable", "detail": f"{type(exc).__name__}: {exc}"}))
            return 1
        print(json.dumps(payload))
        return 0
    try:
        job = json.loads(sys.stdin.read() or "{}")
        payload = run_job(job)
    except Exception as exc:  # noqa: BLE001 - a typed error goes back to the adapter
        print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}))
        return 1
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
