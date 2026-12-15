"""Deterministic Playwright browser tests for Package 2S (F-H1, F-L1, F-L5)."""

from __future__ import annotations

import json
import os
import re
import shutil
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

FETCH_GATE_INIT_SCRIPT = """
(() => {
  const origFetch = window.fetch.bind(window);
  window.__holdPatterns = [];
  window.__heldResolvers = {};
  window.__heldTriggered = [];
  window.__failBootstrap = false;

  window.__holdNext = (substring) => {
    window.__holdPatterns.push(substring);
  };

  window.__releaseHeld = async (substring) => {
    const keys = Object.keys(window.__heldResolvers).filter((k) => k.includes(substring));
    for (const k of keys) {
      const resolvers = window.__heldResolvers[k] || [];
      delete window.__heldResolvers[k];
      for (const fn of resolvers) fn();
    }
    await new Promise((r) => setTimeout(r, 80));
  };

  window.fetch = async (input, init) => {
    const url = typeof input === "string" ? input : input.url;
    if (window.__failBootstrap && url.includes("/api/simulations/cases")) {
      throw new Error("Simulated bootstrap failure");
    }
    const resp = await origFetch(input, init);
    const matchIdx = window.__holdPatterns.findIndex((p) => url.includes(p));
    if (matchIdx >= 0) {
      const pattern = window.__holdPatterns.splice(matchIdx, 1)[0];
      window.__heldTriggered.push(pattern);
      await new Promise((resolve) => {
        if (!window.__heldResolvers[pattern]) window.__heldResolvers[pattern] = [];
        window.__heldResolvers[pattern].push(resolve);
      });
    }
    return resp;
  };
})();
"""


def _extract_sim_id(page) -> str:
    txt = page.locator("p:has-text('Sim ID:')").inner_text()
    m = re.search(r"Sim ID:\s*([0-9a-f]+)", txt)
    assert m is not None, f"Could not extract Sim ID from {txt!r}"
    return m.group(1)


def test_package2s_cross_run_compare_race_and_l1_l5_isolation() -> None:
    """Verify F-H1 delayed compare isolation (cross-case & same-case), F-L1 consistency, and F-L5 guards."""
    prune_runs("p2s-fe", keep=5)
    run_dir = new_run_dir("p2s-fe")
    dist_dir = run_dir / "dist"
    servers: list[ManagedProcess] = []
    try:
        build_frontend_isolated(dist_dir, run_dir / "logs" / "vite_build.log")
        api_port = free_port()
        fe_port = free_port()

        env_be = os.environ.copy()
        src_path = str(REPO_ROOT / "src")
        existing_pp = env_be.get("PYTHONPATH", "")
        env_be["PYTHONPATH"] = f"{src_path}{os.pathsep}{existing_pp}" if existing_pp else src_path
        env_be["THERMOSIM_RUNS_DIR"] = str(run_dir / "backend_runs")
        env_be["THERMOSIM_CORS_ORIGINS"] = f"http://127.0.0.1:{fe_port},http://localhost:{fe_port}"
        be = ManagedProcess(
            "p2s-be",
            [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api_port)],
            REPO_ROOT,
            env_be,
            run_dir / "logs" / "be.log",
        )
        servers.append(be)

        env_fe = os.environ.copy()
        env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api_port}"
        fe = ManagedProcess(
            "p2s-fe",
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
            run_dir / "logs" / "fe.log",
        )
        servers.append(fe)

        wait_http_ok(f"http://127.0.0.1:{api_port}/api/health", be)
        fe_url = f"http://127.0.0.1:{fe_port}"
        wait_http_ok(fe_url, fe)

        with playwright.sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=BROWSER_CHANNEL or None)
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            page.add_init_script(FETCH_GATE_INIT_SCRIPT)
            page.goto(fe_url, wait_until="networkidle")

            # ------------------------------------------------------------------
            # Scenario 1 (F-H1 Cross-Case Race): Run A = Case-1B clean pass, Run B = Case-0 with caveats
            # ------------------------------------------------------------------
            page.locator("article", has=page.get_by_role("heading", name="Case-1B", exact=True)).get_by_role("button", name="Configure").click()
            page.get_by_text("Case-1B:").wait_for(timeout=5000)
            page.get_by_role("button", name="Use Validated Grid").click()
            assert page.get_by_label("Time steps nt (odd)").input_value() == "201"
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=30000)
            sim_a = _extract_sim_id(page)
            badge_a = page.get_by_test_id("overall-validation-badge")
            assert "Canonical Validated" in badge_a.inner_text()

            # Arm deterministic compare gate for Run A, click Compare, wait until fetch is in flight
            page.get_by_role("tab", name="PINN vs Reference").click()
            page.evaluate(f"window.__holdNext('/api/simulations/{sim_a}/compare')")
            page.get_by_role("button", name="Run Reference Comparison").click()
            page.wait_for_function(f"() => window.__heldTriggered.includes('/api/simulations/{sim_a}/compare')")

            # Switch to Run B: Case-0 (101x21 preview grid -> pass_with_limitations)
            page.get_by_role("button", name="Simulation Workspace").click()
            page.get_by_label("Canonical Benchmark Preset").select_option("Case-0")
            page.get_by_text("Case-0:").wait_for(timeout=5000)
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=30000)
            sim_b = _extract_sim_id(page)
            assert sim_b != sim_a

            badge_b = page.get_by_test_id("overall-validation-badge")
            assert "Canonical Gates Passed (With Disclosed Limitations)" in badge_b.inner_text()
            assert page.get_by_text("Canonical Validated", exact=True).count() == 0

            # Now release Run A's delayed comparison response and verify Run B stays isolated!
            page.evaluate(f"window.__releaseHeld('/api/simulations/{sim_a}/compare')")
            page.wait_for_timeout(150)

            assert _extract_sim_id(page) == sim_b
            assert "Canonical Gates Passed (With Disclosed Limitations)" in badge_b.inner_text()
            assert "101x21" in page.locator("p:has-text('Sim ID:')").inner_text()
            assert page.get_by_text("Canonical Validated — All Gates & Diagnostics Clean").count() == 0
            assert page.get_by_text("Case-1B", exact=False).count() == 0

            # Compare tab for B must still be empty (not populated by A's comparison)
            page.get_by_role("tab", name="PINN vs Reference").click()
            page.get_by_text("compute pointwise errors").wait_for(timeout=5000)
            assert page.get_by_test_id("canonical-baseline-panel").count() == 0

            # Both CSV and JSON exports must contain strictly B's data, status, and null comparison
            page.get_by_role("tab", name="Metadata & Export").click()
            with page.expect_download() as dl_csv:
                page.locator("button", has_text="Export Frame").click()
            csv_lines = [ln for ln in open(dl_csv.value.path(), encoding="utf-8").read().splitlines() if ln.strip()]
            assert f"case_id=Case-0, simulation_id={sim_b}" in csv_lines[0]
            assert "validation_status=pass_with_limitations" in csv_lines[1]
            assert "scientifically_validated=true" in csv_lines[1]

            with page.expect_download() as dl_json:
                page.get_by_role("button", name="Export Full JSON").click()
            exported_b = json.load(open(dl_json.value.path(), encoding="utf-8"))
            assert exported_b["provenance"]["case_id"] == "Case-0"
            assert exported_b["provenance"]["simulation_id"] == sim_b
            assert exported_b["results"]["simulation_id"] == sim_b
            assert exported_b["validation_assessment"]["overall_status"] == "pass_with_limitations"
            assert exported_b["comparison"] is None

            # ------------------------------------------------------------------
            # Scenario 2: Same-case switching between two distinct Case-1B simulation IDs
            # ------------------------------------------------------------------
            page.get_by_role("button", name="Simulation Workspace").click()
            page.get_by_label("Canonical Benchmark Preset").select_option("Case-1B")
            page.get_by_text("Case-1B:").wait_for(timeout=5000)
            page.get_by_label("Spatial nx (odd)").fill("21")
            page.get_by_label("Time steps nt (odd)").fill("11")
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=30000)
            sim_c1 = _extract_sim_id(page)

            page.get_by_role("tab", name="PINN vs Reference").click()
            page.evaluate(f"window.__holdNext('/api/simulations/{sim_c1}/compare')")
            page.get_by_role("button", name="Run Reference Comparison").click()
            page.wait_for_function(f"() => window.__heldTriggered.includes('/api/simulations/{sim_c1}/compare')")

            page.get_by_role("button", name="Simulation Workspace").click()
            page.get_by_label("Spatial nx (odd)").fill("51")
            page.get_by_label("Time steps nt (odd)").fill("21")
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=30000)
            sim_c2 = _extract_sim_id(page)
            assert sim_c2 != sim_c1

            page.evaluate(f"window.__releaseHeld('/api/simulations/{sim_c1}/compare')")
            page.wait_for_timeout(150)
            assert _extract_sim_id(page) == sim_c2
            assert "51x21" in page.locator("p:has-text('Sim ID:')").inner_text()
            page.get_by_role("tab", name="PINN vs Reference").click()
            assert page.get_by_test_id("canonical-baseline-panel").count() == 0

            # ------------------------------------------------------------------
            # Scenario 3 (F-L1 + F-L5): Coarse compare keeps Case-0 stored clean pass,
            # results-load race discards delayed sim_b, and bootstrap error clears stale badges
            # ------------------------------------------------------------------
            page.get_by_role("button", name="Simulation Workspace").click()
            page.get_by_label("Canonical Benchmark Preset").select_option("Case-0")
            page.get_by_text("Case-0:").wait_for(timeout=5000)
            page.get_by_role("button", name="Use Validated Grid").click()
            assert page.get_by_label("Time steps nt (odd)").input_value() == "201"
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=30000)
            sim_c0 = _extract_sim_id(page)
            assert "Canonical Validated — All Gates & Diagnostics Clean" in page.get_by_test_id("overall-validation-badge").inner_text()

            page.get_by_role("tab", name="PINN vs Reference").click()
            page.locator("#cmp-solver").select_option("crank_nicolson")
            page.get_by_role("button", name="Run Reference Comparison").click()
            page.get_by_test_id("comparison-scope-assessment").wait_for(timeout=15000)
            assert "Coarse On-Grid CN Parity" in page.get_by_test_id("comparison-scope-assessment").inner_text()
            assert "Non-Authoritative Comparison Reference:" in page.locator("body").inner_text()
            # Header & Recent Runs BOTH keep stored clean pass (F-L1 fixed)
            assert "Canonical Validated — All Gates & Diagnostics Clean" in page.get_by_test_id("overall-validation-badge").inner_text()

            # F-L5: Out-of-order /results load guard from Overview Recent Runs
            page.get_by_role("button", name="Overview").click()
            page.locator("tr", has_text=sim_c0).get_by_text("Canonical Validated").wait_for(timeout=5000)
            page.evaluate(f"window.__holdNext('/api/simulations/{sim_b}/results')")
            page.locator("tr", has_text=sim_b).get_by_role("button", name="Inspect").click()
            page.wait_for_function(f"() => window.__heldTriggered.includes('/api/simulations/{sim_b}/results')")
            # Now inspect sim_c0 while sim_b's /results is still in flight
            page.locator("tr", has_text=sim_c0).get_by_role("button", name="Inspect").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=15000)
            assert _extract_sim_id(page) == sim_c0
            page.evaluate(f"window.__releaseHeld('/api/simulations/{sim_b}/results')")
            page.wait_for_timeout(150)
            assert _extract_sim_id(page) == sim_c0

            # F-L5: Failed bootstrap clears stale green catalog cards
            page.get_by_role("button", name="Overview").click()
            page.evaluate("window.__failBootstrap = true")
            page.get_by_title("Refresh backend connectivity status").click()
            page.wait_for_timeout(150)
            assert page.locator("article").count() == 0

            browser.close()
    finally:
        for srv in reversed(servers):
            srv.stop()
        shutil.rmtree(dist_dir, ignore_errors=True)
