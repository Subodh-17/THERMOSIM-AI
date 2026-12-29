"""Tests for the standalone release archive verifier (`verify_release_zip.py`)."""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
VERIFIER_PATH = REPO_ROOT / "reports" / "task020_evidence" / "release" / "verify_release_zip.py"
PPTX_PATH = next((REPO_ROOT / "deliverables").glob("THERMOSIM_AI_*FINAL.pptx"), None)
PDF_SHA = "7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf"
PDF_PATH = next((p for p in REPO_ROOT.glob("*.pdf") if hashlib.sha256(p.read_bytes()).hexdigest() == PDF_SHA), None)

# The verifier pins the specification PDF's SHA-256; the PDF is kept locally but not published in Git.
pytestmark = pytest.mark.skipif(PDF_PATH is None, reason="specification PDF is local-only (not tracked in Git)")
TOP = "THERMOSIM_AI_FINAL_RELEASE"


def _minimal_15_slide_pptx_bytes() -> bytes:
    if PPTX_PATH:
        return PPTX_PATH.read_bytes()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("ppt/presentation.xml", b"<p:presentation/>")
        for i in range(1, 16):
            zf.writestr(f"ppt/slides/slide{i}.xml", b"<p:sld/>")
    return buf.getvalue()


def _baseline_release_files() -> dict[str, bytes]:
    files: dict[str, bytes] = {
        "README.md": b"# THERMOSIM AI\n\nSee [Runbook](infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md).\n",
        "pyproject.toml": b"[project]\nname = 'thermosim'\n",
        "requirements.lock.txt": b"# locked\n",
        "specification.pdf": PDF_PATH.read_bytes(),
        ".github/workflows/ci.yml": b"name: CI\n",
        "src/thermosim/backend/app.py": b"app = None\n",
        "src/thermosim/backend/hybrid_api.py": b"router = None\n",
        "src/thermosim/worker/runner.py": b"runner = None\n",
        "frontend/package.json": b'{"name": "fe"}\n',
        "frontend/package-lock.json": b"{}\n",
        "infra/Dockerfile.api": b"FROM python:3.11-slim\n",
        "infra/requirements-cloud.txt": b"fastapi>=0.141\n",
        "infra/.env.cloud.example": b"THERMOSIM_DATABASE_URL=postgresql://postgres:<PASSWORD>@host:5432/postgres\n",
        "infra/.env.worker.example": b"THERMOSIM_WORKER_ID=rtx5070\n",
        "infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md": b"# Runbook\n",
        "infra/migrations/001_hybrid_schema_v2.sql": b"-- v2\n",
        "infra/migrations/002_lock_down_data_api.sql": b"-- rls\n",
        "deliverables/THERMOSIM_AI_FINAL.pptx": _minimal_15_slide_pptx_bytes(),
        "deliverables/build_presentation.py": b"# builder\n",
        "reports/task011_evidence/scientific_and_performance/reverify.py": b"# reverify\n",
        "reports/task020_evidence/release/verify_release_zip.py": VERIFIER_PATH.read_bytes(),
    }
    for case_id in ("Case-0", "Case-1A", "Case-1B", "Case-2A", "Case-2B"):
        files[f"experiments/pinn/outputs/{case_id}/model.pt"] = f"ckpt-{case_id}".encode("ascii")
    return files


def _build_zip_from_map(
    zip_path: Path,
    content_files: dict[str, bytes],
    *,
    manifest_override: dict | None = None,
    checksum_extra_line: str = "",
    drop_from_checksums: set[str] | None = None,
    raw_entries: list[tuple[str, bytes]] | None = None,
) -> None:
    all_blobs = dict(content_files)
    manifest = manifest_override or {
        "name": "test",
        "git_commit": "0" * 40,
        "file_count": len(all_blobs),
        "total_bytes": sum(len(b) for b in all_blobs.values()),
        "files": [
            {"path": p, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
            for p, b in sorted(all_blobs.items())
        ],
    }
    all_blobs["RELEASE_MANIFEST.json"] = (json.dumps(manifest, indent=1) + "\n").encode("utf-8")
    drop = drop_from_checksums or set()
    checks = "".join(
        f"{hashlib.sha256(b).hexdigest()}  {p}\n"
        for p, b in sorted(all_blobs.items())
        if p not in drop
    )
    if checksum_extra_line:
        checks += checksum_extra_line
    all_blobs["CHECKSUMS.sha256"] = checks.encode("utf-8")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel, blob in sorted(all_blobs.items()):
            zf.writestr(f"{TOP}/{rel}", blob)
        if raw_entries:
            for raw_name, blob in raw_entries:
                zf.writestr(raw_name, blob)


def _run_verifier(zip_path: Path, extract_dir: Path, verifier_script: Path = VERIFIER_PATH, cwd: Path | None = None) -> tuple[int, dict]:
    proc = subprocess.run(
        [sys.executable, str(verifier_script), str(zip_path), str(extract_dir)],
        cwd=str(cwd or extract_dir.parent),
        capture_output=True,
        text=True,
        timeout=30,
    )
    payload = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {"raw_stdout": proc.stdout, "stderr": proc.stderr}
    return proc.returncode, payload


def test_verifier_passes_standalone_from_extracted_directory(tmp_path: Path) -> None:
    files = _baseline_release_files()
    zpath = tmp_path / "release.zip"
    _build_zip_from_map(zpath, files)

    # Simulate extracting outside the original repo and running the extracted verifier itself
    stage1 = tmp_path / "stage1"
    with zipfile.ZipFile(zpath) as zf:
        zf.extractall(stage1)
    extracted_verifier = stage1 / TOP / "reports" / "task020_evidence" / "release" / "verify_release_zip.py"

    stage2 = tmp_path / "stage2"
    rc, res = _run_verifier(zpath, stage2, verifier_script=extracted_verifier, cwd=stage1 / TOP)
    assert rc == 0, res
    assert res["failed"] == []
    assert res["forbidden_files"] == []  # infra/.env.*.example allowed cleanly
    assert res["deck_slides"] == 15
    assert res["specification_pdf_sha256_ok"] is True


def test_verifier_rejects_corrupt_checksum_and_manifest_mismatch(tmp_path: Path) -> None:
    files = _baseline_release_files()
    zpath = tmp_path / "bad_sum.zip"
    # Build valid metadata first, then corrupt one file inside ZIP
    _build_zip_from_map(zpath, files)
    zcorrupt = tmp_path / "corrupt.zip"
    with zipfile.ZipFile(zpath) as src, zipfile.ZipFile(zcorrupt, "w") as dst:
        for info in src.infolist():
            blob = src.read(info.filename)
            if info.filename.endswith("/pyproject.toml"):
                blob = b"[project]\nname = 'tampered'\n"
            dst.writestr(info.filename, blob)

    rc, res = _run_verifier(zcorrupt, tmp_path / "ext_sum")
    assert rc == 1
    assert "checksum_mismatches" in res["failed"]
    assert "manifest_mismatches" in res["failed"]


def test_verifier_rejects_unexpected_and_missing_manifest_entries(tmp_path: Path) -> None:
    files = _baseline_release_files()
    # Add an extra file to disk not listed in manifest (and missing from checksums)
    files["docs/UNLISTED.md"] = b"surprise"
    manifest_without = {
        "name": "test",
        "git_commit": "0" * 40,
        "file_count": len(files) - 1,
        "files": [
            {"path": p, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
            for p, b in sorted(files.items())
            if p != "docs/UNLISTED.md"
        ],
    }
    zpath = tmp_path / "unexpected.zip"
    _build_zip_from_map(
        zpath,
        files,
        manifest_override=manifest_without,
        drop_from_checksums={"docs/UNLISTED.md"},
        checksum_extra_line="0" * 64 + "  docs/GHOST_MISSING.md\n",
    )
    rc, res = _run_verifier(zpath, tmp_path / "ext_unexpected")
    assert rc == 1
    assert "files_not_in_manifest" in res["failed"]
    assert "files_not_in_checksums" in res["failed"]
    assert "checksum_entries_missing" in res["failed"]


def test_verifier_rejects_duplicates_unsafe_paths_forbidden_secrets_and_missing_required(tmp_path: Path) -> None:
    # 1. Duplicate ZIP entry & path traversal & forbidden .env & secret
    files = _baseline_release_files()
    zbad = tmp_path / "unsafe.zip"
    _build_zip_from_map(
        zbad,
        files,
        raw_entries=[
            (f"{TOP}/README.md", b"# duplicate readme"),
            ("../escape.txt", b"evil"),
            (f"{TOP}/infra/.env.production", b"AKIA" + b"IOSFODNN7EXAMPLEKEY\n"),
        ],
    )
    ext_bad = tmp_path / "ext_bad"
    rc, res = _run_verifier(zbad, ext_bad)
    assert rc == 1
    assert "duplicates" in res["failed"]
    assert "unsafe_paths" in res["failed"]
    assert "forbidden_files" in res["failed"]
    assert "secret_hits" in res["failed"]
    # Must fail closed before extracting unsafe paths into extract dir!
    assert not ext_bad.exists()

    # 2. Missing required release file (Case-2B checkpoint deleted cleanly from archive & manifest)
    files_missing_req = _baseline_release_files()
    del files_missing_req["experiments/pinn/outputs/Case-2B/model.pt"]
    zmiss = tmp_path / "missing_req.zip"
    _build_zip_from_map(zmiss, files_missing_req)
    rc2, res2 = _run_verifier(zmiss, tmp_path / "ext_miss")
    assert rc2 == 1
    assert "missing_required_files" in res2["failed"]
    assert "experiments/pinn/outputs/Case-2B/model.pt" in res2["missing_required_files"]
    shutil.rmtree(tmp_path / "ext_miss", ignore_errors=True)
