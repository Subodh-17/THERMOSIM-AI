"""Package 3 / 3R Unit U9+M-3 Playwright tests: truthful polling state, >=20s restart recovery, and race safety."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import subprocess
import sys
import threading
import time

import httpx
import pytest

from tests._e2e_support import (
    FRONTEND_DIR,
    ManagedProcess,
    REPO_ROOT,
    build_frontend_isolated,
    free_port,
    new_run_dir,
    prune_runs,
    wait_http_ok,
    wait_port_free,
)

playwright = pytest.importorskip("playwright.sync_api")
BROWSER_CHANNEL = os.environ.get("THERMOSIM_E2E_BROWSER_CHANNEL", "msedge")


def _spawn_backend(api_port: int, fe_port: int, runs_dir, log_path) -> ManagedProcess:
    env_be = os.environ.copy()
    src_path = str(REPO_ROOT / "src")
    existing_pp = env_be.get("PYTHONPATH", "")
    env_be["PYTHONPATH"] = f"{src_path}{os.pathsep}{existing_pp}" if existing_pp else src_path
    env_be["THERMOSIM_RUNS_DIR"] = str(runs_dir)
    env_be["THERMOSIM_CORS_ORIGINS"] = f"http://127.0.0.1:{fe_port},http://localhost:{fe_port}"
    env_be["PYTHONUNBUFFERED"] = "1"
    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    return ManagedProcess(
        "m3-be",
        [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api_port)],
        REPO_ROOT,
        env_be,
        log_path,
        creationflags=creationflags,
    )


def test_m3_frontend_truthful_polling_restart_20s_failure_reconnect_and_run_switch() -> None:
    prune_runs("pkg3_u9", keep=5)
    run_dir = new_run_dir("pkg3_u9")
    dist_dir = run_dir / "dist"
    backend_runs = run_dir / "backend_runs"
    servers: list[ManagedProcess] = []
    be: ManagedProcess | None = None
    try:
        build_frontend_isolated(dist_dir, run_dir / "logs" / "vite_build.log")
        api_port = free_port()
        fe_port = free_port()

        be = _spawn_backend(api_port, fe_port, backend_runs, run_dir / "logs" / "be1.log")
        servers.append(be)

        env_fe = os.environ.copy()
        env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api_port}"
        fe = ManagedProcess(
            "m3-fe",
            [
                "node",
                str(FRONTEND_DIR / "node_modules" / "vite" / "bin" / "vite.js"),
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

        wait_http_ok(f"http://127.0.0.1:{api_port}/api/health", be, timeout=30.0)
        fe_url = f"http://127.0.0.1:{fe_port}"
        wait_http_ok(fe_url, fe, timeout=20.0)

        with playwright.sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=BROWSER_CHANNEL or None)
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            page.goto(fe_url, wait_until="networkidle")

            # Open Simulation Workspace on Case-0
            page.locator("article", has=page.get_by_role("heading", name="Case-0", exact=True)).get_by_role(
                "button", name="Configure"
            ).click()
            page.get_by_text("Case-0:").wait_for(timeout=5000)

            # ------------------------------------------------------------------
            # 1. Temporary network loss -> neutral reconnecting state -> recovers
            # ------------------------------------------------------------------
            sim_id_1 = "m3netdrop0000001"
            net_polls = {"n": 0}

            def handle_run_1(route):
                route.fulfill(
                    status=202,
                    content_type="application/json",
                    body=json.dumps(
                        {
                            "simulation_id": sim_id_1,
                            "status": "running",
                            "stage": "solving_reference",
                            "created_at_utc": "2026-12-15T00:00:00Z",
                            "started_at_utc": "2026-12-15T00:00:00Z",
                            "completed_at_utc": None,
                            "execution_time_s": None,
                            "error": None,
                            "is_canonical": True,
                            "scientifically_validated": False,
                            "validation_status": "pending",
                            "validation_label": "Pending Execution Completion",
                        }
                    ),
                )

            def handle_status_1(route):
                net_polls["n"] += 1
                if net_polls["n"] <= 2:
                    route.abort("failed")
                    return
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(
                        {
                            "simulation_id": sim_id_1,
                            "status": "cancelled",
                            "stage": "cancelled",
                            "created_at_utc": "2026-12-15T00:00:00Z",
                            "started_at_utc": "2026-12-15T00:00:00Z",
                            "completed_at_utc": "2026-12-15T00:00:01Z",
                            "execution_time_s": 1.0,
                            "error": None,
                            "is_canonical": True,
                            "scientifically_validated": False,
                            "validation_status": "fail",
                            "validation_label": "Not Validated (Execution Cancelled)",
                        }
                    ),
                )

            page.route("**/api/simulations/run", handle_run_1)
            page.route(f"**/api/simulations/{sim_id_1}/status", handle_status_1)
            page.get_by_role("button", name="Run Simulation").click()
            # Reconnecting chip must appear without any false red terminal 'failed' chip
            page.locator('[data-testid="workspace-polling-status"]').wait_for(timeout=5000)
            assert page.locator('[data-testid="workspace-terminal-status"]').count() == 0
            page.locator('[data-testid="workspace-terminal-status"]').wait_for(timeout=8000)
            assert "cancelled" in page.locator('[data-testid="workspace-terminal-status"]').inner_text().lower()
            assert net_polls["n"] == 3
            page.unroute("**/api/simulations/run")
            page.unroute(f"**/api/simulations/{sim_id_1}/status")

            # ------------------------------------------------------------------
            # 2. Genuine >=20s backend outage/restart -> stays reconnecting, recovers cleanly
            # ------------------------------------------------------------------
            # Submit a real slow CPU pinn_train job on the live backend, stop backend cleanly,
            # keep backend down >= 20s, restart backend on same port & runs_dir, and confirm
            # frontend stays in reconnecting (never red failed) and recovers job_interrupted.
            page.locator("#exec-mode").select_option("pinn_train")
            page.locator("#compute-device").select_option("cpu")
            page.locator("#train-steps").fill("2000")
            page.locator("#train-nint").fill("2048")
            page.get_by_role("button", name="Run Simulation").click()

            # Wait until live backend job is confirmed running
            page.get_by_role("button", name="Cancel (", exact=False).wait_for(timeout=10000)
            # Trigger real backend shutdown + >=20s downtime
            t_down0 = time.monotonic()
            be.graceful_stop(timeout=10.0)
            wait_port_free(api_port, timeout=10.0)

            # Assert UI moves to neutral reconnecting (NOT red failed) during downtime
            page.locator('[data-testid="workspace-polling-status"]').wait_for(timeout=8000)
            reconn_text = page.locator('[data-testid="workspace-polling-status"]').inner_text().lower()
            assert "reconnecting" in reconn_text
            assert page.locator('[data-testid="workspace-terminal-status"]').count() == 0

            # Wait until at least 20.5 seconds have elapsed since outage start before bringing backend back
            remaining_wait = 20.5 - (time.monotonic() - t_down0)
            if remaining_wait > 0:
                time.sleep(remaining_wait)
            assert page.locator('[data-testid="workspace-terminal-status"]').count() == 0

            be = _spawn_backend(api_port, fe_port, backend_runs, run_dir / "logs" / "be2.log")
            servers[0] = be
            wait_http_ok(f"http://127.0.0.1:{api_port}/api/health", be, timeout=30.0)

            # UI automatically recovers real backend 'failed / job_interrupted' status after >=20s restart
            page.get_by_text("job_interrupted:", exact=False).wait_for(timeout=15000)
            term_text = page.locator('[data-testid="workspace-terminal-status"]').inner_text().lower()
            assert "failed" in term_text

            page.locator("#exec-mode").select_option("reference")

            # ------------------------------------------------------------------
            # 3. Actual job failure -> displays genuine red failed chip & banner
            # ------------------------------------------------------------------
            sim_id_3 = "m3realfail000003"
            page.route(
                "**/api/simulations/run",
                lambda route: route.fulfill(
                    status=202,
                    content_type="application/json",
                    body=json.dumps(
                        {
                            "simulation_id": sim_id_3,
                            "status": "running",
                            "stage": "solving_reference",
                            "created_at_utc": "2026-12-15T00:00:00Z",
                            "started_at_utc": "2026-12-15T00:00:00Z",
                            "completed_at_utc": None,
                            "execution_time_s": None,
                            "error": None,
                            "is_canonical": True,
                            "scientifically_validated": False,
                            "validation_status": "pending",
                            "validation_label": "Pending Execution Completion",
                        }
                    ),
                ),
            )
            page.route(
                f"**/api/simulations/{sim_id_3}/status",
                lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(
                        {
                            "simulation_id": sim_id_3,
                            "status": "failed",
                            "stage": "failed",
                            "created_at_utc": "2026-12-15T00:00:00Z",
                            "started_at_utc": "2026-12-15T00:00:00Z",
                            "completed_at_utc": "2026-12-15T00:00:01Z",
                            "execution_time_s": 0.5,
                            "error": {
                                "code": "execution_failed",
                                "message": f"Simulation failed: RuntimeError. See server log for job {sim_id_3}.",
                            },
                            "is_canonical": True,
                            "scientifically_validated": False,
                            "validation_status": "fail",
                            "validation_label": "Not Validated (Execution Failed)",
                        }
                    ),
                ),
            )
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_text("execution_failed:", exact=False).wait_for(timeout=6000)
            assert "failed" in page.locator('[data-testid="workspace-terminal-status"]').inner_text().lower()
            page.unroute("**/api/simulations/run")
            page.unroute(f"**/api/simulations/{sim_id_3}/status")

            # ------------------------------------------------------------------
            # 4. 404 stops cleanly with status-unavailable (NO false red 'failed'),
            #    AND retry-exhausted unavailable resumes & recovers when connectivity returns
            # ------------------------------------------------------------------
            sim_id_404 = "m3missing4040004"
            poll_404 = {"n": 0}
            page.route(
                "**/api/simulations/run",
                lambda route: route.fulfill(
                    status=202,
                    content_type="application/json",
                    body=json.dumps(
                        {
                            "simulation_id": sim_id_404,
                            "status": "running",
                            "stage": "preparing",
                            "created_at_utc": "2026-12-15T00:00:00Z",
                            "started_at_utc": None,
                            "completed_at_utc": None,
                            "execution_time_s": None,
                            "error": None,
                            "is_canonical": True,
                            "scientifically_validated": False,
                            "validation_status": "pending",
                            "validation_label": "Pending Execution Completion",
                        }
                    ),
                ),
            )

            def handle_404(route):
                poll_404["n"] += 1
                route.fulfill(
                    status=404,
                    content_type="application/json",
                    body=json.dumps({"error": {"code": "simulation_not_found", "message": "Unknown simulation"}}),
                )

            page.route(f"**/api/simulations/{sim_id_404}/status", handle_404)
            page.get_by_role("button", name="Run Simulation").click()
            page.locator('[data-testid="workspace-polling-status"]').wait_for(timeout=6000)
            page.wait_for_timeout(400)
            assert poll_404["n"] == 1
            unavail_txt = page.locator('[data-testid="workspace-polling-status"]').inner_text().lower()
            assert "status unavailable" in unavail_txt
            assert "last confirmed: running/preparing" in unavail_txt
            # Crucially: NO false red terminal 'failed' chip!
            assert page.locator('[data-testid="workspace-terminal-status"]').count() == 0
            # Run Simulation button must not remain locked out
            assert not page.get_by_role("button", name="Run Simulation").is_disabled()
            page.unroute("**/api/simulations/run")
            page.unroute(f"**/api/simulations/{sim_id_404}/status")

            # Verify Overview renders neutral 'Status Unavailable' + preserved last confirmed status
            page.get_by_role("button", name="Overview").click()
            page.locator('[title="Status Unavailable (Not Found on Backend)"]').wait_for(timeout=3000)
            page.get_by_text("running (unavailable)", exact=False).wait_for(timeout=3000)
            page.get_by_role("button", name="Simulation Workspace", exact=True).click()

            # 4b. Retry exhaustion -> status unavailable -> Check status / auto-health reconnect recovers real status
            sim_id_rec = "m3reconnect00005"
            outage_active = {"down": True}
            page.route(
                "**/api/simulations/run",
                lambda route: route.fulfill(
                    status=202,
                    content_type="application/json",
                    body=json.dumps(
                        {
                            "simulation_id": sim_id_rec,
                            "status": "running",
                            "stage": "training_pinn",
                            "created_at_utc": "2026-12-15T00:00:00Z",
                            "started_at_utc": "2026-12-15T00:00:00Z",
                            "completed_at_utc": None,
                            "execution_time_s": None,
                            "error": None,
                            "is_canonical": True,
                            "scientifically_validated": False,
                            "validation_status": "pending",
                            "validation_label": "Pending Execution Completion",
                        }
                    ),
                ),
            )

            def handle_status_rec(route):
                if outage_active["down"]:
                    route.fulfill(
                        status=503,
                        content_type="application/json",
                        body=json.dumps({"error": {"code": "service_unavailable", "message": "Down past budget"}}),
                    )
                    return
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(
                        {
                            "simulation_id": sim_id_rec,
                            "status": "cancelled",
                            "stage": "cancelled",
                            "created_at_utc": "2026-12-15T00:00:00Z",
                            "started_at_utc": "2026-12-15T00:00:00Z",
                            "completed_at_utc": "2026-12-15T00:00:35Z",
                            "execution_time_s": 35.0,
                            "error": None,
                            "is_canonical": True,
                            "scientifically_validated": False,
                            "validation_status": "fail",
                            "validation_label": "Not Validated (Execution Cancelled)",
                        }
                    ),
                )

            def handle_health_rec(route):
                if outage_active["down"]:
                    route.fulfill(status=503, body="down")
                    return
                route.continue_()

            page.route(f"**/api/simulations/{sim_id_rec}/status", handle_status_rec)
            page.route("**/api/health", handle_health_rec)
            page.get_by_role("button", name="Run Simulation").click()

            # Exhaust the ~31.75s backoff budget cleanly -> enters status unavailable (never false failed)
            page.get_by_text("Status unavailable for job", exact=False).wait_for(timeout=45000)
            assert page.locator('[data-testid="workspace-terminal-status"]').count() == 0
            assert "status unavailable" in page.locator('[data-testid="workspace-polling-status"]').inner_text().lower()

            # Restore backend connectivity -> background /api/health recovery automatically resumes polling & recovers real status
            outage_active["down"] = False
            page.locator('[data-testid="workspace-terminal-status"]').wait_for(timeout=10000)
            assert "cancelled" in page.locator('[data-testid="workspace-terminal-status"]').inner_text().lower()

            page.unroute("**/api/simulations/run")
            page.unroute(f"**/api/simulations/{sim_id_rec}/status")
            page.unroute("**/api/health")

            # ------------------------------------------------------------------
            # 5. Stale polling response arriving after switching runs is ignored
            # ------------------------------------------------------------------
            sim_a = "m3staleA00000006"
            sim_b = "m3freshB00000007"
            a_poll_started = threading.Event()
            release_stale_a = threading.Event()
            stale_a_sent = threading.Event()
            stale_a_aborted = threading.Event()
            run_counter = {"idx": 0}

            class _DelayedStaleHandler(BaseHTTPRequestHandler):
                def do_OPTIONS(self):  # noqa: N802
                    self.send_response(200)
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Access-Control-Allow-Headers", "*")
                    self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
                    self.end_headers()

                def do_GET(self):  # noqa: N802
                    a_poll_started.set()
                    release_stale_a.wait(timeout=15.0)
                    payload = json.dumps(
                        {
                            "simulation_id": sim_a,
                            "status": "failed",
                            "stage": "failed",
                            "created_at_utc": "2026-12-15T00:00:00Z",
                            "started_at_utc": "2026-12-15T00:00:00Z",
                            "completed_at_utc": "2026-12-15T00:00:02Z",
                            "execution_time_s": 2.0,
                            "error": {"code": "execution_failed", "message": "STALE_A_SHOULD_BE_IGNORED"},
                            "is_canonical": True,
                            "scientifically_validated": False,
                            "validation_status": "fail",
                            "validation_label": "Not Validated",
                        }
                    ).encode("utf-8")
                    try:
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.send_header("Content-Length", str(len(payload)))
                        self.end_headers()
                        self.wfile.write(payload)
                        stale_a_sent.set()
                    except OSError:
                        # Expected when AbortController aborts the in-flight request on run switch
                        stale_a_aborted.set()

                def log_message(self, format, *args):  # noqa: A002
                    return

            delay_srv = ThreadingHTTPServer(("127.0.0.1", 0), _DelayedStaleHandler)
            delay_port = int(delay_srv.server_address[1])
            delay_thread = threading.Thread(target=delay_srv.serve_forever, daemon=True)
            delay_thread.start()
            try:

                def handle_run_switch(route):
                    run_counter["idx"] += 1
                    sid = sim_a if run_counter["idx"] == 1 else sim_b
                    route.fulfill(
                        status=202,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "simulation_id": sid,
                                "status": "running",
                                "stage": "preparing",
                                "created_at_utc": "2026-12-15T00:00:00Z",
                                "started_at_utc": "2026-12-15T00:00:00Z",
                                "completed_at_utc": None,
                                "execution_time_s": None,
                                "error": None,
                                "is_canonical": True,
                                "scientifically_validated": False,
                                "validation_status": "pending",
                                "validation_label": "Pending Execution Completion",
                            }
                        ),
                    )

                def handle_status_a(route):
                    route.continue_(url=f"http://127.0.0.1:{delay_port}/api/simulations/{sim_a}/status")

                def handle_status_b(route):
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "simulation_id": sim_b,
                                "status": "cancelled",
                                "stage": "cancelled",
                                "created_at_utc": "2026-12-15T00:00:00Z",
                                "started_at_utc": "2026-12-15T00:00:00Z",
                                "completed_at_utc": "2026-12-15T00:00:01Z",
                                "execution_time_s": 1.0,
                                "error": None,
                                "is_canonical": True,
                                "scientifically_validated": False,
                                "validation_status": "fail",
                                "validation_label": "Not Validated (Execution Cancelled)",
                            }
                        ),
                    )

                page.route("**/api/simulations/run", handle_run_switch)
                page.route(f"**/api/simulations/{sim_a}/status", handle_status_a)
                page.route(f"**/api/simulations/{sim_b}/status", handle_status_b)
                page.route(
                    f"**/api/simulations/{sim_a}/cancel",
                    lambda route: route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "simulation_id": sim_a,
                                "status": "cancelled",
                                "stage": "cancelled",
                                "created_at_utc": "2026-12-15T00:00:00Z",
                                "started_at_utc": "2026-12-15T00:00:00Z",
                                "completed_at_utc": "2026-12-15T00:00:01Z",
                                "execution_time_s": 0.5,
                                "error": None,
                                "is_canonical": True,
                                "scientifically_validated": False,
                                "validation_status": "fail",
                                "validation_label": "Not Validated (Execution Cancelled)",
                            }
                        ),
                    ),
                )

                # Submit Run A -> wait until its in-flight /status poll reaches our delayed HTTP server
                page.get_by_role("button", name="Run Simulation").click()
                dl_a = time.monotonic() + 8.0
                while not a_poll_started.is_set() and time.monotonic() < dl_a:
                    page.wait_for_timeout(50)
                assert a_poll_started.is_set(), "Run A status poll did not hit delayed server"

                # Cancel Run A & immediately switch to Run B while Run A's slow /status response is still pending
                page.get_by_role("button", name="Cancel (", exact=False).click()
                page.get_by_role("button", name="Run Simulation").wait_for(timeout=5000)

                page.get_by_role("button", name="Run Simulation").click()
                page.locator('[data-testid="workspace-terminal-status"]').wait_for(timeout=6000)
                assert sim_b in page.locator('[data-testid="workspace-terminal-status"]').inner_text()

                # Release Run A's stale HTTP request AFTER Run B became active
                release_stale_a.set()
                dl_s = time.monotonic() + 5.0
                while not (stale_a_sent.is_set() or stale_a_aborted.is_set()) and time.monotonic() < dl_s:
                    page.wait_for_timeout(50)
                assert stale_a_sent.is_set() or stale_a_aborted.is_set()
                page.wait_for_timeout(400)

                # Assert Run B stayed active and Run A's stale failure banner was completely ignored
                assert sim_b in page.locator('[data-testid="workspace-terminal-status"]').inner_text()
                assert "cancelled" in page.locator('[data-testid="workspace-terminal-status"]').inner_text().lower()
                assert page.get_by_text("STALE_A_SHOULD_BE_IGNORED").count() == 0

                # 5b. Simulate a stale HTTP 200 payload that actually settles AFTER switching runs
                #     (bypassing AbortSignal race) and verify generation guard drops it.
                sim_c = "m3staleC00000008"
                sim_d = "m3freshD00000009"
                c_run = {"idx": 0}
                page.unroute("**/api/simulations/run")
                page.route(
                    "**/api/simulations/run",
                    lambda route: (
                        c_run.__setitem__("idx", c_run["idx"] + 1),
                        route.fulfill(
                            status=202,
                            content_type="application/json",
                            body=json.dumps(
                                {
                                    "simulation_id": sim_c if c_run["idx"] == 1 else sim_d,
                                    "status": "running",
                                    "stage": "preparing",
                                    "created_at_utc": "2026-12-15T00:00:00Z",
                                    "started_at_utc": "2026-12-15T00:00:00Z",
                                    "completed_at_utc": None,
                                    "execution_time_s": None,
                                    "error": None,
                                    "is_canonical": True,
                                    "scientifically_validated": False,
                                    "validation_status": "pending",
                                    "validation_label": "Pending Execution Completion",
                                }
                            ),
                        ),
                    )[-1],
                )
                page.route(
                    f"**/api/simulations/{sim_c}/cancel",
                    lambda route: route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "simulation_id": sim_c,
                                "status": "cancelled",
                                "stage": "cancelled",
                                "created_at_utc": "2026-12-15T00:00:00Z",
                                "started_at_utc": "2026-12-15T00:00:00Z",
                                "completed_at_utc": "2026-12-15T00:00:01Z",
                                "execution_time_s": 0.5,
                                "error": None,
                                "is_canonical": True,
                                "scientifically_validated": False,
                                "validation_status": "fail",
                                "validation_label": "Not Validated",
                            }
                        ),
                    ),
                )
                page.route(
                    f"**/api/simulations/{sim_d}/status",
                    lambda route: route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "simulation_id": sim_d,
                                "status": "cancelled",
                                "stage": "cancelled",
                                "created_at_utc": "2026-12-15T00:00:00Z",
                                "started_at_utc": "2026-12-15T00:00:00Z",
                                "completed_at_utc": "2026-12-15T00:00:01Z",
                                "execution_time_s": 0.8,
                                "error": None,
                                "is_canonical": True,
                                "scientifically_validated": False,
                                "validation_status": "fail",
                                "validation_label": "Not Validated",
                            }
                        ),
                    ),
                )
                page.evaluate(
                    """(simC) => {
                      const origFetch = window.fetch.bind(window);
                      window.__origFetchForM3 = origFetch;
                      window.fetch = (input, init) => {
                        const url = typeof input === "string" ? input : input.url;
                        if (url.includes(`/api/simulations/${simC}/status`)) {
                          window.__staleCPollStarted = true;
                          return new Promise((resolve) => {
                            window.__resolveStaleCPoll = () => resolve(new Response(JSON.stringify({
                              simulation_id: simC,
                              status: "failed",
                              stage: "failed",
                              created_at_utc: "2026-12-15T00:00:00Z",
                              started_at_utc: "2026-12-15T00:00:00Z",
                              completed_at_utc: "2026-12-15T00:00:02Z",
                              execution_time_s: 2.0,
                              error: { code: "execution_failed", message: "STALE_C_ARRIVED_IGNORED" },
                              is_canonical: true,
                              scientifically_validated: false,
                              validation_status: "fail",
                              validation_label: "Not Validated"
                            }), { status: 200, headers: { "Content-Type": "application/json" } }));
                          });
                        }
                        return origFetch(input, init);
                      };
                    }""",
                    sim_c,
                )
                page.get_by_role("button", name="Run Simulation").click()
                page.wait_for_function("() => Boolean(window.__staleCPollStarted)", timeout=5000)
                page.get_by_role("button", name="Cancel (", exact=False).click()
                page.get_by_role("button", name="Run Simulation").wait_for(timeout=5000)
                page.get_by_role("button", name="Run Simulation").click()
                page.locator('[data-testid="workspace-terminal-status"]').wait_for(timeout=6000)
                assert sim_d in page.locator('[data-testid="workspace-terminal-status"]').inner_text()
                # Actually settle the delayed fetch response for sim_c AFTER sim_d is active
                page.evaluate("() => window.__resolveStaleCPoll && window.__resolveStaleCPoll()")
                page.wait_for_timeout(300)
                assert sim_d in page.locator('[data-testid="workspace-terminal-status"]').inner_text()
                assert page.get_by_text("STALE_C_ARRIVED_IGNORED").count() == 0
            finally:
                release_stale_a.set()
                delay_srv.shutdown()
                delay_srv.server_close()

            browser.close()
    finally:
        for srv in reversed(servers):
            if srv.alive():
                srv.stop()
