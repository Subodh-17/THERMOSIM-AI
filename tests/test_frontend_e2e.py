"""Real-browser Playwright E2E and Visual QA tests against live FastAPI backend + built Vite frontend."""

from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
import pytest

playwright = pytest.importorskip("playwright.sync_api")

REPO_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = REPO_ROOT / "frontend"
SCREENSHOT_DIR = REPO_ROOT / "reports" / "qa_screenshots_task005C"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_frontend_real_backend_e2e_and_visual_qa() -> None:
    """Verify full frontend-to-backend flow, animation, charts, comparison, validation, tablet layout, and a11y."""
    dist_index = FRONTEND_DIR / "dist" / "index.html"
    assert dist_index.is_file(), "Production frontend build missing at frontend/dist/index.html; run npm run build first."

    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    api_port = _free_port()
    fe_port = _free_port()

    env_be = os.environ.copy()
    env_be["THERMOSIM_CORS_ORIGINS"] = f"http://127.0.0.1:{fe_port},http://localhost:{fe_port}"
    be_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api_port)],
        cwd=str(REPO_ROOT),
        env=env_be,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    env_fe = os.environ.copy()
    env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api_port}"
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
    fe_proc = subprocess.Popen(
        [npm_cmd, "run", "preview", "--", "--host", "127.0.0.1", "--port", str(fe_port), "--strictPort"],
        cwd=str(FRONTEND_DIR),
        env=env_fe,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    try:
        # Wait for backend and preview server readiness
        for _ in range(40):
            try:
                if httpx.get(f"http://127.0.0.1:{api_port}/api/health", timeout=0.5).status_code == 200:
                    break
            except Exception:
                time.sleep(0.25)
        else:
            raise AssertionError("FastAPI backend failed to start cleanly.")

        fe_url = f"http://127.0.0.1:{fe_port}"
        for _ in range(40):
            try:
                if httpx.get(fe_url, timeout=0.5).status_code == 200:
                    break
            except Exception:
                time.sleep(0.25)
        else:
            raise AssertionError("Vite preview frontend server failed to start cleanly.")

        console_errors: list[str] = []
        page_errors: list[str] = []
        browser_metrics: dict[str, float] = {}

        with playwright.sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel="msedge")
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # 1. Load Overview Dashboard & verify backend connectivity + 6 canonical cases
            t_nav0 = time.perf_counter()
            page.goto(fe_url, wait_until="networkidle")
            page.get_by_text("THERMOSIM AI Scientific Simulation Portal").wait_for(timeout=10000)
            page.get_by_text("API v0.2.0").wait_for(timeout=10000)
            page.get_by_text("Connected").wait_for(timeout=10000)
            browser_metrics["overview_load_s"] = round(time.perf_counter() - t_nav0, 3)
            for cid in ("Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A", "Case-2B"):
                page.get_by_role("heading", name=cid, exact=True).wait_for(timeout=5000)
            page.screenshot(path=str(SCREENSHOT_DIR / "01_overview_desktop.png"), full_page=True)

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
            page.screenshot(path=str(SCREENSHOT_DIR / "02_workspace_case2b_desktop.png"), full_page=True)

            # 4. Submit real canonical Case-2B StepLiftedHeatPINN simulation & wait for completion -> Results tab
            t_run0 = time.perf_counter()
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=30000)
            page.get_by_text("Canonical Validated").wait_for(timeout=5000)
            page.locator('[data-testid="primary-temperature-plot"] .plot-container').wait_for(timeout=5000)
            browser_metrics["case2b_e2e_render_s"] = round(time.perf_counter() - t_run0, 3)
            page.screenshot(path=str(SCREENSHOT_DIR / "03_results_heatmap_case2b_desktop.png"), full_page=True)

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
            page.screenshot(path=str(SCREENSHOT_DIR / "04_scientific_charts_desktop.png"), full_page=True)

            # 7. PINN vs Reference comparison tab (real Crank-Nicolson solve on Case-2B)
            page.get_by_role("tab", name="PINN vs Reference").click()
            t_cmp0 = time.perf_counter()
            page.get_by_role("button", name="Run Reference Comparison").click()
            page.get_by_test_id("compare-error-heatmap").wait_for(timeout=30000)
            page.get_by_text("Relative L2 (Delta T)").wait_for(timeout=5000)
            browser_metrics["case2b_compare_render_s"] = round(time.perf_counter() - t_cmp0, 3)
            page.screenshot(path=str(SCREENSHOT_DIR / "05_pinn_vs_reference_desktop.png"), full_page=True)

            # 8. Provenance & Export tab check
            page.get_by_role("tab", name="Metadata & Export").click()
            page.get_by_text("step_lifted").wait_for(timeout=5000)
            page.get_by_text("67861bf81e55").wait_for(timeout=5000)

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
            page.get_by_text("Reference Solver").wait_for(timeout=5000)
            browser_metrics["custom_copper_render_s"] = round(time.perf_counter() - t_cust0, 3)
            page.screenshot(path=str(SCREENSHOT_DIR / "07_custom_results_desktop.png"), full_page=True)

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
                page.screenshot(path=str(SCREENSHOT_DIR / "debug_step10_cancel_timeout.png"), full_page=True)
                raise
            assert "cancelled" in term_badge.inner_text().lower()
            page.screenshot(path=str(SCREENSHOT_DIR / "08_cancelled_job_desktop.png"), full_page=True)

            # 11. Responsive Tablet (768x1024) & Mobile (390x844) layout checks (zero horizontal overflow)
            page.set_viewport_size({"width": 768, "height": 1024})
            page.get_by_role("button", name="Overview").click()
            time.sleep(0.3)
            overflow_tab = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert overflow_tab <= 2, f"Horizontal overflow on tablet viewport: {overflow_tab}px"
            page.screenshot(path=str(SCREENSHOT_DIR / "06_overview_tablet.png"), full_page=True)

            page.set_viewport_size({"width": 390, "height": 844})
            time.sleep(0.3)
            overflow_mob = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert overflow_mob <= 2, f"Horizontal overflow on mobile viewport: {overflow_mob}px"
            page.screenshot(path=str(SCREENSHOT_DIR / "09_overview_mobile.png"), full_page=True)

            # 12. Workflow E2: Backend Disconnect & Reconnect Recovery on Desktop
            page.set_viewport_size({"width": 1440, "height": 900})
            be_proc.terminate()
            be_proc.wait(timeout=5)

            page.get_by_role("button", name="API v0.2.0").click()
            page.get_by_role("button", name="Backend Offline").wait_for(timeout=10000)
            page.screenshot(path=str(SCREENSHOT_DIR / "10_backend_offline_desktop.png"), full_page=True)

            # Restart backend on same port and recover
            be_proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api_port)],
                cwd=str(REPO_ROOT),
                env=env_be,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            for _ in range(40):
                try:
                    if httpx.get(f"http://127.0.0.1:{api_port}/api/health", timeout=0.5).status_code == 200:
                        break
                except Exception:
                    time.sleep(0.25)
            else:
                raise AssertionError("Restarted FastAPI backend failed to become healthy.")

            page.get_by_role("button", name="Backend Offline").click()
            page.get_by_text("Connected").wait_for(timeout=10000)
            page.get_by_text("API v0.2.0").wait_for(timeout=10000)
            page.screenshot(path=str(SCREENSHOT_DIR / "11_backend_reconnected_desktop.png"), full_page=True)

            print(f"\n[E2E 005C] timings={browser_metrics}")
            browser.close()

        # Offline health check legitimately emits transient network console errors during simulated backend kill
        non_offline_console_errors = [
            e for e in console_errors if "ERR_CONNECTION_REFUSED" not in e and "Failed to load resource" not in e
        ]
        assert len(non_offline_console_errors) == 0, f"Unexpected browser console errors: {non_offline_console_errors}"
        assert len(page_errors) == 0, f"Uncaught page errors detected: {page_errors}"
    finally:
        for p_proc in (fe_proc, be_proc):
            p_proc.terminate()
            try:
                p_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p_proc.kill()
                p_proc.wait(timeout=5)
