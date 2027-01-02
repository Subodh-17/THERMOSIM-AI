"""Parallel spatiotemporal temperature prediction modes (seq_cpu, thread_cpu, mp_cpu, cuda_gpu)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import logging
import multiprocessing as mp
import time
from typing import Any

import numpy as np
import torch

from thermosim.pinn.config import PINNConfig, enforce_tf32_off
from thermosim.pinn.model import PINNModel, StepLiftedHeatPINN, build_pinn_model, clone_pinn_model
from .config import apply_process_cpu_affinity, detect_cpu_topology, get_process_cpu_affinity, restore_cpu_affinity
from .telemetry import ResourceTelemetry, TelemetryMonitor

log = logging.getLogger("thermosim.parallel.prediction")


def _set_interop_single_thread() -> None:
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError as exc:
        log.debug("the interop thread count was already fixed (%s)", type(exc).__name__)

# Module-level worker state for Windows 'spawn' multiprocessing pool (never pickled per batch)
_MP_WORKER_MODEL: PINNModel | None = None
_MP_Z_SHARED: torch.Tensor | None = None
_MP_OUT_SHARED: torch.Tensor | None = None
_MP_CHUNK_SIZE: int = 65536


def _partition_ranges(n_total: int, n_parts: int) -> list[tuple[int, int]]:
    """Split [0, n_total) into contiguous disjoint (start, end) slices (handles uneven & small N)."""
    if n_total < 0:
        raise ValueError(f"n_total must be >= 0, got {n_total}.")
    if n_total == 0:
        return []
    parts = max(1, min(n_parts, n_total))
    base, rem = divmod(n_total, parts)
    ranges: list[tuple[int, int]] = []
    cur = 0
    for i in range(parts):
        step = base + (1 if i < rem else 0)
        ranges.append((cur, cur + step))
        cur += step
    return ranges


def verify_partition_coverage(ranges: list[tuple[int, int]], n_total: int) -> None:
    """Assert contiguous exact [0, n_total) coverage with zero gaps and zero overlaps."""
    expected = 0
    for start, end in ranges:
        if start != expected or end <= start:
            raise AssertionError(f"Invalid partition slice ({start}, {end}) at expected {expected}.")
        expected = end
    if expected != n_total:
        raise AssertionError(f"Partition ends at {expected}, expected {n_total}.")


def _eval_slice(model: PINNModel, z_t: torch.Tensor, out_t: torch.Tensor, start: int, end: int, chunk: int) -> None:
    with torch.inference_mode():
        for s in range(start, end, chunk):
            e = min(s + chunk, end)
            out_t[s:e] = model(z_t[s:e]).squeeze(-1)


def _mp_worker_init(
    state_dict: dict[str, torch.Tensor],
    dimension: int,
    hidden_layers: tuple[int, ...],
    activation: str,
    z_shared: torch.Tensor,
    out_shared: torch.Tensor,
    chunk_size: int,
    step_params: dict[str, Any] | None = None,
) -> None:
    """Initialize spawned worker once with shared memory views and 1 intra-op thread."""
    global _MP_WORKER_MODEL, _MP_Z_SHARED, _MP_OUT_SHARED, _MP_CHUNK_SIZE
    torch.set_num_threads(1)
    _set_interop_single_thread()
    enforce_tf32_off()
    model_type = "step_lifted" if step_params is not None else "mlp"
    cfg = PINNConfig(
        hidden_layers=hidden_layers,
        activation=activation,
        model_type=model_type,
    )
    m = build_pinn_model(dimension=dimension, cfg=cfg, step_params=step_params).eval()
    m.load_state_dict(state_dict, strict=True)
    _MP_WORKER_MODEL = m
    _MP_Z_SHARED = z_shared
    _MP_OUT_SHARED = out_shared
    _MP_CHUNK_SIZE = chunk_size


def _mp_worker_run(task: tuple[int, int]) -> tuple[int, int]:
    """Execute prediction over assigned index range [start, end) writing into shared output."""
    start, end = task
    if _MP_WORKER_MODEL is None or _MP_Z_SHARED is None or _MP_OUT_SHARED is None:
        raise RuntimeError("MP worker was not initialized cleanly.")
    if end > start:
        _eval_slice(_MP_WORKER_MODEL, _MP_Z_SHARED, _MP_OUT_SHARED, start, end, _MP_CHUNK_SIZE)
    return start, end


@dataclass
class PredictionRunResult:
    """Output array, phase timings, and telemetry from a single prediction execution."""

    mode: str
    theta: np.ndarray
    n_points: int
    workers: int
    torch_num_threads: int
    affinity_ids: list[int]
    compute_elapsed_s: float
    transfer_elapsed_s: float
    e2e_elapsed_s: float
    telemetry: ResourceTelemetry


def predict_seq_cpu(
    model: PINNModel,
    z_grid: np.ndarray,
    chunk_size: int = 65536,
    telemetry_interval_s: float = 0.05,
) -> PredictionRunResult:
    """Sequential single-thread CPU baseline prediction pinned cleanly to one P-core."""
    enforce_tf32_off()
    prev_threads = torch.get_num_threads()
    saved_aff = get_process_cpu_affinity()
    torch.set_num_threads(1)
    _set_interop_single_thread()
    topo = detect_cpu_topology()
    # Logical CPU 0 takes most OS interrupts on Windows; use the second P-core when there is one
    pin_ids = [topo.p_core_physical_ids[min(1, len(topo.p_core_physical_ids) - 1)]] if topo.p_core_physical_ids else []
    active_aff = apply_process_cpu_affinity(pin_ids) if pin_ids else saved_aff
    try:
        z_f32 = np.ascontiguousarray(z_grid, dtype=np.float32)
        n_pts = z_f32.shape[0]
        cpu_model = clone_pinn_model(model, dtype=torch.float32).eval()

        z_t = torch.from_numpy(z_f32)
        out_t = torch.empty((n_pts,), dtype=torch.float32)
        mon = TelemetryMonitor(interval_s=telemetry_interval_s, monitor_gpu=False).start()
        try:
            t0 = time.perf_counter()
            if n_pts > 0:
                _eval_slice(cpu_model, z_t, out_t, 0, n_pts, chunk_size)
            t1 = time.perf_counter()
        finally:
            tel = mon.stop(use_cuda=False)
        return PredictionRunResult(
            mode="seq_cpu",
            theta=out_t.numpy().copy(),
            n_points=n_pts,
            workers=1,
            torch_num_threads=1,
            affinity_ids=active_aff,
            compute_elapsed_s=t1 - t0,
            transfer_elapsed_s=0.0,
            e2e_elapsed_s=t1 - t0,
            telemetry=tel,
        )
    finally:
        torch.set_num_threads(prev_threads)
        restore_cpu_affinity(saved_aff)


def predict_thread_cpu(
    model: PINNModel,
    z_grid: np.ndarray,
    num_workers: int = 8,
    p_core_only: bool = True,
    chunk_size: int = 65536,
    telemetry_interval_s: float = 0.05,
) -> PredictionRunResult:
    """Concurrent multi-threaded CPU prediction without nested intra-op oversubscription."""
    enforce_tf32_off()
    prev_threads = torch.get_num_threads()
    saved_aff = get_process_cpu_affinity()
    torch.set_num_threads(1)  # prevent ThreadPool x MKL oversubscription
    _set_interop_single_thread()
    topo = detect_cpu_topology()
    if p_core_only and num_workers <= len(topo.p_core_physical_ids):
        aff_target: list[int] | None = list(topo.p_core_physical_ids[:num_workers])
    elif p_core_only and num_workers <= len(topo.p_core_all_logical_ids):
        aff_target = list(topo.p_core_all_logical_ids[:num_workers])
    else:
        aff_target = None
    active_aff = apply_process_cpu_affinity(aff_target) if aff_target else saved_aff
    try:
        z_f32 = np.ascontiguousarray(z_grid, dtype=np.float32)
        n_pts = z_f32.shape[0]
        cpu_model = clone_pinn_model(model, dtype=torch.float32).eval()

        z_t = torch.from_numpy(z_f32)
        out_t = torch.empty((n_pts,), dtype=torch.float32)
        ranges = _partition_ranges(n_pts, num_workers)
        verify_partition_coverage(ranges, n_pts)

        mon = TelemetryMonitor(interval_s=telemetry_interval_s, monitor_gpu=False).start()
        try:
            t0 = time.perf_counter()
            if ranges:
                with ThreadPoolExecutor(max_workers=len(ranges)) as pool:
                    futs = [pool.submit(_eval_slice, cpu_model, z_t, out_t, s, e, chunk_size) for s, e in ranges]
                    for f in futs:
                        f.result()
            t1 = time.perf_counter()
        finally:
            tel = mon.stop(use_cuda=False)
        return PredictionRunResult(
            mode="thread_cpu",
            theta=out_t.numpy().copy(),
            n_points=n_pts,
            workers=len(ranges) if ranges else num_workers,
            torch_num_threads=1,
            affinity_ids=active_aff,
            compute_elapsed_s=t1 - t0,
            transfer_elapsed_s=0.0,
            e2e_elapsed_s=t1 - t0,
            telemetry=tel,
        )
    finally:
        torch.set_num_threads(prev_threads)
        restore_cpu_affinity(saved_aff)


class MPPredictionPool:
    """Persistent Windows 'spawn' worker pool reading/writing torch shared-memory buffers."""

    def __init__(
        self,
        model: PINNModel,
        n_points: int,
        num_workers: int = 4,
        chunk_size: int = 65536,
    ) -> None:
        enforce_tf32_off()
        self.n_points = n_points
        self.num_workers = max(1, num_workers)
        self.z_shared = torch.empty((max(n_points, 1), model.d_in), dtype=torch.float32).share_memory_()
        self.out_shared = torch.empty((max(n_points, 1),), dtype=torch.float32).share_memory_()
        cpu_state = {
            k: (v.detach().cpu().to(torch.float32) if torch.is_floating_point(v) else v.detach().cpu())
            for k, v in model.state_dict().items()
        }
        step_params = model.export_step_params() if isinstance(model, StepLiftedHeatPINN) else None
        ctx = mp.get_context("spawn")
        t0 = time.perf_counter()
        self._pool = ctx.Pool(
            processes=self.num_workers,
            initializer=_mp_worker_init,
            initargs=(
                cpu_state,
                model.dimension,
                model.hidden_layers,
                model.activation_name,
                self.z_shared,
                self.out_shared,
                chunk_size,
                step_params,
            ),
        )
        try:
            # Warm every worker so startup_elapsed_s captures full Windows spawn + weight load cost
            self._pool.map(_mp_worker_run, [(0, 0)] * self.num_workers)
        except BaseException:
            self.terminate()
            raise
        self.startup_elapsed_s = time.perf_counter() - t0

    def predict(self, z_grid: np.ndarray, telemetry_interval_s: float = 0.05) -> PredictionRunResult:
        z_f32 = np.ascontiguousarray(z_grid, dtype=np.float32)
        n_pts = z_f32.shape[0]
        if n_pts > self.z_shared.shape[0]:
            raise ValueError(f"Input size {n_pts} exceeds shared buffer capacity {self.z_shared.shape[0]}.")
        ranges = _partition_ranges(n_pts, self.num_workers)
        verify_partition_coverage(ranges, n_pts)

        mon = TelemetryMonitor(interval_s=telemetry_interval_s, monitor_gpu=False).start()
        try:
            t_copy0 = time.perf_counter()
            if n_pts > 0:
                self.z_shared[:n_pts].copy_(torch.from_numpy(z_f32))
            t_comp0 = time.perf_counter()
            if ranges:
                done_ranges = self._pool.map(_mp_worker_run, ranges)
                verify_partition_coverage(done_ranges, n_pts)
            t_comp1 = time.perf_counter()
            out_arr = self.out_shared[:n_pts].numpy().copy() if n_pts > 0 else np.empty((0,), dtype=np.float32)
            t_end = time.perf_counter()
        finally:
            tel = mon.stop(use_cuda=False)
        return PredictionRunResult(
            mode="mp_cpu",
            theta=out_arr,
            n_points=n_pts,
            workers=self.num_workers,
            torch_num_threads=1,
            affinity_ids=[],
            compute_elapsed_s=t_comp1 - t_comp0,
            transfer_elapsed_s=(t_comp0 - t_copy0) + (t_end - t_comp1),
            e2e_elapsed_s=t_end - t_copy0,
            telemetry=tel,
        )

    def close(self) -> None:
        self._pool.close()
        self._pool.join()

    def terminate(self) -> None:
        self._pool.terminate()
        self._pool.join()

    def __enter__(self) -> "MPPredictionPool":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if exc_type is not None:
            self.terminate()
        else:
            self.close()


def predict_mp_cpu(
    model: PINNModel,
    z_grid: np.ndarray,
    num_workers: int = 4,
    chunk_size: int = 65536,
    telemetry_interval_s: float = 0.05,
) -> PredictionRunResult:
    """Single-call multiprocessing prediction (includes spawn startup inside e2e_elapsed_s)."""
    t0 = time.perf_counter()
    with MPPredictionPool(model, n_points=z_grid.shape[0], num_workers=num_workers, chunk_size=chunk_size) as pool:
        res = pool.predict(z_grid, telemetry_interval_s=telemetry_interval_s)
    total = time.perf_counter() - t0
    res.e2e_elapsed_s = total
    return res


def predict_cuda_gpu(
    model: PINNModel,
    z_grid: np.ndarray,
    batch_size: int = 524288,
    telemetry_interval_s: float = 0.05,
) -> PredictionRunResult:
    """Batched CUDA GPU prediction on RTX 5070 with explicit synchronize and VRAM metrics."""
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA requested for predict_cuda_gpu, but torch.cuda.is_available() is False.")
    enforce_tf32_off()
    dev = torch.device("cuda")
    gpu_model = clone_pinn_model(model, dtype=torch.float32).eval()

    z_f32 = np.ascontiguousarray(z_grid, dtype=np.float32)
    n_pts = z_f32.shape[0]
    torch.cuda.reset_peak_memory_stats(dev)
    mon = TelemetryMonitor(interval_s=telemetry_interval_s, monitor_gpu=True).start()
    try:
        torch.cuda.synchronize(dev)
        t_e2e0 = time.perf_counter()
        gpu_model = gpu_model.to(device=dev, dtype=torch.float32)
        z_dev = torch.from_numpy(z_f32).to(device=dev, dtype=torch.float32)
        out_dev = torch.empty((n_pts,), device=dev, dtype=torch.float32)
        torch.cuda.synchronize(dev)
        t_comp0 = time.perf_counter()
        if n_pts > 0:
            with torch.inference_mode():
                for s in range(0, n_pts, batch_size):
                    e = min(s + batch_size, n_pts)
                    out_dev[s:e] = gpu_model(z_dev[s:e]).squeeze(-1)
        torch.cuda.synchronize(dev)
        t_comp1 = time.perf_counter()
        out_np = out_dev.detach().cpu().numpy().copy()
        torch.cuda.synchronize(dev)
        t_e2e1 = time.perf_counter()
    finally:
        tel = mon.stop(use_cuda=True)

    return PredictionRunResult(
        mode="cuda_gpu",
        theta=out_np,
        n_points=n_pts,
        workers=1,
        torch_num_threads=torch.get_num_threads(),
        affinity_ids=[],
        compute_elapsed_s=t_comp1 - t_comp0,
        transfer_elapsed_s=(t_comp0 - t_e2e0) + (t_e2e1 - t_comp1),
        e2e_elapsed_s=t_e2e1 - t_e2e0,
        telemetry=tel,
    )
