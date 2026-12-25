"""TASK 020 R1-SEC-4 + Production Phase B: deployed CSP/headers & Vercel SPA routing checks."""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import re

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"


def _expected_inline_hashes(html: str) -> set[str]:
    # HTML parsers normalize CRLF/CR to LF before CSP hashing (matches the git LF index and Linux deployment).
    normalized = html.replace("\r\n", "\n").replace("\r", "\n")
    inline = re.findall(r"<script>(.*?)</script>", normalized, flags=re.S)
    return {"'sha256-" + base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode() + "'" for s in inline}


def _parse_csp(value: str) -> dict[str, list[str]]:
    return {d.split()[0]: d.split()[1:] for d in value.split(";") if d.strip()}


def _assert_strict_csp(csp_value: str, expected_hashes: set[str], source_label: str) -> None:
    directives = _parse_csp(csp_value)
    hashes = {src for src in directives["script-src"] if src.startswith("'sha256-")}
    assert hashes == expected_hashes, f"index.html inline script changed: update the CSP hash in {source_label}"
    assert "'unsafe-inline'" not in directives["script-src"] and "'unsafe-eval'" not in directives["script-src"]
    assert directives["object-src"] == ["'none'"] and directives["frame-ancestors"] == ["'none'"]
    assert directives["base-uri"] == ["'self'"] and directives["form-action"] == ["'self'"]


def test_csp_hash_matches_inline_theme_script_and_policy_is_strict() -> None:
    html = (FRONTEND / "index.html").read_bytes().decode("utf-8")
    expected = _expected_inline_hashes(html)
    headers = (FRONTEND / "public" / "_headers").read_text(encoding="utf-8")
    csp_lines = [ln.strip() for ln in headers.splitlines() if ln.strip().startswith("Content-Security-Policy:")]
    assert len(csp_lines) == 1
    _assert_strict_csp(csp_lines[0].split(":", 1)[1].strip(), expected, "frontend/public/_headers")
    vercel = json.loads((FRONTEND / "vercel.json").read_text(encoding="utf-8"))
    vercel_csp = next(h["value"] for e in vercel["headers"] for h in e["headers"] if h["key"] == "Content-Security-Policy")
    assert csp_lines[0].split(":", 1)[1].strip() == vercel_csp, "frontend/public/_headers must mirror the vercel.json CSP"


def test_vercel_headers_match_policy_and_cache_rules() -> None:
    html = (FRONTEND / "index.html").read_bytes().decode("utf-8")
    expected = _expected_inline_hashes(html)
    cfg = json.loads((FRONTEND / "vercel.json").read_text(encoding="utf-8"))

    by_source = {
        entry["source"]: {h["key"]: h["value"] for h in entry["headers"]}
        for entry in cfg["headers"]
    }
    root = by_source["/(.*)"]
    assert root["Strict-Transport-Security"] == "max-age=31536000; includeSubDomains"
    assert root["X-Content-Type-Options"] == "nosniff"
    assert root["X-Frame-Options"] == "DENY"
    assert root["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert root["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"
    _assert_strict_csp(root["Content-Security-Policy"], expected, "frontend/vercel.json")
    # R2-08: production may only connect to itself, the Render API and Supabase Auth (PKCE token/logout).
    assert _parse_csp(root["Content-Security-Policy"])["connect-src"] == [
        "'self'",
        "https://thermosim-cloud-api-4dkc.onrender.com",
        "https://lydjkfrldbqlfccjbjck.supabase.co",
    ]

    assert by_source["/assets/(.*)"]["Cache-Control"] == "public, max-age=31536000, immutable"
    assert by_source["/index.html"]["Cache-Control"] == "no-cache"


def test_vercel_spa_rewrites_do_not_intercept_api_or_static_assets() -> None:
    cfg = json.loads((FRONTEND / "vercel.json").read_text(encoding="utf-8"))
    rewrites = cfg["rewrites"]
    assert len(rewrites) == 1
    rule = rewrites[0]
    assert rule["destination"] == "/index.html"
    pattern = re.compile(f"^{rule['source']}$")

    for spa_route in ("/simulate", "/history", "/history/sim_abc123", "/compare/Case-0", "/case/1.0"):
        assert pattern.match(spa_route), f"SPA route should rewrite to /index.html: {spa_route}"

    for non_spa in (
        "/api",
        "/api/health/live",
        "/api/simulations/cases",
        "/assets/index-abc123.js",
        "/assets/style-def456.css",
        "/favicon.svg",
        "/robots.txt",
        "/_headers",
    ):
        assert pattern.match(non_spa) is None, f"Non-SPA path must NOT be rewritten to /index.html: {non_spa}"
