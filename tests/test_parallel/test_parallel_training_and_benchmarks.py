"""Tests for DDP Gloo training parity, benchmark accounting, fields.npz export, and canonical reporting."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest
import torch

from thermosim.parallel import (
    BenchmarkRecord,
    compute_sample_weighted_pinn_loss,
    partition_collocation_batch,
    save_benchmark_json_and_csv,
    summarize_timings,
    train_cuda_gpu,
    train_ddp_cpu,
    train_seq_cpu,
)
from thermosim.parallel.benchmark import _run_cli_subprocess
from thermosim.physics import energy_refinement_levels, get_canonical_case
from thermosim.pinn import (
    HeatPINN,
    PINNConfig,
    enforce_tf32_off,
    load_prediction_fields_npz,
    sample_collocation_batch,
    set_seed,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUTPUTS_DIR = REPO_ROOT / "experiments" / "pinn" / "outputs"


def test_uneven_batch_sample_weighted_gradient_equivalence() -> None:
    """Verify sample-weighted rank losses sum identically to global single-process gradients on uneven splits."""
    enforce_tf32_off()
    prob = get_canonical_case("Case-2B")
    cfg = PINNConfig.for_problem(prob, hidden_layers=(16, 16), n_interior=64, n_ic=16, n_bc_per_face=16)
    batch = sample_collocation_batch(prob, 64, 16, 16, seed=42).to(torch.device("cpu"), torch.float64)
    fo_max = prob.compute_scaling().Fo_max

    set_seed(42)
    m_global = HeatPINN(2, (16, 16)).to(dtype=torch.float64)
    from thermosim.pinn.losses import compute_pinn_losses

    loss_g, _ = compute_pinn_losses(m_global, batch, fo_max, cfg)
    loss_g.backward()
    grads_g = [p.grad.detach().clone() for p in m_global.parameters()]

    world_size = 3  # 64, 16, 16 are not divisible by 3 -> strictly uneven rank partitions + sparse dir/rob/neu coverage
    acc_grads = [torch.zeros_like(g) for g in grads_g]
    for rank in range(world_size):
        set_seed(42)
        m_rank = HeatPINN(2, (16, 16)).to(dtype=torch.float64)
        local_b, g_counts = partition_collocation_batch(batch, rank, world_size)
        w_loss, _ = compute_sample_weighted_pinn_loss(m_rank, local_b, g_counts, fo_max, cfg, world_size)
        w_loss.backward()
        for idx, p in enumerate(m_rank.parameters()):
            acc_grads[idx] += p.grad.detach() / float(world_size)

    for gg, ga in zip(grads_g, acc_grads):
        assert torch.allclose(gg, ga, atol=1e-12, rtol=1e-12)


def test_ddp_cpu_training_matches_sequential_cpu_parameters() -> None:
    """Verify train_ddp_cpu (Gloo, 2 ranks) matches train_seq_cpu weights within float32 tolerance."""
    prob = get_canonical_case("Case-1A")
    cfg = PINNConfig.for_problem(
        prob, hidden_layers=(32, 32), n_interior=128, n_ic=32, n_bc_per_face=32, adam_steps=20, lbfgs_mode="never"
    )
    r_seq = train_seq_cpu(prob, cfg)
    r_ddp = train_ddp_cpu(prob, cfg, world_size=2, threads_per_worker=1, p_core_only=True)

    assert r_seq.init_weights_sha256 == r_ddp.init_weights_sha256
    max_param_diff = max(
        float(torch.max(torch.abs(p1 - p2)).detach())
        for p1, p2 in zip(r_seq.model.parameters(), r_ddp.model.parameters())
    )
    assert max_param_diff <= 1e-5, f"DDP vs sequential parameter divergence: {max_param_diff:.3e}"

    if torch.cuda.is_available():
        r_gpu = train_cuda_gpu(prob, cfg)
        assert r_gpu.init_weights_sha256 == r_seq.init_weights_sha256
        assert r_gpu.telemetry.peak_vram_allocated_mb is not None


def test_subprocess_worker_failure_raises_cleanly(tmp_path: Path) -> None:
    """Verify failed worker subprocess propagates explicit RuntimeError."""
    bad_payload = {"kind": "prediction", "tag": "bad_mode_test", "mode": "unknown_mode"}
    with pytest.raises(RuntimeError, match="Isolated benchmark subprocess failed"):
        _run_cli_subprocess(bad_payload, tmp_path)


def test_benchmark_results_json_and_csv_persistence(tmp_path: Path) -> None:
    """Verify speedup summary metrics and JSON/CSV export with unavailable metrics marked explicitly."""
    t_seq = summarize_timings(2.5, [2.0, 2.0, 2.0])
    t_par = summarize_timings(1.2, [0.5, 0.5, 0.5])
    rec1 = BenchmarkRecord(
        category="prediction",
        mode="seq_cpu",
        case_id="Case-0",
        grid_shape=[101, 201],
        n_points=20301,
        model_arch=[2, 64, 64, 64, 64, 1],
        dtype="float32",
        workers=1,
        cpu_threads=1,
        affinity_ids=[],
        workload_steps=3,
        startup_elapsed_s=0.0,
        model_load_elapsed_s=0.01,
        transfer_elapsed_s=0.0,
        compute_timing=t_seq,
        e2e_timing=t_seq,
        speedup_compute_vs_seq=1.0,
        speedup_e2e_vs_seq=1.0,
        efficiency_compute_pct=None,
        cpu_util_pct_mean=12.0,
        cpu_util_pct_max=15.0,
        peak_ram_rss_mb=200.0,
        gpu_util_pct_mean=None,
        gpu_util_pct_max=None,
        peak_vram_allocated_mb=None,
        peak_vram_reserved_mb=None,
        unavailable_metrics=["gpu_util_pct"],
        max_theta_diff_vs_seq=0.0,
        relative_l2_delta_t=0.0005,
        mae=0.0001,
        rmse=0.00012,
        l_inf=0.0005,
        heldout_pde_mse=1e-6,
        heldout_ic_mse=1e-8,
        heldout_bc_mse=1e-8,
        max_energy_imbalance=0.0002,
        seed=42,
    )
    rec2 = BenchmarkRecord(**{**rec1.__dict__, "mode": "thread_cpu_w4", "workers": 4, "compute_timing": t_par, "e2e_timing": t_par, "speedup_compute_vs_seq": t_seq.median_s / t_par.median_s, "speedup_e2e_vs_seq": 4.0, "efficiency_compute_pct": 100.0})
    paths = save_benchmark_json_and_csv([rec1, rec2], tmp_path)
    assert paths["json"].exists()
    assert paths["prediction_csv"].exists()
    rows = list(csv.DictReader(paths["prediction_csv"].open(encoding="utf-8")))
    assert len(rows) == 2
    assert float(rows[1]["speedup_compute_vs_seq"]) == pytest.approx(4.0)


@pytest.mark.parametrize("case_id", ["Case-0", "Case-1A", "Case-1B", "Case-2A", "Case-2B"])
def test_canonical_fields_npz_provenance_and_energy_reporting(case_id: str) -> None:
    """Verify exported fields.npz roundtrip, full/post-step energy persistence, and propagation plots."""
    case_dir = OUTPUTS_DIR / case_id
    if not (case_dir / "fields.npz").exists():
        pytest.fail(f"Versioned fields.npz missing at {case_dir}; evidence must be committed (audit F-02)")

    loaded = load_prediction_fields_npz(case_dir / "fields.npz")
    meta = loaded["metadata"]
    cm = meta["case_manifest"]
    assert cm["case_id"] == case_id
    assert "initial_temperature" in cm and cm["initial_temperature"]["units"] == cm["temperature_units"]
    assert "coordinate_units" in cm and "time_units" in cm and "source_terms" in cm
    assert loaded["T_pinn"].shape == loaded["T_ref"].shape

    metrics = json.loads((case_dir / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["full_interval_max_energy_imbalance"] is not None
    assert "q_bdry_by_face_J" in metrics and "full_interval_q_bdry_by_face_J" in metrics
    conv = metrics["energy_convergence"]
    assert conv["nt_levels"][-1] == energy_refinement_levels(case_id)[1] and conv["converged"], conv
    if case_id == "Case-2B":
        assert conv["gated_value"] <= 0.015, conv
    assert (case_dir / "comparison.png").exists()
    assert (case_dir / "heat_propagation_profiles.png").exists()


def test_empty_shard_weighted_loss_no_nan_and_cli_happy_path(tmp_path: Path) -> None:
    """Verify empty local shard doesn't produce 0*NaN and _cli prediction worker honors pre_env_threads."""
    enforce_tf32_off()
    prob = get_canonical_case("Case-1A")
    cfg = PINNConfig.for_problem(prob, hidden_layers=(16, 16), n_interior=64, n_ic=16, n_bc_per_face=16)
    batch = sample_collocation_batch(prob, 64, 16, 16, seed=42).to(torch.device("cpu"), torch.float32)
    model = HeatPINN(1, (16, 16))
    # world_size=65 on n_interior=64, n_ic=16 puts 0 interior & 0 IC items on rank 64
    local_b, g_counts = partition_collocation_batch(batch, rank=64, world_size=65)
    assert local_b.z_interior.shape[0] == 0 and local_b.z_ic.shape[0] == 0
    w_loss, _ = compute_sample_weighted_pinn_loss(model, local_b, g_counts, prob.compute_scaling().Fo_max, cfg, world_size=65)
    assert torch.isfinite(w_loss) and float(w_loss) >= 0.0

    ckpt_dir = tmp_path / "ckpt"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), ckpt_dir / "model.pt")
    (ckpt_dir / "manifest.json").write_text(json.dumps({"pinn_config": cfg.model_dump()}), encoding="utf-8")

    payload = {
        "kind": "prediction",
        "tag": "cli_happy",
        "mode": "cuda_gpu" if torch.cuda.is_available() else "seq_cpu",
        "case_id": "Case-1A",
        "checkpoint_dir": str(ckpt_dir),
        "nx": 11,
        "nt": 5,
        "workers": 1,
        "p_core_only": True,
        "repeats": 1,
        "pre_env_threads": 1,
        "theta_out_npy": str(tmp_path / "theta.npy"),
    }
    res = _run_cli_subprocess(payload, tmp_path)
    assert res["cpu_threads"] == 1
    assert len(res["checkpoint_sha256"]) == 64
    assert Path(res["theta_out_npy"]).exists()


def test_time_graded_sampling_default_is_bit_identical_and_bootstrap_ci_brackets_ratio() -> None:
    """t_power=1 must reproduce the original Sobol batch exactly; bootstrap CI must bracket the median ratio."""
    from thermosim.parallel.results import bootstrap_speedup_ci

    prob = get_canonical_case("Case-2B")
    base = sample_collocation_batch(prob, 256, 32, 32, seed=7)
    same = sample_collocation_batch(prob, 256, 32, 32, seed=7, t_power=1.0)
    graded = sample_collocation_batch(prob, 256, 32, 32, seed=7, t_power=2.0)
    assert torch.equal(base.z_interior, same.z_interior) and torch.equal(base.z_dir, same.z_dir)
    assert torch.equal(base.z_ic, graded.z_ic)  # IC is never graded
    assert (graded.z_interior[:, -1] < 0.1).float().mean() > 2.5 * (base.z_interior[:, -1] < 0.1).float().mean()
    with pytest.raises(ValueError):
        sample_collocation_batch(prob, 64, 16, 16, t_power=0.5)

    ci = bootstrap_speedup_ci([10.0, 10.2, 9.9, 10.1, 10.0], [2.0, 2.05, 1.98, 2.02, 2.0])
    assert ci is not None and ci[0] <= 5.0 <= ci[1] and ci[1] - ci[0] < 0.5
    assert bootstrap_speedup_ci([1.0, 1.0], [1.0, 1.0, 1.0]) is None
