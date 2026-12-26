"""Deterministic adversarial regression tests for TASK 006 Package 2S (F-M1..F-M5, F-L1..F-L4)."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import shutil
import threading

from fastapi.testclient import TestClient
import numpy as np
import pytest

from thermosim.backend import BackendSettings, create_app
from thermosim.backend.validation import AUTHORITATIVE_REFERENCE_KINDS, build_validation_assessment
from thermosim.physics import compute_error_metrics, get_canonical_case
from thermosim.reference import solve_reference


def _copy_canonical_outputs(tmp_path: Path, cases: tuple[str, ...]) -> Path:
    src_root = Path(__file__).resolve().parents[1] / "experiments" / "pinn" / "outputs"
    dst_root = tmp_path / "outputs"
    for cid in cases:
        shutil.copytree(src_root / cid, dst_root / cid)
    return dst_root


# ---------------------------------------------------------------------------
# F-M1: Preserve Coarse Reference Caveats Across Comparisons
# ---------------------------------------------------------------------------


def test_fm1_coarse_reference_caveats_preserved_across_multiple_comparisons() -> None:
    app = create_app(BackendSettings())
    with TestClient(app) as tc:
        for n in (21, 9):
            r = tc.post(
                "/api/simulations/run",
                json={"case_id": "Case-2B", "execution_mode": "reference", "nx": n, "ny": n, "nt": n, "wait_for_completion": True},
            ).json()
            sid = r["simulation_id"]
            assert r["status"] == "completed"
            assert r["scientifically_validated"] is False
            assert r["validation_status"] == "reference_only"
            assert "Coarse Grid" in r["validation_label"]

            m0 = tc.get(f"/api/simulations/{sid}/metadata").json()
            assert m0["reference_quality_kind"] == "coarse_on_grid_cn"
            assert "Coarse Grid" in m0["validation_assessment"]["overall_label"]
            assert any("Coarse/on-grid Crank-Nicolson" in lim for lim in m0["validation_assessment"]["disclosed_limitations"])

            # Run multiple comparisons (auto validated subgrid/interpolated, then crank_nicolson)
            for solver in ("auto", "crank_nicolson"):
                cmp = tc.post(
                    f"/api/simulations/{sid}/compare",
                    json={"reference_solver": solver, "expected_simulation_id": sid, "include_fields": False},
                ).json()
                assert cmp["job_scientifically_validated"] is False
                assert cmp["job_validation_status"] == "reference_only"
                assert "Coarse Grid" in cmp["job_validation_label"]
                assert any("Coarse/on-grid Crank-Nicolson" in lim for lim in cmp["validation_assessment"]["disclosed_limitations"])
                expected_cmp_kind = "validated_benchmark_subgrid" if n == 21 else "validated_benchmark_interpolated"
                assert cmp["provenance"]["reference_quality_kind"] == expected_cmp_kind
                assert cmp["validation_assessment"]["reference_comparison_quality"]["status"] == "not_applicable"
                assert cmp["job_validation_assessment"] is not None
                assert "Coarse Grid" in cmp["job_validation_assessment"]["overall_label"]

                m_after = tc.get(f"/api/simulations/{sid}/metadata").json()
                assert m_after["scientifically_validated"] is False
                assert m_after["reference_quality_kind"] == "coarse_on_grid_cn"
                assert "Coarse Grid" in m_after["validation_assessment"]["overall_label"]
                assert any("Coarse/on-grid Crank-Nicolson" in lim for lim in m_after["validation_assessment"]["disclosed_limitations"])

        # F-L1: Case-0 clean pass preserves stored clean pass after coarse CN comparison
        r0 = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "nt": 201, "wait_for_completion": True},
        ).json()
        sid0 = r0["simulation_id"]
        assert r0["validation_status"] == "pass"
        cmp0_cn = tc.post(f"/api/simulations/{sid0}/compare", json={"reference_solver": "crank_nicolson"}).json()
        assert cmp0_cn["validation_assessment"]["reference_comparison_quality"]["status"] == "warning"
        assert cmp0_cn["job_validation_status"] == "pass"
        assert cmp0_cn["job_scientifically_validated"] is True
        assert cmp0_cn["job_validation_assessment"]["overall_status"] == "pass"


# ---------------------------------------------------------------------------
# F-M2 & F-L2: Content-Addressed Cache Invalidation + Concurrency Safety
# ---------------------------------------------------------------------------


def test_fm2_fl2_content_addressed_cache_and_checkpoint_invalidation(tmp_path: Path) -> None:
    out_dir = _copy_canonical_outputs(tmp_path, ("Case-0", "Case-1B"))
    app = create_app(BackendSettings(outputs_dir=out_dir))
    mpath = out_dir / "Case-0" / "metrics.json"
    epath = out_dir / "Case-0" / "eval_manifest.json"
    ptpath = out_dir / "Case-0" / "model.pt"

    with TestClient(app) as tc:
        # Warm evidence cache & model checkpoint cache
        c0_warm = next(c for c in tc.get("/api/simulations/cases").json() if c["case_id"] == "Case-0")
        assert c0_warm["scientifically_validated"] is True and c0_warm["validation_summary_status"] == "pass"
        r_warm = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "nt": 201, "wait_for_completion": True},
        ).json()
        assert r_warm["status"] == "completed" and r_warm["validation_status"] == "pass"

        orig_metrics_bytes = mpath.read_bytes()
        orig_stat = mpath.stat()

        # 1. Same-size replacement with identical preserved mtime_ns/atime_ns
        orig_text = orig_metrics_bytes.decode("utf-8")
        obj = json.loads(orig_text)
        obj["heldout_residuals"]["pde"] = 1.0  # fails < 0.01 gate
        bad_raw = json.dumps(obj, indent=2).encode("utf-8")
        if len(bad_raw) < len(orig_metrics_bytes):
            bad_raw = bad_raw + b" " * (len(orig_metrics_bytes) - len(bad_raw))
        elif len(bad_raw) > len(orig_metrics_bytes):
            bad_compact = json.dumps(obj, separators=(",", ":")).encode("utf-8")
            assert len(bad_compact) <= len(orig_metrics_bytes)
            bad_raw = bad_compact + b" " * (len(orig_metrics_bytes) - len(bad_compact))
        assert len(bad_raw) == len(orig_metrics_bytes)
        mpath.write_bytes(bad_raw)
        os.utime(mpath, ns=(orig_stat.st_atime_ns, orig_stat.st_mtime_ns))

        c0_same_size = next(c for c in tc.get("/api/simulations/cases").json() if c["case_id"] == "Case-0")
        assert c0_same_size["validation_summary_status"] == "fail"
        assert c0_same_size["scientifically_validated"] is False

        # 2. Different-size replacement back to valid with identical preserved mtime_ns
        good_compact = json.dumps(json.loads(orig_text), separators=(",", ":")).encode("utf-8")
        assert len(good_compact) != len(orig_metrics_bytes)
        mpath.write_bytes(good_compact)
        os.utime(mpath, ns=(orig_stat.st_atime_ns, orig_stat.st_mtime_ns))

        c0_diff_size = next(c for c in tc.get("/api/simulations/cases").json() if c["case_id"] == "Case-0")
        assert c0_diff_size["validation_summary_status"] == "pass"
        assert c0_diff_size["scientifically_validated"] is True

        # 3. Deletion -> insufficient_evidence, recreation -> pass, valid->corrupt->valid
        mpath.unlink()
        assert next(c for c in tc.get("/api/simulations/cases").json() if c["case_id"] == "Case-0")["validation_summary_status"] == "insufficient_evidence"
        mpath.write_bytes(orig_metrics_bytes)
        assert next(c for c in tc.get("/api/simulations/cases").json() if c["case_id"] == "Case-0")["validation_summary_status"] == "pass"

        mpath.write_text("{corrupt", encoding="utf-8")
        assert next(c for c in tc.get("/api/simulations/cases").json() if c["case_id"] == "Case-0")["validation_summary_status"] == "insufficient_evidence"
        mpath.write_bytes(orig_metrics_bytes)
        assert next(c for c in tc.get("/api/simulations/cases").json() if c["case_id"] == "Case-0")["validation_summary_status"] == "pass"

        # 4. Checkpoint (model.pt) replacement with preserved timestamps (F-L2 + F-M2)
        import hashlib
        import torch

        ckpt_stat = ptpath.stat()
        orig_pt = ptpath.read_bytes()
        orig_eval = epath.read_bytes()
        # Mutate one float in state_dict in a fresh valid torch file & re-sign eval_manifest with preserved mtime
        loaded_sd = torch.load(ptpath, map_location="cpu", weights_only=True)
        sd = loaded_sd["model_state_dict"] if isinstance(loaded_sd, dict) and "model_state_dict" in loaded_sd else loaded_sd
        first_k = next(iter(sd.keys()))
        sd[first_k] = sd[first_k] + 5.0
        torch.save(loaded_sd, ptpath)
        os.utime(ptpath, ns=(ckpt_stat.st_atime_ns, ckpt_stat.st_mtime_ns))

        # Before eval_manifest update -> hash mismatch caught immediately!
        assert next(c for c in tc.get("/api/simulations/cases").json() if c["case_id"] == "Case-0")["validation_summary_status"] == "insufficient_evidence"

        # Now update eval_manifest to match tampered checkpoint with preserved mtime -> CheckpointCache reloads perturbed weights
        new_sha = hashlib.sha256(ptpath.read_bytes()).hexdigest()
        ev_obj = json.loads(orig_eval.decode("utf-8"))
        ev_stat = epath.stat()
        ev_obj["checkpoint_sha256"] = new_sha
        epath.write_text(json.dumps(ev_obj), encoding="utf-8")
        os.utime(epath, ns=(ev_stat.st_atime_ns, ev_stat.st_mtime_ns))

        res_orig = tc.get(f"/api/simulations/{r_warm['simulation_id']}/results").json()
        r_mut = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "nt": 201, "wait_for_completion": True},
        ).json()
        res_mut = tc.get(f"/api/simulations/{r_mut['simulation_id']}/results").json()
        diff_max = float(np.max(np.abs(np.asarray(res_mut["temperature_field"]["data"]) - np.asarray(res_orig["temperature_field"]["data"]))))
        assert diff_max > 0.1, "CheckpointCache served stale weights after preserved-timestamp model.pt replacement"

        # Restore original Case-0 files before concurrent read/write test
        ptpath.write_bytes(orig_pt)
        epath.write_bytes(orig_eval)
        mpath.write_bytes(orig_metrics_bytes)

        # 5. Concurrent cache invalidation & assessment (zero crashes / partial dicts)
        stop_flag = threading.Event()
        errors: list[Exception] = []
        observed: list[str] = []

        def reader() -> None:
            try:
                while not stop_flag.is_set():
                    d = app.state.manager.get_case("Case-0")
                    if d.validation_assessment is not None:
                        observed.append(d.validation_assessment.overall_status)
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        def writer() -> None:
            try:
                for i in range(25):
                    mpath.write_bytes(bad_raw if i % 2 == 0 else orig_metrics_bytes)
                    os.utime(mpath, ns=(orig_stat.st_atime_ns, orig_stat.st_mtime_ns))
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=reader) for _ in range(4)] + [threading.Thread(target=writer)]
        for th in threads:
            th.start()
        threads[-1].join(timeout=10.0)
        stop_flag.set()
        for th in threads[:-1]:
            th.join(timeout=10.0)
        assert not errors
        assert set(observed).issubset({"pass", "fail", "insufficient_evidence"})


# ---------------------------------------------------------------------------
# F-M3: 401-Step Temporal Refinement Evidence Enforcement
# ---------------------------------------------------------------------------


def test_fm3_401_step_refinement_enforcement() -> None:
    good_c0 = json.loads((Path(__file__).resolve().parents[1] / "experiments" / "pinn" / "outputs" / "Case-0" / "metrics.json").read_text(encoding="utf-8"))

    # Valid multi-level refinement ending in 401 -> pass
    for levels in ([201, 401], [101, 201, 401]):
        m_ok = dict(good_c0, energy_convergence={"nt_levels": levels, "max_imbalance": [0.00016] * len(levels), "converged": True, "gated_value": 0.00016})
        a, ok = build_validation_assessment(
            case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
            nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=m_ok, live_ic_l_inf=0.001, live_eps_e=0.0002,
        )
        assert ok is True and a.overall_status == "pass"

    # Sub-401 / single-level / malformed nt_levels / NaN max_imbalance / missing ec (even at validated grid!) -> insufficient_evidence
    invalid_ecs = [
        {"nt_levels": [101], "converged": True, "gated_value": 0.0001},
        {"nt_levels": [101, 201], "converged": True, "gated_value": 0.0001},
        {"nt_levels": [401], "converged": True, "gated_value": 0.0001},
        {"nt_levels": [], "converged": True, "gated_value": 0.0001},
        {"nt_levels": [401, 201], "converged": True, "gated_value": 0.0001},
        {"nt_levels": [201, True], "converged": True, "gated_value": 0.0001},
        {"nt_levels": [201, "401"], "converged": True, "gated_value": 0.0001},
        {"nt_levels": [201, 401], "max_imbalance": [0.0001, float("nan")], "converged": True, "gated_value": 0.0001},
        {"nt_levels": [201, 401], "max_imbalance": [0.0001], "converged": True, "gated_value": 0.0001},
        None,
    ]
    for ec_bad in invalid_ecs:
        m_bad = dict(good_c0)
        if ec_bad is None:
            m_bad.pop("energy_convergence", None)
        else:
            m_bad["energy_convergence"] = ec_bad
        a, ok = build_validation_assessment(
            case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
            nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=m_bad, live_ic_l_inf=0.001, live_eps_e=0.0002,
        )
        assert ok is False, f"Expected failure for invalid energy_convergence={ec_bad}"
        assert a.overall_status == "insufficient_evidence"
        assert a.energy_conservation_compliance.status == "insufficient_evidence"


# ---------------------------------------------------------------------------
# F-M4: Case-2B High-Nt (nt > 201) Reference & Wall-Step Discontinuity Integrity
# ---------------------------------------------------------------------------


def test_fm4_case2b_high_nt_wall_step_discontinuity_and_non_authoritative() -> None:
    assert "validated_benchmark_upsampled" not in AUTHORITATIVE_REFERENCE_KINDS
    assert "non_authoritative_high_nt_cn" not in AUTHORITATIVE_REFERENCE_KINDS

    prob = get_canonical_case("Case-2B")
    sc = prob.compute_scaling()
    app = create_app(BackendSettings())
    with TestClient(app) as tc:
        ic_left_mid = float(prob.eval_ic(np.array([0.0]), np.array([0.5 * float(prob.Ly)]))[0])
        # 1. nt=201 (dt=5.0s exact time): t=0 left wall matches IC (~300.034K), t[1]=5.0s jumps to 350K
        r201 = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 21, "ny": 21, "nt": 201, "wait_for_completion": True},
        ).json()
        c201 = tc.post(f"/api/simulations/{r201['simulation_id']}/compare", json={"reference_solver": "auto", "include_fields": True}).json()
        assert c201["reference_config"]["reference_kind"] == "validated_benchmark_subgrid"
        ref201 = np.asarray(c201["reference_temperature_field"], dtype=np.float64)
        assert abs(ref201[0, 0, 10] - ic_left_mid) < 1e-9
        assert abs(ref201[1, 0, 10] - 350.0) < 1e-6

        # 2. nt=401 (dt=2.5s): BEFORE fix linear interp yielded 325.0K at t[1]=2.5s (25K error!)
        r401 = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 21, "ny": 21, "nt": 401, "wait_for_completion": True},
        ).json()
        res401_before = np.asarray(tc.get(f"/api/simulations/{r401['simulation_id']}/results").json()["temperature_field"]["data"], dtype=np.float64)
        meta401_before = tc.get(f"/api/simulations/{r401['simulation_id']}/metadata").json()

        c401 = tc.post(f"/api/simulations/{r401['simulation_id']}/compare", json={"reference_solver": "auto", "include_fields": True}).json()
        res401_after = np.asarray(tc.get(f"/api/simulations/{r401['simulation_id']}/results").json()["temperature_field"]["data"], dtype=np.float64)
        meta401_after = tc.get(f"/api/simulations/{r401['simulation_id']}/metadata").json()

        # PINN output unmodified bit-for-bit & stored job verdict not overwritten
        assert np.array_equal(res401_before, res401_after)
        assert meta401_after["validation_assessment"] == meta401_before["validation_assessment"]

        assert c401["reference_config"]["reference_kind"] == "non_authoritative_high_nt_cn"
        assert c401["validation_assessment"]["reference_comparison_quality"]["status"] == "warning"
        assert "Non-Authoritative" in c401["validation_assessment"]["reference_comparison_quality"]["label"]
        assert any("25 K" in lim for lim in c401["limitations"])

        ref401 = np.asarray(c401["reference_temperature_field"], dtype=np.float64)
        sol401_ind = solve_reference(prob, nx=101, ny=101, nt=401)
        truth401_sub = sol401_ind.T[:, ::5, ::5]
        # Immediately before (t=0), at first step (t=2.5s), and after (t=5.0s) match exact step without 25K smear
        assert abs(ref401[0, 0, 10] - ic_left_mid) < 1e-9
        assert abs(ref401[1, 0, 10] - 350.0) < 1e-6  # Was ~325.0 K in buggy upsampler!
        assert abs(ref401[2, 0, 10] - 350.0) < 1e-6
        assert float(np.max(np.abs(ref401 - truth401_sub))) < 1e-9
        # L-4: Independent nt=1201 CN temporal convergence check (step1 <= 0.5 K, decays <= 0.05 K for t >= 50s)
        sol1201_ind = solve_reference(prob, nx=101, ny=101, nt=1201)
        diff_401_vs_1201 = np.abs(ref401 - sol1201_ind.T[::3, ::5, ::5])
        assert float(np.max(diff_401_vs_1201[1])) < 0.50
        assert float(np.max(diff_401_vs_1201[int(np.searchsorted(sol401_ind.t, 50.0)) :])) < 0.05
        pinn_vs_ind = compute_error_metrics(res401_before, truth401_sub, t_base=sc.T_base)
        assert abs(c401["metrics"]["relative_l2_delta_t"] - pinn_vs_ind.relative_l2_delta_t) < 1e-12

        # 3. Non-integer alignment odd nt=303 (dt = 1000/302 ~= 3.311s) -> exact high-nt CN, non-authoritative, 0K wall-step smear
        r303 = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 11, "ny": 11, "nt": 303, "wait_for_completion": True},
        ).json()
        c303 = tc.post(f"/api/simulations/{r303['simulation_id']}/compare", json={"reference_solver": "auto", "include_fields": True}).json()
        assert c303["reference_config"]["reference_kind"] == "non_authoritative_high_nt_cn"
        ref303 = np.asarray(c303["reference_temperature_field"], dtype=np.float64)
        assert abs(ref303[0, 0, 5] - ic_left_mid) < 1e-9
        assert abs(ref303[1, 0, 5] - 350.0) < 1e-6

        # 4. Non-integer coarse nt=151 (dt=6.67s > 5.0s) -> interpolated strictly after wall step
        r151 = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 11, "ny": 11, "nt": 151, "wait_for_completion": True},
        ).json()
        c151 = tc.post(f"/api/simulations/{r151['simulation_id']}/compare", json={"reference_solver": "auto", "include_fields": True}).json()
        assert c151["reference_config"]["reference_kind"] == "validated_benchmark_interpolated"
        ref151 = np.asarray(c151["reference_temperature_field"], dtype=np.float64)
        assert abs(ref151[0, 0, 5] - ic_left_mid) < 1e-9 and abs(ref151[1, 0, 5] - 350.0) < 1e-6


# ---------------------------------------------------------------------------
# F-M5: Required Delta-U Baseline Integrity vs Case-1B Legitimate Null
# ---------------------------------------------------------------------------


def test_fm5_required_delta_u_baseline_integrity(tmp_path: Path) -> None:
    out_dir = _copy_canonical_outputs(tmp_path, ("Case-0", "Case-1A", "Case-1B", "Case-2A", "Case-2B"))

    # Deleting delta_u_vs_ref_max_rel on Case-0/1A/2A/2B MUST yield insufficient_evidence (never drop caveats!)
    for cid in ("Case-0", "Case-1A", "Case-2A", "Case-2B"):
        mpath = out_dir / cid / "metrics.json"
        m = json.loads(mpath.read_text(encoding="utf-8"))
        m.pop("delta_u_vs_ref_max_rel", None)
        mpath.write_text(json.dumps(m), encoding="utf-8")

    app = create_app(BackendSettings(outputs_dir=out_dir))
    with TestClient(app) as tc:
        cases = {c["case_id"]: c for c in tc.get("/api/simulations/cases").json()}
        for cid in ("Case-0", "Case-1A", "Case-2A", "Case-2B"):
            assert cases[cid]["scientifically_validated"] is False
            assert cases[cid]["validation_summary_status"] == "insufficient_evidence"
        # Case-1B legitimate null Delta-U stays pass!
        assert cases["Case-1B"]["scientifically_validated"] is True
        assert cases["Case-1B"]["validation_summary_status"] == "pass"

        # Comparison on Case-2B without delta_u_vs_ref_max_rel must stay insufficient_evidence
        r2b = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 21, "ny": 21, "nt": 11, "wait_for_completion": True},
        ).json()
        assert r2b["validation_status"] == "insufficient_evidence" and r2b["scientifically_validated"] is False
        cmp2b = tc.post(f"/api/simulations/{r2b['simulation_id']}/compare", json={"reference_solver": "auto"}).json()
        assert cmp2b["job_validation_status"] == "insufficient_evidence" and cmp2b["job_scientifically_validated"] is False

    # Direct checks: null, NaN, Inf, bool, string on Case-1A & Case-1B
    base_1a = json.loads((Path(__file__).resolve().parents[1] / "experiments" / "pinn" / "outputs" / "Case-1A" / "metrics.json").read_text(encoding="utf-8"))
    for bad_val in (None, float("nan"), float("inf"), True, "0.059"):
        m_bad = dict(base_1a, delta_u_vs_ref_max_rel=bad_val)
        a, ok = build_validation_assessment(
            case_id="Case-1A", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
            nx=101, ny=None, nt=201, temp_unit="K", canonical_metrics=m_bad, live_ic_l_inf=0.02, live_eps_e=0.0025,
        )
        assert ok is False and a.overall_status == "insufficient_evidence"

    base_1b = json.loads((Path(__file__).resolve().parents[1] / "experiments" / "pinn" / "outputs" / "Case-1B" / "metrics.json").read_text(encoding="utf-8"))
    for bad_1b in (float("nan"), True, "null"):
        m1b_bad = dict(base_1b, delta_u_vs_ref_max_rel=bad_1b)
        a1b, ok1b = build_validation_assessment(
            case_id="Case-1B", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
            nx=101, ny=None, nt=201, temp_unit="K", canonical_metrics=m1b_bad, live_ic_l_inf=0.09, live_eps_e=0.0001,
        )
        assert ok1b is False and a1b.overall_status == "insufficient_evidence"


# ---------------------------------------------------------------------------
# F-L3, F-L4, Request Identity Binding & Compare Concurrency Barrier
# ---------------------------------------------------------------------------


def test_fl3_fl4_identity_mismatch_and_compare_concurrency() -> None:
    # F-L3: RMSE vs L_inf threshold. Case-1A has the same 2 K time-zero limit as the other cases (ADR-038).
    m_1a = json.loads((Path(__file__).resolve().parents[1] / "experiments" / "pinn" / "outputs" / "Case-1A" / "metrics.json").read_text(encoding="utf-8"))
    for ic_error, passes in ((0.02, True), (8.47, False)):
        a1a, ok_1a = build_validation_assessment(
            case_id="Case-1A", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
            nx=101, ny=None, nt=201, temp_unit="K", canonical_metrics=m_1a, live_ic_l_inf=ic_error, live_eps_e=0.0025,
        )
        assert ok_1a is passes and (a1a.initial_condition_compliance.status == "pass") is passes

    m_0 = json.loads((Path(__file__).resolve().parents[1] / "experiments" / "pinn" / "outputs" / "Case-0" / "metrics.json").read_text(encoding="utf-8"))
    a0_rmse, _ = build_validation_assessment(
        case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="not_started",
        nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=m_0,
    )
    assert "Hist RMSE Available" in a0_rmse.initial_condition_compliance.label
    assert a0_rmse.initial_condition_compliance.threshold is None

    # F-L4, expected_simulation_id mismatch (409), and concurrent compare barrier
    app = create_app(BackendSettings())
    with TestClient(app) as tc:
        r1 = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 21, "ny": 21, "nt": 11, "wait_for_completion": True},
        ).json()
        r2 = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 31, "ny": 31, "nt": 21, "wait_for_completion": True},
        ).json()
        sid1, sid2 = r1["simulation_id"], r2["simulation_id"]

        # Mismatched expected_simulation_id rejected 409
        bad = tc.post(
            f"/api/simulations/{sid1}/compare",
            json={"reference_solver": "auto", "expected_simulation_id": sid2},
        )
        assert bad.status_code == 409

        # Concurrent compare barrier + shared read-only Case-2B cache identity
        res_out: list[dict] = []
        entered = threading.Event()
        release = threading.Event()
        mgr = app.state.manager
        orig_solve_cache = mgr._resolve_validated_case2b_reference

        def gated_ref(job, prob, x, y, t):
            entered.set()
            release.wait(timeout=3.0)
            return orig_solve_cache(job, prob, x, y, t)

        mgr._resolve_validated_case2b_reference = gated_ref  # type: ignore[method-assign]
        t_cmp = threading.Thread(
            target=lambda: res_out.append(tc.post(f"/api/simulations/{sid1}/compare", json={"reference_solver": "auto"}).json())
        )
        t_cmp.start()
        assert entered.wait(timeout=3.0)
        # Status / metadata stay clean while compare blocked in flight
        st_mid = tc.get(f"/api/simulations/{sid1}/status").json()
        assert st_mid["status"] == "completed" and st_mid["validation_status"] == "pass_with_limitations"
        release.set()
        t_cmp.join(timeout=10.0)
        mgr._resolve_validated_case2b_reference = orig_solve_cache  # type: ignore[method-assign]
        assert len(res_out) == 1 and res_out[0]["simulation_id"] == sid1

        tc.post(f"/api/simulations/{sid2}/compare", json={"reference_solver": "auto"}).json()
        assert mgr._validated_2b_ref_cache is not None
        assert mgr._validated_2b_ref_cache[3].flags.writeable is False
