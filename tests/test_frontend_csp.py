"""TASK 020 R1-SEC-4: the deployed Content-Security-Policy must allow exactly the inline theme script in index.html."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path
import re

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"


def test_csp_hash_matches_inline_theme_script_and_policy_is_strict() -> None:
    html = (FRONTEND / "index.html").read_bytes().decode("utf-8")
    headers = (FRONTEND / "public" / "_headers").read_text(encoding="utf-8")
    csp_lines = [ln.strip() for ln in headers.splitlines() if ln.strip().startswith("Content-Security-Policy:")]
    assert len(csp_lines) == 1
    directives = {d.split()[0]: d.split()[1:] for d in csp_lines[0].split(":", 1)[1].split(";") if d.strip()}

    inline = re.findall(r"<script>(.*?)</script>", html, flags=re.S)
    expected = {"'sha256-" + base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode() + "'" for s in inline}
    hashes = {src for src in directives["script-src"] if src.startswith("'sha256-")}
    assert hashes == expected, "index.html inline script changed: update the CSP hash in frontend/public/_headers"
    assert "'unsafe-inline'" not in directives["script-src"] and "'unsafe-eval'" not in directives["script-src"]
    assert directives["object-src"] == ["'none'"] and directives["frame-ancestors"] == ["'none'"]
