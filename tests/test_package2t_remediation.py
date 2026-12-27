"""Regression and adversarial tests for TASK 006 Package 2T (N-M1 TOCTOU, N-M2 refinement)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import threading

from fastapi.testclient import TestClient
import numpy as np
import pytest
import torch

from thermosim.backend import BackendSettings, CheckpointCache, create_app
from thermosim.backend import core as backend_core
from thermosim.backend.validation import build_validation_assessment


def _copy_outputs(tmp_path: Path, cases: tuple[str, ...]) -> Path:
    src_root = Path(__file__).resolve().parents[1] / "experiments" / "pinn" / "outputs"
    dst_root = tmp_path / "outputs"
    for cid in cases:
        shutil.copytree(src_root / cid, dst_root / cid)
    return dst_root


# ---------------------------------------------------------------------------
# N-M1: CheckpointCache Single Immutable Snapshot & TOCTOU Prevention
# ---------------------------------------------------------------------------


def test_nm1_checkpoint_cache_single_snapshot_and_toctou(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Core module must deserialize exclusively from bytes, never via path-reopening load_pinn_checkpoint
    assert not hasattr(backend_core, "load_pinn_checkpoint")
    core_src = Path(backend_core.__file__).read_text(encoding="utf-8")
    assert "load_pinn_checkpoint" not in core_src

    out_dir = _copy_outputs(tmp_path, ("Case-0", "Case-1B", "Case-2B"))
    pt_path = out_dir / "Case-0" / "model.pt"
    eval_path = out_dir / "Case-0" / "eval_manifest.json"
    canon_pt_bytes = pt_path.read_bytes()
    canon_sha = hashlib.sha256(canon_pt_bytes).hexdigest()

    # Build a distinct valid Case-0 weights payload (perturbed first tensor)
    perturbed_path = tmp_path / "perturbed_model.pt"
    sd_raw = torch.load(pt_path, map_location="cpu", weights_only=True)
    sd = sd_raw["model_state_dict"] if isinstance(sd_raw, dict) and "model_state_dict" in sd_raw else sd_raw
    first_k = next(iter(sd.keys()))
    sd[first_k] = sd[first_k] + 3.5
    torch.save(sd_raw, perturbed_path)
    perturbed_bytes = perturbed_path.read_bytes()
    perturbed_sha = hashlib.sha256(perturbed_bytes).hexdigest()
    assert perturbed_sha != canon_sha

    # 1. Baseline canonical Case-0 field from an untampered cache
    app_ref = create_app(BackendSettings(outputs_dir=out_dir))
    with TestClient(app_ref) as tc_ref:
        r_ref = tc_ref.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "nt": 201, "wait_for_completion": True},
        ).json()
        T_canon = np.asarray(tc_ref.get(f"/api/simulations/{r_ref['simulation_id']}/results").json()["temperature_field"]["data"])

    # 2. Deterministic A->B->A swap-during-load TOCTOU simulation + single-read verification
    app_toctou = create_app(BackendSettings(outputs_dir=out_dir))
    pt_read_count = {"n": 0}
    orig_read_bytes = Path.read_bytes

    def counting_read_bytes(self_path: Path) -> bytes:
        if self_path == pt_path:
            pt_read_count["n"] += 1
        return orig_read_bytes(self_path)

    with TestClient(app_toctou) as tc:
        cache = app_toctou.state.manager.runtime.cache
        orig_load_snapshot = cache._load_snapshot

        def swap_during_load(pt_b: bytes, man_b: bytes, *, problem, source_label: str):
            # External writer overwrites model.pt with perturbed weights during deserialization, then restores canonical bytes
            pt_path.write_bytes(perturbed_bytes)
            try:
                return orig_load_snapshot(pt_b, man_b, problem=problem, source_label=source_label)
            finally:
                pt_path.write_bytes(canon_pt_bytes)

        monkeypatch.setattr(Path, "read_bytes", counting_read_bytes)
        monkeypatch.setattr(cache, "_load_snapshot", swap_during_load)

        r1 = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "nt": 201, "wait_for_completion": True},
        ).json()
        assert r1["status"] == "completed" and r1["scientifically_validated"] is True and r1["validation_status"] == "pass"
        assert pt_read_count["n"] == 1  # single read during initial load!
        T_r1 = np.asarray(tc.get(f"/api/simulations/{r1['simulation_id']}/results").json()["temperature_field"]["data"])
        meta1 = tc.get(f"/api/simulations/{r1['simulation_id']}/metadata").json()
        assert meta1["checkpoint_identity"]["checkpoint_sha256"] == canon_sha
        assert float(np.max(np.abs(T_r1 - T_canon))) == 0.0  # Immune to A->B->A disk swap during load

        # Subsequent run with clean disk still executes exact canonical weights
        r2 = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "nt": 201, "wait_for_completion": True},
        ).json()
        T_r2 = np.asarray(tc.get(f"/api/simulations/{r2['simulation_id']}/results").json()["temperature_field"]["data"])
        assert float(np.max(np.abs(T_r2 - T_canon))) == 0.0

    monkeypatch.undo()

    # 3. Fail-closed on corrupt bytes, deletion -> restoration, replacement, and concurrent stress
    c_direct = CheckpointCache(out_dir)
    pt_path.write_bytes(b"corrupt-checkpoint-bytes")
    with pytest.raises(Exception):
        c_direct.get("Case-0", "cpu")
    assert "Case-0" not in c_direct._cpu_entries
    assert ("Case-0", "cpu") not in c_direct._device_entries

    # Restore valid canonical, load, then delete -> fails closed & evicts
    pt_path.write_bytes(canon_pt_bytes)
    loaded_ok = c_direct.get("Case-0", "cpu")
    assert loaded_ok.checkpoint_sha256 == canon_sha
    pt_path.unlink()
    with pytest.raises(FileNotFoundError):
        c_direct.get("Case-0", "cpu")
    assert "Case-0" not in c_direct._cpu_entries

    # Restore canonical, then replace with perturbed bytes & re-sign eval_manifest (timestamps preserved)
    pt_path.write_bytes(canon_pt_bytes)
    assert c_direct.get("Case-0", "cpu").checkpoint_sha256 == canon_sha
    st_pt = pt_path.stat()
    pt_path.write_bytes(perturbed_bytes)
    os.utime(pt_path, ns=(st_pt.st_atime_ns, st_pt.st_mtime_ns))
    loaded_new = c_direct.get("Case-0", "cpu")
    assert loaded_new.checkpoint_sha256 == perturbed_sha

    # Update eval_manifest to match perturbed_sha so live run uses new model cleanly
    ev = json.loads(eval_path.read_text(encoding="utf-8"))
    ev["checkpoint_sha256"] = perturbed_sha
    eval_path.write_text(json.dumps(ev), encoding="utf-8")

    # Concurrent readers + clear + atomic checkpoint replacement under contention
    pt_path.write_bytes(canon_pt_bytes)
    canon_w0 = next(c_direct.get("Case-0", "cpu").model.parameters()).detach().cpu().numpy().copy()
    errs: list[Exception] = []
    observed_shas: set[str] = set()
    stop_evt = threading.Event()

    def reader_worker() -> None:
        while not stop_evt.is_set():
            try:
                entry = c_direct.get("Case-0", "cpu")
                # In-memory model weights must ALWAYS match the cached digest (zero hash/weight mismatch)
                w0 = next(entry.model.parameters()).detach().cpu().numpy().copy()
                assert entry.checkpoint_sha256 in (canon_sha, perturbed_sha)
                if entry.checkpoint_sha256 == canon_sha:
                    assert np.array_equal(w0, canon_w0)
                else:
                    assert np.allclose(w0, canon_w0 + 3.5, atol=1e-6)
                observed_shas.add(entry.checkpoint_sha256)
            except (OSError, FileNotFoundError):
                # Transient Windows file-sharing lock or mid-swap absence fails closed safely
                continue
            except Exception as exc:  # pragma: no cover
                errs.append(exc)

    def swapper_worker() -> None:
        import time

        try:
            for i in range(12):
                tmp_sw = pt_path.with_name(f"model_swap_{i}.tmp")
                tmp_sw.write_bytes(perturbed_bytes if i % 2 == 0 else canon_pt_bytes)
                for _ in range(20):
                    try:
                        os.replace(tmp_sw, pt_path)
                        break
                    except PermissionError:
                        time.sleep(0.002)
                if i % 3 == 0:
                    c_direct.clear()
        except Exception as exc:  # pragma: no cover
            errs.append(exc)

    readers = [threading.Thread(target=reader_worker) for _ in range(4)]
    swapper = threading.Thread(target=swapper_worker)
    for th in readers:
        th.start()
    swapper.start()
    swapper.join(timeout=15.0)
    stop_evt.set()
    for th in readers:
        th.join(timeout=15.0)
    assert not errs
    assert observed_shas.issubset({canon_sha, perturbed_sha})


# ---------------------------------------------------------------------------
# N-M2: Numerical Refinement Validation, 201 vs 401 or 401 vs 801 for Case-1A (ADR-020, ADR-038 / Math Spec 5.3)
# ---------------------------------------------------------------------------


def test_nm2_numerical_201_vs_401_refinement_and_regression(tmp_path: Path) -> None:
    root_out = Path(__file__).resolve().parents[1] / "experiments" / "pinn" / "outputs"

    # 1. All 5 real canonical PINN metrics.json files must pass exact numerical ADR-020 verification
    for cid, temp_u, nx, ny, nt, ic_live in (
        ("Case-0", "dimensionless", 101, None, 201, 0.0002),
        ("Case-1A", "K", 101, None, 201, 0.02),
        ("Case-1B", "K", 101, None, 201, 0.095),
        ("Case-2A", "K", 101, 101, 101, 0.166),
        ("Case-2B", "K", 101, 101, 101, 0.907),
    ):
        m = json.loads((root_out / cid / "metrics.json").read_text(encoding="utf-8"))
        a, ok = build_validation_assessment(
            case_id=cid,
            is_canonical=True,
            exec_mode="pinn_pretrained",
            execution_status="completed",
            nx=nx,
            ny=ny,
            nt=nt,
            temp_unit=temp_u,
            canonical_metrics=m,
            live_ic_l_inf=ic_live,
            live_eps_e=m["energy_convergence"]["gated_value"],
            live_pde_residual=m["heldout_residuals"]["pde"],
            live_bc_residual=m["heldout_residuals"]["bc"],
            live_compare_rel_l2=m["relative_l2_delta_t"],
        )
        assert ok is True, f"{cid} unexpectedly failed N-M2 check: {a}"
        assert a.energy_conservation_compliance.status in ("pass", "pass_with_limitations")

    good_c0 = json.loads((root_out / "Case-0" / "metrics.json").read_text(encoding="utf-8"))

    # 2. 9x disagreement with fabricated converged=True and gated_value=0.009 (< Case-0 gate 0.01) -> FAIL!
    m_9x = dict(
        good_c0,
        energy_convergence={
            "nt_levels": [101, 201, 401],
            "max_imbalance": [0.0001, 0.001, 0.009],
            "rel_tol": 0.1,
            "abs_tol": 0.001,
            "converged": True,
            "gated_value": 0.009,
        },
    )
    a_9x, ok_9x = build_validation_assessment(
        case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=m_9x,
        live_ic_l_inf=0.0002, live_eps_e=0.009,
    )
    assert ok_9x is False
    assert a_9x.overall_status == "fail"
    assert a_9x.energy_conservation_compliance.status == "fail"
    assert "Nt=201 vs Nt=401" in a_9x.energy_conservation_compliance.summary

    # 3. Structural / tolerance / level rejections -> insufficient_evidence
    bad_ecs_insufficient = [
        # Missing 201 level
        {"nt_levels": [3, 401], "max_imbalance": [0.0001, 0.0001], "converged": True, "gated_value": 0.0001},
        {"nt_levels": [400, 401], "max_imbalance": [0.0001, 0.0001], "converged": True, "gated_value": 0.0001},
        {"nt_levels": [101, 401], "max_imbalance": [0.0001, 0.0001], "converged": True, "gated_value": 0.0001},
        # Duplicate levels or 401 not finest
        {"nt_levels": [201, 201, 401], "max_imbalance": [0.0001, 0.0001, 0.0001], "converged": True, "gated_value": 0.0001},
        {"nt_levels": [201, 401, 601], "max_imbalance": [0.0001, 0.0001, 0.0001], "converged": True, "gated_value": 0.0001},
        # Missing max_imbalance per-level list
        {"nt_levels": [201, 401], "converged": True, "gated_value": 0.0001},
        # Gated value != max_imbalance[idx(401)]
        {"nt_levels": [101, 201, 401], "max_imbalance": [0.0001, 0.0002, 0.0002], "converged": True, "gated_value": 0.0001},
        # Relaxed self-declared tolerances
        {"nt_levels": [201, 401], "max_imbalance": [0.0001, 0.0001], "rel_tol": 10.0, "abs_tol": 0.001, "converged": True, "gated_value": 0.0001},
        {"nt_levels": [201, 401], "max_imbalance": [0.0001, 0.0001], "rel_tol": 0.1, "abs_tol": 0.05, "converged": True, "gated_value": 0.0001},
        # String/missing converged or negative imbalance
        {"nt_levels": [201, 401], "max_imbalance": [0.0001, 0.0001], "converged": "true", "gated_value": 0.0001},
        {"nt_levels": [201, 401], "max_imbalance": [-0.0001, 0.0001], "converged": True, "gated_value": 0.0001},
    ]
    for bad_ec in bad_ecs_insufficient:
        m_bad = dict(good_c0, energy_convergence=bad_ec)
        a_b, ok_b = build_validation_assessment(
            case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
            nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=m_bad,
            live_ic_l_inf=0.0002, live_eps_e=0.0001,
        )
        assert ok_b is False, f"Expected failure for {bad_ec}"
        assert a_b.overall_status == "insufficient_evidence", f"Wrong status for {bad_ec}: {a_b.overall_status}"
        assert a_b.energy_conservation_compliance.status == "insufficient_evidence"

    # Case-1A needs its own pair (401, 801) and gets the same tolerances
    good_1a = json.loads((root_out / "Case-1A" / "metrics.json").read_text(encoding="utf-8"))
    for ec, expected in (
        ({"nt_levels": [201, 401], "max_imbalance": [0.001, 0.001], "converged": True, "gated_value": 0.001}, "insufficient_evidence"),
        ({"nt_levels": [201, 801], "max_imbalance": [0.001, 0.001], "converged": True, "gated_value": 0.001}, "insufficient_evidence"),
        ({"nt_levels": [401, 801], "max_imbalance": [0.003, 0.001], "converged": True, "gated_value": 0.001}, "fail"),
        ({"nt_levels": [401, 801], "max_imbalance": [0.0015, 0.001], "converged": True, "gated_value": 0.001}, "pass"),
    ):
        a_1a, _ = build_validation_assessment(
            case_id="Case-1A", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
            nx=101, ny=None, nt=201, temp_unit="K", canonical_metrics=dict(good_1a, energy_convergence=ec),
            live_ic_l_inf=0.02, live_eps_e=0.001,
        )
        assert a_1a.energy_conservation_compliance.status == expected, (ec, a_1a.energy_conservation_compliance)

    # 4. Boundary passes: (a) small value within 0.1 pp (abs_tol=1e-3) floor; (b) large value within 10% rel_tol
    m_floor = dict(
        good_c0,
        energy_convergence={"nt_levels": [201, 401], "max_imbalance": [0.0002, 0.0005], "converged": True, "gated_value": 0.0005},
    )
    a_fl, ok_fl = build_validation_assessment(
        case_id="Case-0", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=101, ny=None, nt=201, temp_unit="dimensionless", canonical_metrics=m_floor, live_ic_l_inf=0.0002, live_eps_e=0.0005,
    )
    assert ok_fl is True and a_fl.overall_status == "pass"

    good_2b = json.loads((root_out / "Case-2B" / "metrics.json").read_text(encoding="utf-8"))
    m_rel10 = dict(
        good_2b,
        delta_u_vs_ref_max_rel=0.031,  # above the 2% limit, so the stored-energy caveat must appear
        energy_convergence={"nt_levels": [201, 401], "max_imbalance": [0.012, 0.013], "converged": True, "gated_value": 0.013},
    )
    a_r10, ok_r10 = build_validation_assessment(
        case_id="Case-2B", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed",
        nx=101, ny=101, nt=101, temp_unit="K", canonical_metrics=m_rel10, live_ic_l_inf=0.907, live_eps_e=0.013,
    )
    assert ok_r10 is True and a_r10.energy_conservation_compliance.status == "pass_with_limitations"
    assert any("stored-energy discrepancy" in lim for lim in a_r10.disclosed_limitations)

    # 5. End-to-end API catalog & run verification on scratch Case-0 with 9x disagreement -> fail / False
    out_dir = _copy_outputs(tmp_path, ("Case-0",))
    (out_dir / "Case-0" / "metrics.json").write_text(json.dumps(m_9x), encoding="utf-8")
    app = create_app(BackendSettings(outputs_dir=out_dir))
    with TestClient(app) as tc:
        c0_cat = next(c for c in tc.get("/api/simulations/cases").json() if c["case_id"] == "Case-0")
        assert c0_cat["scientifically_validated"] is False and c0_cat["validation_summary_status"] == "fail"
        c0_det = tc.get("/api/simulations/cases/Case-0").json()
        assert c0_det["scientifically_validated"] is False and c0_det["validation_assessment"]["overall_status"] == "fail"
        run_res = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "nt": 201, "wait_for_completion": True},
        ).json()
        assert run_res["scientifically_validated"] is False and run_res["validation_status"] == "fail"
