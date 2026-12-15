"""Package 3 Unit U4 TDD tests: bounded compare concurrency admission and health telemetry."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import threading
import time

from fastapi.testclient import TestClient

from thermosim.backend.app import create_app
from thermosim.backend.core import BackendSettings


def test_u4_compare_admission_cap_and_health_count() -> None:
    app = create_app(BackendSettings(max_concurrent_compares=2))
    with TestClient(app) as client:
        run_r = client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "pinn_pretrained",
                "device": "cpu",
                "nx": 21,
                "nt": 11,
                "wait_for_completion": True,
            },
        )
        assert run_r.status_code == 202
        sim_id = run_r.json()["simulation_id"]
        assert run_r.json()["status"] == "completed"

        mgr = app.state.manager
        orig_solve = mgr._solve_reference_grid
        lock = threading.Lock()
        in_solve = 0
        both_entered = threading.Event()
        release = threading.Event()

        def gated_solve(prob, x, y, t, solver_choice):
            nonlocal in_solve
            with lock:
                in_solve += 1
                if in_solve >= 2:
                    both_entered.set()
            release.wait(timeout=8.0)
            return orig_solve(prob, x, y, t, solver_choice)

        mgr._solve_reference_grid = gated_solve  # type: ignore[method-assign]
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(
                    lambda: client.post(
                        f"/api/simulations/{sim_id}/compare",
                        json={"reference_solver": "analytical", "include_fields": False},
                    )
                )
                f2 = pool.submit(
                    lambda: client.post(
                        f"/api/simulations/{sim_id}/compare",
                        json={"reference_solver": "analytical", "include_fields": False},
                    )
                )
                assert both_entered.wait(timeout=5.0), "Two compares did not enter concurrently."

                hr = client.get("/api/health")
                assert hr.status_code == 200
                assert hr.json()["compares_in_flight"] == 2

                r3 = client.post(
                    f"/api/simulations/{sim_id}/compare",
                    json={"reference_solver": "analytical", "include_fields": False},
                )
                assert r3.status_code == 429
                assert r3.json()["error"]["code"] == "too_many_compares"

                release.set()
                res1, res2 = f1.result(timeout=5.0), f2.result(timeout=5.0)
                assert res1.status_code == 200
                assert res2.status_code == 200
        finally:
            release.set()
            mgr._solve_reference_grid = orig_solve  # type: ignore[method-assign]

        hr_after = client.get("/api/health")
        assert hr_after.status_code == 200
        assert hr_after.json()["compares_in_flight"] == 0


def test_u4_compare_exception_releases_slot_cleanly() -> None:
    app = create_app(BackendSettings(max_concurrent_compares=1))
    with TestClient(app, raise_server_exceptions=False) as client:
        run_r = client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "pinn_pretrained",
                "device": "cpu",
                "nx": 21,
                "nt": 11,
                "wait_for_completion": True,
            },
        )
        sim_id = run_r.json()["simulation_id"]
        mgr = app.state.manager
        orig_solve = mgr._solve_reference_grid

        def exploding_solve(prob, x, y, t, solver_choice):
            raise RuntimeError("injected compare failure")

        mgr._solve_reference_grid = exploding_solve  # type: ignore[method-assign]
        try:
            r_err = client.post(
                f"/api/simulations/{sim_id}/compare",
                json={"reference_solver": "analytical", "include_fields": False},
            )
            assert r_err.status_code == 500
        finally:
            mgr._solve_reference_grid = orig_solve  # type: ignore[method-assign]

        assert client.get("/api/health").json()["compares_in_flight"] == 0
        r_ok = client.post(
            f"/api/simulations/{sim_id}/compare",
            json={"reference_solver": "analytical", "include_fields": False},
        )
        assert r_ok.status_code == 200


def test_u4_canonical_five_cases_compare_parity() -> None:
    app = create_app(BackendSettings(max_concurrent_compares=2))
    expected_thresholds = {
        "Case-0": 0.01,
        "Case-1A": 0.02,
        "Case-1B": 0.02,
        "Case-2A": 0.02,
        "Case-2B": 0.03,
    }
    with TestClient(app) as client:
        for cid, l2_tol in expected_thresholds.items():
            solver = "analytical" if cid != "Case-2B" else "crank_nicolson"
            res_spec = client.get(f"/api/simulations/cases/{cid}").json()
            assert res_spec["checkpoint_available"] is True
            payload = {"case_id": cid, "execution_mode": "pinn_pretrained", "wait_for_completion": True}
            if cid in ("Case-2A", "Case-2B"):
                payload.update({"nx": 101, "ny": 101, "nt": 101})
            else:
                payload.update({"nx": 101, "nt": 201})
            run_r = client.post("/api/simulations/run", json=payload)
            assert run_r.status_code == 202
            sim_id = run_r.json()["simulation_id"]
            cmp_r = client.post(
                f"/api/simulations/{sim_id}/compare",
                json={"reference_solver": solver, "include_fields": False},
            )
            assert cmp_r.status_code == 200
            m = cmp_r.json()["metrics"]
            assert m["relative_l2_delta_t"] < l2_tol
            assert client.get("/api/health").json()["compares_in_flight"] == 0
