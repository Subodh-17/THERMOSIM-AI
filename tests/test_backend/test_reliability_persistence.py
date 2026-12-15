"""Package 3 Unit U7b TDD tests: write-through lifecycle, restart recovery, and eviction 410."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
import threading
import time

from fastapi.testclient import TestClient
import httpx
import numpy as np
import psutil
import pytest

from tests._e2e_support import ManagedProcess, REPO_ROOT, free_port, wait_http_ok, wait_port_free
import thermosim.backend.services as backend_services
from thermosim.backend.app import create_app
from thermosim.backend.core import BackendSettings


def test_u7b_restart_preserves_completed_status_and_identical_metadata(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    app1 = create_app(BackendSettings(runs_dir=runs_dir))
    with TestClient(app1) as c1:
        assert c1.get("/api/health").json()["store"] == "ok"
        r = c1.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-1A",
                "execution_mode": "pinn_pretrained",
                "device": "cpu",
                "nx": 101,
                "nt": 201,
                "wait_for_completion": True,
            },
        )
        assert r.status_code == 202
        st_before = r.json()
        assert st_before["status"] == "completed"
        sim_id = st_before["simulation_id"]
        meta_before = c1.get(f"/api/simulations/{sim_id}/metadata").json()

    # Fresh app instance pointing at the same runs_dir
    app2 = create_app(BackendSettings(runs_dir=runs_dir))
    with TestClient(app2) as c2:
        h2 = c2.get("/api/health").json()
        assert h2["store"] == "ok"
        assert h2["recovered_interrupted_jobs"] == 0

        r_st = c2.get(f"/api/simulations/{sim_id}/status")
        assert r_st.status_code == 200
        assert r_st.json() == st_before

        r_meta = c2.get(f"/api/simulations/{sim_id}/metadata")
        assert r_meta.status_code == 200
        assert r_meta.json() == meta_before

        # Unknown id still returns 404
        assert c2.get("/api/simulations/nonexistent000000/status").status_code == 404


def test_u7b_hard_crash_recovery_marks_running_job_interrupted(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs_crash"
    port1 = free_port()
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["THERMOSIM_RUNS_DIR"] = str(runs_dir)
    env["PYTHONUNBUFFERED"] = "1"

    proc1 = ManagedProcess(
        name="uvicorn-u7b-crash",
        cmd=[sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(port1)],
        cwd=REPO_ROOT,
        env=env,
        log_path=tmp_path / "u7b_1.log",
    )
    sim_id: str
    try:
        url1 = f"http://127.0.0.1:{port1}"
        wait_http_ok(f"{url1}/api/health", proc1, timeout=30.0)
        r = httpx.post(
            f"{url1}/api/simulations/run",
            json={
                "case_id": None,
                "execution_mode": "pinn_train",
                "device": "cpu",
                "nx": 21,
                "nt": 11,
                "dimension": 1,
                "geometry": {"Lx": 0.1},
                "t_max": 20.0,
                "material": {"name": "TestSteel", "k": 45.0, "rho": 7850.0, "cp": 460.0},
                "initial_temperature": {"kind": "uniform", "t0_k": 300.0},
                "boundary_conditions": {
                    "left": {"kind": "dirichlet", "value": 400.0},
                    "right": {"kind": "neumann", "value": 0.0},
                },
                "training_options": {
                    "model_type": "mlp",
                    "hidden_layers": [64, 64, 64, 64],
                    "adam_steps": 2000,
                    "n_interior": 2048,
                    "seed": 42,
                },
            },
            timeout=5.0,
        )
        assert r.status_code == 202
        sim_id = r.json()["simulation_id"]
        dl = time.perf_counter() + 5.0
        while time.perf_counter() < dl:
            if httpx.get(f"{url1}/api/simulations/{sim_id}/status", timeout=2.0).json()["stage"] == "training_pinn":
                break
            time.sleep(0.05)

        # Simulate hard process crash (kill entire process tree without lifespan cleanup)
        parent = psutil.Process(proc1.pid)
        for p in parent.children(recursive=True) + [parent]:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
        proc1.stop(timeout=5.0)
        wait_port_free(port1, timeout=10.0)
    finally:
        if proc1.alive():
            proc1.stop(timeout=5.0)

    # Restart against the same runs_dir -> interrupted job recovered cleanly
    app2 = create_app(BackendSettings(runs_dir=runs_dir))
    with TestClient(app2) as c2:
        h = c2.get("/api/health").json()
        assert h["store"] == "ok"
        assert h["recovered_interrupted_jobs"] == 1
        st = c2.get(f"/api/simulations/{sim_id}/status")
        assert st.status_code == 200
        body = st.json()
        assert body["status"] == "failed"
        assert body["stage"] == "interrupted"
        assert body["error"]["code"] == "job_interrupted"
        assert body["scientifically_validated"] is False


def test_u7b_eviction_keeps_status_metadata_and_returns_410_for_results(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs_evict"
    app = create_app(BackendSettings(runs_dir=runs_dir, max_stored_jobs=2, max_job_history=10))
    with TestClient(app) as client:
        ids = []
        for _ in range(3):
            r = client.post(
                "/api/simulations/run",
                json={
                    "case_id": "Case-0",
                    "execution_mode": "reference",
                    "reference_solver": "analytical",
                    "nx": 11,
                    "nt": 11,
                    "wait_for_completion": True,
                },
            )
            assert r.status_code == 202
            assert r.json()["status"] == "completed"
            ids.append(r.json()["simulation_id"])

        oldest = ids[0]
        r_st = client.get(f"/api/simulations/{oldest}/status")
        assert r_st.status_code == 200
        assert r_st.json()["status"] == "completed"

        r_meta = client.get(f"/api/simulations/{oldest}/metadata")
        assert r_meta.status_code == 200

        r_res = client.get(f"/api/simulations/{oldest}/results")
        assert r_res.status_code == 410
        assert r_res.json()["error"]["code"] == "simulation_results_expired"

        assert client.get("/api/simulations/doesnotexist999/status").status_code == 404


def test_u7c_restart_five_canonical_cases_bit_identical_results_and_compare_parity(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs_u7c_parity"
    cases = [
        ("Case-0", {"nx": 101, "nt": 201}, "analytical"),
        ("Case-1A", {"nx": 101, "nt": 201}, "analytical"),
        ("Case-1B", {"nx": 101, "nt": 201}, "analytical"),
        ("Case-2A", {"nx": 101, "ny": 101, "nt": 101}, "analytical"),
        ("Case-2B", {"nx": 101, "ny": 101, "nt": 101}, "crank_nicolson"),
    ]
    before: dict[str, tuple[str, dict, dict]] = {}

    app1 = create_app(BackendSettings(runs_dir=runs_dir, max_response_points=1_100_000))
    with TestClient(app1) as c1:
        for cid, grid, ref_solver in cases:
            r = c1.post(
                "/api/simulations/run",
                json={"case_id": cid, "execution_mode": "pinn_pretrained", "device": "cpu", "wait_for_completion": True, **grid},
            )
            assert r.status_code == 202
            assert r.json()["status"] == "completed"
            sid = r.json()["simulation_id"]
            cmp_before = c1.post(
                f"/api/simulations/{sid}/compare",
                json={"reference_solver": ref_solver, "include_fields": False},
            ).json()
            res_before = c1.get(f"/api/simulations/{sid}/results").json()
            before[cid] = (sid, res_before, cmp_before)

    app2 = create_app(BackendSettings(runs_dir=runs_dir, max_response_points=1_100_000))
    with TestClient(app2) as c2:
        for cid, _grid, ref_solver in cases:
            sid, res_before, cmp_before = before[cid]
            r_res = c2.get(f"/api/simulations/{sid}/results")
            assert r_res.status_code == 200
            res_after = r_res.json()
            assert np.array_equal(
                np.asarray(res_before["temperature_field"]["data"], dtype=np.float64),
                np.asarray(res_after["temperature_field"]["data"], dtype=np.float64),
            )
            assert np.array_equal(
                np.asarray(res_before["coordinates"]["x"], dtype=np.float64),
                np.asarray(res_after["coordinates"]["x"], dtype=np.float64),
            )
            assert np.array_equal(
                np.asarray(res_before["coordinates"]["t"], dtype=np.float64),
                np.asarray(res_after["coordinates"]["t"], dtype=np.float64),
            )
            assert res_before["energy_metrics"] == res_after["energy_metrics"]
            assert res_before["metadata"] == res_after["metadata"]

            r_cmp = c2.post(
                f"/api/simulations/{sid}/compare",
                json={"reference_solver": ref_solver, "include_fields": False},
            )
            assert r_cmp.status_code == 200
            cmp_after = r_cmp.json()
            assert cmp_after["metrics"] == cmp_before["metrics"]
            assert cmp_after["energy_comparison"] == cmp_before["energy_comparison"]
            assert cmp_after["validation_assessment"] == cmp_before["validation_assessment"]
            assert cmp_after["job_validation_status"] == cmp_before["job_validation_status"]


def test_u7c_corrupt_npz_fails_closed_409_and_put_result_oserror_leaves_no_orphan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs_dir = tmp_path / "runs_u7c_corrupt"
    app1 = create_app(BackendSettings(runs_dir=runs_dir))
    with TestClient(app1) as c1:
        r = c1.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "reference",
                "reference_solver": "analytical",
                "nx": 11,
                "nt": 11,
                "wait_for_completion": True,
            },
        )
        sid = r.json()["simulation_id"]
        assert c1.get(f"/api/simulations/{sid}/results").status_code == 200

        # Simulate write failure on a second job -> fails cleanly with no completed row and no stray files
        store = app1.state.manager.store
        assert store is not None
        orig_put = store.put_result

        def failing_put(*args, **kwargs):
            raise OSError("disk full simulated")

        monkeypatch.setattr(store, "put_result", failing_put)
        r_fail = c1.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "reference",
                "reference_solver": "analytical",
                "nx": 11,
                "nt": 11,
                "wait_for_completion": True,
            },
        )
        monkeypatch.setattr(store, "put_result", orig_put)
        assert r_fail.status_code == 202
        b_fail = r_fail.json()
        fail_id = b_fail["simulation_id"]
        assert b_fail["status"] == "failed"
        assert b_fail["error"]["code"] == "execution_failed"
        assert not (runs_dir / "results" / f"{fail_id}.npz").exists()
        assert not (runs_dir / "results" / f"{fail_id}.npz.tmp").exists()

    # Corrupt first job's npz on disk -> fresh app rejects /results and /compare with 409
    npz_file = runs_dir / "results" / f"{sid}.npz"
    assert npz_file.is_file()
    raw = bytearray(npz_file.read_bytes())
    raw[len(raw) // 2] ^= 0xFF
    npz_file.write_bytes(bytes(raw))

    app2 = create_app(BackendSettings(runs_dir=runs_dir))
    with TestClient(app2) as c2:
        res_corrupt = c2.get(f"/api/simulations/{sid}/results")
        assert res_corrupt.status_code == 409
        assert res_corrupt.json()["error"]["code"] == "simulation_results_corrupt"

        cmp_corrupt = c2.post(
            f"/api/simulations/{sid}/compare",
            json={"reference_solver": "analytical", "include_fields": False},
        )
        assert cmp_corrupt.status_code == 409
        assert cmp_corrupt.json()["error"]["code"] == "simulation_results_corrupt"


def test_m1_reloaded_and_memory_evicted_job_writes_back_monotonic_fail_and_is_sticky(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Part A: After restart reload, failing compare writes back 'fail' and stays sticky across subsequent compares & restarts
    runs_dir = tmp_path / "runs_m1_restart"
    app1 = create_app(BackendSettings(runs_dir=runs_dir))
    with TestClient(app1) as c1:
        r = c1.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-1A",
                "execution_mode": "pinn_pretrained",
                "device": "cpu",
                "nx": 101,
                "nt": 201,
                "wait_for_completion": True,
            },
        )
        assert r.status_code == 202
        st0 = r.json()
        assert st0["status"] == "completed"
        assert st0["validation_status"] == "pass_with_limitations"
        assert st0["scientifically_validated"] is True
        sim_id = st0["simulation_id"]

    orig_build = backend_services.build_validation_assessment

    def failing_build(*args, **kwargs):
        assess, _ = orig_build(*args, **kwargs)
        failed = assess.model_copy(
            update={"overall_status": "fail", "overall_label": "Not Validated (Forced Compare Failure)"}
        )
        return failed, False

    app2 = create_app(BackendSettings(runs_dir=runs_dir))
    with TestClient(app2) as c2:
        assert sim_id not in app2.state.manager._jobs
        with monkeypatch.context() as mp:
            mp.setattr(backend_services, "build_validation_assessment", failing_build)
            r_cmp1 = c2.post(
                f"/api/simulations/{sim_id}/compare",
                json={"reference_solver": "analytical", "include_fields": False},
            )
            assert r_cmp1.status_code == 200
            b_cmp1 = r_cmp1.json()
            assert b_cmp1["validation_assessment"]["overall_status"] == "fail"
            assert b_cmp1["job_validation_status"] == "fail"
            assert b_cmp1["job_scientifically_validated"] is False

        st_after = c2.get(f"/api/simulations/{sim_id}/status").json()
        assert st_after["validation_status"] == "fail"
        assert st_after["scientifically_validated"] is False

        meta_after = c2.get(f"/api/simulations/{sim_id}/metadata").json()
        assert meta_after["scientifically_validated"] is False
        assert meta_after["validation_assessment"]["overall_status"] == "fail"

        res_after = c2.get(f"/api/simulations/{sim_id}/results").json()
        assert res_after["metadata"]["scientifically_validated"] is False
        assert res_after["metadata"]["validation_assessment"]["overall_status"] == "fail"

        # Passing compare afterwards must not overwrite sticky fail
        r_cmp2 = c2.post(
            f"/api/simulations/{sim_id}/compare",
            json={"reference_solver": "analytical", "include_fields": False},
        )
        assert r_cmp2.status_code == 200
        b_cmp2 = r_cmp2.json()
        assert b_cmp2["job_validation_status"] == "fail"
        assert b_cmp2["job_scientifically_validated"] is False

    # Sticky fail also survives a subsequent restart
    app3 = create_app(BackendSettings(runs_dir=runs_dir))
    with TestClient(app3) as c3:
        st3 = c3.get(f"/api/simulations/{sim_id}/status").json()
        assert st3["validation_status"] == "fail"
        assert st3["scientifically_validated"] is False

    # Part B: Memory eviction inside same live process (no restart) also writes back monotonically
    runs_mem = tmp_path / "runs_m1_mem_evict"
    app_mem = create_app(BackendSettings(runs_dir=runs_mem, max_stored_jobs=2))
    with TestClient(app_mem) as cm:
        r_ok = cm.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-1A",
                "execution_mode": "pinn_pretrained",
                "device": "cpu",
                "nx": 101,
                "nt": 201,
                "wait_for_completion": True,
            },
        )
        assert r_ok.status_code == 202
        sid_m = r_ok.json()["simulation_id"]
        assert r_ok.json()["validation_status"] == "pass_with_limitations"

        # Evict sid_m from in-memory _jobs via failed jobs (so .npz in JobStore stays retained)
        mgr = app_mem.state.manager
        orig_solve = mgr._solve_reference_grid

        def boom(*_args, **_kwargs):
            raise RuntimeError("evict helper failure")

        mgr._solve_reference_grid = boom  # type: ignore[method-assign]
        try:
            for _ in range(2):
                rf = cm.post(
                    "/api/simulations/run",
                    json={
                        "case_id": "Case-0",
                        "execution_mode": "reference",
                        "reference_solver": "analytical",
                        "nx": 11,
                        "nt": 11,
                        "wait_for_completion": True,
                    },
                )
                assert rf.status_code == 202
                assert rf.json()["status"] == "failed"
        finally:
            mgr._solve_reference_grid = orig_solve  # type: ignore[method-assign]

        assert sid_m not in mgr._jobs

        with monkeypatch.context() as mp:
            mp.setattr(backend_services, "build_validation_assessment", failing_build)
            rc = cm.post(
                f"/api/simulations/{sid_m}/compare",
                json={"reference_solver": "analytical", "include_fields": False},
            )
            assert rc.status_code == 200
            bc = rc.json()
            assert bc["job_validation_status"] == "fail"
            assert bc["job_scientifically_validated"] is False

        assert cm.get(f"/api/simulations/{sid_m}/status").json()["validation_status"] == "fail"
        assert cm.get(f"/api/simulations/{sid_m}/status").json()["scientifically_validated"] is False


def test_m1_concurrent_competing_compares_against_reloaded_job_never_clobber_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs_dir = tmp_path / "runs_m1_race"
    app1 = create_app(BackendSettings(runs_dir=runs_dir))
    with TestClient(app1) as c1:
        r = c1.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-1A",
                "execution_mode": "pinn_pretrained",
                "device": "cpu",
                "nx": 101,
                "nt": 201,
                "wait_for_completion": True,
            },
        )
        assert r.status_code == 202
        sim_id = r.json()["simulation_id"]
        assert r.json()["validation_status"] == "pass_with_limitations"

    app2 = create_app(BackendSettings(runs_dir=runs_dir, max_concurrent_compares=2))
    orig_build = backend_services.build_validation_assessment
    orig_update = None

    passing_loaded_snapshot = threading.Event()
    failing_finished_writeback = threading.Event()
    gate_lock = threading.Lock()
    call_order: list[str] = []

    with TestClient(app2) as c2:
        assert app2.state.manager.store is not None
        orig_update = app2.state.manager.store.update_validation

        def wrapped_update(sid: str, **kwargs):
            orig_update(sid, **kwargs)
            if kwargs.get("validation_status") == "fail":
                failing_finished_writeback.set()

        monkeypatch.setattr(app2.state.manager.store, "update_validation", wrapped_update)

        def racing_build(*args, **kwargs):
            with gate_lock:
                role = "pass" if len(call_order) == 0 else "fail"
                call_order.append(role)
            if role == "pass":
                # Signal that passing compare has loaded initial 'pass_with_limitations' snapshot,
                # then wait until failing compare commits 'fail' BEFORE passing compare writes back.
                passing_loaded_snapshot.set()
                assert failing_finished_writeback.wait(timeout=10.0)
                return orig_build(*args, **kwargs)
            assess, _ = orig_build(*args, **kwargs)
            return (
                assess.model_copy(
                    update={"overall_status": "fail", "overall_label": "Not Validated (Racing Fail Compare)"}
                ),
                False,
            )

        monkeypatch.setattr(backend_services, "build_validation_assessment", racing_build)

        def run_compare_req():
            return c2.post(
                f"/api/simulations/{sim_id}/compare",
                json={"reference_solver": "analytical", "include_fields": False},
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            fut_pass = pool.submit(run_compare_req)
            assert passing_loaded_snapshot.wait(timeout=10.0)
            fut_fail = pool.submit(run_compare_req)
            res_fail = fut_fail.result(timeout=20.0)
            res_pass = fut_pass.result(timeout=20.0)

        assert res_fail.status_code == 200
        assert res_pass.status_code == 200
        assert res_fail.json()["job_validation_status"] == "fail"
        # Passing compare finishing second must read sticky 'fail' from store and never downgrade back
        assert res_pass.json()["job_validation_status"] == "fail"
        assert res_pass.json()["job_scientifically_validated"] is False

        st_final = c2.get(f"/api/simulations/{sim_id}/status").json()
        assert st_final["validation_status"] == "fail"
        assert st_final["scientifically_validated"] is False
        meta_final = c2.get(f"/api/simulations/{sim_id}/metadata").json()
        assert meta_final["validation_assessment"]["overall_status"] == "fail"
