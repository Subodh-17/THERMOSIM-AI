"""TASK 021 Phases 2, 5 & 6: Documented local backend + Vite dev startup, Playwright workflows (1440p & 390p), DB restart persistence & reliability checks."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tests._e2e_support import FRONTEND_DIR, ManagedProcess, wait_http_ok, wait_port_free  # noqa: E402

EVIDENCE = ROOT / "reports" / "task021_evidence"
SHOTS = EVIDENCE / "screenshots"
RUNS_LIVE = EVIDENCE / "runs_live"
SHOTS.mkdir(parents=True, exist_ok=True)
if RUNS_LIVE.exists():
    shutil.rmtree(RUNS_LIVE, ignore_errors=True)
RUNS_LIVE.mkdir(parents=True, exist_ok=True)


def http_json(url: str) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def step_shot(page, name: str) -> str:
    p = SHOTS / f"{name}.png"
    page.screenshot(path=str(p), full_page=False)
    return str(p.relative_to(ROOT))


def main() -> int:
    report: dict = {"phase2_startup": {}, "phase5_workflows": {}, "phase6_reliability": {}}

    # ── Phase 2a: Default documented configuration startup check (read-only over default runs/backend) ──
    default_log = EVIDENCE / "backend_default_startup.log"
    default_be = ManagedProcess(
        "be-default",
        [sys.executable, "-m", "thermosim.backend"],
        ROOT,
        {**os.environ, "PYTHONUNBUFFERED": "1"},
        default_log,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    try:
        wait_http_ok("http://127.0.0.1:8000/api/health", default_be, timeout=60)
        rc_h, health_def = http_json("http://127.0.0.1:8000/api/health")
        rc_sys, sys_def = http_json("http://127.0.0.1:8000/api/system/info")
        rc_cases, cases_def = http_json("http://127.0.0.1:8000/api/simulations/cases")
        rc_list, list_def = http_json("http://127.0.0.1:8000/api/simulations")
        report["phase2_startup"]["default_config"] = {
            "command": ".\\.venv\\Scripts\\python.exe -m thermosim.backend",
            "health_status": rc_h,
            "health": health_def,
            "system_info_status": rc_sys,
            "gpu_detected": sys_def.get("gpu_name"),
            "cuda_available": sys_def.get("cuda_available"),
            "cases_count": len(cases_def) if isinstance(cases_def, list) else len(cases_def.get("cases", [])),
            "existing_jobs_preserved": list_def.get("total"),
        }
    finally:
        default_be.stop()
        wait_port_free(8000, timeout=15.0)

    # ── Phase 2b: Start Backend (isolated TASK 021 runs dir) & Frontend Vite Dev Server (port 5173) ──
    be_log_1 = EVIDENCE / "backend_live_run1.log"
    fe_log = EVIDENCE / "frontend_vite_dev.log"
    be_env = {**os.environ, "PYTHONUNBUFFERED": "1", "THERMOSIM_RUNS_DIR": str(RUNS_LIVE)}
    be_proc = ManagedProcess(
        "be-live-1",
        [sys.executable, "-m", "thermosim.backend"],
        ROOT,
        be_env,
        be_log_1,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    fe_proc = ManagedProcess(
        "fe-vite-dev",
        ["npm.cmd" if os.name == "nt" else "npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173", "--strictPort"],
        FRONTEND_DIR,
        {**os.environ, "VITE_API_PROXY_TARGET": "http://127.0.0.1:8000"},
        fe_log,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )

    console_errors: list[str] = []
    page_errors: list[str] = []
    failed_requests: list[dict] = []
    screenshots: dict[str, str] = {}
    pre_restart_case2b_id = None
    pre_restart_stats: dict | None = None

    try:
        wait_http_ok("http://127.0.0.1:8000/api/health", be_proc, timeout=60)
        wait_http_ok("http://127.0.0.1:5173/", fe_proc, timeout=45)
        report["phase2_startup"]["vite_dev"] = {
            "command": "npm run dev -- --host 127.0.0.1 --port 5173",
            "url": "http://127.0.0.1:5173/",
            "proxy_target": "http://127.0.0.1:8000",
            "accessible": True,
        }

        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)

            # ── Desktop 1440 x 900 Workflows ──
            ctx_d = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="dark")
            pg = ctx_d.new_page()
            pg.on("console", lambda m: console_errors.append(f"desk:{m.text}") if m.type == "error" else None)
            pg.on("pageerror", lambda err: page_errors.append(f"desk:{err}"))
            pg.on(
                "response",
                lambda r: failed_requests.append({"vp": "desk", "url": r.url, "status": r.status})
                if r.status >= 400
                else None,
            )

            pg.goto("http://127.0.0.1:5173/", wait_until="networkidle")
            pg.wait_for_timeout(800)
            screenshots["01_desk_overview"] = step_shot(pg, "01_desk_overview")

            # Disabled Results tab tooltip before first run
            res_nav = pg.get_by_role("button", name="Results & Visualisation").first
            res_tooltip = res_nav.get_attribute("title")

            # 1D Workflow: Case-1A
            pg.get_by_role("button", name="Configure").nth(1).click()
            pg.wait_for_timeout(700)
            screenshots["02_desk_workspace_1d"] = step_shot(pg, "02_desk_workspace_1d")

            # Check Case-1C Reference Only (disabled Pretrained PINN) + odd-grid validation warning
            pg.get_by_role("button", name="Overview").first.click()
            pg.wait_for_timeout(400)
            pg.get_by_role("button", name="Configure").nth(3).click()  # Case-1C
            pg.wait_for_timeout(600)
            ref_only_disabled_pinn = pg.locator("option", has_text="Canonical Pretrained PINN").is_disabled() if pg.locator("option", has_text="Canonical Pretrained PINN").count() > 0 else True
            # Verify odd-grid validation warning and Run button disabled when user enters an even number (40)
            nx_input = pg.locator("#grid-nx")
            nx_input.fill("40")
            pg.wait_for_timeout(300)
            err_box = pg.locator("#workspace-validation-errors")
            odd_warning_visible = err_box.is_visible()
            odd_warning_text = err_box.inner_text().strip() if odd_warning_visible else ""
            run_disabled_on_invalid = pg.get_by_role("button", name="Run Simulation").first.is_disabled()
            screenshots["03_desk_case1c_ref_only_and_validation"] = step_shot(pg, "03_desk_case1c_ref_only_and_validation")

            # Now configure Case-1A and run
            pg.get_by_role("button", name="Overview").first.click()
            pg.wait_for_timeout(400)
            pg.get_by_role("button", name="Configure").nth(1).click()
            pg.wait_for_timeout(600)
            pg.get_by_role("button", name="Run Simulation").first.click()
            pg.get_by_role("tab", name="PINN vs Reference").wait_for(timeout=120000)
            pg.wait_for_timeout(1200)
            screenshots["04_desk_results_1d"] = step_shot(pg, "04_desk_results_1d")

            pg.get_by_role("tab", name="PINN vs Reference").click()
            pg.wait_for_timeout(400)
            pg.get_by_role("button", name="Run Reference Comparison").click()
            pg.locator('[data-testid="compare-1d-overlay"]').wait_for(timeout=30000)
            pg.wait_for_timeout(800)
            pg.evaluate("window.scrollTo(0, 260)")
            pg.wait_for_timeout(300)
            screenshots["05_desk_compare_1d"] = step_shot(pg, "05_desk_compare_1d")

            # 2D Workflow: Case-2B
            pg.evaluate("window.scrollTo(0, 0)")
            pg.get_by_role("button", name="Overview").first.click()
            pg.wait_for_timeout(400)
            pg.get_by_role("button", name="Configure").nth(5).click()
            pg.wait_for_timeout(800)
            screenshots["06_desk_workspace_2d_schematic"] = step_shot(pg, "06_desk_workspace_2d_schematic")

            pg.get_by_role("button", name="Run Simulation").first.click()
            pg.get_by_role("tab", name="PINN vs Reference").wait_for(timeout=120000)
            pg.wait_for_timeout(1500)
            pg.evaluate("window.scrollTo(0, 320)")
            pg.wait_for_timeout(400)
            screenshots["07_desk_results_2d"] = step_shot(pg, "07_desk_results_2d")

            # Toggle 3D Surface
            pg.evaluate("window.scrollTo(0, 0)")
            pg.get_by_role("button", name="Switch to 3D Surface").click()
            pg.wait_for_timeout(1800)
            pg.evaluate("window.scrollTo(0, 320)")
            pg.wait_for_timeout(400)
            screenshots["08_desk_results_3d"] = step_shot(pg, "08_desk_results_3d")

            # 2D PINN vs Reference Comparison
            pg.evaluate("window.scrollTo(0, 0)")
            pg.get_by_role("tab", name="PINN vs Reference").click()
            pg.wait_for_timeout(400)
            pg.get_by_role("button", name="Run Reference Comparison").click()
            pg.locator('[data-testid="compare-primary-heatmap"]').wait_for(timeout=45000)
            pg.wait_for_timeout(1000)
            pg.evaluate("window.scrollTo(0, 260)")
            pg.wait_for_timeout(300)
            screenshots["09_desk_compare_2d"] = step_shot(pg, "09_desk_compare_2d")

            # Metadata & Export tab
            pg.evaluate("window.scrollTo(0, 0)")
            pg.get_by_role("tab", name="Metadata & Export").click()
            pg.wait_for_timeout(600)
            screenshots["10_desk_metadata"] = step_shot(pg, "10_desk_metadata")

            # Benchmarks workflow
            pg.get_by_role("button", name="Benchmarks").first.click()
            pg.wait_for_timeout(600)
            pg.get_by_role("button", name="Run Live Benchmark").click()
            pg.locator("text=Measured Execution & Parity Table").wait_for(timeout=60000)
            # Wait until all 3 backends (incl. cuda_gpu) complete cleanly
            for _ in range(120):
                if pg.locator("tbody tr").count() >= 3 and pg.get_by_role("button", name="Run Live Benchmark").count() > 0:
                    break
                pg.wait_for_timeout(250)
            pg.wait_for_timeout(800)
            bench_rows = pg.evaluate("""() => [...document.querySelectorAll('tbody tr')].map(r => [...r.querySelectorAll('td')].map(td => td.innerText.trim()))""")
            pg.evaluate("window.scrollTo(0, 320)")
            pg.wait_for_timeout(300)
            screenshots["11_desk_benchmarks"] = step_shot(pg, "11_desk_benchmarks")

            desk_overflow = pg.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")

            # Capture pre-restart Case-2B DB record & API metrics
            _, hist_pre = http_json("http://127.0.0.1:8000/api/simulations?limit=25")
            for item in hist_pre.get("items", []):
                if item.get("case_id") == "Case-2B" and item.get("status") == "completed":
                    pre_restart_case2b_id = item["simulation_id"]
                    _, r2b = http_json(f"http://127.0.0.1:8000/api/simulations/{pre_restart_case2b_id}/results")
                    pre_restart_stats = {
                        "simulation_id": pre_restart_case2b_id,
                        "temp_min": r2b["temperature_field"]["temperature_min"],
                        "temp_max": r2b["temperature_field"]["temperature_max"],
                        "energy_max_imbalance": r2b["energy_metrics"]["max_imbalance"],
                        "shape": r2b["temperature_field"]["shape"],
                    }
                    break

            report["phase5_workflows"]["desktop_1440"] = {
                "overflow_scroll_vs_inner": desk_overflow,
                "disabled_results_tooltip": res_tooltip,
                "case1c_pretrained_pinn_disabled": ref_only_disabled_pinn,
                "odd_grid_validation_warning_visible": odd_warning_visible,
                "odd_grid_validation_text": odd_warning_text,
                "run_disabled_on_invalid_grid": run_disabled_on_invalid,
                "benchmark_rows": bench_rows,
                "pre_restart_jobs_count": hist_pre.get("total"),
            }

            # ── Mobile 390 x 844 Workflows ──
            ctx_m = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, color_scheme="dark")
            pgm = ctx_m.new_page()
            pgm.on("console", lambda m: console_errors.append(f"m390:{m.text}") if m.type == "error" else None)
            pgm.on("pageerror", lambda err: page_errors.append(f"m390:{err}"))
            pgm.on(
                "response",
                lambda r: failed_requests.append({"vp": "m390", "url": r.url, "status": r.status})
                if r.status >= 400
                else None,
            )
            pgm.goto("http://127.0.0.1:5173/", wait_until="networkidle")
            pgm.wait_for_timeout(800)
            screenshots["12_m390_overview"] = step_shot(pgm, "12_m390_overview")
            pgm.get_by_role("button", name="Configure").nth(5).click()
            pgm.wait_for_timeout(800)
            sch_m = pgm.locator("text=Physical Domain & Boundary Schematic").first.locator("xpath=ancestor::div[contains(@class,'rounded-lg')][1]")
            sch_m.scroll_into_view_if_needed()
            screenshots["13_m390_schematic"] = step_shot(pgm, "13_m390_schematic")
            pgm.get_by_role("button", name="Run Simulation").first.click()
            pgm.get_by_role("tab", name="PINN vs Reference").wait_for(timeout=120000)
            pgm.wait_for_timeout(1200)
            hm_m = pgm.get_by_test_id("primary-temperature-plot")
            hm_m.scroll_into_view_if_needed()
            pgm.wait_for_timeout(500)
            screenshots["14_m390_heatmap"] = step_shot(pgm, "14_m390_heatmap")
            m390_overflow = pgm.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
            report["phase5_workflows"]["mobile_390"] = {
                "overflow_scroll_vs_inner": m390_overflow,
            }
            ctx_m.close()

            # ── Phase 6: Backend Restart & Database Persistence Verification ──
            be_proc.stop()
            wait_port_free(8000, timeout=15.0)
            time.sleep(0.5)
            be_log_2 = EVIDENCE / "backend_live_restart.log"
            be_proc_2 = ManagedProcess(
                "be-live-2",
                [sys.executable, "-m", "thermosim.backend"],
                ROOT,
                be_env,
                be_log_2,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
            try:
                wait_http_ok("http://127.0.0.1:8000/api/health", be_proc_2, timeout=60)
                _, hist_post = http_json("http://127.0.0.1:8000/api/simulations?limit=25")
                _, r2b_post = http_json(f"http://127.0.0.1:8000/api/simulations/{pre_restart_case2b_id}/results")
                post_stats = {
                    "simulation_id": pre_restart_case2b_id,
                    "temp_min": r2b_post["temperature_field"]["temperature_min"],
                    "temp_max": r2b_post["temperature_field"]["temperature_max"],
                    "energy_max_imbalance": r2b_post["energy_metrics"]["max_imbalance"],
                    "shape": r2b_post["temperature_field"]["shape"],
                }

                # Reload desktop browser cleanly, switch to Overview, and inspect Session History after backend restart
                pg.goto("http://127.0.0.1:5173/", wait_until="networkidle")
                pg.get_by_role("button", name="Overview").first.click()
                pg.wait_for_timeout(1200)
                pg.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                pg.wait_for_timeout(500)
                screenshots["15_desk_session_history_after_restart"] = step_shot(pg, "15_desk_session_history_after_restart")

                # Re-open persisted Case-2B run from Session History and verify UI loads heatmap cleanly
                open_btn = pg.locator(f'button[title="Load results for {pre_restart_case2b_id}"]')
                open_btn.scroll_into_view_if_needed()
                open_btn.click()
                pg.get_by_test_id("primary-temperature-plot").wait_for(timeout=30000)
                pg.wait_for_timeout(1000)
                pg.evaluate("window.scrollTo(0, 320)")
                pg.wait_for_timeout(400)
                screenshots["16_desk_reopened_persisted_case2b"] = step_shot(pg, "16_desk_reopened_persisted_case2b")

                # Inspect SQLite index.db rows directly
                conn = sqlite3.connect(f"file:{RUNS_LIVE / 'index.db'}?mode=ro", uri=True)
                sqlite_jobs = conn.execute("SELECT COUNT(*), SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) FROM jobs").fetchone()
                conn.close()

                report["phase6_reliability"] = {
                    "pre_restart_jobs_count": hist_pre.get("total"),
                    "post_restart_jobs_count": hist_post.get("total"),
                    "sqlite_total_rows": sqlite_jobs[0],
                    "sqlite_completed_rows": sqlite_jobs[1],
                    "pre_restart_case2b": pre_restart_stats,
                    "post_restart_case2b": post_stats,
                    "result_integrity_exact_match": pre_restart_stats == post_stats,
                    "console_errors": console_errors,
                    "page_errors": page_errors,
                    "failed_network_requests": failed_requests,
                }
            finally:
                be_proc_2.stop()
                wait_port_free(8000, timeout=15.0)

            # Intentional offline-backend state check (after recording normal-flow console/network results above)
            offline_ctx = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="dark")
            pg_off = offline_ctx.new_page()
            pg_off.goto("http://127.0.0.1:5173/", wait_until="domcontentloaded")
            pg_off.wait_for_timeout(1500)
            offline_banner_visible = pg_off.locator("text=/unavailable|offline|Failed|connect/i").count() > 0
            screenshots["17_desk_backend_offline_error_state"] = step_shot(pg_off, "17_desk_backend_offline_error_state")
            report["phase5_workflows"]["offline_error_state"] = {
                "offline_error_indicator_visible": offline_banner_visible,
            }
            offline_ctx.close()

            ctx_d.close()
            browser.close()
    finally:
        fe_proc.stop()
        be_proc.stop()
        wait_port_free(5173, timeout=15.0)
        wait_port_free(8000, timeout=15.0)

    report["screenshots"] = screenshots
    (EVIDENCE / "local_e2e_qa_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
