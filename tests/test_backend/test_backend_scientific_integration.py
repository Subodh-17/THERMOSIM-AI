"""Real scientific integration tests for FastAPI backend simulation & reference comparison."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest
import torch

from thermosim.backend import BackendSettings, create_app


@pytest.fixture()
def client() -> TestClient:
    app = create_app(BackendSettings())
    with TestClient(app) as tc:
        yield tc


def test_canonical_case1a_pinn_cpu_results_and_analytical_compare(client: TestClient) -> None:
    """(6, 8, 9, 10, 13, 14) Case-1A PINN inference on CPU compares cleanly vs analytical solver."""
    run = client.post(
        "/api/simulations/run",
        json={
            "case_id": "Case-1A",
            "execution_mode": "pinn_pretrained",
            "device": "cpu",
            "nx": 51,
            "nt": 21,
            "wait_for_completion": True,
        },
    )
    assert run.status_code == 202
    sim_id = run.json()["simulation_id"]
    assert run.json()["status"] == "completed"
    assert run.json()["is_canonical"] is True
    assert run.json()["scientifically_validated"] is True

    meta = client.get(f"/api/simulations/{sim_id}/metadata").json()
    assert meta["model_type"] == "step_lifted"
    assert meta["compute_device"] == "cpu"
    assert meta["allow_tf32"] is False
    assert meta["material"]["units"]["k"] == "W/(m*K)"

    # Results with downsampling stride
    res_ds = client.get(f"/api/simulations/{sim_id}/results", params={"t_stride": 2, "spatial_stride": 2}).json()
    assert res_ds["temperature_field"]["downsampled"] is True
    assert res_ds["temperature_field"]["shape"] == [11, 26]
    assert res_ds["prediction_provenance"]["is_prediction"] is True

    cmp_res = client.post(
        f"/api/simulations/{sim_id}/compare",
        json={"reference_solver": "analytical", "include_fields": True},
    )
    assert cmp_res.status_code == 200
    body = cmp_res.json()
    assert "Closed-form analytical" in body["reference_method"]
    assert body["metrics"]["relative_l2_delta_t"] <= 0.02
    assert body["reference_temperature_field"] is not None
    assert body["abs_error_field"] is not None


def test_canonical_case2b_step_lifted_execution_and_crank_nicolson_compare(client: TestClient) -> None:
    """(7, 8, 10, 13, 14) Canonical Case-2B StepLiftedHeatPINN passes gates on CPU/CUDA and rejects analytical."""
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    run = client.post(
        "/api/simulations/run",
        json={
            "case_id": "Case-2B",
            "execution_mode": "pinn_pretrained",
            "device": dev,
            "nx": 51,
            "ny": 51,
            "nt": 21,
            "wait_for_completion": True,
        },
    )
    assert run.status_code == 202
    sim_id = run.json()["simulation_id"]
    assert run.json()["status"] == "completed"

    res = client.get(f"/api/simulations/{sim_id}/results").json()
    assert res["metadata"]["model_type"] == "step_lifted"
    assert res["metadata"]["checkpoint_identity"]["checkpoint_sha256"].startswith("67861bf81e55")
    assert res["metadata"]["compute_device"] == dev
    assert res["energy_metrics"]["max_imbalance"] <= 0.015

    # Analytical solver inapplicable for Case-2B -> clean 422
    bad_cmp = client.post(f"/api/simulations/{sim_id}/compare", json={"reference_solver": "analytical"})
    assert bad_cmp.status_code == 422
    assert bad_cmp.json()["error"]["code"] == "analytical_unavailable"

    cmp_res = client.post(f"/api/simulations/{sim_id}/compare", json={"reference_solver": "crank_nicolson"})
    assert cmp_res.status_code == 200
    cbody = cmp_res.json()
    assert "Crank-Nicolson" in cbody["reference_method"]
    assert cbody["metrics"]["relative_l2_delta_t"] <= 0.03
    assert any("Step-discontinuous" in note for note in cbody["limitations"])


def test_custom_reference_and_case1b_inapplicable_delta_u_null_not_zero(client: TestClient) -> None:
    """(8, 10) Custom physical reference marks scientifically_validated=False; Case-1B DeltaU rel diff returns None."""
    # Custom configuration solved via Crank-Nicolson
    r_cust = client.post(
        "/api/simulations/run",
        json={
            "case_id": None,
            "dimension": 1,
            "geometry": {"Lx": 0.2},
            "t_max": 200.0,
            "material": {"name": "Copper", "k": 401.0, "rho": 8960.0, "cp": 385.0},
            "initial_temperature": {"kind": "gaussian_hotspot", "t0_k": 300.0, "amplitude_k": 80.0, "sigma_m": 0.03},
            "boundary_conditions": {
                "left": {"kind": "neumann", "value": 0.0},
                "right": {"kind": "dirichlet", "value": 300.0},
            },
            "execution_mode": "reference",
            "nx": 31,
            "nt": 15,
            "wait_for_completion": True,
        },
    )
    assert r_cust.status_code == 202
    cid_cust = r_cust.json()["simulation_id"]
    assert r_cust.json()["is_canonical"] is False
    assert r_cust.json()["scientifically_validated"] is False
    res_cust = client.get(f"/api/simulations/{cid_cust}/results").json()
    assert res_cust["prediction_provenance"]["is_prediction"] is False
    assert res_cust["energy_metrics"]["boundary_flux_mismatch"] is None

    # Case-1B adiabatic PINN vs analytical: net Delta U ~ 0 -> delta_u_rel_diff_at_final MUST be None (not 0.0)
    r_1b = client.post(
        "/api/simulations/run",
        json={
            "case_id": "Case-1B",
            "execution_mode": "pinn_pretrained",
            "device": "cpu",
            "nx": 51,
            "nt": 21,
            "wait_for_completion": True,
        },
    )
    assert r_1b.status_code == 202
    cmp_1b = client.post(f"/api/simulations/{r_1b.json()['simulation_id']}/compare", json={"reference_solver": "analytical"})
    assert cmp_1b.status_code == 200
    assert cmp_1b.json()["energy_comparison"]["delta_u_rel_diff_at_final"] is None


def test_on_demand_custom_pinn_training_and_parallel_backend(client: TestClient) -> None:
    """(8, 13) Bounded on-demand PINN training executes cleanly with unvalidated disclaimer & parallel backend option."""
    r_tr = client.post(
        "/api/simulations/run",
        json={
            "case_id": "Case-1A",
            "execution_mode": "pinn_train",
            "device": "cpu",
            "parallel_backend": "thread_cpu",
            "nx": 21,
            "nt": 11,
            "material": {"name": "Custom Alloy", "k": 80.0, "rho": 7500.0, "cp": 500.0},
            "training_options": {
                "model_type": "mlp",
                "hidden_layers": [16, 16],
                "adam_steps": 20,
                "n_interior": 128,
                "n_ic": 32,
                "n_bc_per_face": 32,
            },
            "wait_for_completion": True,
        },
    )
    assert r_tr.status_code == 202
    assert r_tr.json()["status"] == "completed"
    assert r_tr.json()["is_canonical"] is False
    assert r_tr.json()["scientifically_validated"] is False
    meta = client.get(f"/api/simulations/{r_tr.json()['simulation_id']}/metadata").json()
    assert meta["checkpoint_identity"]["checkpoint_sha256"] is None
    assert "on_demand_trained" in meta["checkpoint_identity"]["checkpoint_source"]
