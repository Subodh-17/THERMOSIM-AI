"""Adversarial regression tests for TASK 006 Package 2R (H-1, H-2, M-1..M-3, L-1)."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import threading
import time

from fastapi.testclient import TestClient
import numpy as np
import pytest

from thermosim.backend import BackendSettings, create_app
from thermosim.backend.validation import build_validation_assessment
from thermosim.physics import compute_error_metrics, get_canonical_case
from thermosim.reference import solve_reference


def _copy_canonical_outputs(tmp_path: Path, cases: tuple[str, ...]) -> Path:
    src_root = Path(__file__).resolve().parents[1] / "experiments" / "pinn" / "outputs"
    dst_root = tmp_path / "outputs"
    for cid in cases:
        shutil.copytree(src_root / cid, dst_root / cid)
    return dst_root


# ---------------------------------------------------------------------------
# H-1: Missing / Null / Corrupt / Unverified Canonical Evidence Must Not Pass
# ---------------------------------------------------------------------------


def test_h1_missing_deleted_corrupt_and_mismatched_evidence(tmp_path: Path) -> None:
    out_dir = _copy_canonical_outputs(tmp_path, ("Case-0", "Case-1A", "Case-1B", "Case-2A", "Case-2B"))

    # 1. Missing metrics.json on Case-2A -> insufficient_evidence + False everywhere
    (out_dir / "Case-2A" / "metrics.json").unlink()
    app = create_app(BackendSettings(outputs_dir=out_dir))
    with TestClient(app) as tc:
        cases = {c["case_id"]: c for c in tc.get("/api/simulations/cases").json()}
        c2a = cases["Case-2A"]
        assert c2a["checkpoint_available"] is True
        assert c2a["scientifically_validated"] is False
        assert c2a["validation_summary_status"] == "insufficient_evidence"

        d2a = tc.get("/api/simulations/cases/Case-2A").json()
        assert d2a["scientifically_validated"] is False
        va2a = d2a["validation_assessment"]
        assert va2a["overall_status"] == "insufficient_evidence"
        assert va2a["energy_conservation_compliance"]["status"] == "insufficient_evidence"
        assert va2a["energy_conservation_compliance"]["evidence_scope"] == "none"
        assert "0.000%" not in va2a["energy_conservation_compliance"]["summary"]

        # Running Case-2A without metrics.json stays insufficient_evidence even after /compare
        r_run = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2A", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 21, "ny": 21, "nt": 11, "wait_for_completion": True},
        ).json()
        assert r_run["scientifically_validated"] is False
        assert r_run["validation_status"] == "insufficient_evidence"
        cmp = tc.post(f"/api/simulations/{r_run['simulation_id']}/compare", json={"reference_solver": "analytical"}).json()
        assert cmp["job_scientifically_validated"] is False
        assert cmp["job_validation_status"] == "insufficient_evidence"

        # 2. Deleting metrics.json AFTER it was cached on Case-0 must invalidate cache immediately
        assert cases["Case-0"]["scientifically_validated"] is True
        (out_dir / "Case-0" / "metrics.json").unlink()
        cases_after_del = {c["case_id"]: c for c in tc.get("/api/simulations/cases").json()}
        assert cases_after_del["Case-0"]["scientifically_validated"] is False
        assert cases_after_del["Case-0"]["validation_summary_status"] == "insufficient_evidence"

        # 3. Missing eval_manifest.json on Case-1A -> insufficient_evidence
        (out_dir / "Case-1A" / "eval_manifest.json").unlink()
        d1a = tc.get("/api/simulations/cases/Case-1A").json()
        assert d1a["scientifically_validated"] is False
        assert d1a["validation_assessment"]["overall_status"] == "insufficient_evidence"

        # 4. Replaced/mismatched model.pt SHA-256 on Case-1B -> both catalog & runtime flag mismatch!
        (out_dir / "Case-1B" / "model.pt").write_bytes((out_dir / "Case-1B" / "model.pt").read_bytes() + b"\x00")
        cases_after_hash = {c["case_id"]: c for c in tc.get("/api/simulations/cases").json()}
        assert cases_after_hash["Case-1B"]["scientifically_validated"] is False
        assert cases_after_hash["Case-1B"]["validation_summary_status"] == "insufficient_evidence"

        # 5. Missing checkpoint on canonical PINN Case-2B -> insufficient_evidence, NOT reference_only
        (out_dir / "Case-2B" / "model.pt").unlink()
        cases_no_pt = {c["case_id"]: c for c in tc.get("/api/simulations/cases").json()}
        assert cases_no_pt["Case-2B"]["checkpoint_available"] is False
        assert cases_no_pt["Case-2B"]["scientifically_validated"] is False
        assert cases_no_pt["Case-2B"]["validation_summary_status"] == "insufficient_evidence"
        assert cases_no_pt["Case-2B"]["validation_summary_status"] != "reference_only"


def test_h1_corrupt_non_dict_null_bool_string_and_partial_metrics(tmp_path: Path) -> None:
    out_dir = _copy_canonical_outputs(tmp_path, ("Case-0", "Case-1B", "Case-2A"))
    # Corrupt manifest.json & non-dict metrics.json must NOT return HTTP 500
    (out_dir / "Case-2A" / "manifest.json").write_text("{corrupt", encoding="utf-8")
    (out_dir / "Case-0" / "metrics.json").write_text("[1, 2, 3]", encoding="utf-8")
    app = create_app(BackendSettings(outputs_dir=out_dir))
    with TestClient(app) as tc:
        r_list = tc.get("/api/simulations/cases")
        assert r_list.status_code == 200
        by_id = {c["case_id"]: c for c in r_list.json()}
        assert by_id["Case-2A"]["checkpoint_available"] is False
        assert by_id["Case-2A"]["scientifically_validated"] is False
        assert by_id["Case-0"]["scientifically_validated"] is False
        assert by_id["Case-0"]["validation_summary_status"] == "insufficient_evidence"

    # Direct schema & null/bool/string/unconverged tests on build_validation_assessment
    good_base = json.loads((Path(__file__).resolve().parents[1] / "experiments" / "pinn" / "outputs" / "Case-0" / "metrics.json").read_text(encoding="utf-8"))

    # Null relative_l2_delta_t -> insufficient_evidence
    m_null_l2 = dict(good_base, relative_l2_delta_t=None)
    a, ok = build_validation_assessment(
        case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=m_null_l2, live_ic_l_inf=0.001,
    )
    assert ok is False and a.overall_status == "insufficient_evidence"

    # Null energy_convergence.gated_value (even if max_energy_imbalance present) -> insufficient_evidence on preview grid
    m_null_ec = dict(good_base, energy_convergence={"nt_levels": [101, 201, 401], "converged": True, "gated_value": None})
    a, ok = build_validation_assessment(
        case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=51, ny=None, nt=21, temp_unit="dimensionless", canonical_metrics=m_null_ec, live_ic_l_inf=0.001, live_eps_e=0.001,
    )
    assert ok is False and a.overall_status == "insufficient_evidence"

    # energy_convergence.converged == False -> fail (even on validated grid)
    m_unconv = dict(good_base, energy_convergence={"nt_levels": [101, 201, 401], "converged": False, "gated_value": 0.0001})
    a, ok = build_validation_assessment(
        case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=m_unconv, live_ic_l_inf=0.001, live_eps_e=0.0001,
    )
    assert ok is False and a.overall_status == "fail" and a.energy_conservation_compliance.status == "fail"

    # String & bool values must be rejected (not coerced to float)
    m_str = dict(good_base, relative_l2_delta_t="0.0004")
    a, ok = build_validation_assessment(
        case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=m_str, live_ic_l_inf=0.001,
    )
    assert ok is False and a.overall_status == "insufficient_evidence"

    m_bool = dict(good_base, heldout_residuals={"pde": True, "bc": 1e-7})
    a, ok = build_validation_assessment(
        case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=m_bool, live_ic_l_inf=0.001,
    )
    assert ok is False and a.overall_status == "insufficient_evidence"

    # Case-1B partial boundary_flux_rmse (missing "right") -> insufficient_evidence
    m_1b = json.loads((Path(__file__).resolve().parents[1] / "experiments" / "pinn" / "outputs" / "Case-1B" / "metrics.json").read_text(encoding="utf-8"))
    m_1b_partial = dict(m_1b, boundary_flux_rmse={"left": 3.7})
    a, ok = build_validation_assessment(
        case_id="Case-1B", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=101, ny=None, nt=201, temp_unit="K", canonical_metrics=m_1b_partial, live_ic_l_inf=0.05,
    )
    assert ok is False and a.overall_status == "insufficient_evidence" and a.boundary_condition_compliance.status == "insufficient_evidence"

    # Missing OPTIONAL metrics on Case-0 still PASS cleanly
    m_opt_missing = dict(good_base)
    for opt in ("energy_imbalance_fixed_scale_max", "spatial_rmse_max", "boundary_flux_rmse"):
        m_opt_missing.pop(opt, None)
    a, ok = build_validation_assessment(
        case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=m_opt_missing, live_ic_l_inf=0.0005, live_eps_e=0.0002,
    )
    assert ok is True and a.overall_status == "pass"

    # Legitimate Case-1B adiabatic null delta_u preserved -> pass + True
    a1b, ok1b = build_validation_assessment(
        case_id="Case-1B", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=101, ny=None, nt=201, temp_unit="K", canonical_metrics=m_1b, live_ic_l_inf=0.05, live_eps_e=0.0001,
    )
    assert ok1b is True and a1b.overall_status == "pass"

    # Case-0 0.05 IC boundary check
    a0_ok, ok_low = build_validation_assessment(
        case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=good_base, live_ic_l_inf=0.04, live_eps_e=0.0002,
    )
    assert ok_low is True and a0_ok.overall_status == "pass"
    a0_bad, ok_high = build_validation_assessment(
        case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=good_base, live_ic_l_inf=0.06, live_eps_e=0.0002,
    )
    assert ok_high is False and a0_bad.overall_status == "fail" and "0.05" in a0_bad.initial_condition_compliance.summary

    # Off-grid high live energy must NOT emit misleading "<= threshold"
    a_off, ok_off = build_validation_assessment(
        case_id="Case-1B", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=21, ny=None, nt=11, temp_unit="K", canonical_metrics=m_1b, live_ic_l_inf=0.05, live_eps_e=0.02,
    )
    assert a_off.energy_conservation_compliance.status == "warning"
    assert "<=" not in a_off.energy_conservation_compliance.summary

    # Source hygiene check: zero 'or 0' fallbacks in validation.py
    val_src = (Path(__file__).resolve().parents[1] / "src" / "thermosim" / "backend" / "validation.py").read_text(encoding="utf-8")
    assert "or 0)" not in val_src and "or 0.0)" not in val_src


def test_b3_nan_live_field_fails_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app(BackendSettings())
    with TestClient(app) as tc:
        manager = app.state.manager
        orig_pred = manager._predict_on_grid

        def nan_pred(model, prob, x, y, t, target_device, parallel_backend):
            arr = orig_pred(model, prob, x, y, t, target_device, parallel_backend)
            arr[0, 0] = np.nan
            return arr

        monkeypatch.setattr(manager, "_predict_on_grid", nan_pred)
        r = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 21, "nt": 11, "wait_for_completion": True},
        ).json()
        assert r["status"] == "completed"
        assert r["scientifically_validated"] is False
        assert r["validation_status"] == "fail"


# ---------------------------------------------------------------------------
# H-2 & B4 & B5 & B6: Lifecycle Validation, Lock Discipline & /compare Write-Back
# ---------------------------------------------------------------------------


def test_h2_lifecycle_queued_running_cancelled_failed_and_compare_writeback() -> None:
    # 1. Slow worker to observe queued, running (before commit), queued cancel, late cancel, and error
    app = create_app(BackendSettings(max_workers=1, max_queued_jobs=4, job_timeout_s=5.0))
    gate = threading.Event()
    with TestClient(app) as tc:
        mgr = app.state.manager
        orig_solve = mgr._solve_reference_grid

        def slow_solve(prob, x, y, t, solver_choice):
            gate.wait(timeout=3.0)
            return orig_solve(prob, x, y, t, solver_choice)

        mgr._solve_reference_grid = slow_solve  # type: ignore[method-assign]
        try:
            # Submit Case-1A reference & a queued second job
            s1 = tc.post("/api/simulations/run", json={"case_id": "Case-1A", "execution_mode": "reference", "nx": 11, "nt": 5}).json()
            s2 = tc.post("/api/simulations/run", json={"case_id": "Case-1A", "execution_mode": "reference", "nx": 11, "nt": 5}).json()
            assert s1["scientifically_validated"] is False
            assert s1["validation_status"] == "pending"
            assert s2["scientifically_validated"] is False
            assert s2["validation_status"] == "pending"

            # Queued cancel s2 -> False / fail
            c2 = tc.post(f"/api/simulations/{s2['simulation_id']}/cancel").json()
            assert c2["status"] == "cancelled"
            assert c2["scientifically_validated"] is False
            assert c2["validation_status"] == "fail"

            # Cancel running s1 while blocked -> release gate -> cancelled / False / fail
            tc.post(f"/api/simulations/{s1['simulation_id']}/cancel")
            gate.set()
            for _ in range(40):
                st1 = tc.get(f"/api/simulations/{s1['simulation_id']}/status").json()
                if st1["status"] in ("cancelled", "completed", "failed"):
                    break
                time.sleep(0.05)
            assert st1["status"] == "cancelled"
            assert st1["scientifically_validated"] is False
            assert st1["validation_status"] == "fail"
        finally:
            gate.set()
            mgr._solve_reference_grid = orig_solve  # type: ignore[method-assign]

    # 2. Failed/timed-out job -> never scientifically_validated; settles to failed/cancelled + fail
    app_to = create_app(BackendSettings(job_timeout_s=0.0001))
    with TestClient(app_to) as tc_to:
        r_fail = tc_to.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 51, "ny": 51, "nt": 21, "wait_for_completion": True},
        ).json()
        assert r_fail["scientifically_validated"] is False
        for _ in range(100):
            if r_fail["status"] not in ("queued", "running"):
                break
            assert r_fail["validation_status"] == "pending"
            assert r_fail["scientifically_validated"] is False
            time.sleep(0.05)
            r_fail = tc_to.get(f"/api/simulations/{r_fail['simulation_id']}/status").json()
        assert r_fail["status"] in ("failed", "cancelled")
        assert r_fail["scientifically_validated"] is False
        assert r_fail["validation_status"] == "fail"

        # Deterministic worker failure -> status='failed' & validation_status='fail'
        def boom_solve(*args, **kwargs):
            raise TimeoutError("deterministic worker timeout")

        tc_to.app.state.manager._solve_reference_grid = boom_solve  # type: ignore[method-assign]
        r_err = tc_to.post(
            "/api/simulations/run",
            json={"case_id": "Case-1C", "execution_mode": "reference", "nx": 11, "nt": 5, "wait_for_completion": True},
        ).json()
        assert r_err["status"] == "failed"
        assert r_err["scientifically_validated"] is False
        assert r_err["validation_status"] == "fail"

    # 3. Async canonical PINN poll while running -> False/pending until completed -> True
    app_pinn = create_app(BackendSettings())
    with TestClient(app_pinn) as tc_p:
        # Submit async (no wait) Case-0 101x201 -> initially queued/running
        sub = tc_p.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "nt": 201, "wait_for_completion": False},
        ).json()
        assert sub["scientifically_validated"] is False
        assert sub["validation_status"] == "pending"
        sid = sub["simulation_id"]
        for _ in range(80):
            polled = tc_p.get(f"/api/simulations/{sid}/status").json()
            if polled["status"] == "completed":
                assert polled["scientifically_validated"] is True
                assert polled["validation_status"] == "pass"
                break
            assert polled["scientifically_validated"] is False
            assert polled["validation_status"] == "pending"
            time.sleep(0.05)

        # Coarse /compare on completed Case-2A MUST return warning in response WITHOUT corrupting stored job verdict
        r2a = tc_p.post(
            "/api/simulations/run",
            json={"case_id": "Case-2A", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 21, "ny": 21, "nt": 11, "wait_for_completion": True},
        ).json()
        sid2a = r2a["simulation_id"]
        pre_status = r2a["validation_status"]
        assert pre_status == "pass_with_limitations"
        cmp_coarse = tc_p.post(
            f"/api/simulations/{sid2a}/compare",
            json={"reference_solver": "crank_nicolson", "include_fields": False},
        ).json()
        assert cmp_coarse["reference_config"]["reference_kind"] == "coarse_on_grid_cn"
        assert cmp_coarse["validation_assessment"]["reference_comparison_quality"]["status"] == "warning"
        assert cmp_coarse["job_validation_status"] == pre_status  # Monotonic: coarse did not replace stored job status

        # Authoritative /compare failure sticks permanently across /status and /metadata
        mgr_p = app_pinn.state.manager
        with mgr_p._jobs_lock:
            mgr_p._jobs[sid2a].T_field = mgr_p._jobs[sid2a].T_field + 50.0  # Inject large finite error -> rel L2 > 2%
        cmp_fail = tc_p.post(
            f"/api/simulations/{sid2a}/compare",
            json={"reference_solver": "analytical", "include_fields": False},
        ).json()
        assert cmp_fail["validation_assessment"]["overall_status"] == "fail"
        assert cmp_fail["job_validation_status"] == "fail"
        assert cmp_fail["job_scientifically_validated"] is False
        st_after_fail = tc_p.get(f"/api/simulations/{sid2a}/status").json()
        meta_after_fail = tc_p.get(f"/api/simulations/{sid2a}/metadata").json()
        assert st_after_fail["validation_status"] == "fail" and st_after_fail["scientifically_validated"] is False
        assert meta_after_fail["scientifically_validated"] is False
        # Even restoring T_field and calling coarse /compare keeps sticky fail!
        with mgr_p._jobs_lock:
            mgr_p._jobs[sid2a].T_field = mgr_p._jobs[sid2a].T_field - 50.0
        cmp_coarse2 = tc_p.post(
            f"/api/simulations/{sid2a}/compare",
            json={"reference_solver": "crank_nicolson", "include_fields": False},
        ).json()
        assert cmp_coarse2["job_validation_status"] == "fail"
        assert cmp_coarse2["job_scientifically_validated"] is False


# ---------------------------------------------------------------------------
# M-1, M-2, M-3, L-1: Reference Quality, Coarse Reference Caveats & 201-Step Cache
# ---------------------------------------------------------------------------


def test_m1_m2_m3_reference_runs_and_coarse_cn_labeling() -> None:
    app = create_app(BackendSettings())
    with TestClient(app) as tc:
        # M-1 & M-3: Case-2B reference runs at coarse 5^3, 9^3, 21^3 and validated 101^3
        for n in (5, 9, 21):
            rr = tc.post(
                "/api/simulations/run",
                json={"case_id": "Case-2B", "execution_mode": "reference", "nx": n, "ny": n, "nt": n, "wait_for_completion": True},
            ).json()
            assert rr["scientifically_validated"] is False
            assert rr["validation_status"] == "reference_only"
            meta = tc.get(f"/api/simulations/{rr['simulation_id']}/metadata").json()
            assert meta["reference_quality_kind"] == "coarse_on_grid_cn"
            assert any("Coarse/on-grid Crank-Nicolson" in lim for lim in meta["validation_assessment"]["disclosed_limitations"])
            cmp = tc.post(f"/api/simulations/{rr['simulation_id']}/compare", json={"reference_solver": "auto"}).json()
            assert cmp["validation_assessment"]["overall_status"] == "reference_only"
            assert "did not complete" not in cmp["validation_assessment"]["model_validation"]["summary"]
            assert cmp["validation_assessment"]["reference_comparison_quality"]["status"] == "not_applicable"

        # Case-1C with explicit crank_nicolson even at nt=201 reports coarse_on_grid_cn (not analytical benchmark)
        r1c_cn = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-1C", "execution_mode": "reference", "reference_solver": "crank_nicolson", "nx": 51, "nt": 201, "wait_for_completion": True},
        ).json()
        m1c = tc.get(f"/api/simulations/{r1c_cn['simulation_id']}/metadata").json()
        assert m1c["reference_quality_kind"] == "coarse_on_grid_cn"
        assert any("Coarse/on-grid Crank-Nicolson" in lim for lim in m1c["validation_assessment"]["disclosed_limitations"])

        # Custom t_max < 200 on Case-1C-based setup or Case-2A on-grid CN also classifies as coarse_on_grid_cn
        r2a_cn = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2A", "execution_mode": "reference", "reference_solver": "crank_nicolson", "nx": 21, "ny": 21, "nt": 21, "wait_for_completion": True},
        ).json()
        assert tc.get(f"/api/simulations/{r2a_cn['simulation_id']}/metadata").json()["reference_quality_kind"] == "coarse_on_grid_cn"

        # Analytical Case-1A reference run on 11x5 grid does NOT trigger coarse CN caveat
        r1a_ana = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-1A", "execution_mode": "reference", "reference_solver": "analytical", "nx": 11, "nt": 5, "wait_for_completion": True},
        ).json()
        m1a_ana = tc.get(f"/api/simulations/{r1a_ana['simulation_id']}/metadata").json()
        assert m1a_ana["reference_quality_kind"] == "analytical_exact"
        assert not any("Coarse/on-grid" in lim for lim in m1a_ana["validation_assessment"]["disclosed_limitations"])


def test_l1_case2b_full_201_step_cache_accuracy_and_upsampling() -> None:
    app = create_app(BackendSettings())
    with TestClient(app) as tc:
        # 1. Exact 101^3 match to metrics.json rel L2 (<= 1e-12)
        m2b = json.loads((Path(__file__).resolve().parents[1] / "experiments" / "pinn" / "outputs" / "Case-2B" / "metrics.json").read_text(encoding="utf-8"))
        r101 = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "ny": 101, "nt": 101, "wait_for_completion": True},
        ).json()
        c101 = tc.post(f"/api/simulations/{r101['simulation_id']}/compare", json={"reference_solver": "auto", "include_fields": False}).json()
        assert c101["reference_config"]["reference_kind"] == "validated_benchmark_exact"
        assert abs(c101["metrics"]["relative_l2_delta_t"] - m2b["relative_l2_delta_t"]) < 1e-12

        # 2. Newly aligned nt=9 subgrid uses exact_aligned_subgrid (from full 201 steps) & nt=251 upsamples
        r9 = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 21, "ny": 21, "nt": 9, "wait_for_completion": True},
        ).json()
        c9 = tc.post(f"/api/simulations/{r9['simulation_id']}/compare", json={"reference_solver": "auto", "include_fields": False}).json()
        assert c9["reference_config"]["interpolation_method"] == "exact_aligned_subgrid"

        r_up = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 11, "ny": 11, "nt": 251, "wait_for_completion": True},
        ).json()
        c_up = tc.post(f"/api/simulations/{r_up['simulation_id']}/compare", json={"reference_solver": "auto", "include_fields": False}).json()
        assert "exact_time_" in c_up["reference_config"]["interpolation_method"]
        assert c_up["reference_config"]["reference_kind"] == "non_authoritative_high_nt_cn"
        assert c_up["validation_assessment"]["reference_comparison_quality"]["status"] == "warning"

        # 3. 31^3 interpolated ref vs independent 301^3 CN ground truth <= 0.025% rel L2
        r31 = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 31, "ny": 31, "nt": 31, "wait_for_completion": True},
        ).json()
        c31 = tc.post(
            f"/api/simulations/{r31['simulation_id']}/compare",
            json={"reference_solver": "auto", "include_fields": True},
        ).json()
        T_interp = np.asarray(c31["reference_temperature_field"], dtype=np.float64)
        prob = get_canonical_case("Case-2B")
        sc = prob.compute_scaling()
        sol_301 = solve_reference(prob, nx=301, ny=301, nt=301)
        truth_31 = sol_301.T[::10, ::10, ::10]
        ref_interp_err = compute_error_metrics(T_interp, truth_31, t_base=sc.T_base)
        assert ref_interp_err.relative_l2_delta_t <= 0.00025
