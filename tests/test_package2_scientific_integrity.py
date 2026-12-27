"""Tests for TASK 006 Package 2: Scientific Result Integrity (Findings 1-4)."""

from __future__ import annotations

from fastapi.testclient import TestClient
import numpy as np
import pytest
import torch

from thermosim.backend import BackendSettings, create_app
from thermosim.backend.validation import METRIC_DEFINITIONS, build_validation_assessment
from thermosim.physics import compute_error_metrics, get_canonical_case


@pytest.fixture()
def client() -> TestClient:
    app = create_app(BackendSettings())
    with TestClient(app) as tc:
        yield tc


def test_1_and_2_case2b_validated_vs_coarse_reference_comparison(client: TestClient) -> None:
    """(1, 2, 10) Canonical Case-2B runs at validated 101x101x101 & distinguishes coarse vs validated CN."""
    dev = "cuda" if torch.cuda.is_available() else "cpu"

    # A. Exact canonical validated resolution (101 x 101 x 101 = 1,030,301 pts)
    r_val = client.post(
        "/api/simulations/run",
        json={
            "case_id": "Case-2B",
            "execution_mode": "pinn_pretrained",
            "device": dev,
            "nx": 101,
            "ny": 101,
            "nt": 101,
            "wait_for_completion": True,
        },
    )
    assert r_val.status_code == 202
    sid_val = r_val.json()["simulation_id"]
    assert r_val.json()["status"] == "completed"

    # Un-strided raw fetch > 250k rejected cleanly; auto_downsample succeeds cleanly
    assert client.get(f"/api/simulations/{sid_val}/results").status_code == 422
    res_auto = client.get(f"/api/simulations/{sid_val}/results", params={"auto_downsample": True})
    assert res_auto.status_code == 200
    ra = res_auto.json()
    assert ra["temperature_field"]["downsampled"] is True
    assert ra["temperature_field"]["original_shape"] == [101, 101, 101]
    assert np.prod(ra["temperature_field"]["shape"]) <= 250_000
    assert ra["metadata"]["is_canonical_resolution"] is True

    # Validated resolution live comparison matches ~0.273% without hardcoding
    cmp_val = client.post(
        f"/api/simulations/{sid_val}/compare",
        json={"reference_solver": "auto", "include_fields": True, "auto_downsample": True},
    )
    assert cmp_val.status_code == 200
    cv = cmp_val.json()
    assert cv["reference_config"]["ref_solve_nx"] == 101
    assert cv["reference_config"]["ref_solve_nt"] == 201
    assert cv["reference_config"]["ref_solve_dt"] == 5.0
    assert cv["reference_config"]["interpolated_to_request_grid"] is False
    assert abs(cv["metrics"]["relative_l2_delta_t"] - 0.00273450734) < 1e-4
    assert cv["coarse_reference_comparison"] is None
    assert cv["canonical_validation_baseline"] is not None
    assert cv["fields_downsampled"] is True
    assert cv["validation_assessment"]["energy_conservation_compliance"]["status"] == "pass"
    assert not any("stored-energy discrepancy" in lim for lim in cv["validation_assessment"]["disclosed_limitations"])

    # B. Coarse 51x51x51 run shows ~0.27% validated vs ~0.29% coarse on-grid CN separately
    r_51 = client.post(
        "/api/simulations/run",
        json={
            "case_id": "Case-2B",
            "execution_mode": "pinn_pretrained",
            "device": dev,
            "nx": 51,
            "ny": 51,
            "nt": 51,
            "wait_for_completion": True,
        },
    )
    assert r_51.status_code == 202
    cmp_51 = client.post(
        f"/api/simulations/{r_51.json()['simulation_id']}/compare",
        json={"reference_solver": "crank_nicolson", "include_fields": False},
    ).json()
    assert cmp_51["reference_config"]["ref_solve_nt"] == 201
    assert cmp_51["reference_config"]["interpolation_method"] == "exact_aligned_subgrid"
    assert cmp_51["metrics"]["relative_l2_delta_t"] < 0.0035
    coarse = cmp_51["coarse_reference_comparison"]
    assert coarse is not None
    assert abs(coarse["metrics"]["relative_l2_delta_t"] - 0.00294) < 5e-4
    assert 0 < coarse["discretization_gap_rel_l2"] < 5e-4  # about 0.003 before the finer start (ADR-039)


def test_3_and_4_interpolation_consistency_and_metric_definitions(client: TestClient) -> None:
    """(3, 4) Off-node odd Case-2B grid interpolates cleanly from validated CN; error metrics exact."""
    r = client.post(
        "/api/simulations/run",
        json={
            "case_id": "Case-2B",
            "execution_mode": "pinn_pretrained",
            "device": "cpu",
            "nx": 31,
            "ny": 31,
            "nt": 31,
            "wait_for_completion": True,
        },
    )
    assert r.status_code == 202
    cmp_res = client.post(
        f"/api/simulations/{r.json()['simulation_id']}/compare",
        json={"reference_solver": "crank_nicolson", "include_fields": False},
    )
    assert cmp_res.status_code == 200
    body = cmp_res.json()
    assert body["reference_config"]["interpolated_to_request_grid"] is True
    assert "RegularGridInterpolator" in body["reference_config"]["interpolation_method"]
    assert body["metrics"]["relative_l2_delta_t"] < 0.006
    assert body["coarse_reference_comparison"] is not None

    # Exact mathematical check of metric definitions
    T_ref = np.array([[300.0, 310.0], [320.0, 340.0]], dtype=np.float64)
    T_pred = T_ref + np.array([[1.0, -1.0], [2.0, -2.0]], dtype=np.float64)
    prob = get_canonical_case("Case-2B")
    sc = prob.compute_scaling()  # T_base = 300.0
    m = compute_error_metrics(T_pred, T_ref, t_base=sc.T_base)
    expected_rmse = np.sqrt((1 + 1 + 4 + 4) / 4.0)
    expected_mae = (1 + 1 + 2 + 2) / 4.0
    expected_rel_l2_dt = np.linalg.norm(T_pred - T_ref) / np.linalg.norm(T_ref - 300.0)
    assert abs(m.rmse - expected_rmse) < 1e-12
    assert abs(m.mae - expected_mae) < 1e-12
    assert abs(m.l_inf - 2.0) < 1e-12
    assert abs(m.relative_l2_delta_t - expected_rel_l2_dt) < 1e-12


def test_5_and_6_resource_limits_and_memory_estimation_rejections() -> None:
    """(5, 6) Custom excessive grids rejected; canonical 2D permitted; low RAM/VRAM budget rejects pre-alloc."""
    app_default = create_app(BackendSettings())
    with TestClient(app_default) as tc:
        # Custom grid on Case-2B over 250k points must STILL be rejected cleanly
        r_cust_big = tc.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-2B",
                "execution_mode": "reference",
                "material": {"name": "Copper", "k": 400.0, "rho": 8960.0, "cp": 385.0},
                "nx": 101,
                "ny": 101,
                "nt": 101,
            },
        )
        assert r_cust_big.status_code == 422
        assert r_cust_big.json()["error"]["code"] == "resource_limit_exceeded"

        # Canonical grid beyond 101x101x101 (e.g. 151x151x101) must ALSO be rejected
        r_over_canon = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "nx": 151, "ny": 151, "nt": 101},
        )
        assert r_over_canon.status_code == 422
        assert r_over_canon.json()["error"]["code"] == "resource_limit_exceeded"

    # Tight pre-allocation RAM budget rejection
    app_low_ram = create_app(BackendSettings(max_estimated_ram_mb=5.0))
    with TestClient(app_low_ram) as tc_ram:
        r_ram = tc_ram.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "reference", "nx": 51, "ny": 51, "nt": 21},
        )
        assert r_ram.status_code == 422
        assert r_ram.json()["error"]["code"] == "memory_budget_exceeded"

    # Tight CUDA VRAM budget rejection when CUDA available
    if torch.cuda.is_available():
        app_low_vram = create_app(BackendSettings(max_estimated_vram_mb=100.0))
        with TestClient(app_low_vram) as tc_vram:
            r_vram = tc_vram.post(
                "/api/simulations/run",
                json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cuda", "nx": 21, "ny": 21, "nt": 11},
            )
            assert r_vram.status_code == 422
            assert r_vram.json()["error"]["code"] == "memory_budget_exceeded"


def test_7_8_and_9_validation_statuses_limitations_nullable_and_negative_gates(client: TestClient) -> None:
    """(7, 8, 9) Case-1A passes without an allowance; Case-2B too, since its reference follows the sudden start (ADR-039); 8 axes exposed; Case-1B null; negative gate failure."""
    d1a = client.get("/api/simulations/cases/Case-1A").json()
    a1a = d1a["validation_assessment"]
    assert a1a["overall_status"] == "pass" and a1a["disclosed_limitations"] == []
    assert "Nt=801" in a1a["energy_conservation_compliance"]["summary"]

    # Case-2B's old 3.1% stored-energy caveat was its reference's error (ADR-039); test_package2t checks that the caveat still appears above 2%
    a2b = client.get("/api/simulations/cases/Case-2B").json()["validation_assessment"]
    r2b = client.post(
        "/api/simulations/run",
        json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "ny": 101, "nt": 101, "wait_for_completion": True},
    )
    c2b = client.post(f"/api/simulations/{r2b.json()['simulation_id']}/compare", json={"reference_solver": "auto", "include_fields": False}).json()
    for assessment in (a2b, c2b["validation_assessment"]):
        assert assessment["overall_status"] == "pass_with_limitations"  # its boundary-condition caveat remains
        assert assessment["energy_conservation_compliance"]["status"] == "pass"
        assert not any("stored-energy discrepancy" in lim for lim in assessment["disclosed_limitations"])

    # Verify all 8 statuses on a completed Case-1A run, measured live at time zero against the common 2 K limit
    r1a = client.post(
        "/api/simulations/run",
        json={"case_id": "Case-1A", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "nt": 201, "wait_for_completion": True},
    )
    sid_1a = r1a.json()["simulation_id"]
    meta1a = client.get(f"/api/simulations/{sid_1a}/metadata").json()
    va1a = meta1a["validation_assessment"]
    assert va1a["overall_status"] == "pass"
    assert va1a["initial_condition_compliance"]["measured_value"] < 0.1
    assert va1a["initial_condition_compliance"]["threshold"] == 2.0
    for field in (
        "model_validation",
        "initial_condition_compliance",
        "boundary_condition_compliance",
        "pde_residual_compliance",
        "energy_conservation_compliance",
        "reference_comparison_quality",
        "configuration_validity",
        "execution_status",
    ):
        assert field in va1a
    c1a = client.post(f"/api/simulations/{sid_1a}/compare", json={"reference_solver": "analytical", "include_fields": False}).json()
    assert c1a["validation_assessment"]["overall_status"] == "pass"

    # Negative test: failing energy or L2 or PDE gate MUST force overall_status="fail" & scientifically_validated=False
    bad_assess, bad_ok = build_validation_assessment(
        case_id="Case-1A",
        is_canonical=True,
        exec_mode="pinn_pretrained",
        execution_status="completed",
        nx=101,
        ny=None,
        nt=201,
        temp_unit="K",
        canonical_metrics={
            "relative_l2_delta_t": 0.05,  # > 0.02 gate!
            "l_inf": 8.47,
            "energy_convergence": {"gated_value": 0.02},  # > 0.01 gate!
            "heldout_residuals": {"pde": 0.05, "bc": 0.001},  # >= 0.01 gate!
        },
    )
    assert bad_ok is False
    assert bad_assess.overall_status == "fail"
    assert bad_assess.model_validation.status == "fail"
    assert bad_assess.energy_conservation_compliance.status == "fail"
    assert bad_assess.pde_residual_compliance.status == "fail"
    assert bad_assess.reference_comparison_quality.status == "fail"

    # Negative test: out-of-range IC error on ANY case must trigger IC threshold enforcement (no false "pass" or "(<= 2.0 K)")
    bad_ic_2b, ok_2b = build_validation_assessment(
        case_id="Case-2B",
        is_canonical=True,
        exec_mode="pinn_pretrained",
        execution_status="completed",
        nx=101,
        ny=101,
        nt=101,
        temp_unit="K",
        canonical_metrics={
            "relative_l2_delta_t": 0.003,
            "energy_convergence": {"gated_value": 0.004},
            "heldout_residuals": {"pde": 0.0002},  # deliberately omit bc -> must not crash!
        },
        live_ic_l_inf=5.0,
    )
    assert ok_2b is False
    assert bad_ic_2b.overall_status == "fail"
    assert bad_ic_2b.initial_condition_compliance.status == "fail"
    assert "(<= 2.0" not in bad_ic_2b.initial_condition_compliance.summary
    assert "(< 2.0" not in bad_ic_2b.initial_condition_compliance.summary

    bad_ic_c0, ok_c0 = build_validation_assessment(
        case_id="Case-0",
        is_canonical=True,
        exec_mode="pinn_pretrained",
        execution_status="completed",
        nx=101,
        ny=None,
        nt=201,
        temp_unit="dimensionless",
        canonical_metrics={"relative_l2_delta_t": 0.0005, "energy_convergence": {"gated_value": 0.0002}, "heldout_residuals": {"pde": 1e-6, "bc": 1e-7}},
        live_ic_l_inf=50.0,
    )
    assert ok_c0 is False
    assert bad_ic_c0.overall_status == "fail"
    assert bad_ic_c0.initial_condition_compliance.status == "fail"

    failed_exec, ok_exec = build_validation_assessment(
        case_id="Case-0",
        is_canonical=True,
        exec_mode="pinn_pretrained",
        execution_status="failed",
        nx=101,
        ny=None,
        nt=201,
        temp_unit="dimensionless",
        canonical_metrics={"relative_l2_delta_t": 0.0005, "energy_convergence": {"gated_value": 0.0002}, "heldout_residuals": {"pde": 1e-6, "bc": 1e-7}},
    )
    assert ok_exec is False
    assert failed_exec.overall_status == "fail"

    # Canonical reference runs (Case-1A analytical/CN, Case-1C CN) at validated grids must NOT fail PINN surrogate gates
    for cid, solver_mode in (("Case-1A", "analytical"), ("Case-1A", "crank_nicolson"), ("Case-1C", "crank_nicolson")):
        r_ref = client.post(
            "/api/simulations/run",
            json={
                "case_id": cid,
                "execution_mode": "reference",
                "reference_solver": solver_mode,
                "nx": 101,
                "nt": 201,
                "wait_for_completion": True,
            },
        ).json()
        assert r_ref["status"] == "completed"
        m_ref = client.get(f"/api/simulations/{r_ref['simulation_id']}/metadata").json()
        assert m_ref["scientifically_validated"] is False
        assert m_ref["validation_assessment"]["overall_status"] == "reference_only"
        assert m_ref["validation_assessment"]["energy_conservation_compliance"]["status"] == "not_applicable"

    # Case-1B nullable delta_u_rel_diff_at_final & clean Case-0 green pass at validated resolution
    r0 = client.post(
        "/api/simulations/run",
        json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "nt": 201, "wait_for_completion": True},
    ).json()
    m0 = client.get(f"/api/simulations/{r0['simulation_id']}/metadata").json()
    assert m0["validation_assessment"]["overall_status"] == "pass"

    r1b = client.post(
        "/api/simulations/run",
        json={"case_id": "Case-1B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 51, "nt": 21, "wait_for_completion": True},
    ).json()
    c1b = client.post(f"/api/simulations/{r1b['simulation_id']}/compare", json={"reference_solver": "analytical"}).json()
    assert c1b["energy_comparison"]["delta_u_rel_diff_at_final"] is None


def test_11_exported_scientific_metadata_and_provenance(client: TestClient) -> None:
    """(10, 11) Complete scientific provenance, SHA-256, tolerances, & metric definitions on metadata & compare."""
    r = client.post(
        "/api/simulations/run",
        json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 21, "ny": 21, "nt": 11, "wait_for_completion": True},
    ).json()
    sid = r["simulation_id"]
    meta = client.get(f"/api/simulations/{sid}/metadata").json()
    assert meta["checkpoint_identity"]["checkpoint_sha256"].startswith("67861bf81e55")
    assert meta["allow_tf32"] is False
    assert set(METRIC_DEFINITIONS.keys()).issubset(set(meta["metric_definitions"].keys()))
    assert meta["numerical_tolerances"]["rel_l2_max"] == 0.03
    assert meta["numerical_tolerances"]["eps_e_max"] == 0.015

    cmp = client.post(f"/api/simulations/{sid}/compare", json={"reference_solver": "auto"}).json()
    prov = cmp["provenance"]
    assert prov["checkpoint_identity"]["checkpoint_sha256"].startswith("67861bf81e55")
    assert prov["reference_config"]["ref_solve_nt"] == 201
    assert prov["metric_definitions"] == meta["metric_definitions"]
    assert prov["numerical_tolerances"] == meta["numerical_tolerances"]
