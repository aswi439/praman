#!/usr/bin/env python3
"""DYNAMISM centralized AI model and artifact manager.

Manages heavyweight models independently from Git using ``models/artifacts.yaml``.
Supports shared model caches (``DYNAMISM_MODELS_DIR`` or ``--models-dir``), SHA-256
verification, resumable atomic HTTP downloads (``.part`` + ``Range``), strict offline
mode, and offline distribution bundle export/import.

Examples:
    python scripts/artifacts.py status
    python scripts/artifacts.py verify --quick
    python scripts/artifacts.py verify
    python scripts/artifacts.py fetch --only whisper_tiny_en diarization_bundle
    python scripts/artifacts.py fetch --offline
    python scripts/artifacts.py export-bundle --out ../dynamism-offline-v1 --dry-run
    python scripts/artifacts.py import-bundle --from ../dynamism-offline-v1
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = REPO_ROOT / "models" / "artifacts.yaml"
BUNDLE_FORMAT = "dynamism-artifact-bundle/1"
BUNDLE_MANIFEST = "bundle-manifest.json"
SKIP_EXPORT_DIRS = {".cache", "__pycache__"}
SKIP_EXPORT_SUFFIXES = {".part", ".tmp", ".tar.bz2"}


class ArtifactError(RuntimeError):
    """Raised when artifact validation, download, or bundle handling fails."""


def _is_offline(flag: bool = False) -> bool:
    if flag:
        return True
    return os.environ.get("DYNAMISM_OFFLINE_MODE", "").strip().lower() in {"1", "true", "yes"}


def _default_models_dir(override: Path | None = None) -> Path:
    if override is not None:
        return override.expanduser().resolve()
    env = os.environ.get("DYNAMISM_MODELS_DIR", "").strip()
    if env:
        candidate = Path(env).expanduser()
        return candidate.resolve() if candidate.is_absolute() else (REPO_ROOT / candidate).resolve()
    return (REPO_ROOT / "models").resolve()


def _load_manifest(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:
        raise ArtifactError(
            "PyYAML is required to read models/artifacts.yaml. "
            "Run with the project venv (.venv\\Scripts\\python.exe scripts/artifacts.py ...)."
        ) from exc
    if not path.is_file():
        raise ArtifactError(f"Artifact manifest not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("artifacts"), list):
        raise ArtifactError(f"Invalid artifact manifest: {path}")
    return data


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _dir_size_bytes(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    if not path.is_dir():
        return 0
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            total += item.stat().st_size
    return total


def _safe_relpath(rel: str) -> Path:
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts or ":" in rel or not p.parts:
        raise ArtifactError(f"Unsafe relative path in manifest: {rel!r}")
    return p


def _installed_ollama_models() -> tuple[bool, dict[str, str], str]:
    ollama = shutil.which("ollama")
    if not ollama:
        return False, {}, "ollama CLI not found on PATH"
    try:
        completed = subprocess.run(
            [ollama, "list"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, {}, f"ollama list failed: {exc}"
    if completed.returncode != 0:
        return False, {}, (completed.stderr or completed.stdout).strip()[:200] or "ollama service not reachable"
    models: dict[str, str] = {}
    for line in completed.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            models[parts[0]] = parts[1]
    return True, models, "ok"


def _resolve_artifact_dir(entry: dict[str, Any], models_dir: Path) -> tuple[Path | None, bool]:
    """Return ``(existing_dir, is_alternate)`` for a filesystem artifact."""
    primary = models_dir / _safe_relpath(str(entry["local_path"]))
    if primary.exists():
        return primary, False
    for alt in entry.get("alternate_paths") or []:
        candidate = models_dir / _safe_relpath(str(alt))
        if candidate.exists():
            return candidate, True
    return None, False


def _inspect_entry(
    entry: dict[str, Any],
    models_dir: Path,
    *,
    check_hashes: bool = False,
    ollama_state: tuple[bool, dict[str, str], str] | None = None,
) -> dict[str, Any]:
    art_id = str(entry["id"])
    kind = str(entry.get("kind") or "")
    result: dict[str, Any] = {
        "id": art_id,
        "kind": kind,
        "required": bool(entry.get("required", False)),
        "licence": entry.get("licence"),
        "status": "missing",
        "path": None,
        "size_mb": 0.0,
        "details": [],
    }
    if kind == "ollama":
        ok, installed, reason = ollama_state if ollama_state is not None else _installed_ollama_models()
        ref = str(entry["runtime_ref"])
        result["path"] = f"ollama://{ref}"
        if not ok:
            result["status"] = "ollama_unavailable"
            result["details"].append(reason)
            return result
        digest = installed.get(ref)
        if not digest and ":" in ref:
            base_name = ref.split(":", 1)[0]
            if ref.endswith(":latest"):
                digest = installed.get(base_name)
        if not digest:
            result["status"] = "missing"
            result["details"].append(f"Not installed in Ollama. Run: ollama pull {ref}")
            return result
        expected_prefix = str(entry.get("digest_prefix") or "").strip().lower()
        result["size_mb"] = float(entry.get("approx_size_mb") or 0.0)
        if expected_prefix and not digest.lower().startswith(expected_prefix):
            result["status"] = "version_mismatch"
            result["details"].append(f"Installed digest {digest} does not start with {expected_prefix}.")
            return result
        result["status"] = "ok"
        result["details"].append(f"digest {digest}")
        return result

    existing, is_alt = _resolve_artifact_dir(entry, models_dir)
    if existing is None:
        result["path"] = str(models_dir / _safe_relpath(str(entry["local_path"])))
        result["details"].append("Directory missing.")
        return result

    result["path"] = str(existing)
    result["size_mb"] = round(_dir_size_bytes(existing) / (1024 * 1024), 2)
    problems: list[str] = []

    for rel_dir in entry.get("required_dirs") or []:
        if not (existing / _safe_relpath(str(rel_dir))).is_dir():
            problems.append(f"Missing required directory: {rel_dir}")

    for spec in entry.get("required_files") or []:
        if isinstance(spec, str):
            spec = {"path": spec}
        rel = str(spec["path"])
        target = existing / _safe_relpath(rel)
        if not target.is_file():
            problems.append(f"Missing file: {rel}")
            continue
        actual_size = target.stat().st_size
        if actual_size == 0:
            problems.append(f"Empty file: {rel}")
            continue
        if not is_alt:
            expected_size = spec.get("size_bytes")
            if expected_size is not None and actual_size != int(expected_size):
                problems.append(f"Size mismatch for {rel}: got {actual_size}, expected {expected_size}")
                continue
            expected_sha = spec.get("sha256")
            if check_hashes and expected_sha:
                actual_sha = _sha256_file(target)
                if actual_sha.lower() != str(expected_sha).lower():
                    problems.append(f"SHA-256 mismatch for {rel}: got {actual_sha[:12]}..., expected {str(expected_sha)[:12]}...")

    if problems:
        has_any_file = any(item.startswith(("Size mismatch", "SHA-256 mismatch", "Empty file")) for item in problems)
        result["status"] = "corrupt" if has_any_file else "incomplete"
        result["details"] = problems
    else:
        result["status"] = "ok_alternate" if is_alt else "ok"
        if is_alt:
            result["details"].append(f"Using compatible alternate directory {existing.name}; primary checksum skipped.")
    return result


def _download_resumable(url: str, dest: Path, *, expected_sha256: str | None = None, expected_size: int | None = None) -> None:
    """Download ``url`` into ``dest.part`` with optional HTTP Range resume and atomic replace."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    existing = part.stat().st_size if part.is_file() else 0
    headers: dict[str, str] = {"User-Agent": "dynamism-artifacts/1.0"}
    if existing > 0:
        headers["Range"] = f"bytes={existing}-"

    request = urllib.request.Request(url, headers=headers)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
            code = getattr(response, "status", 200)
            if existing > 0 and code == 200:
                # Server ignored Range; restart cleanly.
                existing = 0
                mode = "wb"
            elif existing > 0 and code == 206:
                mode = "ab"
            else:
                existing = 0
                mode = "wb"
            total_hdr = response.headers.get("Content-Length")
            total = (existing + int(total_hdr)) if total_hdr and total_hdr.isdigit() else expected_size
            downloaded = existing
            last_pct = -1
            with part.open(mode) as handle:
                while True:
                    chunk = response.read(1 << 20)
                    if not chunk:
                        break
                    handle.write(chunk)
                    downloaded += len(chunk)
                    if total:
                        pct = int(downloaded * 100 / total)
                        if pct >= last_pct + 10 or downloaded == total:
                            print(f"  {dest.name}: {pct}% ({downloaded / (1024 * 1024):.1f} MB)")
                            last_pct = pct
    except urllib.error.HTTPError as exc:
        if exc.code == 416 and part.is_file():
            # Already fully downloaded in .part; fall through to verification.
            pass
        else:
            raise ArtifactError(f"HTTP {exc.code} downloading {url} (partial file kept at {part.name})") from exc
    except OSError as exc:
        raise ArtifactError(f"Download interrupted for {url}: {exc} (resume supported via {part.name})") from exc

    if expected_size is not None and part.stat().st_size != int(expected_size):
        raise ArtifactError(
            f"Size mismatch after downloading {dest.name}: got {part.stat().st_size}, expected {expected_size}. "
            f"Partial file left at {part.name}; re-run or delete it to retry."
        )
    if expected_sha256:
        actual = _sha256_file(part)
        if actual.lower() != expected_sha256.lower():
            corrupt_path = dest.with_suffix(dest.suffix + ".corrupt")
            os.replace(part, corrupt_path)
            raise ArtifactError(
                f"SHA-256 mismatch for {dest.name}: got {actual}, expected {expected_sha256}. "
                f"Corrupt partial file moved to {corrupt_path.name}."
            )
    os.replace(part, dest)


def _extract_tar_bz2(archive: Path, dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:bz2") as tar:
        tar.extractall(dest_dir, filter="data")


def _fetch_entry(entry: dict[str, Any], models_dir: Path, *, keep_archives: bool = False) -> None:
    kind = str(entry["kind"])
    art_id = str(entry["id"])
    target = models_dir / _safe_relpath(str(entry["local_path"])) if kind != "ollama" else models_dir

    if kind == "ollama":
        ollama = shutil.which("ollama")
        if not ollama:
            raise ArtifactError("Ollama CLI not found on PATH. Install Ollama from https://ollama.com first.")
        ref = str(entry["runtime_ref"])
        print(f"Pulling Ollama model {ref} ...")
        completed = subprocess.run([ollama, "pull", ref])
        if completed.returncode != 0:
            raise ArtifactError(f"ollama pull {ref} failed with exit code {completed.returncode}.")
        return

    if kind == "hf_whisper":
        try:
            from faster_whisper.utils import download_model
        except ImportError as exc:
            raise ArtifactError("faster-whisper is missing. Install apps/api/requirements-media.txt first.") from exc
        target.mkdir(parents=True, exist_ok=True)
        print(f"Downloading Whisper {entry['whisper_size']} into {target} ...")
        download_model(str(entry["whisper_size"]), output_dir=str(target))
        return

    if kind == "hf_snapshot":
        try:
            from huggingface_hub import snapshot_download
        except ImportError as exc:
            raise ArtifactError("huggingface_hub is missing. Install apps/api/requirements-media.txt first.") from exc
        target.mkdir(parents=True, exist_ok=True)
        kwargs: dict[str, Any] = {
            "repo_id": str(entry["repo_id"]),
            "local_dir": str(target),
        }
        if entry.get("revision"):
            kwargs["revision"] = str(entry["revision"])
        if entry.get("allow_patterns"):
            kwargs["allow_patterns"] = list(entry["allow_patterns"])
        if entry.get("ignore_patterns"):
            kwargs["ignore_patterns"] = list(entry["ignore_patterns"])
        token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_HUB_TOKEN")
        if token:
            kwargs["token"] = token
        print(f"Downloading {entry['repo_id']} into {target} ...")
        snapshot_download(**kwargs)
        return

    if kind == "tarball_url":
        parent = target.parent
        parent.mkdir(parents=True, exist_ok=True)
        archive_name = Path(str(entry["source"])).name or f"{art_id}.tar.bz2"
        archive = parent / archive_name
        if not archive.is_file():
            print(f"Downloading {entry['source']} ...")
            _download_resumable(str(entry["source"]), archive)
        print(f"Extracting {archive.name} ...")
        _extract_tar_bz2(archive, parent)
        extracted_name = entry.get("extract_dirname")
        if extracted_name:
            extracted = parent / str(extracted_name)
            if extracted.is_dir() and extracted.resolve() != target.resolve():
                if target.exists():
                    shutil.rmtree(target)
                extracted.rename(target)
        if not keep_archives:
            archive.unlink(missing_ok=True)
        return

    if kind == "multi_url":
        target.mkdir(parents=True, exist_ok=True)
        for item in entry.get("downloads") or []:
            url = str(item["url"])
            if item.get("type") == "tar_bz2":
                archive = target / (Path(url).name or f"{art_id}.tar.bz2")
                _download_resumable(url, archive, expected_sha256=item.get("sha256"), expected_size=item.get("size_bytes"))
                _extract_tar_bz2(archive, target / _safe_relpath(str(item.get("extract_to", "."))))
                if not keep_archives:
                    archive.unlink(missing_ok=True)
            else:
                dest = target / _safe_relpath(str(item["dest"]))
                _download_resumable(url, dest, expected_sha256=item.get("sha256"), expected_size=item.get("size_bytes"))
        return

    if kind == "paddle_cache":
        raise ArtifactError(
            "PaddleOCR models are warmed via the isolated .venv-paddle environment:\n"
            "  .venv-paddle\\Scripts\\python.exe scripts/paddle_ocr_worker.py --health\n"
            "Or import a pre-warmed cache from an offline bundle using `scripts/artifacts.py import-bundle`."
        )

    raise ArtifactError(f"Unsupported artifact kind {kind!r} for {art_id}.")


def _select_entries(manifest: dict[str, Any], only: list[str] | None, *, required_only: bool = False, skip_ollama: bool = False) -> list[dict[str, Any]]:
    all_entries: list[dict[str, Any]] = list(manifest["artifacts"])
    by_id = {str(e["id"]): e for e in all_entries}
    if only:
        unknown = [item for item in only if item not in by_id]
        if unknown:
            raise ArtifactError(f"Unknown artifact id(s): {', '.join(unknown)}. Valid: {', '.join(by_id)}")
        selected = [by_id[item] for item in only]
    else:
        selected = all_entries
    if required_only:
        selected = [e for e in selected if e.get("required")]
    if skip_ollama:
        selected = [e for e in selected if e.get("kind") != "ollama"]
    return selected


def _iter_export_files(source_dir: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(source_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(source_dir)
        if any(part in SKIP_EXPORT_DIRS for part in rel.parts):
            continue
        if path.name.endswith(tuple(SKIP_EXPORT_SUFFIXES)):
            continue
        files.append(path)
    return files


def _cmd_status(args: argparse.Namespace, manifest: dict[str, Any], models_dir: Path) -> int:
    entries = _select_entries(manifest, args.only, skip_ollama=args.skip_ollama)
    ollama_state = _installed_ollama_models() if any(e.get("kind") == "ollama" for e in entries) else None
    rows = [_inspect_entry(e, models_dir, check_hashes=args.checksums, ollama_state=ollama_state) for e in entries]
    if args.json:
        print(json.dumps({"models_dir": str(models_dir), "artifacts": rows}, indent=2))
    else:
        print(f"Models directory: {models_dir}")
        for row in rows:
            tag = "[REQ]" if row["required"] else "[OPT]"
            print(f"  {tag} {row['id']:<26} {row['status']:<18} {row['size_mb']:>8.1f} MB  {row['path']}")
            for detail in row["details"]:
                print(f"        -> {detail}")
    return 0


def _cmd_verify(args: argparse.Namespace, manifest: dict[str, Any], models_dir: Path) -> int:
    entries = _select_entries(manifest, args.only, required_only=args.required_only, skip_ollama=args.skip_ollama)
    ollama_state = _installed_ollama_models() if any(e.get("kind") == "ollama" for e in entries) else None
    rows = [_inspect_entry(e, models_dir, check_hashes=not args.quick, ollama_state=ollama_state) for e in entries]
    failures = [r for r in rows if r["status"] not in {"ok", "ok_alternate"}]
    if args.json:
        print(json.dumps({"models_dir": str(models_dir), "ok": not failures, "artifacts": rows}, indent=2))
    else:
        mode = "quick" if args.quick else "sha256"
        print(f"Verification ({mode}) against {models_dir}:")
        for row in rows:
            marker = "OK" if row["status"] in {"ok", "ok_alternate"} else "FAIL"
            print(f"  [{marker:<4}] {row['id']:<26} {row['status']:<18} {row['size_mb']:>8.1f} MB")
            for detail in row["details"]:
                print(f"         -> {detail}")
    return 1 if failures else 0


def _cmd_fetch(args: argparse.Namespace, manifest: dict[str, Any], models_dir: Path) -> int:
    offline = _is_offline(args.offline)
    entries = _select_entries(manifest, args.only, required_only=args.required_only, skip_ollama=args.skip_ollama)
    ollama_state = _installed_ollama_models() if any(e.get("kind") == "ollama" for e in entries) else None
    missing: list[dict[str, Any]] = []
    for entry in entries:
        status = _inspect_entry(entry, models_dir, check_hashes=not args.skip_checksums, ollama_state=ollama_state)
        if status["status"] in {"ok", "ok_alternate"}:
            print(f"[SKIP] {entry['id']} ({status['status']})")
        else:
            missing.append(entry)
    if not missing:
        print("All selected artifacts are already installed and valid.")
        return 0
    if offline:
        names = ", ".join(str(e["id"]) for e in missing)
        print(f"OFFLINE MODE: refusing network downloads for missing/invalid artifact(s): {names}", file=sys.stderr)
        print("Import them locally with: python scripts/artifacts.py import-bundle --from <bundle-dir>", file=sys.stderr)
        return 1
    if args.dry_run:
        for entry in missing:
            print(f"[PLAN] Would fetch {entry['id']} ({entry.get('approx_size_mb', '?')} MB) from {entry.get('source')}")
        return 0
    errors: list[str] = []
    for entry in missing:
        try:
            _fetch_entry(entry, models_dir, keep_archives=args.keep_archives)
            post = _inspect_entry(entry, models_dir, check_hashes=not args.skip_checksums)
            if post["status"] not in {"ok", "ok_alternate"}:
                errors.append(f"{entry['id']}: post-fetch verification failed ({post['status']}: {'; '.join(post['details'])})")
            else:
                print(f"[DONE] {entry['id']} verified ({post['status']})")
        except ArtifactError as exc:
            errors.append(f"{entry['id']}: {exc}")
    if errors:
        print("\nSome artifacts could not be provisioned:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    return 0


def _cmd_export_bundle(args: argparse.Namespace, manifest: dict[str, Any], models_dir: Path) -> int:
    entries = _select_entries(manifest, args.only, skip_ollama=True)
    out_dir = args.out.expanduser().resolve()
    bundle_entries: list[dict[str, Any]] = []
    total_bytes = 0
    for entry in entries:
        if entry.get("offline_export") != True:  # noqa: E712 - must be explicit True
            continue
        if not entry.get("redistributable", False):
            print(f"[SKIP] {entry['id']} marked non-redistributable.")
            continue
        existing, _ = _resolve_artifact_dir(entry, models_dir)
        if existing is None:
            print(f"[MISS] {entry['id']} not present in {models_dir}; skipping.")
            continue
        rel_root = existing.relative_to(models_dir).as_posix()
        files = _iter_export_files(existing)
        art_bytes = sum(p.stat().st_size for p in files)
        total_bytes += art_bytes
        if args.dry_run:
            print(f"[PLAN] {entry['id']:<24} {len(files):>4} files  {art_bytes / (1024 * 1024):>8.1f} MB  ({rel_root})")
            bundle_entries.append({"id": entry["id"], "local_path": rel_root, "file_count": len(files), "bytes": art_bytes})
            continue
        file_records: list[dict[str, Any]] = []
        for src in files:
            rel_in_models = src.relative_to(models_dir).as_posix()
            dst = out_dir / "models" / rel_in_models
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            file_records.append(
                {
                    "path": rel_in_models,
                    "size_bytes": src.stat().st_size,
                    "sha256": _sha256_file(dst),
                }
            )
        bundle_entries.append(
            {
                "id": entry["id"],
                "local_path": rel_root,
                "licence": entry.get("licence"),
                "redistribution_note": entry.get("redistribution_note"),
                "files": file_records,
            }
        )
        print(f"[COPY] {entry['id']:<24} {len(files):>4} files  {art_bytes / (1024 * 1024):>8.1f} MB")

    bundle_meta = {
        "format": BUNDLE_FORMAT,
        "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "total_bytes": total_bytes,
        "artifacts": bundle_entries,
        "ollama_models": [
            {"id": e["id"], "runtime_ref": e["runtime_ref"], "digest_prefix": e.get("digest_prefix"), "licence": e.get("licence")}
            for e in manifest["artifacts"]
            if e.get("kind") == "ollama"
        ],
    }
    if args.dry_run:
        print(f"Dry run complete: {len(bundle_entries)} artifact(s), {total_bytes / (1024 * 1024):.1f} MB total -> {out_dir}")
        return 0
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / BUNDLE_MANIFEST).write_text(json.dumps(bundle_meta, indent=2), encoding="utf-8")
    print(f"Exported bundle manifest to {out_dir / BUNDLE_MANIFEST} ({total_bytes / (1024 * 1024):.1f} MB)")
    return 0


def _cmd_import_bundle(args: argparse.Namespace, _manifest: dict[str, Any], models_dir: Path) -> int:
    bundle_dir = args.source.expanduser().resolve()
    manifest_file = bundle_dir / BUNDLE_MANIFEST
    if not manifest_file.is_file():
        raise ArtifactError(f"Bundle manifest not found: {manifest_file}")
    bundle = json.loads(manifest_file.read_text(encoding="utf-8"))
    if bundle.get("format") != BUNDLE_FORMAT:
        raise ArtifactError(f"Unsupported bundle format: {bundle.get('format')!r}")

    copied = 0
    skipped = 0
    for artifact in bundle.get("artifacts") or []:
        for rec in artifact.get("files") or []:
            rel = _safe_relpath(str(rec["path"]))
            src = bundle_dir / "models" / rel
            if not src.is_file():
                raise ArtifactError(f"Bundle is missing file: {rel}")
            expected_size = int(rec["size_bytes"])
            expected_sha = str(rec["sha256"])
            if src.stat().st_size != expected_size:
                raise ArtifactError(f"Bundle size mismatch for {rel}")
            if _sha256_file(src).lower() != expected_sha.lower():
                raise ArtifactError(f"Bundle SHA-256 mismatch for {rel}")
            dst = models_dir / rel
            if (
                dst.is_file()
                and not args.force
                and dst.stat().st_size == expected_size
                and _sha256_file(dst).lower() == expected_sha.lower()
            ):
                skipped += 1
                continue
            if args.dry_run:
                print(f"[PLAN] Would import {rel} ({expected_size} bytes)")
                copied += 1
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            part = dst.with_suffix(dst.suffix + ".part")
            shutil.copy2(src, part)
            os.replace(part, dst)
            copied += 1
    print(f"Import complete: {copied} file(s) {'planned' if args.dry_run else 'imported'}, {skipped} reused -> {models_dir}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="DYNAMISM model and artifact manager")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="Path to artifacts.yaml")
    parser.add_argument("--models-dir", type=Path, default=None, help="Override DYNAMISM_MODELS_DIR")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Show local presence and sizes for manifest artifacts")
    p_status.add_argument("--only", nargs="*", default=None)
    p_status.add_argument("--skip-ollama", action="store_true")
    p_status.add_argument("--checksums", action="store_true")
    p_status.add_argument("--json", action="store_true")

    p_verify = sub.add_parser("verify", help="Verify artifact completeness and SHA-256 checksums")
    p_verify.add_argument("--only", nargs="*", default=None)
    p_verify.add_argument("--required-only", action="store_true")
    p_verify.add_argument("--skip-ollama", action="store_true")
    p_verify.add_argument("--quick", action="store_true", help="Skip SHA-256 hashing of large files")
    p_verify.add_argument("--json", action="store_true")

    p_fetch = sub.add_parser("fetch", help="Provision missing or invalid artifacts only")
    p_fetch.add_argument("--only", nargs="*", default=None)
    p_fetch.add_argument("--required-only", action="store_true")
    p_fetch.add_argument("--skip-ollama", action="store_true")
    p_fetch.add_argument("--skip-checksums", action="store_true")
    p_fetch.add_argument("--keep-archives", action="store_true")
    p_fetch.add_argument("--offline", action="store_true", help="Never contact the network")
    p_fetch.add_argument("--dry-run", action="store_true")

    p_export = sub.add_parser("export-bundle", help="Export authorized local artifacts for offline transfer")
    p_export.add_argument("--out", type=Path, required=True)
    p_export.add_argument("--only", nargs="*", default=None)
    p_export.add_argument("--dry-run", action="store_true")

    p_import = sub.add_parser("import-bundle", help="Verify and import artifacts from an offline bundle")
    p_import.add_argument("--from", dest="source", type=Path, required=True)
    p_import.add_argument("--force", action="store_true")
    p_import.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        manifest = _load_manifest(args.manifest.expanduser().resolve())
        models_dir = _default_models_dir(args.models_dir)
        handlers = {
            "status": _cmd_status,
            "verify": _cmd_verify,
            "fetch": _cmd_fetch,
            "export-bundle": _cmd_export_bundle,
            "import-bundle": _cmd_import_bundle,
        }
        return handlers[args.command](args, manifest, models_dir)
    except (ArtifactError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
