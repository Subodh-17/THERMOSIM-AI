"""TASK 020 Phase 8: verify the release ZIP and extract it cleanly outside the source tree.

Usage: python verify_release_zip.py <zip> <empty_extract_dir>   -> prints JSON, exit 1 on any failed check.
Checks: ZIP integrity, duplicates (exact & case-insensitive), path traversal, symlinks, forbidden files, secret
patterns, CHECKSUMS.sha256 parity, RELEASE_MANIFEST.json completeness/bytes/SHA-256 parity, required release files,
README relative/file links, specification PDF SHA-256, and 15-slide presentation deck count.
"""
from __future__ import annotations

import hashlib
import json
import re
import stat
import sys
import zipfile
from pathlib import Path, PurePosixPath

TOP = "THERMOSIM_AI_FINAL_RELEASE"
PDF_SHA = "7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf"
FORBIDDEN = re.compile(
    r"(^|/)(\.venv|venv|node_modules|__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache|dist|build|runs|"
    r"test-artifacts|graphify-out|\.vite|\.idea|\.vscode)/|(^|/)\.env($|\.(?![^/]*\.?example$)[^/]*$)|"
    r"\.(pem|key|pyc|db|sqlite|sqlite3|zip|tmp)$|(^|/)(\.DS_Store|Thumbs\.db)$"
)
SECRET = re.compile(
    rb"BEGIN (RSA |EC |OPENSSH |DSA |ED25519 )?PRIVATE KEY|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|"
    rb"xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}|sb_secret_[A-Za-z0-9]{10,}|"
    rb"eyJ[A-Za-z0-9_-]{20,}\.eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}|postgres(ql)?://[^:@/\s]+:(?!<PASSWORD>)[^@/\s]{6,}@"
)
REQUIRED_FILES = (
    "README.md",
    "pyproject.toml",
    "requirements.lock.txt",
    ".github/workflows/ci.yml",
    "src/thermosim/backend/app.py",
    "src/thermosim/backend/hybrid_api.py",
    "src/thermosim/worker/runner.py",
    "frontend/package.json",
    "frontend/package-lock.json",
    "infra/Dockerfile.api",
    "infra/requirements-cloud.txt",
    "infra/migrations/001_hybrid_schema_v2.sql",
    "infra/migrations/002_lock_down_data_api.sql",
    "deliverables/build_presentation.py",
    "reports/task011_evidence/scientific_and_performance/reverify.py",
    "reports/task020_evidence/release/verify_release_zip.py",
    "experiments/pinn/outputs/Case-0/model.pt",
    "experiments/pinn/outputs/Case-1A/model.pt",
    "experiments/pinn/outputs/Case-1B/model.pt",
    "experiments/pinn/outputs/Case-2A/model.pt",
    "experiments/pinn/outputs/Case-2B/model.pt",
)


def verify_archive(zpath: Path, dest: Path) -> tuple[int, dict[str, object]]:
    checks: dict[str, object] = {}
    fail: list[str] = []
    with zipfile.ZipFile(zpath) as z:
        infos = z.infolist()
        names = [i.filename for i in infos]
        checks["entries"] = len(names)
        checks["uncompressed_bytes"] = sum(i.file_size for i in infos)
        dups = sorted({n for n in names if names.count(n) > 1})
        lower = [n.lower() for n in names]
        case_dups = sorted({n for n in lower if lower.count(n) > 1})
        bad_paths = [
            n
            for n in names
            if n.startswith(("/", "\\"))
            or "\\" in n
            or re.match(r"^[A-Za-z]:", n)
            or ".." in PurePosixPath(n).parts
            or not n.startswith(TOP + "/")
        ]
        links = [i.filename for i in infos if stat.S_ISLNK(i.external_attr >> 16)]
        rel = [n[len(TOP) + 1 :] if n.startswith(TOP + "/") else n for n in names]
        forbidden = [r for r in rel if FORBIDDEN.search(r)]
        secrets = [n for n in names if SECRET.search(z.read(n))]
        checks.update(
            duplicates=dups,
            case_insensitive_duplicates=case_dups,
            unsafe_paths=bad_paths,
            symlinks=links,
            forbidden_files=forbidden,
            secret_hits=secrets,
            zip_test=z.testzip(),
        )
        for k in ("duplicates", "case_insensitive_duplicates", "unsafe_paths", "symlinks", "forbidden_files", "secret_hits"):
            if checks[k]:
                fail.append(k)
        if checks["zip_test"] is not None:
            fail.append("zip_test")
        if dest.exists() and any(dest.iterdir()):
            raise RuntimeError(f"extract dir not empty: {dest}")
        if fail:
            # Fail closed before writing invalid/unsafe entries into dest
            checks["failed"] = fail
            return 1, checks
        dest.mkdir(parents=True, exist_ok=True)
        z.extractall(dest)

    base = dest / TOP
    if not base.is_dir():
        checks["failed"] = ["missing_top_directory"]
        return 1, checks

    on_disk_all = {f.relative_to(base).as_posix() for f in base.rglob("*") if f.is_file()}
    missing_meta = [m for m in ("CHECKSUMS.sha256", "RELEASE_MANIFEST.json") if m not in on_disk_all]
    if missing_meta:
        checks["missing_metadata"] = missing_meta
        checks["failed"] = ["missing_metadata"]
        return 1, checks

    bad_sums = []
    listed: set[str] = set()
    dup_sums: list[str] = []
    for line in (base / "CHECKSUMS.sha256").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        if "  " not in line:
            bad_sums.append(line)
            continue
        digest, p = line.split("  ", 1)
        if p in listed:
            dup_sums.append(p)
        listed.add(p)
        fp = base / p
        if not fp.is_file() or hashlib.sha256(fp.read_bytes()).hexdigest() != digest:
            bad_sums.append(p)

    on_disk_minus_checksums = on_disk_all - {"CHECKSUMS.sha256"}
    on_disk_content = on_disk_all - {"CHECKSUMS.sha256", "RELEASE_MANIFEST.json"}

    manifest = json.loads((base / "RELEASE_MANIFEST.json").read_text(encoding="utf-8"))
    manifest_entries = manifest.get("files", [])
    manifest_paths_list = [e["path"] for e in manifest_entries]
    manifest_dups = sorted({p for p in manifest_paths_list if manifest_paths_list.count(p) > 1})
    manifest_paths = set(manifest_paths_list)
    bad_manifest = [
        e["path"]
        for e in manifest_entries
        if not (base / e["path"]).is_file()
        or (base / e["path"]).stat().st_size != e.get("bytes")
        or hashlib.sha256((base / e["path"]).read_bytes()).hexdigest() != e["sha256"]
    ]
    files_not_in_manifest = sorted(on_disk_content - manifest_paths)
    manifest_entries_missing = sorted(manifest_paths - on_disk_content)
    manifest_count_ok = manifest.get("file_count") == len(manifest_entries) == len(on_disk_content)

    missing_required = [req for req in REQUIRED_FILES if req not in on_disk_content]

    checks.update(
        checksum_mismatches=bad_sums,
        checksum_duplicates=dup_sums,
        files_not_in_checksums=sorted(on_disk_minus_checksums - listed),
        checksum_entries_missing=sorted(listed - on_disk_minus_checksums),
        manifest_mismatches=bad_manifest,
        manifest_duplicates=manifest_dups,
        files_not_in_manifest=files_not_in_manifest,
        manifest_entries_missing=manifest_entries_missing,
        manifest_count_ok=manifest_count_ok,
        missing_required_files=missing_required,
        manifest_commit=manifest.get("git_commit"),
        manifest_file_count=manifest.get("file_count"),
    )
    for k in (
        "checksum_mismatches",
        "checksum_duplicates",
        "files_not_in_checksums",
        "checksum_entries_missing",
        "manifest_mismatches",
        "manifest_duplicates",
        "files_not_in_manifest",
        "manifest_entries_missing",
        "missing_required_files",
    ):
        if checks[k]:
            fail.append(k)
    if not manifest_count_ok:
        fail.append("manifest_count_ok")

    readme = (base / "README.md").read_text(encoding="utf-8")
    checks["readme_file_links"] = readme.count("file:///")
    broken = [t for t in re.findall(r"\]\(([^)#\s]+)", readme) if not t.startswith(("http://", "https://")) and not (base / t).exists()]
    checks["readme_broken_relative_links"] = broken
    checks["specification_pdf_sha256_ok"] = any(hashlib.sha256(p.read_bytes()).hexdigest() == PDF_SHA for p in base.glob("*.pdf"))
    # a missing deck resolves to a path that does not exist, which the check below reports
    pptx_path = next((base / "deliverables").glob("THERMOSIM_AI_*FINAL.pptx"), base / "deliverables" / "missing.pptx")
    try:
        from pptx import Presentation

        checks["deck_slides"] = len(Presentation(str(pptx_path)).slides)
    except ModuleNotFoundError:
        try:
            with zipfile.ZipFile(pptx_path) as ppt_zip:
                ppt_names = ppt_zip.namelist()
                if "ppt/presentation.xml" not in ppt_names:
                    raise ValueError("missing ppt/presentation.xml")
                checks["deck_slides"] = sum(
                    1 for n in ppt_names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)
                )
        except Exception as exc:  # noqa: BLE001 - reported as a failed check
            checks["deck_slides"] = f"error: {exc}"
    except Exception as exc:  # noqa: BLE001 - reported as a failed check
        checks["deck_slides"] = f"error: {exc}"
    if checks["readme_file_links"] or broken:
        fail.append("readme_links")
    if not checks["specification_pdf_sha256_ok"]:
        fail.append("specification_pdf")
    if checks["deck_slides"] != 15:
        fail.append("deck_slides")
    checks["zip_sha256"] = hashlib.sha256(zpath.read_bytes()).hexdigest()
    checks["zip_bytes"] = zpath.stat().st_size
    checks["failed"] = fail
    return (1 if fail else 0), checks


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print("Usage: python verify_release_zip.py <zip> <empty_extract_dir>", file=sys.stderr)
        return 2
    zpath, dest = Path(args[0]).resolve(), Path(args[1]).resolve()
    try:
        rc, checks = verify_archive(zpath, dest)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(checks, indent=1))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
