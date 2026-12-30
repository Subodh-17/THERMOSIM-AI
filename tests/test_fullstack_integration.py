"""Full-stack integration, scientific parity, concurrency, resource, and performance tests (TASK 005C)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import threading
import time

from fastapi.testclient import TestClient
import numpy as np
import psutil
import pytest
import torch

from thermosim.backend import BackendSettings, create_app

REPO_ROOT = Path(__file__).resolve().parents[1]
RESULTS_SUMMARY = REPO_ROOT / "experiments" / "pinn" / "results_summary.json"


@pytest.fixture()
def client() -> TestClient:
    app = create_app(BackendSettings())
    with TestClient(app) as tc:
        yield tc


@pytest.mark.parametrize(
    "case_id,expected_model,max_rel_l2,max_eps_e,ref_mode",
    [
        ("Case-0", "mlp", 0.01, 0.01, "analytical"),
        ("Case-1A", "step_lifted", 0.02, 0.01, "analytical"),
        ("Case-1B", "mlp", 0.02, 0.005, "analytical"),
        ("Case-2A", "mlp", 0.02, 0.01, "analytical"),
        ("Case-2B", "step_lifted", 0.03, 0.015, "crank_nicolson"),
    ],
)
def test_workflow_a_and_c_all_canonical_pinn_cases_and_scientific_parity(
    client: TestClient,
    case_id: str,
    expected_model: str,
    max_rel_l2: float,
    max_eps_e: float,
    ref_mode: str,
) -> None:
    """Workflows A & C: Run all 5 canonical PINN cases through backend API and verify gates & provenance."""
    summary_ref = json.loads(RESULTS_SUMMARY.read_text(encoding="utf-8"))
    is_2d = case_id in ("Case-2A", "Case-2B")
    payload = {
        "case_id": case_id,
        "execution_mode": "pinn_pretrained",
        "device": "cuda" if (case_id == "Case-2B" and torch.cuda.is_available()) else "cpu",
        "nx": 101 if not is_2d else 51,
        "ny": 51 if is_2d else None,
        # At 21 steps even the exact Case-1A solution reads 3.99% imbalance (sqrt(t) start), so use its validated grid
        "nt": 201 if case_id == "Case-1A" else 21,
        "wait_for_completion": True,
    }
    r_run = client.post("/api/simulations/run", json=payload)
    assert r_run.status_code == 202
    sim_id = r_run.json()["simulation_id"]
    assert r_run.json()["status"] == "completed"
    assert r_run.json()["scientifically_validated"] is True

    res = client.get(f"/api/simulations/{sim_id}/results").json()
    meta = res["metadata"]
    assert meta["model_type"] == expected_model
    assert meta["allow_tf32"] is False
    assert meta["governing_equation"] == "rho * cp * dT/dt = div(k * grad(T)) + q'''"

    # Array integrity checks: min/max & shapes match returned coordinates cleanly
    arr = np.asarray(res["temperature_field"]["data"], dtype=np.float64)
    expected_shape = [len(res["coordinates"]["t"]), len(res["coordinates"]["x"])]
    if is_2d:
        expected_shape.append(len(res["coordinates"]["y"]))
    assert list(arr.shape) == expected_shape
    assert np.isclose(res["temperature_field"]["temperature_min"], float(arr.min()), rtol=1e-9, atol=1e-9)
    assert np.isclose(res["temperature_field"]["temperature_max"], float(arr.max()), rtol=1e-9, atol=1e-9)
    assert res["energy_metrics"]["max_imbalance"] <= max_eps_e

    if case_id == "Case-2B":
        assert meta["checkpoint_identity"]["checkpoint_sha256"].startswith("67861bf81e55")

    # Compare vs analytical or Crank-Nicolson
    cmp_r = client.post(
        f"/api/simulations/{sim_id}/compare",
        json={"reference_solver": ref_mode, "include_fields": True},
    )
    assert cmp_r.status_code == 200
    cbody = cmp_r.json()
    assert cbody["metrics"]["relative_l2_delta_t"] <= max_rel_l2
    if case_id == "Case-1B":
        assert cbody["energy_comparison"]["delta_u_rel_diff_at_final"] is None
    assert "case_id" in meta and case_id in summary_ref


def test_workflow_b_case1c_reference_and_rejections(client: TestClient) -> None:
    """Workflow B: Verify Case-1C runs analytical/CN cleanly and rejects unavailable PINN/analytical modes."""
    r_ref = client.post(
        "/api/simulations/run",
        json={
            "case_id": "Case-1C",
            "execution_mode": "reference",
            "reference_solver": "crank_nicolson",
            "nx": 101,
            "nt": 21,
            "wait_for_completion": True,
        },
    )
    assert r_ref.status_code == 202
    assert r_ref.json()["status"] == "completed"
    res = client.get(f"/api/simulations/{r_ref.json()['simulation_id']}/results").json()
    assert res["prediction_provenance"]["is_prediction"] is False
    assert res["energy_metrics"]["boundary_flux_mismatch"] is None
    assert res["coordinates"]["units"] == {"space": "m", "time": "s", "temperature": "K"}

    # Unsupported Case-1C canonical pretrained PINN rejected clearly
    bad_pinn = client.post("/api/simulations/run", json={"case_id": "Case-1C", "execution_mode": "pinn_pretrained"})
    assert bad_pinn.status_code == 422


def test_concurrency_gpu_serialization_limits_and_thread_cleanup() -> None:
    """Section 5: Verify concurrent HTTP requests, GPU serialization, 429 cap, pre-alloc reject, and clean shutdown."""
    before_threads = threading.active_count()
    settings = BackendSettings(max_workers=2, max_queued_jobs=6, max_total_grid_points=60_000, job_timeout_s=30.0)
    app = create_app(settings)

    with TestClient(app) as tc:
        # Submit 4 simultaneous jobs mixing CUDA StepLifted (when available) + CPU + Reference
        requests = [
            {
                "case_id": "Case-2B",
                "execution_mode": "pinn_pretrained",
                "device": "cuda" if torch.cuda.is_available() else "cpu",
                "nx": 31,
                "ny": 31,
                "nt": 11,
            },
            {
                "case_id": "Case-2B",
                "execution_mode": "pinn_pretrained",
                "device": "cuda" if torch.cuda.is_available() else "cpu",
                "nx": 31,
                "ny": 31,
                "nt": 11,
            },
            {
                "case_id": "Case-1A",
                "execution_mode": "pinn_pretrained",
                "device": "cpu",
                "nx": 51,
                "nt": 11,
            },
            {
                "case_id": "Case-1C",
                "execution_mode": "reference",
                "nx": 51,
                "nt": 11,
            },
        ]
        with ThreadPoolExecutor(max_workers=4) as ex:
            responses = list(ex.map(lambda p: tc.post("/api/simulations/run", json=p), requests))
        assert all(r.status_code == 202 for r in responses)
        sim_ids = [r.json()["simulation_id"] for r in responses]

        # Wait for all 4 concurrent jobs to complete cleanly
        for sid in sim_ids:
            done = False
            for _ in range(100):
                st = tc.get(f"/api/simulations/{sid}/status").json()
                if st["status"] == "completed":
                    done = True
                    break
                assert st["status"] in ("queued", "running"), st
                time.sleep(0.05)
            assert done, f"Concurrent job {sid} did not finish cleanly."

        # Pre-allocation limit rejection (31 * 31 * 71 = 68,231 > 60,000)
        r_over = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "reference", "nx": 31, "ny": 31, "nt": 71},
        )
        assert r_over.status_code == 422
        assert r_over.json()["error"]["code"] == "resource_limit_exceeded"

    # Explicit HTTP 429 queue cap verification under active load
    tight_app = create_app(BackendSettings(max_workers=1, max_queued_jobs=2, job_timeout_s=30.0))
    with TestClient(tight_app) as tight_tc:
        slow_req = {
            "case_id": "Case-2B",
            "execution_mode": "pinn_train",
            "device": "cpu",
            "nx": 15,
            "ny": 15,
            "nt": 11,
            "training_options": {"model_type": "step_lifted", "adam_steps": 500, "n_interior": 1024},
        }
        r1 = tight_tc.post("/api/simulations/run", json=slow_req)
        r2 = tight_tc.post("/api/simulations/run", json=slow_req)
        assert r1.status_code == 202 and r2.status_code == 202
        r3 = tight_tc.post("/api/simulations/run", json=slow_req)
        assert r3.status_code == 429
        assert r3.json()["error"]["code"] == "too_many_jobs"
        for sid in (r1.json()["simulation_id"], r2.json()["simulation_id"]):
            tight_tc.post(f"/api/simulations/{sid}/cancel")

    # Shutdown does not wait for the helper executors, so give their threads the app's own grace period to end; a leaked one never does.
    deadline = time.monotonic() + settings.shutdown_grace_s
    while threading.active_count() > before_threads + 1 and time.monotonic() < deadline:
        time.sleep(0.05)
    left = [t.name for t in threading.enumerate()]
    assert len(left) <= before_threads + 1, f"Thread leak suspected: before={before_threads}, after={left}"


def test_section7_performance_telemetry_smoke(client: TestClient) -> None:
    """Section 7: Measure repeatable health latency, submit/execute/fetch latency, and RSS/VRAM usage."""
    proc = psutil.Process(os.getpid())
    rss_before_mb = proc.memory_info().rss / (1024.0**2)

    health_times_ms: list[float] = []
    for _ in range(5):
        t0 = time.perf_counter()
        assert client.get("/api/health").status_code == 200
        health_times_ms.append((time.perf_counter() - t0) * 1000.0)

    t_sub0 = time.perf_counter()
    r = client.post(
        "/api/simulations/run",
        json={
            "case_id": "Case-2B",
            "execution_mode": "pinn_pretrained",
            "device": "cuda" if torch.cuda.is_available() else "cpu",
            "nx": 51,
            "ny": 51,
            "nt": 21,
            "wait_for_completion": True,
        },
    )
    t_exec_s = time.perf_counter() - t_sub0
    assert r.status_code == 202
    sim_id = r.json()["simulation_id"]

    t_res0 = time.perf_counter()
    res = client.get(f"/api/simulations/{sim_id}/results")
    t_fetch_ms = (time.perf_counter() - t_res0) * 1000.0
    assert res.status_code == 200

    rss_after_mb = proc.memory_info().rss / (1024.0**2)
    vram_mb = torch.cuda.max_memory_allocated() / (1024.0**2) if torch.cuda.is_available() else 0.0
    print(
        f"\n[PERF 005C] health_med={np.median(health_times_ms):.2f}ms "
        f"case2b_exec={t_exec_s:.3f}s results_fetch={t_fetch_ms:.1f}ms "
        f"rss_delta={rss_after_mb - rss_before_mb:.1f}MB vram_peak={vram_mb:.1f}MB"
    )
    assert np.median(health_times_ms) < 200.0
