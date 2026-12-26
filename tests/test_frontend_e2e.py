"""Real-browser Playwright E2E and Visual QA tests against live FastAPI backend + built Vite frontend.

Test-infrastructure guarantees (TASK 006 Package 1):
- Screenshots, server logs and a run manifest go to a unique ``test-artifacts/e2e/<run_id>/``
  directory; retained historical evidence under ``reports/`` is never written.
- The frontend is built from current sources into the run directory, so a concurrent
  ``npm run build`` cannot delete files in use and a stale ``frontend/dist`` is never served.
- Backend and preview servers are owned ``ManagedProcess`` trees (Windows Job Objects with
  kill-on-close), stopped in ``finally`` and checked for leaks after every run.
"""

from __future__ import annotations

from importlib import metadata
import json
import os
import platform
import shutil
import subprocess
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

# Edge is the default on Windows; set THERMOSIM_E2E_BROWSER_CHANNEL=chromium (or "") elsewhere.
BROWSER_CHANNEL = os.environ.get("THERMOSIM_E2E_BROWSER_CHANNEL", "msedge")
KEEP_RUNS = int(os.environ.get("THERMOSIM_E2E_KEEP_RUNS", "10"))


def _start_backend(api_port: int, env_be: dict[str, str], run_dir, tag: str) -> ManagedProcess:
    return ManagedProcess(
        f"backend-{tag}",
        [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api_port)],
        REPO_ROOT,
        env_be,
        run_dir / "logs" / f"backend_{tag}.log",
    )


def _environment_record(api_port: int, fe_port: int) -> dict:
    def _out(cmd: list[str]) -> str:
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=20, cwd=REPO_ROOT).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return "unavailable"

    return {
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "node": _out([node_executable(), "--version"]),
        "vite_entry": str(vite_entry()),
        "playwright": metadata.version("playwright"),
        "browser_channel": BROWSER_CHANNEL or "bundled-chromium",
        "git_head": _out(["git", "rev-parse", "HEAD"]),
        "git_dirty": bool(_out(["git", "status", "--porcelain"])),
        "api_port": api_port,
        "frontend_port": fe_port,
    }


def test_frontend_real_backend_e2e_and_visual_qa() -> None:
    """Verify full frontend-to-backend flow, animation, charts, comparison, validation, tablet layout, and a11y."""
    prune_runs("e2e", keep=KEEP_RUNS)
    run_dir = new_run_dir("e2e")
    shot_dir = run_dir / "screenshots"
    shot_dir.mkdir()
    assert_not_historical(shot_dir)
    dist_dir = run_dir / "dist"  # temporary: removed after the run
    manifest: dict = {"run_dir": str(run_dir), "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "processes": []}
    servers: list[ManagedProcess] = []
    outcome = "error"

    try:
        manifest["build"] = build_frontend_isolated(dist_dir, run_dir / "logs" / "vite_build.log")

        api_port = free_port()
        fe_port = free_port()
        manifest["environment"] = _environment_record(api_port, fe_port)

        env_be = os.environ.copy()
        env_be["THERMOSIM_RUNS_DIR"] = str(run_dir / "backend_runs")
        env_be["THERMOSIM_CORS_ORIGINS"] = f"http://127.0.0.1:{fe_port},http://localhost:{fe_port}"
        be = _start_backend(api_port, env_be, run_dir, "initial")
        servers.append(be)

        env_fe = os.environ.copy()
        env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api_port}"
        # node + vite.js directly: no npm.cmd/cmd.exe intermediates whose children could be orphaned.
        fe = ManagedProcess(
            "vite-preview",
            [node_executable(), str(vite_entry()), "preview", "--outDir", str(dist_dir),
             "--host", "127.0.0.1", "--port", str(fe_port), "--strictPort"],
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
        browser_metrics: dict[str, float] = {}

        with playwright.sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=BROWSER_CHANNEL or None)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # 1. Load Overview Dashboard & verify backend connectivity + 6 canonical cases
            t_nav0 = time.perf_counter()
            page.goto(fe_url, wait_until="networkidle")
            page.get_by_role("heading", name="THERMOSIM AI", exact=True).wait_for(timeout=10000)
            page.get_by_text("Physics-informed temperature prediction and heat-transfer simulation.").wait_for(timeout=5000)
            page.get_by_text("API v0.2.0").wait_for(timeout=10000)
            page.get_by_text("Connected").wait_for(timeout=10000)
            browser_metrics["overview_load_s"] = round(time.perf_counter() - t_nav0, 3)
            for cid in ("Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A", "Case-2B"):
                page.get_by_role("heading", name=cid, exact=True).wait_for(timeout=5000)
            page.get_by_text("StepLiftedHeatPINN (Caveats)", exact=True).wait_for(timeout=5000)
            case1a_card = page.locator("article", has=page.get_by_role("heading", name="Case-1A", exact=True))
            case1a_card.get_by_text("StepLiftedHeatPINN", exact=True).wait_for(timeout=5000)
            page.screenshot(path=str(shot_dir / "01_overview_desktop.png"), full_page=True)

            # 2. Accessibility / Keyboard focus check on main nav tabs
            page.keyboard.press("Tab")
            active_tag = page.evaluate("document.activeElement?.tagName")
            assert active_tag in ("BUTTON", "A", "INPUT", "SELECT")

            # 3. Navigate to Workspace from Case-2B Configure button & verify input validation
            case2b_card = page.locator("article", has=page.get_by_role("heading", name="Case-2B", exact=True))
            case2b_card.get_by_role("button", name="Configure").click()
            page.get_by_text("Canonical Configuration (Locked)").wait_for(timeout=5000)

            nt_input = page.get_by_label("Time steps nt (odd)")
            nt_input.fill("20")
            page.get_by_text("nt must be an odd integer").wait_for(timeout=5000)
            assert page.get_by_role("button", name="Run Simulation").is_disabled()
            nt_input.fill("21")
            page.screenshot(path=str(shot_dir / "02_workspace_case2b_desktop.png"), full_page=True)

            # 4. Submit real canonical Case-2B StepLiftedHeatPINN simulation & wait for completion -> Results tab
            t_run0 = time.perf_counter()
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=30000)
            badge = page.get_by_test_id("overall-validation-badge")
            badge.wait_for(timeout=5000)
            assert "Canonical Gates Passed (With Disclosed Limitations)" in badge.inner_text()
            assert page.get_by_text("Canonical Validated", exact=True).count() == 0
            page.get_by_test_id("validation-assessment-panel").wait_for(timeout=5000)
            page.locator('[data-testid="primary-temperature-plot"] .plot-container').wait_for(timeout=5000)
            browser_metrics["case2b_e2e_render_s"] = round(time.perf_counter() - t_run0, 3)
            page.screenshot(path=str(shot_dir / "03_results_heatmap_case2b_desktop.png"), full_page=True)

            # 5. Timeline animation: Play, step frame, slider advance, & 3D Surface toggle
            before_time = page.get_by_text("/ 1000 s").inner_text()
            page.get_by_role("button", name="Next time frame").click()
            after_step_time = page.get_by_text("/ 1000 s").inner_text()
            assert after_step_time != before_time
            page.get_by_role("button", name="Play animation").click()
            time.sleep(0.6)
            page.get_by_role("button", name="Pause animation").click()

            page.get_by_role("button", name="Switch to 3D Surface").click()
            page.locator('[data-testid="primary-temperature-plot"] .plot-container').wait_for(timeout=5000)
            page.get_by_role("button", name="Switch to 2D Heatmap").click()

            # 6. Scientific Charts tab (T vs t, Spatial Slices, Energy Balance, Boundary Flux)
            page.get_by_role("tab", name="Scientific Charts").click()
            page.get_by_test_id("temp-vs-time-chart").wait_for(timeout=5000)
            page.get_by_test_id("spatial-slice-chart").wait_for(timeout=5000)
            page.get_by_test_id("energy-conservation-chart").wait_for(timeout=5000)
            page.get_by_test_id("boundary-flux-chart").wait_for(timeout=5000)
            page.screenshot(path=str(shot_dir / "04_scientific_charts_desktop.png"), full_page=True)

            # 7. PINN vs Reference comparison tab (real Crank-Nicolson solve on Case-2B)
            page.get_by_role("tab", name="PINN vs Reference").click()
            t_cmp0 = time.perf_counter()
            page.get_by_role("button", name="Run Reference Comparison").click()
            page.get_by_test_id("compare-error-heatmap").wait_for(timeout=30000)
            page.get_by_text("Relative L2 (Delta T)").wait_for(timeout=5000)
            page.get_by_test_id("coarse-vs-validated-panel").wait_for(timeout=5000)
            page.get_by_test_id("canonical-baseline-panel").wait_for(timeout=5000)
            browser_metrics["case2b_compare_render_s"] = round(time.perf_counter() - t_cmp0, 3)
            page.screenshot(path=str(shot_dir / "05_pinn_vs_reference_desktop.png"), full_page=True)

            # 8. Provenance & Export tab check
            page.get_by_role("tab", name="Metadata & Export").click()
            page.get_by_text("step_lifted").wait_for(timeout=5000)
            page.get_by_text("67861bf81e55").wait_for(timeout=5000)
            page.get_by_text("Evaluation Metric Definitions").wait_for(timeout=5000)
            with page.expect_download() as dl_info:
                page.get_by_role("button", name="Export Full JSON").click()
            dl_path = dl_info.value.path()
            import json as _json
            with open(dl_path, encoding="utf-8") as _fh:
                exported = _json.load(_fh)
            assert exported["provenance"]["checkpoint_identity"]["checkpoint_sha256"].startswith("67861bf81e55")
            assert exported["validation_assessment"]["overall_status"] == "pass_with_limitations"
            assert exported["comparison"]["coarse_reference_comparison"] is not None
            with page.expect_download() as csv_dl_info:
                page.locator("button", has_text="Export Frame").click()
            csv_text = open(csv_dl_info.value.path(), encoding="utf-8").read()
            csv_lines = [ln for ln in csv_text.splitlines() if ln.strip()]
            assert "is_canonical=true" in csv_lines[0]
            assert "validation_status=pass_with_limitations" in csv_lines[1]
            assert "downsampled=false, t_stride=1, spatial_stride=1, original_grid=51x51x21, exported_grid=51x51x21" in csv_lines[2]
            assert "far_boundary_dropped_x=false, far_boundary_dropped_y=false" in csv_lines[2]
            assert csv_lines[3] == "x_m,y_m,T_K"
            assert len(csv_lines) == 4 + 51 * 51

            # 9. Workflow D: Custom Copper + Gaussian + Reference simulation -> Unvalidated results
            page.get_by_role("button", name="Simulation Workspace").click()
            page.get_by_role("button", name="Canonical Configuration (Locked)").click()
            page.get_by_text("Custom Configuration Warning:").wait_for(timeout=5000)
            assert page.get_by_text("Custom Overrides Active (Unvalidated)").is_visible()

            page.locator("#mat-name").fill("Copper Custom")
            page.locator("#mat-k").fill("400.0")
            page.locator("#mat-rho").fill("8960.0")
            page.locator("#mat-cp").fill("385.0")
            page.locator("#ic-kind").select_option("gaussian_hotspot")
            page.locator("#grid-nx").fill("31")
            page.locator("#grid-ny").fill("31")
            page.get_by_label("Time steps nt (odd)").fill("11")
            page.locator("#exec-mode").select_option("reference")

            t_cust0 = time.perf_counter()
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=30000)
            page.get_by_text("Unvalidated Custom / On-Demand").wait_for(timeout=5000)
            page.get_by_text("Reference Solver (2D Sparse Crank-Nicolson (splu))").wait_for(timeout=5000)
            browser_metrics["custom_copper_render_s"] = round(time.perf_counter() - t_cust0, 3)
            page.screenshot(path=str(shot_dir / "07_custom_results_desktop.png"), full_page=True)

            # 10. Workflow E1: Live Job Cancellation via Workspace UI
            page.get_by_role("button", name="Simulation Workspace").click()
            page.locator("#compute-device").select_option("cpu")
            page.locator("#exec-mode").select_option("pinn_train")
            page.locator("#train-steps").fill("350")
            page.locator("#train-nint").fill("1024")
            page.locator("#grid-nx").fill("15")
            page.locator("#grid-ny").fill("15")
            page.get_by_role("button", name="Run Simulation").click()
            cancel_btn = page.locator("button", has_text="Cancel (")
            cancel_btn.wait_for(timeout=10000)
            cancel_btn.click()
            term_badge = page.get_by_test_id("workspace-terminal-status")
            try:
                term_badge.wait_for(timeout=30000)
            except Exception:
                page.screenshot(path=str(shot_dir / "debug_step10_cancel_timeout.png"), full_page=True)
                raise
            assert "cancelled" in term_badge.inner_text().lower()
            page.screenshot(path=str(shot_dir / "08_cancelled_job_desktop.png"), full_page=True)
            page.get_by_role("button", name="Overview").click()
            page.get_by_text("Validated (Caveats)").wait_for(timeout=5000)
            page.get_by_text("Custom / Unvalidated").wait_for(timeout=5000)
            page.get_by_text("Cancelled (Not Validated)").wait_for(timeout=5000)
            assert page.get_by_text("Canonical Validated", exact=True).count() == 0

            # 11. Responsive Tablet (768x1024) & Mobile (390x844) layout checks (zero horizontal overflow)
            page.set_viewport_size({"width": 768, "height": 1024})
            page.get_by_role("button", name="Overview").click()
            time.sleep(0.3)
            overflow_tab = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert overflow_tab <= 2, f"Horizontal overflow on tablet viewport: {overflow_tab}px"
            page.screenshot(path=str(shot_dir / "06_overview_tablet.png"), full_page=True)

            page.set_viewport_size({"width": 390, "height": 844})
            time.sleep(0.3)
            overflow_mob = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert overflow_mob <= 2, f"Horizontal overflow on mobile viewport: {overflow_mob}px"
            page.screenshot(path=str(shot_dir / "09_overview_mobile.png"), full_page=True)

            # 12. Workflow E2: Backend Disconnect & Reconnect Recovery on Desktop
            page.set_viewport_size({"width": 1440, "height": 900})
            manifest["processes"].append(be.stop())
            servers.remove(be)

            page.get_by_role("button", name="API v0.2.0").click()
            page.get_by_role("button", name="Backend Offline").wait_for(timeout=10000)
            page.screenshot(path=str(shot_dir / "10_backend_offline_desktop.png"), full_page=True)

            # Restart backend on same port and recover
            wait_port_free(api_port)
            be = _start_backend(api_port, env_be, run_dir, "restarted")
            servers.append(be)
            wait_http_ok(f"http://127.0.0.1:{api_port}/api/health", be)

            page.get_by_role("button", name="Backend Offline").click()
            page.get_by_text("Connected").wait_for(timeout=10000)
            page.get_by_text("API v0.2.0").wait_for(timeout=10000)
            page.screenshot(path=str(shot_dir / "11_backend_reconnected_desktop.png"), full_page=True)

            manifest["browser_metrics"] = browser_metrics
            print(f"\n[E2E] run_dir={run_dir} timings={browser_metrics}")
            browser.close()

        # Offline health check legitimately emits transient network console errors during simulated backend kill
        non_offline_console_errors = [
            e for e in console_errors if "ERR_CONNECTION_REFUSED" not in e and "Failed to load resource" not in e
        ]
        assert len(non_offline_console_errors) == 0, f"Unexpected browser console errors: {non_offline_console_errors}"
        assert len(page_errors) == 0, f"Uncaught page errors detected: {page_errors}"
        outcome = "passed"
    except BaseException as exc:  # includes KeyboardInterrupt: cleanup below always runs
        outcome = f"{type(exc).__name__}"
        raise
    finally:
        stop_errors: list[str] = []
        for srv in reversed(servers):
            try:
                manifest["processes"].append(srv.stop())
            except Exception as exc:  # keep stopping the rest; never replace the test's own failure
                stop_errors.append(f"{srv.name} (pid {srv.pid}): {type(exc).__name__}: {exc}")
        shutil.rmtree(dist_dir, ignore_errors=True)
        leaked = [(r["name"], r["leaked_pids"]) for r in manifest["processes"] if r.get("leaked_pids")]
        manifest.update(outcome=outcome, leaked=leaked, stop_errors=stop_errors,
                        finished_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        (run_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
        if outcome == "passed" and (leaked or stop_errors):
            pytest.fail(f"E2E server cleanup failed: leaked={leaked} stop_errors={stop_errors}")
