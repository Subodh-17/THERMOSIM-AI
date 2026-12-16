"""Package 5 Playwright E2E: persistent history across browser reload, backend restart recovery, and WCAG audit."""

from __future__ import annotations

import json
import os
import sqlite3
import sys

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
    }
    assert not blocking, f"axe-core {label} had blocking WCAG violations: {blocking}"


def test_package5_persistent_history_browser_reload_and_backend_restart() -> None:
    prune_runs("package5_history", keep=KEEP_RUNS)
    run_dir = new_run_dir("package5_history")
    shot_dir = run_dir / "screenshots"
    shot_dir.mkdir()
    assert_not_historical(shot_dir)
    dist_dir = run_dir / "dist"
    backend_runs = run_dir / "backend_runs"
    servers: list[ManagedProcess] = []
    manifest: dict = {"run_dir": str(run_dir), "axe": {}}
    outcome = "error"

    try:
        manifest["build"] = build_frontend_isolated(dist_dir, run_dir / "logs" / "vite_build.log")

        api_port = free_port()
        fe_port = free_port()

        env_be = os.environ.copy()
        env_be["THERMOSIM_RUNS_DIR"] = str(backend_runs)
        env_be["THERMOSIM_CORS_ORIGINS"] = f"http://127.0.0.1:{fe_port},http://localhost:{fe_port}"

        be1 = ManagedProcess(
            "backend-p5-1",
            [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api_port)],
            REPO_ROOT,
            env_be,
            run_dir / "logs" / "backend_p5_1.log",
        )
        servers.append(be1)

        env_fe = os.environ.copy()
        env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api_port}"
        fe = ManagedProcess(
            "vite-preview-p5",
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

        wait_http_ok(f"http://127.0.0.1:{api_port}/api/health", be1)
        fe_url = f"http://127.0.0.1:{fe_port}"
        wait_http_ok(fe_url, fe)

        console_errors: list[str] = []
        page_errors: list[str] = []

        with playwright.sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=BROWSER_CHANNEL or None)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # 1. Fresh overview shows empty state cleanly
            page.goto(fe_url, wait_until="networkidle")
            page.get_by_text("Connected").wait_for(timeout=10000)
            page.get_by_text("No simulations executed yet.").wait_for(timeout=5000)

            # 2. Submit Case-1A Pretrained PINN run
            page.get_by_role("button", name="Simulation Workspace", exact=True).click()
            page.locator("#case-select").select_option("Case-1A")
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=60000)

            # 3. Reload browser while on Results -> active run & results survive reload cleanly
            page.reload(wait_until="networkidle")
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=20000)

            # 4. Navigate to Overview -> persisted history row hydrated with Inspect button
            page.get_by_role("button", name="Overview", exact=True).click()
            inspect_btns = page.locator("button[aria-label^='Inspect ']:not([aria-label*='unavailable'])")
            inspect_btns.first.wait_for(timeout=10000)
            assert inspect_btns.count() == 1
            sim_id = inspect_btns.first.get_attribute("aria-label").replace("Inspect ", "").strip()
            manifest["persisted_sim_id"] = sim_id

            # Reload directly on Overview -> history remains hydrated from GET /api/simulations
            page.reload(wait_until="networkidle")
            page.get_by_text(sim_id).wait_for(timeout=10000)
            assert page.get_by_text(sim_id).count() == 1
            _run_axe_audit(page, "overview_hydrated_history", manifest["axe"])
            assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 2

            # 5. Stop backend, inject a crashed interrupted job row, restart backend on same runs_dir & port
            be1.stop()
            wait_port_free(api_port, timeout=15.0)

            with sqlite3.connect(backend_runs / "index.db") as conn:
                conn.execute(
                    """
                    INSERT INTO jobs (
                        simulation_id, status, stage, created_at_utc, is_canonical,
                        scientifically_validated, validation_status, validation_label,
                        request_json
                    ) VALUES (?, 'running', 'running_inference', '2026-12-16T04:20:00+00:00', 1, 0, 'pending', 'Pending Execution Completion', ?)
                    """,
                    (
                        "interrupted_e2e_01",
                        json.dumps(
                            {
                                "case_id": "Case-1B",
                                "execution_mode": "pinn_pretrained",
                                "device": "cpu",
                                "parallel_backend": "auto",
                                "nx": 101,
                                "nt": 51,
                            }
                        ),
                    ),
                )
                conn.commit()

            be2 = ManagedProcess(
                "backend-p5-2",
                [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api_port)],
                REPO_ROOT,
                env_be,
                run_dir / "logs" / "backend_p5_2.log",
            )
            servers.append(be2)
            wait_http_ok(f"http://127.0.0.1:{api_port}/api/health", be2)

            # Reload page against restarted backend -> shows BOTH interrupted job and completed persisted run
            page.reload(wait_until="networkidle")
            page.get_by_text("interrupted_e2e_01").wait_for(timeout=10000)
            page.get_by_text("Interrupted (Not Validated)").wait_for(timeout=5000)
            assert page.get_by_label("Inspect interrupted_e2e_01 unavailable (interrupted)").is_disabled()
            page.screenshot(path=str(shot_dir / "overview_restarted_history.png"), full_page=True)

            # Clicking Inspect on persisted run after backend restart loads field & energy audit cleanly
            page.get_by_label(f"Inspect {sim_id}").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=20000)

            # Mobile overflow check (390x844) on Overview history
            page.set_viewport_size({"width": 390, "height": 844})
            page.get_by_role("button", name="Overview", exact=True).click()
            page.get_by_text(sim_id).wait_for(timeout=5000)
            assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 2

            assert not console_errors, f"Console errors: {console_errors}"
            assert not page_errors, f"Page errors: {page_errors}"
            browser.close()

        manifest["outcome"] = outcome = "passed"
    finally:
        for srv in reversed(servers):
            srv.stop()
        (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
