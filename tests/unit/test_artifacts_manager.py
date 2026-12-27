"""Unit tests for the centralized artifact manager, portable model paths, and offline guards."""

from __future__ import annotations

import hashlib
import http.server
import importlib.util
import json
import threading
from pathlib import Path

import pytest
from services.model_gateway.adapters.base import AdapterError
from services.model_gateway.adapters.paddleocr import PaddleOCRAdapter

from dynamism import paths


def _load_artifacts_module():
    script_path = Path(__file__).resolve().parents[2] / "scripts" / "artifacts.py"
    spec = importlib.util.spec_from_file_location("dynamism_artifacts_cli", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_manifest(tmp_path: Path, artifacts_yaml: str) -> Path:
    manifest = tmp_path / "artifacts.yaml"
    manifest.write_text(artifacts_yaml, encoding="utf-8")
    return manifest


def test_portable_models_dir_and_resolve_model_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    shared = tmp_path / "shared_models"
    monkeypatch.setenv("DYNAMISM_MODELS_DIR", str(shared))
    assert paths.models_dir() == shared.resolve()
    assert paths.resolve_model_path("models/whisper/tiny.en") == shared.resolve() / "whisper" / "tiny.en"
    custom = tmp_path / "custom_whisper"
    assert paths.resolve_model_path(str(custom)) == custom


def test_paddleocr_adapter_honors_models_dir_and_offline_guard(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    shared = tmp_path / "shared_models"
    fake_py = tmp_path / "python.exe"
    fake_worker = tmp_path / "worker.py"
    fake_py.write_text("", encoding="utf-8")
    fake_worker.write_text("", encoding="utf-8")
    monkeypatch.setenv("DYNAMISM_MODELS_DIR", str(shared))
    monkeypatch.setenv("DYNAMISM_OFFLINE_MODE", "true")

    adapter = PaddleOCRAdapter(python=fake_py, worker=fake_worker)
    assert adapter.cache_home == shared.resolve() / "paddleocr"
    with pytest.raises(AdapterError) as excinfo:
        adapter.ocr("paddleocr-ppocrv5", "")
    assert excinfo.value.code == "MODEL_NOT_INSTALLED"


def test_verify_detects_ok_alternate_missing_incomplete_and_corrupt(tmp_path: Path) -> None:
    mod = _load_artifacts_module()
    models_dir = tmp_path / "models"
    payload = b"hello-model-weights"
    sha = _sha256(payload)

    # Valid primary
    good = models_dir / "m_good"
    good.mkdir(parents=True)
    (good / "weights.bin").write_bytes(payload)

    # Valid alternate directory
    alt = models_dir / "m_alt_v2"
    alt.mkdir(parents=True)
    (alt / "weights.bin").write_bytes(b"different-version")

    # Incomplete (missing file)
    (models_dir / "m_inc").mkdir(parents=True)

    # Corrupt (wrong content / hash)
    bad = models_dir / "m_bad"
    bad.mkdir(parents=True)
    (bad / "weights.bin").write_bytes(b"corrupted-bytes-123")

    manifest_path = _write_manifest(
        tmp_path,
        f"""
manifest_version: 1
artifacts:
  - id: good
    kind: hf_snapshot
    local_path: m_good
    required_files:
      - path: weights.bin
        size_bytes: {len(payload)}
        sha256: "{sha}"
  - id: alt
    kind: tarball_url
    local_path: m_alt_v1
    alternate_paths: [m_alt_v2]
    required_files:
      - path: weights.bin
        size_bytes: {len(payload)}
        sha256: "{sha}"
  - id: missing
    kind: hf_snapshot
    local_path: m_missing
    required_files: [weights.bin]
  - id: incomplete
    kind: hf_snapshot
    local_path: m_inc
    required_files: [weights.bin]
  - id: corrupt
    kind: hf_snapshot
    local_path: m_bad
    required_files:
      - path: weights.bin
        size_bytes: {len(payload)}
        sha256: "{sha}"
""",
    )
    manifest = mod._load_manifest(manifest_path)
    by_id = {e["id"]: mod._inspect_entry(e, models_dir, check_hashes=True)["status"] for e in manifest["artifacts"]}
    assert by_id == {
        "good": "ok",
        "alt": "ok_alternate",
        "missing": "missing",
        "incomplete": "incomplete",
        "corrupt": "corrupt",
    }


def test_fetch_offline_refuses_missing_without_network(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    mod = _load_artifacts_module()
    manifest_path = _write_manifest(
        tmp_path,
        """
manifest_version: 1
artifacts:
  - id: sample
    kind: tarball_url
    local_path: sample
    source: "http://127.0.0.1:9/never-called.tar.bz2"
    required_files: [model.bin]
""",
    )
    rc = mod.main(
        [
            "--manifest",
            str(manifest_path),
            "--models-dir",
            str(tmp_path / "models"),
            "fetch",
            "--offline",
        ]
    )
    assert rc == 1
    captured = capsys.readouterr()
    assert "OFFLINE MODE" in captured.err
    assert "sample" in captured.err


def test_export_and_import_bundle_roundtrip_and_tamper_detection(tmp_path: Path) -> None:
    mod = _load_artifacts_module()
    src_models = tmp_path / "src_models"
    dst_models = tmp_path / "dst_models"
    bundle_dir = tmp_path / "bundle"

    art_dir = src_models / "tiny"
    art_dir.mkdir(parents=True)
    data = b"weights-content-v1"
    (art_dir / "model.bin").write_bytes(data)
    (art_dir / ".cache").mkdir()
    (art_dir / ".cache" / "ignored.tmp").write_bytes(b"skip")
    (art_dir / "leftover.tar.bz2").write_bytes(b"skip")

    manifest_path = _write_manifest(
        tmp_path,
        f"""
manifest_version: 1
artifacts:
  - id: tiny
    kind: hf_snapshot
    local_path: tiny
    licence: MIT
    redistributable: true
    offline_export: true
    required_files:
      - path: model.bin
        size_bytes: {len(data)}
        sha256: "{_sha256(data)}"
""",
    )
    assert mod.main(["--manifest", str(manifest_path), "--models-dir", str(src_models), "export-bundle", "--out", str(bundle_dir)]) == 0
    assert (bundle_dir / "models" / "tiny" / "model.bin").is_file()
    assert not (bundle_dir / "models" / "tiny" / ".cache" / "ignored.tmp").exists()
    assert not (bundle_dir / "models" / "tiny" / "leftover.tar.bz2").exists()

    assert mod.main(["--manifest", str(manifest_path), "--models-dir", str(dst_models), "import-bundle", "--from", str(bundle_dir)]) == 0
    assert (dst_models / "tiny" / "model.bin").read_bytes() == data
    # Re-import reuses existing file cleanly
    assert mod.main(["--manifest", str(manifest_path), "--models-dir", str(dst_models), "import-bundle", "--from", str(bundle_dir)]) == 0

    # Tampered file in bundle fails verification before overwriting dst
    (bundle_dir / "models" / "tiny" / "model.bin").write_bytes(b"tampered-content!!")
    assert mod.main(["--manifest", str(manifest_path), "--models-dir", str(dst_models), "import-bundle", "--from", str(bundle_dir)]) == 1
    assert (dst_models / "tiny" / "model.bin").read_bytes() == data

    # Path traversal in bundle manifest is rejected
    meta = json.loads((bundle_dir / "bundle-manifest.json").read_text(encoding="utf-8"))
    meta["artifacts"][0]["files"][0]["path"] = "../escape.bin"
    (bundle_dir / "bundle-manifest.json").write_text(json.dumps(meta), encoding="utf-8")
    assert mod.main(["--manifest", str(manifest_path), "--models-dir", str(dst_models), "import-bundle", "--from", str(bundle_dir)]) == 1


def test_resumable_download_and_corrupt_checksum_quarantine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    mod = _load_artifacts_module()
    payload = b"0123456789ABCDEF" * 16
    good_sha = _sha256(payload)

    class RangeHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):
                start = int(rng.split("=", 1)[1].split("-", 1)[0])
                body = payload[start:]
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{len(payload) - 1}/{len(payload)}")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), RangeHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        dest = tmp_path / "downloaded.bin"
        part = dest.with_suffix(dest.suffix + ".part")
        part.write_bytes(payload[:32])
        mod._download_resumable(f"http://127.0.0.1:{port}/model.bin", dest, expected_sha256=good_sha, expected_size=len(payload))
        assert dest.read_bytes() == payload
        assert not part.exists()

        bad_dest = tmp_path / "bad.bin"
        with pytest.raises(mod.ArtifactError, match="SHA-256 mismatch"):
            mod._download_resumable(f"http://127.0.0.1:{port}/model.bin", bad_dest, expected_sha256="0" * 64, expected_size=len(payload))
        assert not bad_dest.exists()
        assert bad_dest.with_suffix(bad_dest.suffix + ".corrupt").is_file()
    finally:
        server.shutdown()
        server.server_close()
