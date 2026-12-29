"""IR-LOW-04 Playwright E2E: nav scroll arrows without hysteresis, signed out and signed in, 320-1440 px.

The production header shows "Sign in" (signed out) or the user badge + "Sign out" (signed in) only in
hybrid mode with OAuth configured. This test builds the frontend with placeholder OAuth settings (no
network call is ever made to them), runs the real local backend, and rewrites only the
`deployment_mode` field of /api/system/info to `hybrid_api` so that header renders. The signed-in state
is a seeded sessionStorage session with a dummy token: the header is what is under test, not auth.
"""

from __future__ import annotations

import json
import os
import sys

import pytest

from _e2e_support import (
    FRONTEND_DIR,
    REPO_ROOT,
    ManagedProcess,
    build_frontend_isolated,
    free_port,
    new_run_dir,
    node_executable,
    prune_runs,
    vite_entry,
    wait_http_ok,
)

playwright = pytest.importorskip("playwright.sync_api")

BROWSER_CHANNEL = os.environ.get("THERMOSIM_E2E_BROWSER_CHANNEL", "msedge")
WIDTHS = (320, 390, 768, 1024, 1040, 1056, 1070, 1280, 1440)
SWEEP = list(range(310, 1145, 15))
AUTH_ENV = {"VITE_SUPABASE_URL": "https://auth.e2e.invalid", "VITE_SUPABASE_ANON_KEY": "e2e-placeholder-not-a-key"}
SEEDED_SESSION = {
    "accessToken": "e2e.placeholder.token",
    "refreshToken": None,
    "expiresAtMs": 4102444800000,  # 2100-01-01
    "tokenType": "Bearer",
    "subject": "e2e-user",
    "email": "e2e.reviewer@example.test",
    "role": "runner",
}
MEASURE = """() => {
    const nav = document.querySelector('nav[aria-label="Main navigation"]');
    return {
        navClient: nav.clientWidth,
        maxScroll: nav.scrollWidth - nav.clientWidth,
        scrollLeft: nav.scrollLeft,
        right: !!document.querySelector('[data-testid="nav-scroll-right"]'),
        left: !!document.querySelector('[data-testid="nav-scroll-left"]'),
        pageOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        signIn: !!document.querySelector('[data-testid="auth-signin-button"]'),
        signedIn: !!document.querySelector('[data-testid="auth-user-badge"]'),
    };
}"""
BENCH_VISIBLE = """() => {
    const nav = document.querySelector('nav[aria-label="Main navigation"]');
    const b = [...nav.querySelectorAll('button')].find(x => x.innerText.includes('Benchmarks')).getBoundingClientRect();
    const n = nav.getBoundingClientRect();
    const arrow = document.querySelector('[data-testid="nav-scroll-right"]');
    const a = arrow ? arrow.getBoundingClientRect() : null;
    return b.left >= n.left - 1 && b.right <= n.right + 1 && (!a || b.right <= a.left + 1);
}"""


def _consistent(m: dict) -> bool:
    return m["right"] == (m["maxScroll"] - m["scrollLeft"] > 2) and m["left"] == (m["scrollLeft"] > 2)


def test_nav_arrows_are_stable_and_benchmarks_reachable_signed_out_and_in() -> None:
    prune_runs("nav_overflow", keep=5)
    run_dir = new_run_dir("nav_overflow")
    dist_dir = run_dir / "dist"
    servers: list[ManagedProcess] = []
    report: dict = {"fresh": {}, "sweep": {}}
    try:
        build_frontend_isolated(dist_dir, run_dir / "logs" / "vite_build.log", env_overrides=AUTH_ENV)
        api_port, fe_port = free_port(), free_port()
        env_be = os.environ.copy()
        env_be["THERMOSIM_RUNS_DIR"] = str(run_dir / "backend_runs")
        env_be["THERMOSIM_CORS_ORIGINS"] = f"http://127.0.0.1:{fe_port},http://localhost:{fe_port}"
        be = ManagedProcess(
            "backend-nav",
            [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api_port)],
            REPO_ROOT, env_be, run_dir / "logs" / "backend.log",
        )
        servers.append(be)
        env_fe = os.environ.copy()
        env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api_port}"
        fe = ManagedProcess(
            "vite-preview-nav",
            [node_executable(), str(vite_entry()), "preview", "--outDir", str(dist_dir), "--host", "127.0.0.1",
             "--port", str(fe_port), "--strictPort"],
            FRONTEND_DIR, env_fe, run_dir / "logs" / "vite_preview.log",
        )
        servers.append(fe)
        wait_http_ok(f"http://127.0.0.1:{api_port}/api/health", be)
        fe_url = f"http://127.0.0.1:{fe_port}"
        wait_http_ok(fe_url, fe)

        def _as_hybrid(route) -> None:  # type: ignore[no-untyped-def]
            resp = route.fetch()
            body = resp.json()
            body["deployment_mode"] = "hybrid_api"
            route.fulfill(response=resp, body=json.dumps(body))

        with playwright.sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=BROWSER_CHANNEL or None)
            for state in ("signed_out", "signed_in"):
                context = browser.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark")
                if state == "signed_in":
                    context.add_init_script(
                        f"sessionStorage.setItem('thermosim.hybrid.auth_session', {json.dumps(json.dumps(SEEDED_SESSION))});"
                    )
                context.route("**/api/system/info", _as_hybrid)
                page = context.new_page()
                badge = "auth-signin-button" if state == "signed_out" else "auth-user-badge"

                for w in WIDTHS:
                    page.set_viewport_size({"width": w, "height": 800})
                    page.goto(fe_url, wait_until="networkidle")
                    page.get_by_text("API v0.2.0").wait_for(timeout=15000)
                    if w >= 640:  # the badge is hidden below `sm`; Sign in always shows
                        page.get_by_test_id(badge).wait_for(timeout=10000)
                    page.wait_for_timeout(250)
                    m = page.evaluate(MEASURE)
                    assert m["pageOverflow"] <= 0, (state, w, m)
                    assert _consistent(m), (state, w, m)
                    clicks = 0
                    while page.get_by_test_id("nav-scroll-right").count() and clicks < 8:
                        page.get_by_test_id("nav-scroll-right").click()
                        clicks += 1
                        page.wait_for_timeout(450)
                    assert page.evaluate(BENCH_VISIBLE), (state, w, "Benchmarks not fully visible")
                    page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Benchmarks", exact=True).click()
                    assert page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Benchmarks", exact=True).get_attribute("aria-current") == "page"
                    after = page.evaluate(MEASURE)
                    assert after["pageOverflow"] <= 0 and _consistent(after), (state, w, after)
                    report["fresh"][f"{state}_{w}"] = {**m, "right_clicks_to_benchmarks": clicks}

                # The arrow must actually be exercised: the menu does not fit on the smallest phones.
                assert report["fresh"][f"{state}_320"]["right"] is True
                assert report["fresh"][f"{state}_1024"]["signIn" if state == "signed_out" else "signedIn"] is True

                # Hysteresis sweep without reloads: same width, same nav width, whichever way we got there.
                page.set_viewport_size({"width": SWEEP[-1], "height": 800})
                page.goto(fe_url, wait_until="networkidle")
                page.get_by_text("API v0.2.0").wait_for(timeout=15000)
                page.get_by_test_id(badge).wait_for(timeout=10000)
                seen: dict[str, dict[int, dict]] = {"up": {}, "down": {}}
                for direction, widths in (("up", SWEEP), ("down", list(reversed(SWEEP)))):
                    for w in widths:
                        page.set_viewport_size({"width": w, "height": 800})
                        page.wait_for_timeout(120)
                        m = page.evaluate(MEASURE)
                        assert m["pageOverflow"] <= 0 and _consistent(m), (state, direction, w, m)
                        seen[direction][w] = m
                diffs = {w: (seen["up"][w]["navClient"], seen["down"][w]["navClient"]) for w in SWEEP
                         if seen["up"][w]["navClient"] != seen["down"][w]["navClient"]
                         or seen["up"][w]["maxScroll"] != seen["down"][w]["maxScroll"]}
                assert {seen["up"][w]["maxScroll"] > 2 for w in SWEEP} == {True, False}, f"{state}: the sweep never crosses the overflow point"
                assert not diffs, f"{state}: nav width/overflow depends on resize direction: {diffs}"
                report["sweep"][state] = {w: {"navClient": seen["up"][w]["navClient"], "maxScroll": seen["up"][w]["maxScroll"]} for w in SWEEP}
                context.close()
            browser.close()
    finally:
        for s in reversed(servers):
            s.stop()
        (run_dir / "nav_overflow_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
