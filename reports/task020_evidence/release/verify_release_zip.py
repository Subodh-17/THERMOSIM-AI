"""TASK 020 Phase 8: verify the release ZIP and extract it outside the source tree.

Usage: python verify_release_zip.py <zip> <empty_extract_dir>   -> prints JSON, exit 1 on any failed check.
Checks: listing, duplicates, path traversal, symlinks, forbidden content, secrets, checksums and manifest after
extraction, README links, organizer PDF hash, deck slide count.
"""
from __future__ import annotations

import hashlib
import json
import re
import stat
import sys
import zipfile
from pathlib import Path, PurePosixPath

zpath, dest = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
TOP = "THERMOSIM_AI_FINAL_RELEASE"
PDF_SHA = "7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf"
FORBIDDEN = re.compile(
    r"(^|/)(\.venv|venv|node_modules|__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache|dist|build|runs|"
    r"test-artifacts|graphify-out|\.vite|\.idea|\.vscode)/|(^|/)\.env($|\.(?!example$)[^/]*$)|"
    r"\.(pem|key|pyc|db|sqlite|sqlite3|zip|tmp)$|(^|/)(\.DS_Store|Thumbs\.db)$")
SECRET = re.compile(
    rb"BEGIN (RSA |EC |OPENSSH |DSA |ED25519 )?PRIVATE KEY|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|"
    rb"xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}|sb_secret_[A-Za-z0-9]{10,}|"
    rb"eyJ[A-Za-z0-9_-]{20,}\.eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}|postgres(ql)?://[^:@/\s]+:(?!<PASSWORD>)[^@/\s]{6,}@")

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
    bad_paths = [n for n in names if n.startswith(("/", "\\")) or "\\" in n or re.match(r"^[A-Za-z]:", n)
                 or ".." in PurePosixPath(n).parts or not n.startswith(TOP + "/")]
    links = [i.filename for i in infos if stat.S_ISLNK(i.external_attr >> 16)]
    rel = [n[len(TOP) + 1:] for n in names]
    forbidden = [r for r in rel if FORBIDDEN.search(r)]
    secrets = [n for n in names if SECRET.search(z.read(n))]
    checks.update(duplicates=dups, case_insensitive_duplicates=case_dups, unsafe_paths=bad_paths, symlinks=links,
                  forbidden_files=forbidden, secret_hits=secrets, zip_test=z.testzip())
    for k in ("duplicates", "case_insensitive_duplicates", "unsafe_paths", "symlinks", "forbidden_files", "secret_hits"):
        if checks[k]:
            fail.append(k)
    if checks["zip_test"] is not None:
        fail.append("zip_test")
    if dest.exists() and any(dest.iterdir()):
        sys.exit(f"extract dir not empty: {dest}")
    dest.mkdir(parents=True, exist_ok=True)
    z.extractall(dest)

base = dest / TOP
bad_sums = []
listed = set()
for line in (base / "CHECKSUMS.sha256").read_text(encoding="utf-8").splitlines():
    digest, p = line.split("  ", 1)
    listed.add(p)
    if hashlib.sha256((base / p).read_bytes()).hexdigest() != digest:
        bad_sums.append(p)
on_disk = {f.relative_to(base).as_posix() for f in base.rglob("*") if f.is_file()} - {"CHECKSUMS.sha256"}
manifest = json.loads((base / "RELEASE_MANIFEST.json").read_text(encoding="utf-8"))
bad_manifest = [e["path"] for e in manifest["files"]
                if hashlib.sha256((base / e["path"]).read_bytes()).hexdigest() != e["sha256"]]
checks.update(checksum_mismatches=bad_sums, files_not_in_checksums=sorted(on_disk - listed),
              checksum_entries_missing=sorted(listed - on_disk), manifest_mismatches=bad_manifest,
              manifest_commit=manifest["git_commit"], manifest_file_count=manifest["file_count"])
for k in ("checksum_mismatches", "files_not_in_checksums", "checksum_entries_missing", "manifest_mismatches"):
    if checks[k]:
        fail.append(k)

readme = (base / "README.md").read_text(encoding="utf-8")
checks["readme_file_links"] = readme.count("file:///")
broken = [t for t in re.findall(r"\]\(([^)#]+)\)", readme) if not t.startswith("http") and not (base / t).exists()]
checks["readme_broken_relative_links"] = broken
pdf = base / "WCE_Hackathon_2027_PS3.pdf"
checks["organizer_pdf_sha256_ok"] = pdf.exists() and hashlib.sha256(pdf.read_bytes()).hexdigest() == PDF_SHA
try:
    from pptx import Presentation
    checks["deck_slides"] = len(Presentation(str(base / "deliverables" / "THERMOSIM_AI_WCE_2027_FINAL.pptx")).slides)
except Exception as exc:  # noqa: BLE001 - reported as a failed check
    checks["deck_slides"] = f"error: {exc}"
if checks["readme_file_links"] or broken:
    fail.append("readme_links")
if not checks["organizer_pdf_sha256_ok"]:
    fail.append("organizer_pdf")
if checks["deck_slides"] != 15:
    fail.append("deck_slides")
checks["zip_sha256"] = hashlib.sha256(zpath.read_bytes()).hexdigest()
checks["zip_bytes"] = zpath.stat().st_size
checks["failed"] = fail
print(json.dumps(checks, indent=1))
sys.exit(1 if fail else 0)
