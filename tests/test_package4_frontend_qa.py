"""Package 4 Playwright QA: axe-core WCAG (Dark & Light), responsive layout, and live Benchmark Lab."""

from __future__ import annotations

import json
import os
import sys
import time

import pytest

from _e2e_support import (
    FRONTEND_DIR,
    REPO_ROOT,
    ManagedProcess,
    assert_not_historical,
    build_frontend_isolated,
    free_port,
    new_run_dir,
    node_executable,
    prune_runs,
    vite_entry,
    wait_http_ok,
    wait_port_free,
)

playwright = pytest.importorskip("playwright.sync_api")

BROWSER_CHANNEL = os.environ.get("THERMOSIM_E2E_BROWSER_CHANNEL", "msedge")
KEEP_RUNS = int(os.environ.get("THERMOSIM_E2E_KEEP_RUNS", "10"))
AXE_SCRIPT_PATH = FRONTEND_DIR / "node_modules" / "axe-core" / "axe.min.js"


def _run_axe_audit(page, label: str, reports: dict) -> None:
    """Inject local axe-core bundle and assert zero critical or serious WCAG violations."""
    assert AXE_SCRIPT_PATH.exists(), f"Missing local axe-core at {AXE_SCRIPT_PATH}"
    page.add_script_tag(path=str(AXE_SCRIPT_PATH))
    res = page.evaluate(
        """async () => {
            return await axe.run(document, {
                runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa'] }
            });
        }"""
    )
    blocking = [v for v in res.get("violations", []) if v.get("impact") in ("critical", "serious")]
    reports[label] = {
        "violation_count": len(res.get("violations", [])),
        "blocking_count": len(blocking),
        "violations": [
            {
                "id": v.get("id"),
                "impact": v.get("impact"),
                "description": v.get("description"),
                "nodes": [n.get("target") for n in v.get("nodes", [])[:5]],
            }
            for v in res.get("violations", [])
        ],
    }
    assert not blocking, f"axe-core {label} had blocking WCAG violations: {blocking}"


def _assert_no_horizontal_overflow(page, label: str) -> None:
    overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert overflow <= 2, f"{label} horizontal overflow detected: {overflow}px"


def test_package4_accessibility_themes_responsive_and_benchmark_lab() -> None:
    """Verify Dark & Light axe-core compliance, responsive viewports, and live Benchmark Lab."""
    prune_runs("package4_qa", keep=KEEP_RUNS)
    run_dir = new_run_dir("package4_qa")
    shot_dir = run_dir / "screenshots"
    shot_dir.mkdir()
    assert_not_historical(shot_dir)
    dist_dir = run_dir / "dist"
    servers: list[ManagedProcess] = []
    manifest: dict = {"run_dir": str(run_dir), "axe": {}}
    outcome = "error"

    try:
        manifest["build"] = build_frontend_isolated(dist_dir, run_dir / "logs" / "vite_build.log")

        api_port = free_port()
        fe_port = free_port()

        env_be = os.environ.copy()
        env_be["THERMOSIM_RUNS_DIR"] = str(run_dir / "backend_runs")
        env_be["THERMOSIM_CORS_ORIGINS"] = f"http://127.0.0.1:{fe_port},http://localhost:{fe_port}"
        be = ManagedProcess(
            "backend-p4qa",
            [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api_port)],
            REPO_ROOT,
            env_be,
            run_dir / "logs" / "backend_p4qa.log",
        )
        servers.append(be)

        env_fe = os.environ.copy()
        env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api_port}"
        fe = ManagedProcess(
            "vite-preview-p4qa",
            [
                node_executable(),
                str(vite_entry()),
                "preview",
                "--outDir",
                str(dist_dir),
                "--host",
                "127.0.0.1",
                "--port",
                str(fe_port),
                "--strictPort",
            ],
            FRONTEND_DIR,
            env_fe,
            run_dir / "logs" / "vite_preview.log",
        )
        servers.append(fe)

        wait_http_ok(f"http://127.0.0.1:{api_port}/api/health", be)
        fe_url = f"http://127.0.0.1:{fe_port}"
        wait_http_ok(fe_url, fe)

        console_errors: list[str] = []
        page_errors: list[str] = []

        with playwright.sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=BROWSER_CHANNEL or None)
            context = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
            page = context.new_page()
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # 1. Overview (Initial Theme: dark or light depending on OS preference -> normalize to dark)
            page.goto(fe_url, wait_until="networkidle")
            page.get_by_text("Connected").wait_for(timeout=10000)
            page.get_by_text("250,000 pts max").wait_for(timeout=5000)
            page.get_by_text("2D canonical 1,030,301").wait_for(timeout=5000)
            initial_theme = page.evaluate("document.documentElement.getAttribute('data-theme')")
            assert initial_theme in ("dark", "light")
            if initial_theme != "dark":
                page.get_by_test_id("theme-toggle-button").click()
                page.wait_for_timeout(250)
                assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"
            _assert_no_horizontal_overflow(page, "overview-dark-1440")
            _run_axe_audit(page, "overview_dark", manifest["axe"])

            # 2. Switch to Light theme + persistence check across reload
            page.get_by_test_id("theme-toggle-button").click()
            page.wait_for_timeout(250)
            assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "light"
            page.reload(wait_until="networkidle")
            page.get_by_text("Connected").wait_for(timeout=10000)
            assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "light"
            _run_axe_audit(page, "overview_light", manifest["axe"])
            page.screenshot(path=str(shot_dir / "overview_light.png"), full_page=True)

            # 3. Workspace (Case-2B, Light + Dark)
            case2b_card = page.locator("article", has=page.get_by_role("heading", name="Case-2B", exact=True))
            case2b_card.get_by_role("button", name="Configure").click()
            page.get_by_text("Physical Domain & Boundary Schematic (2D)").wait_for(timeout=5000)
            _assert_no_horizontal_overflow(page, "workspace-light-1440")
            _run_axe_audit(page, "workspace_light", manifest["axe"])

            page.get_by_test_id("theme-toggle-button").click()
            page.wait_for_timeout(250)
            assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"
            _run_axe_audit(page, "workspace_dark", manifest["axe"])

            # 4. Run Case-1A Pretrained PINN + inspect all Results subtabs
            page.get_by_role("button", name="Simulation Workspace", exact=True).click()
            page.locator("#case-select").select_option("Case-1A")
            page.get_by_text("Physical Domain & Boundary Schematic (1D)").wait_for(timeout=5000)
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=60000)
            _run_axe_audit(page, "results_field_dark", manifest["axe"])

            # Check ValidationAxis expandable details
            inspect_btn = page.get_by_role("button", name="Inspect Axis Details")
            inspect_btn.click()
            page.get_by_role("button", name="Compact View").wait_for(timeout=3000)

            page.get_by_role("tab", name="Scientific Charts").click()
            page.get_by_test_id("boundary-flux-chart").wait_for(timeout=10000)
            _run_axe_audit(page, "results_charts_dark", manifest["axe"])

            page.get_by_role("tab", name="PINN vs Reference").click()
            page.get_by_role("button", name="Run Reference Comparison").click()
            page.get_by_text("Relative L2 (Delta T)").wait_for(timeout=30000)
            _run_axe_audit(page, "results_compare_dark", manifest["axe"])

            page.get_by_role("tab", name="Metadata & Export").click()
            page.get_by_text("Evaluation Metric Definitions").wait_for(timeout=5000)
            page.get_by_text("Lx=0.2 m", exact=True).wait_for(timeout=5000)
            page.get_by_text("Time Horizon & Unit Metadata", exact=True).wait_for(timeout=5000)
            _run_axe_audit(page, "results_provenance_dark", manifest["axe"])

            # Verify Case-1B live manifest IC text in DomainSchematic & Case-1B preset selection
            page.get_by_role("button", name="Simulation Workspace", exact=True).click()
            page.locator("#case-select").select_option("Case-1B")
            page.get_by_text("Spatially varying T_0 in [300, 400] K").wait_for(timeout=5000)
            page.get_by_role("button", name="Results & Visualisation", exact=True).click()
            page.get_by_role("tab", name="Metadata & Export").click()

            # Light theme Results check
            page.get_by_test_id("theme-toggle-button").click()
            page.wait_for_timeout(250)
            assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "light"
            page.get_by_role("tab", name="Heatmap & Animation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=10000)
            _run_axe_audit(page, "results_field_light", manifest["axe"])

            # 5. Live Benchmark Lab: seq_cpu vs thread_cpu on Case-1A (Switch back to Dark)
            page.get_by_test_id("theme-toggle-button").click()
            page.wait_for_timeout(250)
            page.get_by_role("button", name="Benchmarks").click()
            page.locator("#bench-case").select_option("Case-1A")
            page.get_by_role("button", name="Run Live Benchmark").click()
            page.get_by_test_id("benchmark-timing-chart").wait_for(timeout=90000)
            page.get_by_test_id("benchmark-speedup-chart").wait_for(timeout=10000)
            parity_table = page.get_by_role("table").filter(has=page.get_by_role("columnheader", name="Speedup"))
            parity_table.get_by_role("cell", name="seq_cpu", exact=True).wait_for(timeout=5000)
            parity_table.get_by_role("cell", name="thread_cpu", exact=True).wait_for(timeout=5000)
            export_btn = page.get_by_role("button", name="Export Benchmark JSON")
            assert not export_btn.is_disabled()
            _run_axe_audit(page, "benchmarks_dark", manifest["axe"])
            page.screenshot(path=str(shot_dir / "benchmarks_dark.png"), full_page=True)

            # 6. Responsive viewports check (Tablet 768x1024 + Mobile 390x844)
            page.set_viewport_size({"width": 768, "height": 1024})
            page.get_by_role("button", name="Overview").click()
            _assert_no_horizontal_overflow(page, "overview-tablet-768")

            page.set_viewport_size({"width": 390, "height": 844})
            _assert_no_horizontal_overflow(page, "overview-mobile-390")
            page.get_by_role("button", name="Simulation Workspace", exact=True).click()
            _assert_no_horizontal_overflow(page, "workspace-mobile-390")
            page.get_by_role("button", name="Results & Visualisation", exact=True).click()
            _assert_no_horizontal_overflow(page, "results-mobile-390")
            page.get_by_role("button", name="Benchmarks", exact=True).click()
            _assert_no_horizontal_overflow(page, "benchmarks-mobile-390")

            assert not console_errors, f"Console errors observed: {console_errors}"
            assert not page_errors, f"Uncaught page errors observed: {page_errors}"

            context.close()
            browser.close()
            outcome = "passed"
    finally:
        for srv in reversed(servers):
            srv.stop()
        if dist_dir.exists():
            import shutil

            shutil.rmtree(dist_dir, ignore_errors=True)
        manifest["outcome"] = outcome
        manifest["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        (run_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        for p in servers:
            wait_port_free(int(p.cmd[p.cmd.index("--port") + 1]))
