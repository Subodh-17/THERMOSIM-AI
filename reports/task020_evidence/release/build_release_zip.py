"""TASK 020 Phase 8: build deliverables/THERMOSIM_AI_FINAL_RELEASE.zip from the committed allowlist.

Contents = every file tracked by Git at HEAD (the reviewed publication allowlist), minus the superseded candidate
checkpoint arrays (raw datasets, kept in Git history and on disk), plus RELEASE_MANIFEST.json and CHECKSUMS.sha256.
Bytes come from the HEAD blobs (`git cat-file`), not the working tree, so the ZIP equals the commit.
Deterministic: sorted entries, fixed timestamps, no symlinks.
Usage: python build_release_zip.py <repo_root>
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

root = Path(sys.argv[1]).resolve()
TOP = "THERMOSIM_AI_FINAL_RELEASE"
OUT = root / "deliverables" / f"{TOP}.zip"
# Superseded TASK 004F candidate arrays and duplicate legacy/staging snapshots: raw datasets, not needed to run/verify.
EXCLUDE = re.compile(
    r"^(experiments/pinn/outputs/candidates_[^/]+/.+\.(npz|pt)|"
    r"experiments/benchmarks/outputs_legacy_mlp_backup/|"
    r"experiments/pinn/outputs_task004F8_staging/)"
)


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True).stdout


head = git("rev-parse", "HEAD").decode().strip()
if git("status", "--porcelain", "--untracked-files=no").strip():
    sys.exit("tracked files have uncommitted changes; commit first so the ZIP equals HEAD")
entries = []  # (path, mode, sha1)
for line in git("ls-tree", "-r", "-z", "HEAD").split(b"\0"):
    if not line:
        continue
    meta, path = line.decode("utf-8").split("\t", 1)
    mode, kind, obj = meta.split()
    if kind != "blob" or mode == "120000":  # skip symlinks and submodules
        continue
    if not EXCLUDE.match(path):
        entries.append((path, obj))
entries.sort()

files: dict[str, bytes] = {p: git("cat-file", "blob", o) for p, o in entries}
excluded = sorted(set(git("ls-files").decode().splitlines()) - set(files))
manifest = {
    "name": "THERMOSIM AI — WCE Hackathon 2027 PS3 final release",
    "git_commit": head,
    "file_count": len(files),
    "total_bytes": sum(len(b) for b in files.values()),
    "excluded_tracked_files": {"rule": EXCLUDE.pattern, "count": len(excluded), "paths": excluded},
    "files": [{"path": p, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()} for p, b in files.items()],
}
files["RELEASE_MANIFEST.json"] = (json.dumps(manifest, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
checks = "".join(f"{hashlib.sha256(b).hexdigest()}  {p}\n" for p, b in sorted(files.items()))
files["CHECKSUMS.sha256"] = checks.encode("utf-8")

OUT.parent.mkdir(parents=True, exist_ok=True)
tmp = OUT.with_suffix(".zip.tmp")
with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for p in sorted(files):
        info = zipfile.ZipInfo(f"{TOP}/{p}", date_time=(2026, 12, 16, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        z.writestr(info, files[p])
tmp.replace(OUT)
print(json.dumps({"zip": str(OUT.relative_to(root)), "commit": head, "files": len(files), "excluded": len(excluded),
                  "bytes": OUT.stat().st_size, "sha256": hashlib.sha256(OUT.read_bytes()).hexdigest()}))
