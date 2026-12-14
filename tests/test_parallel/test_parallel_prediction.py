"""Unit and parity tests for parallel spatiotemporal PINN prediction modes."""

from __future__ import annotations

import numpy as np
import pytest
import torch

from thermosim.parallel import (
    MPPredictionPool,
    detect_cpu_topology,
    predict_cuda_gpu,
    predict_mp_cpu,
    predict_seq_cpu,
    predict_thread_cpu,
    verify_partition_coverage,
)
from thermosim.parallel.prediction import _partition_ranges
from thermosim.pinn import HeatPINN, enforce_tf32_off, set_seed


@pytest.mark.parametrize("n_pts,parts", [(0, 4), (1, 4), (7, 4), (17, 8), (1000, 3)])
def test_partition_coverage_uneven_and_empty(n_pts: int, parts: int) -> None:
    """Verify coordinate slicing covers [0, n_pts) with zero gaps and zero overlaps."""
    ranges = _partition_ranges(n_pts, parts)
    verify_partition_coverage(ranges, n_pts)
    covered = [idx for s, e in ranges for idx in range(s, e)]
    assert covered == list(range(n_pts))


def test_parallel_prediction_modes_ordering_and_parity() -> None:
    """Verify seq_cpu, thread_cpu, mp_cpu, and cuda_gpu produce identical ordered outputs."""
    enforce_tf32_off()
    set_seed(42)
    model = HeatPINN(dimension=2, hidden_layers=(32, 32), activation="tanh").eval()
    rng = np.random.default_rng(123)
    # Non-power-of-two uneven point count to stress slicing & chunking
    z_grid = rng.random((4099, 3), dtype=np.float32)

    r_seq = predict_seq_cpu(model, z_grid, chunk_size=512)
    r_thr = predict_thread_cpu(model, z_grid, num_workers=4, p_core_only=True, chunk_size=512)
    r_mp = predict_mp_cpu(model, z_grid, num_workers=2, chunk_size=512)

    assert r_seq.theta.shape == (4099,)
    assert np.all(np.isfinite(r_seq.theta))
    assert float(np.max(np.abs(r_thr.theta - r_seq.theta))) <= 1e-6
    assert float(np.max(np.abs(r_mp.theta - r_seq.theta))) <= 1e-6
    assert detect_cpu_topology().physical_cores >= 1

    # Deterministic repeat check
    r_thr2 = predict_thread_cpu(model, z_grid, num_workers=4, p_core_only=True, chunk_size=512)
    assert np.array_equal(r_thr.theta, r_thr2.theta)

    if torch.cuda.is_available():
        r_gpu = predict_cuda_gpu(model, z_grid, batch_size=1024)
        assert float(np.max(np.abs(r_gpu.theta - r_seq.theta))) <= 1e-5
        assert r_gpu.telemetry.peak_vram_allocated_mb is not None


def test_empty_grid_and_mp_capacity_error_handling() -> None:
    """Verify empty batch (N=0) returns cleanly and pool rejects oversized batches safely."""
    enforce_tf32_off()
    model = HeatPINN(dimension=1, hidden_layers=(16, 16)).eval()
    z_empty = np.empty((0, 2), dtype=np.float32)

    assert predict_seq_cpu(model, z_empty).theta.shape == (0,)
    assert predict_thread_cpu(model, z_empty, num_workers=4).theta.shape == (0,)
    assert predict_mp_cpu(model, z_empty, num_workers=2).theta.shape == (0,)
    if torch.cuda.is_available():
        assert predict_cuda_gpu(model, z_empty).theta.shape == (0,)

    with MPPredictionPool(model, n_points=10, num_workers=2) as pool:
        with pytest.raises(ValueError, match="exceeds shared buffer capacity"):
            pool.predict(np.zeros((11, 2), dtype=np.float32))


def test_cpu_affinity_restoration_and_telemetry_cleanup() -> None:
    """Verify predict_seq_cpu and predict_thread_cpu restore original CPU affinity and TelemetryMonitor polls."""
    import psutil
    from thermosim.parallel import TelemetryMonitor

    proc = psutil.Process()
    before_aff = list(proc.cpu_affinity()) if hasattr(proc, "cpu_affinity") else []
    model = HeatPINN(dimension=1, hidden_layers=(16, 16)).eval()
    z = np.zeros((256, 2), dtype=np.float32)

    r_seq = predict_seq_cpu(model, z)
    if hasattr(proc, "cpu_affinity"):
        assert list(proc.cpu_affinity()) == before_aff
    r_thr = predict_thread_cpu(model, z, num_workers=4, p_core_only=True)
    if hasattr(proc, "cpu_affinity"):
        assert list(proc.cpu_affinity()) == before_aff
    assert r_seq.telemetry.sample_count >= 1
    assert r_thr.telemetry.peak_ram_rss_mb > 0.0

    mon = TelemetryMonitor(interval_s=0.02, monitor_gpu=torch.cuda.is_available()).start()
    tel = mon.stop(use_cuda=torch.cuda.is_available())
    assert tel.sample_count >= 1
