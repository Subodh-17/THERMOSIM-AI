"""Package 3 Unit U2 TDD tests: abort reasons, in-training timeout, abortable GPU wait, locked transitions."""

from __future__ import annotations

import hashlib
import threading
import time

from fastapi.testclient import TestClient
import pytest
import torch

from thermosim.backend.app import create_app
from thermosim.backend.core import BackendSettings
from thermosim.backend.services import _SimulationJob


def _poll_until_terminal(client: TestClient, sim_id: str, timeout_s: float = 15.0) -> dict:
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        r = client.get(f"/api/simulations/{sim_id}/status")
        assert r.status_code == 200
        body = r.json()
        if body["status"] in ("completed", "failed", "cancelled"):
            return body
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for job {sim_id} to finish.")


def test_u2_abort_requested_truth_table_and_locked_transitions() -> None:
    app = create_app(BackendSettings(job_timeout_s=5.0))
    with TestClient(app):
        mgr = app.state.manager

        # 1. Neither cancelled nor past deadline -> False
        job = _SimulationJob(simulation_id="j1", created_at_utc="2026-12-15T00:00:00Z", is_canonical=False)
        job.deadline = time.perf_counter() + 10.0
        assert mgr._abort_requested(job) is False
        assert job.abort_reason is None

        # 2. Deadline expired -> True and sets abort_reason='timeout'
        job.deadline = time.perf_counter() - 0.1
        assert mgr._abort_requested(job) is True
        assert job.abort_reason == "timeout"
        assert job.cancel_event.is_set()

        # 3. Cancel event set with 'cancel' -> True, reason preserved
        job2 = _SimulationJob(simulation_id="j2", created_at_utc="2026-12-15T00:00:00Z", is_canonical=False)
        job2.deadline = time.perf_counter() + 10.0
        job2.abort_reason = "cancel"
        job2.cancel_event.set()
        assert mgr._abort_requested(job2) is True
        assert job2.abort_reason == "cancel"

        # 4. Cancel event set with 'shutdown' even after deadline -> preserves 'shutdown'
        job3 = _SimulationJob(simulation_id="j3", created_at_utc="2026-12-15T00:00:00Z", is_canonical=False)
        job3.deadline = time.perf_counter() - 0.1
        job3.abort_reason = "shutdown"
        job3.cancel_event.set()
        assert mgr._abort_requested(job3) is True
        assert job3.abort_reason == "shutdown"

        # 5. _transition writes under _jobs_lock
        lock_state = {"was_locked": False}

        def check_locked() -> None:
            acquired = mgr._jobs_lock.acquire(blocking=False)
            if acquired:
                mgr._jobs_lock.release()
                lock_state["was_locked"] = False
            else:
                lock_state["was_locked"] = True

        # Acquire lock briefly inside a transition check via property proxy
        class _ProbeJob(_SimulationJob):
            @property  # type: ignore[override]
            def stage(self) -> str:  # noqa: D401
                return self._stage

            @stage.setter
            def stage(self, val: str) -> None:
                check_locked()
                self._stage = val

        pjob = _ProbeJob(simulation_id="j4", created_at_utc="2026-12-15T00:00:00Z", is_canonical=False)
        pjob._stage = "queued"
        mgr._transition(pjob, status="running", stage="preparing")
        assert lock_state["was_locked"] is True
        assert pjob.status == "running"
        assert pjob.stage == "preparing"


def test_u2_timeout_aborts_real_cpu_training_promptly() -> None:
    app = create_app(BackendSettings(max_workers=1, job_timeout_s=1.0))
    with TestClient(app) as client:
        t0 = time.perf_counter()
        resp = client.post(
            "/api/simulations/run",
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
                    "n_ic": 128,
                    "n_bc_per_face": 128,
                    "seed": 42,
                },
            },
        )
        assert resp.status_code == 202
        sim_id = resp.json()["simulation_id"]
        st = _poll_until_terminal(client, sim_id, timeout_s=8.0)
        elapsed = time.perf_counter() - t0
        assert st["status"] == "failed"
        assert st["stage"] == "timeout"
        assert st["error"]["code"] == "simulation_timeout"
        assert elapsed < 3.5, f"Expected timeout abort < 3.5s, took {elapsed:.2f}s"


def test_u2_cancel_during_training_still_cancels() -> None:
    app = create_app(BackendSettings(max_workers=1, job_timeout_s=60.0))
    with TestClient(app) as client:
        resp = client.post(
            "/api/simulations/run",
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
        )
        sim_id = resp.json()["simulation_id"]
        deadline = time.perf_counter() + 5.0
        while time.perf_counter() < deadline:
            if client.get(f"/api/simulations/{sim_id}/status").json()["stage"] == "training_pinn":
                break
            time.sleep(0.02)

        t0 = time.perf_counter()
        rc = client.post(f"/api/simulations/{sim_id}/cancel")
        assert rc.status_code == 200
        st = _poll_until_terminal(client, sim_id, timeout_s=5.0)
        elapsed = time.perf_counter() - t0
        assert st["status"] == "cancelled"
        assert st["stage"] == "cancelled"
        assert st["error"]["code"] == "simulation_cancelled"
        assert elapsed < 1.5


def test_u2_cancel_unblocks_job_waiting_on_gpu_lock_and_frees_worker() -> None:
    app = create_app(BackendSettings(max_workers=1, job_timeout_s=30.0))
    with TestClient(app) as client:
        mgr = app.state.manager
        rt = app.state.runtime
        target_device = "cuda" if torch.cuda.is_available() else "cpu"

        # If CPU-only host, verify _gpu() directly with a tiny stub on _predict_on_grid
        orig_predict = mgr._predict_on_grid
        entered_gpu_wait = threading.Event()

        def stub_predict(model, prob, x, y, t, td, pb):
            if td == "cpu" and not torch.cuda.is_available():
                entered_gpu_wait.set()
                with mgr._gpu():
                    return orig_predict(model, prob, x, y, t, td, pb)
            return orig_predict(model, prob, x, y, t, td, pb)

        if target_device == "cpu":
            mgr._predict_on_grid = stub_predict  # type: ignore[method-assign]

        # Hold gpu_lock in test thread BEFORE submitting CUDA (or gated) job
        assert rt.gpu_lock.acquire(timeout=2.0)
        try:
            r1 = client.post(
                "/api/simulations/run",
                json={
                    "case_id": "Case-0",
                    "execution_mode": "pinn_pretrained",
                    "device": target_device,
                    "nx": 11,
                    "nt": 11,
                },
            )
            assert r1.status_code == 202
            sim1 = r1.json()["simulation_id"]

            if target_device == "cuda":
                # Give worker moment to reach loading_checkpoint/running_inference wait
                deadline = time.perf_counter() + 5.0
                while time.perf_counter() < deadline:
                    if client.get(f"/api/simulations/{sim1}/status").json()["stage"] == "running_inference":
                        break
                    time.sleep(0.02)
                time.sleep(0.15)
            else:
                assert entered_gpu_wait.wait(timeout=5.0)

            t0 = time.perf_counter()
            rc = client.post(f"/api/simulations/{sim1}/cancel")
            assert rc.status_code == 200
            st1 = _poll_until_terminal(client, sim1, timeout_s=3.0)
            elapsed = time.perf_counter() - t0
            assert st1["status"] == "cancelled"
            assert st1["error"]["code"] == "simulation_cancelled"
            assert elapsed < 1.0, f"Cancel during GPU lock wait took {elapsed:.2f}s"

            # Worker (max_workers=1) is now free while gpu_lock is STILL held: a CPU job finishes cleanly
            r2 = client.post(
                "/api/simulations/run",
                json={
                    "case_id": "Case-0",
                    "execution_mode": "reference",
                    "reference_solver": "analytical",
                    "nx": 11,
                    "nt": 11,
                },
            )
            assert r2.status_code == 202
            st2 = _poll_until_terminal(client, r2.json()["simulation_id"], timeout_s=5.0)
            assert st2["status"] == "completed"
        finally:
            mgr._predict_on_grid = orig_predict  # type: ignore[method-assign]
            rt.gpu_lock.release()


def test_u2_commit_preserves_completed_work_if_only_deadline_elapsed_during_commit() -> None:
    app = create_app(BackendSettings(max_workers=1, job_timeout_s=0.15))
    with TestClient(app) as client:
        mgr = app.state.manager
        orig_audit = None

        # Monkeypatch audit inside services module briefly? Better: slow down _predict_on_grid on reference=no,
        # wait right before commit by slowing _solve_reference_grid slightly beyond 0.15s ONLY?
        # Wait: _execute_job checks _check_abort right after _solve_reference_grid! So slow post-solve energy check!
        import thermosim.backend.services as svc_mod

        orig_audit = svc_mod.audit_energy_conservation
        calls = {"n": 0}

        def slow_audit(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                time.sleep(0.25)  # deadline passes while auditing, AFTER all _check_abort gates before commit
            return orig_audit(*args, **kwargs)

        svc_mod.audit_energy_conservation = slow_audit  # type: ignore[assignment]
        try:
            r = client.post(
                "/api/simulations/run",
                json={"case_id": "Case-0", "execution_mode": "reference", "reference_solver": "analytical", "nx": 11, "nt": 11},
            )
            assert r.status_code == 202
            st = _poll_until_terminal(client, r.json()["simulation_id"], timeout_s=5.0)
            assert st["status"] == "completed", f"Finished work before commit was wrongly discarded: {st}"
        finally:
            svc_mod.audit_energy_conservation = orig_audit  # type: ignore[assignment]


def test_u2_fixed_seed_pinn_train_parity_with_deadline_check() -> None:
    from thermosim.physics import get_canonical_case
    from thermosim.pinn import PINNConfig, train_pinn

    prob = get_canonical_case("Case-0")
    cfg = PINNConfig.for_problem(
        prob,
        model_type="mlp",
        hidden_layers=(16, 16),
        adam_steps=20,
        n_interior=128,
        n_ic=32,
        n_bc_per_face=32,
        lbfgs_mode="never",
        device="cpu",
        seed=123,
    )
    res_baseline = train_pinn(prob, cfg, output_dir=None, cancel_check=lambda: False)

    app = create_app(BackendSettings(job_timeout_s=60.0))
    with TestClient(app):
        mgr = app.state.manager
        job = _SimulationJob(simulation_id="parity", created_at_utc="2026-12-15T00:00:00Z", is_canonical=False)
        job.deadline = time.perf_counter() + 60.0
        res_u2 = train_pinn(prob, cfg, output_dir=None, cancel_check=lambda: mgr._abort_requested(job))

    def hash_state(model: torch.nn.Module) -> str:
        h = hashlib.sha256()
        for k in sorted(model.state_dict().keys()):
            h.update(k.encode())
            h.update(model.state_dict()[k].detach().cpu().numpy().tobytes())
        return h.hexdigest()

    assert hash_state(res_baseline.model) == hash_state(res_u2.model)
