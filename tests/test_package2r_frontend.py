"""Browser UI, polling race, fail-closed badge, and CSV export verification for Package 2R."""

from __future__ import annotations

import json
import os
import shutil
import sys
import time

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


def test_package2r_frontend_badges_polling_race_and_csv_provenance() -> None:
    """Verify Recent Runs badges, stale-poll guard, unknown/insufficient cards, and exact M-4 CSV exports."""
    prune_runs("p2r-fe", keep=5)
    run_dir = new_run_dir("p2r-fe")
    dist_dir = run_dir / "dist"
    servers: list[ManagedProcess] = []
    try:
        build_frontend_isolated(dist_dir, run_dir / "logs" / "vite_build.log")
        api_port = free_port()
        fe_port = free_port()

        env_be = os.environ.copy()
        env_be["THERMOSIM_RUNS_DIR"] = str(run_dir / "backend_runs")
        env_be["THERMOSIM_CORS_ORIGINS"] = f"http://127.0.0.1:{fe_port},http://localhost:{fe_port}"
        be = ManagedProcess(
            "p2r-be",
            [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api_port)],
            REPO_ROOT,
            env_be,
            run_dir / "logs" / "be.log",
        )
        servers.append(be)

        env_fe = os.environ.copy()
        env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api_port}"
        fe = ManagedProcess(
            "p2r-fe",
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

            # ------------------------------------------------------------------
            # Part 1: Live 101x101x101 Case-2B auto-downsampled CSV frame export
            # ------------------------------------------------------------------
            page.goto(fe_url, wait_until="networkidle")
            case2b_card = page.locator("article", has=page.get_by_role("heading", name="Case-2B", exact=True))
            case2b_card.get_by_role("button", name="Configure").click()
            page.get_by_role("button", name="Use Validated Grid").click()
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=30000)

            # Advance one frame -> frame index 1 -> original_time_index = 2 (t = 20 s)
            page.get_by_role("button", name="Next time frame").click()
            page.get_by_role("tab", name="Metadata & Export").click()
            with page.expect_download() as dl_ds:
                page.locator("button", has_text="Export Frame").click()
            csv_ds_lines = [ln for ln in open(dl_ds.value.path(), encoding="utf-8").read().splitlines() if ln.strip()]
            assert "is_canonical=true" in csv_ds_lines[0]
            assert "validation_status=pass_with_limitations" in csv_ds_lines[1]
            hdr = csv_ds_lines[2]
            assert "downsampled=true, t_stride=2, spatial_stride=2" in hdr
            assert "original_grid=101x101x101, exported_grid=51x51x51" in hdr
            assert "original_shape=101x101x101, exported_shape=51x51x51" in hdr
            assert "exported_frame_index=1, original_time_index=2, t=20 s" in hdr
            assert "far_boundary_dropped_x=false, far_boundary_dropped_y=false" in hdr
            assert csv_ds_lines[3] == "x_m,y_m,T_K"
            assert len(csv_ds_lines) == 4 + 51 * 51
            # Verify first and last spatial coordinates match strided [0 .. 0.4] x [0 .. 0.3]
            assert csv_ds_lines[4].startswith("0,0,")
            assert csv_ds_lines[-1].startswith("0.4,0.3,")

            # ------------------------------------------------------------------
            # Part 2: Route-intercepted fail-closed badges, poll error, & stale-poll race
            # ------------------------------------------------------------------
            page2 = ctx.new_page()

            def _route_cases(route):
                resp = route.fetch()
                data = json.loads(resp.text())
                for c in data:
                    if c["case_id"] == "Case-0":
                        c["validation_summary_status"] = "insufficient_evidence"
                        c["scientifically_validated"] = False
                    elif c["case_id"] == "Case-1B":
                        c["validation_summary_status"] = "mystery_unknown_status"
                route.fulfill(status=200, content_type="application/json", body=json.dumps(data))

            page2.add_init_script("""
              const _origFetch = window.fetch.bind(window);
              window.fetch = async (input, init) => {
                const url = typeof input === 'string' ? input : input.url;
                if (url.includes('/simA_race/status')) {
                  await new Promise((r) => setTimeout(r, 400));
                }
                return _origFetch(input, init);
              };
            """)
            page2.route("**/api/simulations/cases", _route_cases)
            page2.goto(fe_url, wait_until="networkidle")

            c0_card = page2.locator("article", has=page2.get_by_role("heading", name="Case-0", exact=True))
            c0_card.get_by_text("Insufficient Evidence").wait_for(timeout=5000)
            assert "emerald" not in (c0_card.locator("span", has_text="Insufficient Evidence").first.get_attribute("class") or "")

            c1b_card = page2.locator("article", has=page2.get_by_role("heading", name="Case-1B", exact=True))
            c1b_card.get_by_text("Unvalidated / Unknown").wait_for(timeout=5000)
            assert "emerald" not in (c1b_card.locator("span", has_text="Unvalidated / Unknown").first.get_attribute("class") or "")

            # Stale poll + network abort test on Recent Runs
            poll_count = {"sim_a": 0}

            def _route_run(route):
                body = json.loads(route.request.post_data or "{}")
                if body.get("nt") == 17:
                    route.fulfill(
                        status=202,
                        content_type="application/json",
                        body=json.dumps({
                            "simulation_id": "simA_race",
                            "status": "running",
                            "stage": "running_inference",
                            "created_at_utc": "2026-12-15T10:00:00Z",
                            "started_at_utc": "2026-12-15T10:00:00Z",
                            "completed_at_utc": None,
                            "execution_time_s": None,
                            "error": None,
                            "is_canonical": True,
                            "scientifically_validated": False,
                            "validation_status": "pending",
                            "validation_label": "Pending Execution Completion",
                        }),
                    )
                else:
                    route.fulfill(
                        status=202,
                        content_type="application/json",
                        body=json.dumps({
                            "simulation_id": "simB_neterr",
                            "status": "running",
                            "stage": "running_inference",
                            "created_at_utc": "2026-12-15T10:00:01Z",
                            "started_at_utc": "2026-12-15T10:00:01Z",
                            "completed_at_utc": None,
                            "execution_time_s": None,
                            "error": None,
                            "is_canonical": True,
                            "scientifically_validated": False,
                            "validation_status": "pending",
                            "validation_label": "Pending Execution Completion",
                        }),
                    )

            def _route_status(route):
                url = route.request.url
                if "simA_race" in url:
                    poll_count["sim_a"] += 1
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps({
                            "simulation_id": "simA_race",
                            "status": "running",
                            "stage": "running_inference",
                            "created_at_utc": "2026-12-15T10:00:00Z",
                            "started_at_utc": "2026-12-15T10:00:00Z",
                            "completed_at_utc": None,
                            "execution_time_s": None,
                            "error": None,
                            "is_canonical": True,
                            "scientifically_validated": False,
                            "validation_status": "pending",
                            "validation_label": "Pending Execution Completion",
                        }),
                    )
                elif "simB_neterr" in url:
                    route.abort("failed")
                else:
                    route.continue_()

            def _route_cancel(route):
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({
                        "simulation_id": "simA_race",
                        "status": "cancelled",
                        "stage": "cancelled",
                        "created_at_utc": "2026-12-15T10:00:00Z",
                        "started_at_utc": "2026-12-15T10:00:00Z",
                        "completed_at_utc": "2026-12-15T10:00:01Z",
                        "execution_time_s": 0.5,
                        "error": {"code": "simulation_cancelled", "message": "Cancelled"},
                        "is_canonical": True,
                        "scientifically_validated": False,
                        "validation_status": "fail",
                        "validation_label": "Not Validated (Execution Cancelled)",
                    }),
                )

            page2.route("**/api/simulations/run", _route_run)
            page2.route("**/api/simulations/*/status", _route_status)
            page2.route("**/api/simulations/*/cancel", _route_cancel)

            c2b_p2 = page2.locator("article", has=page2.get_by_role("heading", name="Case-2B", exact=True))
            c2b_p2.get_by_role("button", name="Configure").click()
            page2.get_by_label("Time steps nt (odd)").fill("17")
            page2.get_by_role("button", name="Run Simulation").click()
            page2.locator("button", has_text="Cancel (").wait_for(timeout=5000)
            page2.wait_for_timeout(180)  # allow first poll fetch to enter flight
            page2.locator("button", has_text="Cancel (").click()
            page2.get_by_test_id("workspace-terminal-status").wait_for(timeout=5000)
            page2.wait_for_timeout(600)  # the server state is refreshed after a cancel
            assert page2.get_by_label("Time steps nt (odd)").input_value() == "17", "the refresh reset the form"

            # Submit simB while simA's delayed running poll arrives late; wait past 0.5s
            page2.get_by_label("Time steps nt (odd)").fill("19")
            page2.get_by_role("button", name="Run Simulation").click()
            page2.wait_for_timeout(600)

            page2.get_by_role("button", name="Overview").click()
            sim_a_row = page2.locator("tr", has_text="simA_race")
            sim_a_row.get_by_text("Cancelled (Not Validated)").wait_for(timeout=5000)
            sim_b_row = page2.locator("tr", has_text="simB_neterr")
            sim_b_row.get_by_text("Status Unknown").wait_for(timeout=5000)
            assert page2.get_by_text("Canonical Validated", exact=True).count() == 0

            # ------------------------------------------------------------------
            # Part 3: Edge CSV shapes via Chromium (100x100x100 far_boundary_dropped, 1D 3x3, custom quote escape)
            # ------------------------------------------------------------------
            def _mock_results_payload(
                sim_id: str,
                *,
                case_id: str,
                is_canonical: bool,
                overall_status: str,
                overall_label: str,
                nx: int,
                ny: int | None,
                nt: int,
                t_stride: int,
                spatial_stride: int,
            ) -> dict:
                xs = [round(i * (1.0 / (nx - 1)), 6) for i in range(0, nx, spatial_stride)]
                ts = [round(i * (10.0 / (nt - 1)), 6) for i in range(0, nt, t_stride)]
                ys = [round(j * (1.0 / (ny - 1)), 6) for j in range(0, ny, spatial_stride)] if ny is not None else None
                if ys is None:
                    data = [[300.0 + ti + xi for xi in range(len(xs))] for ti in range(len(ts))]
                    shape = [len(ts), len(xs)]
                    orig_shape = [nt, nx]
                else:
                    data = [[[300.0 for _ in ys] for _ in xs] for _ in ts]
                    shape = [len(ts), len(xs), len(ys)]
                    orig_shape = [nt, nx, ny]
                ax = {
                    "status": "pass" if overall_status == "pass" else "unvalidated",
                    "label": "Axis",
                    "summary": "s",
                    "evidence_scope": "current_run",
                }
                return {
                    "simulation_id": sim_id,
                    "status": "completed",
                    "metadata": {
                        "simulation_id": sim_id,
                        "case_id": case_id,
                        "is_canonical": is_canonical,
                        "scientifically_validated": False,
                        "validation_disclaimer": overall_label,
                        "is_canonical_resolution": False,
                        "validated_resolution": None,
                        "estimated_memory_mb": None,
                        "governing_equation": "rho * cp * dT/dt = div(k * grad(T)) + q'''",
                        "material": {"name": "Custom", "k": 50.0, "rho": 7850.0, "cp": 460.0, "units": {"k": "W/(m*K)", "rho": "kg/m^3", "cp": "J/(kg*K)", "alpha": "m^2/s"}},
                        "geometry": {"Lx": 1.0, "Ly": 1.0 if ny is not None else None, "units": "m"},
                        "initial_conditions": {"min": 300.0, "max": 400.0, "units": "K"},
                        "boundary_conditions": {},
                        "time_interval": {"t_min": 0.0, "t_max": 10.0, "units": "s"},
                        "resolution": {"nx": nx, "ny": ny, "nt": nt, "total_points": nt * nx * (ny or 1)},
                        "execution_mode": "reference",
                        "model_type": None,
                        "checkpoint_identity": None,
                        "compute_device": "cpu",
                        "allow_tf32": False,
                        "reference_solver": "CN",
                        "reference_quality_kind": "coarse_on_grid_cn",
                        "metric_definitions": {},
                        "numerical_tolerances": {},
                        "validation_assessment": {
                            "overall_status": overall_status,
                            "overall_label": overall_label,
                            "is_canonical_resolution": False,
                            "historical_vs_live_note": "test",
                            "disclosed_limitations": [],
                            "model_validation": ax,
                            "initial_condition_compliance": ax,
                            "boundary_condition_compliance": ax,
                            "pde_residual_compliance": ax,
                            "energy_conservation_compliance": ax,
                            "reference_comparison_quality": ax,
                            "configuration_validity": ax,
                            "execution_status": ax,
                        },
                    },
                    "coordinates": {"x": xs, "y": ys, "t": ts, "units": {"space": "m", "time": "s", "temperature": "K"}},
                    "temperature_field": {
                        "data": data,
                        "shape": shape,
                        "original_shape": orig_shape,
                        "t_stride": t_stride,
                        "spatial_stride": spatial_stride,
                        "downsampled": (t_stride > 1 or spatial_stride > 1),
                        "temperature_min": 300.0,
                        "temperature_max": 400.0,
                    },
                    "energy_metrics": {
                        "E_scale_J": 1.0,
                        "max_imbalance": 0.001,
                        "final_imbalance": 0.001,
                        "window_note": "Full",
                        "full_interval_max_imbalance": 0.001,
                        "delta_U_J": [0.0 for _ in ts],
                        "Q_bdry_net_J": [0.0 for _ in ts],
                        "imbalance_ratio": [0.001 for _ in ts],
                        "boundary_flux_mismatch": None,
                    },
                    "execution_timing": {"total_elapsed_s": 0.1, "inference_or_solve_elapsed_s": 0.05, "energy_audit_elapsed_s": 0.05, "model_load_elapsed_s": 0.0},
                    "prediction_provenance": {"is_prediction": False, "source_label": "Reference"},
                }

            scenarios = [
                # Non-divisible 100x100x100 downsampled by spatial_stride=2 -> far wall dropped!
                (
                    "sim_nondiv",
                    _mock_results_payload(
                        "sim_nondiv", case_id="Case-2B", is_canonical=True, overall_status="reference_only",
                        overall_label="Canonical Reference Solver (Coarse Grid)", nx=100, ny=100, nt=100, t_stride=2, spatial_stride=2,
                    ),
                ),
                # 1D custom with nt=3 + quote in overall_label
                (
                    "sim_1d_cust",
                    _mock_results_payload(
                        "sim_1d_cust", case_id="custom-problem", is_canonical=False, overall_status="unvalidated",
                        overall_label='Unvalidated "Quoted" Run', nx=3, ny=None, nt=3, t_stride=1, spatial_stride=1,
                    ),
                ),
            ]
            def _make_run_handler(k: str, p_obj: dict):
                def _h(route):
                    route.fulfill(
                        status=202,
                        content_type="application/json",
                        body=json.dumps({
                            "simulation_id": k, "status": "completed", "stage": "completed",
                            "created_at_utc": "2026-12-15T10:00:00Z", "started_at_utc": "2026-12-15T10:00:00Z",
                            "completed_at_utc": "2026-12-15T10:00:01Z", "execution_time_s": 0.1,
                            "error": None, "is_canonical": p_obj["metadata"]["is_canonical"],
                            "scientifically_validated": False,
                            "validation_status": p_obj["metadata"]["validation_assessment"]["overall_status"],
                            "validation_label": p_obj["metadata"]["validation_assessment"]["overall_label"],
                        }),
                    )
                return _h

            def _make_res_handler(p_obj: dict):
                def _h(route):
                    route.fulfill(status=200, content_type="application/json", body=json.dumps(p_obj))
                return _h

            for sid_key, payload_obj in scenarios:
                page3 = ctx.new_page()
                page3.route("**/api/simulations/run", _make_run_handler(sid_key, payload_obj))
                page3.route(f"**/api/simulations/{sid_key}/results**", _make_res_handler(payload_obj))
                page3.goto(fe_url, wait_until="networkidle")
                page3.locator("article", has=page3.get_by_role("heading", name="Case-2B", exact=True)).get_by_role("button", name="Configure").click()
                page3.get_by_role("button", name="Run Simulation").click()
                page3.get_by_test_id("primary-temperature-plot").wait_for(timeout=15000)
                page3.get_by_role("tab", name="Metadata & Export").click()
                with page3.expect_download() as dl_edge:
                    page3.locator("button", has_text="Export Frame").click()
                edge_lines = [ln for ln in open(dl_edge.value.path(), encoding="utf-8").read().splitlines() if ln.strip()]
                if sid_key == "sim_nondiv":
                    assert "original_grid=100x100x100, exported_grid=50x50x50" in edge_lines[2]
                    assert "far_boundary_dropped_x=true, far_boundary_dropped_y=true" in edge_lines[2]
                    assert edge_lines[3] == "x_m,y_m,T_K"
                else:
                    assert "case_id=custom-problem" in edge_lines[0]
                    assert "is_canonical=false" in edge_lines[0]
                    assert 'validation_label="Unvalidated ""Quoted"" Run"' in edge_lines[1]
                    assert "validation_status=unvalidated" in edge_lines[1]
                    assert "far_boundary_dropped_y" not in edge_lines[2]
                    assert "far_boundary_dropped_x=false" in edge_lines[2]
                    assert edge_lines[3] == "x_m,T_K"
                    assert len(edge_lines) == 4 + 3
                page3.close()

            browser.close()
    finally:
        for srv in reversed(servers):
            srv.stop()
        shutil.rmtree(dist_dir, ignore_errors=True)
