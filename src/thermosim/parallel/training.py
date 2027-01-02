"""Parallel PINN model training baselines and CPU Gloo DDP implementation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import timedelta
import logging
import multiprocessing as mp
import os
from pathlib import Path
import queue
import tempfile
import time
from typing import Any

import torch
import torch.distributed as dist
# Must be loaded before a process group exists. Otherwise DDP loads it, and its functions then keep the group as a default
# argument for good: its Gloo threads outlive destroy_process_group(), and one that is still cleaning up when Python shuts
# down aborts the process (exit code -6).
import torch.distributed.nn  # noqa: F401
import torch.nn as nn

from thermosim.physics.problem import ProblemSpec
from thermosim.pinn.config import PINNConfig, enforce_tf32_off, set_seed
from thermosim.pinn.losses import compute_pinn_losses
from thermosim.pinn.model import PINNModel, build_pinn_model, resolve_step_lift_params
from thermosim.pinn.sampling import CollocationBatch, sample_collocation_batch
from thermosim.pinn.trainer import _state_dict_sha256
from .config import apply_process_cpu_affinity, detect_cpu_topology, get_process_cpu_affinity, restore_cpu_affinity
from .prediction import _partition_ranges
from .telemetry import ResourceTelemetry, TelemetryMonitor

log = logging.getLogger("thermosim.parallel.training")


def _set_interop_single_thread() -> None:
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError as exc:
        log.debug("the interop thread count was already fixed (%s)", type(exc).__name__)


@dataclass
class ParallelTrainingResult:
    """Trained HeatPINN model, startup/compute timings, weights hash, and telemetry."""

    mode: str
    model: PINNModel
    config: PINNConfig
    workers: int
    torch_num_threads: int
    affinity_ids: list[int]
    init_weights_sha256: str
    startup_elapsed_s: float
    train_elapsed_s: float
    total_elapsed_s: float
    history: list[dict[str, float]]
    final_losses: dict[str, float]
    telemetry: ResourceTelemetry
    global_counts: dict[str, int]
    optimizer_note: str


def _slice_pair(total: int, rank: int, world_size: int) -> slice:
    if total == 0:
        return slice(0, 0)
    if rank >= total:
        return slice(0, 0)
    parts = min(world_size, total)
    ranges = _partition_ranges(total, parts)
    s, e = ranges[rank]
    return slice(s, e)


def partition_collocation_batch(
    batch: CollocationBatch, rank: int, world_size: int
) -> tuple[CollocationBatch, dict[str, int]]:
    """Partition global CollocationBatch across world_size ranks with zero drops or duplicates."""
    if rank < 0 or rank >= world_size:
        raise ValueError(f"Invalid rank {rank} for world_size={world_size}.")

    s_int = _slice_pair(batch.z_interior.shape[0], rank, world_size)
    s_ic = _slice_pair(batch.z_ic.shape[0], rank, world_size)
    s_dir = _slice_pair(batch.z_dir.shape[0], rank, world_size)
    s_neu = _slice_pair(batch.z_neu.shape[0], rank, world_size)
    s_rob = _slice_pair(batch.z_rob.shape[0], rank, world_size)

    local = CollocationBatch(
        z_interior=batch.z_interior[s_int],
        q_tilde_src=batch.q_tilde_src[s_int],
        z_ic=batch.z_ic[s_ic],
        theta_0=batch.theta_0[s_ic],
        z_dir=batch.z_dir[s_dir],
        theta_b=batch.theta_b[s_dir],
        z_neu=batch.z_neu[s_neu],
        n_neu=batch.n_neu[s_neu],
        q_tilde_in=batch.q_tilde_in[s_neu],
        z_rob=batch.z_rob[s_rob],
        n_rob=batch.n_rob[s_rob],
        bi_rob=batch.bi_rob[s_rob],
        theta_inf=batch.theta_inf[s_rob],
    )
    global_counts = {
        "pde": int(batch.z_interior.shape[0]),
        "ic": int(batch.z_ic.shape[0]),
        "bc_dir": int(batch.z_dir.shape[0]),
        "bc_neu": int(batch.z_neu.shape[0]),
        "bc_rob": int(batch.z_rob.shape[0]),
    }
    return local, global_counts


def compute_sample_weighted_pinn_loss(
    model: PINNModel,
    local_batch: CollocationBatch,
    global_counts: dict[str, int],
    fo_max: float,
    cfg: PINNConfig,
    world_size: int,
) -> tuple[torch.Tensor, dict[str, torch.Tensor]]:
    """Compute rank-local loss scaled by (world_size * N_local / N_global) for exact DDP AVG equivalence."""
    if world_size < 1:
        raise ValueError(f"world_size must be >= 1, got {world_size}.")
    _, comps = compute_pinn_losses(model, local_batch, fo_max, cfg)
    local_counts = {
        "pde": int(local_batch.z_interior.shape[0]),
        "ic": int(local_batch.z_ic.shape[0]),
        "bc_dir": int(local_batch.z_dir.shape[0]),
        "bc_neu": int(local_batch.z_neu.shape[0]),
        "bc_rob": int(local_batch.z_rob.shape[0]),
    }

    def _w(key: str) -> float:
        g = global_counts[key]
        l = local_counts[key]
        if g == 0 or l == 0:
            return 0.0
        return float(world_size) * (float(l) / float(g))

    zero = torch.zeros((), dtype=comps["pde"].dtype, device=comps["pde"].device)
    l_pde = (_w("pde") * comps["pde"]) if _w("pde") > 0.0 else zero
    l_ic = (_w("ic") * comps["ic"]) if _w("ic") > 0.0 else zero
    l_bc = (
        ((_w("bc_dir") * comps["bc_dir"]) if _w("bc_dir") > 0.0 else zero)
        + ((_w("bc_neu") * comps["bc_neu"]) if _w("bc_neu") > 0.0 else zero)
        + ((_w("bc_rob") * comps["bc_rob"]) if _w("bc_rob") > 0.0 else zero)
    )
    weighted_total = cfg.w_pde * l_pde + cfg.w_ic * l_ic + cfg.w_bc * l_bc
    return weighted_total, comps


class _DDPLossWrapper(nn.Module):
    """Wraps HeatPINN + sample-weighted PINN loss cleanly for PyTorch DDP forward/backward hooks."""

    def __init__(self, inner: PINNModel, fo_max: float, cfg: PINNConfig, world_size: int) -> None:
        super().__init__()
        self.inner = inner
        self.fo_max = fo_max
        self.cfg = cfg
        self.world_size = world_size

    def forward(
        self, local_batch: CollocationBatch, global_counts: dict[str, int]
    ) -> tuple[torch.Tensor, dict[str, torch.Tensor]]:
        return compute_sample_weighted_pinn_loss(
            self.inner, local_batch, global_counts, self.fo_max, self.cfg, self.world_size
        )


def _adam_cfg_for_benchmark(problem: ProblemSpec, config: PINNConfig | None) -> PINNConfig:
    cfg = config or PINNConfig.for_problem(problem, lbfgs_mode="never")
    if cfg.lbfgs_mode != "never":
        return cfg.model_copy(update={"lbfgs_mode": "never"})
    return cfg


def train_seq_cpu(
    problem: ProblemSpec,
    config: PINNConfig | None = None,
    telemetry_interval_s: float = 0.05,
) -> ParallelTrainingResult:
    """Single-process single-thread CPU baseline pinned to one P-core (Adam cosine decay)."""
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
        cfg = _adam_cfg_for_benchmark(problem, config)
        set_seed(cfg.seed)
        scaling = problem.compute_scaling()
        batch_f64 = sample_collocation_batch(
            problem, cfg.n_interior, cfg.n_ic, cfg.n_bc_per_face, seed=cfg.seed, scaling=scaling,
            t_power=cfg.t_sample_power,
        )
        batch = batch_f64.to(torch.device("cpu"), torch.float32)

        model = build_pinn_model(problem.dimension, cfg, problem=problem)
        init_sha = _state_dict_sha256(model)
        optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr)
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
            optimizer, T_max=cfg.adam_steps, eta_min=cfg.eta_min
        )

        history: list[dict[str, float]] = []
        mon = TelemetryMonitor(interval_s=telemetry_interval_s, monitor_gpu=False).start()
        try:
            t0 = time.perf_counter()
            model.train()
            for step in range(1, cfg.adam_steps + 1):
                optimizer.zero_grad(set_to_none=True)
                loss, comps = compute_pinn_losses(model, batch, scaling.Fo_max, cfg)
                if not torch.isfinite(loss):
                    raise FloatingPointError(f"Non-finite loss in train_seq_cpu at step {step}: {loss}")
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=cfg.grad_clip_norm)
                optimizer.step()
                scheduler.step()
                if step == 1 or step % cfg.log_interval == 0 or step == cfg.adam_steps:
                    history.append(
                        {
                            "step": float(step),
                            "elapsed_s": time.perf_counter() - t0,
                            **{k: float(v.detach().cpu()) for k, v in comps.items()},
                        }
                    )
            t1 = time.perf_counter()
        finally:
            tel = mon.stop(use_cuda=False)
        _, final_comps = compute_pinn_losses(model, batch, scaling.Fo_max, cfg, create_graph=False)
        global_counts = {
            "pde": int(batch.z_interior.shape[0]),
            "ic": int(batch.z_ic.shape[0]),
            "bc_dir": int(batch.z_dir.shape[0]),
            "bc_neu": int(batch.z_neu.shape[0]),
            "bc_rob": int(batch.z_rob.shape[0]),
        }
        return ParallelTrainingResult(
            mode="train_seq_cpu",
            model=model,
            config=cfg,
            workers=1,
            torch_num_threads=1,
            affinity_ids=active_aff,
            init_weights_sha256=init_sha,
            startup_elapsed_s=0.0,
            train_elapsed_s=t1 - t0,
            total_elapsed_s=t1 - t0,
            history=history,
            final_losses={k: float(v.detach().cpu()) for k, v in final_comps.items()},
            telemetry=tel,
            global_counts=global_counts,
            optimizer_note="P-core pinned Adam cosine decay (float32, TF32 off); L-BFGS excluded for DDP parity.",
        )
    finally:
        torch.set_num_threads(prev_threads)
        restore_cpu_affinity(saved_aff)


def _ddp_cpu_worker(
    rank: int,
    world_size: int,
    init_file: str,
    dimension: int,
    fo_max: float,
    cfg: PINNConfig,
    batch_cpu_f32: CollocationBatch,
    threads_per_worker: int,
    core_id: int | None,
    out_q: Any,
    step_params: dict[str, Any] | None = None,
) -> None:
    """Worker entrypoint for Windows 'spawn' Gloo DDP CPU data-parallel PINN training."""
    try:
        os.environ["OMP_NUM_THREADS"] = str(threads_per_worker)
        os.environ["MKL_NUM_THREADS"] = str(threads_per_worker)
        torch.set_num_threads(threads_per_worker)
        _set_interop_single_thread()
        enforce_tf32_off()
        if core_id is not None:
            apply_process_cpu_affinity([core_id])

        dist.init_process_group(
            backend="gloo",
            init_method=f"file:///{init_file.replace(os.sep, '/')}",
            rank=rank,
            world_size=world_size,
            timeout=timedelta(seconds=60),
        )
        try:
            set_seed(cfg.seed)
            local_batch, global_counts = partition_collocation_batch(batch_cpu_f32, rank, world_size)
            base_model = build_pinn_model(dimension, cfg, step_params=step_params)
            init_sha = _state_dict_sha256(base_model)

            ddp_wrapper = torch.nn.parallel.DistributedDataParallel(
                _DDPLossWrapper(base_model, fo_max, cfg, world_size),
                find_unused_parameters=False,
            )
            optimizer = torch.optim.Adam(ddp_wrapper.parameters(), lr=cfg.lr)
            scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
                optimizer, T_max=cfg.adam_steps, eta_min=cfg.eta_min
            )

            dist.barrier()
            t0 = time.perf_counter()
            history: list[dict[str, float]] = []
            ddp_wrapper.train()
            for step in range(1, cfg.adam_steps + 1):
                optimizer.zero_grad(set_to_none=True)
                w_loss, comps = ddp_wrapper(local_batch, global_counts)
                if not torch.isfinite(w_loss):
                    raise FloatingPointError(f"Non-finite DDP loss on rank {rank} at step {step}")
                w_loss.backward()
                torch.nn.utils.clip_grad_norm_(base_model.parameters(), max_norm=cfg.grad_clip_norm)
                optimizer.step()
                scheduler.step()
                if rank == 0 and (step == 1 or step % cfg.log_interval == 0 or step == cfg.adam_steps):
                    history.append(
                        {
                            "step": float(step),
                            "elapsed_s": time.perf_counter() - t0,
                            **{k: float(v.detach().cpu()) for k, v in comps.items()},
                        }
                    )
            dist.barrier()
            t1 = time.perf_counter()

            if rank == 0:
                _, full_comps = compute_pinn_losses(
                    base_model, batch_cpu_f32, fo_max, cfg, create_graph=False
                )
                out_q.put(
                    {
                        "ok": True,
                        # NumPy copies the values into the message. A tensor would be shared memory, which on Linux
                        # is gone if this process exits before the parent has read it.
                        "state_dict": {k: v.detach().cpu().numpy() for k, v in base_model.state_dict().items()},
                        "init_sha": init_sha,
                        "train_elapsed_s": t1 - t0,
                        "history": history,
                        "final_losses": {k: float(v.detach().cpu()) for k, v in full_comps.items()},
                        "global_counts": global_counts,
                    }
                )
            else:
                out_q.put({"ok": True, "rank": rank, "init_sha": init_sha})
        finally:
            if dist.is_initialized():
                dist.destroy_process_group()
    except Exception as exc:
        out_q.put({"ok": False, "rank": rank, "error": f"{type(exc).__name__}: {exc}"})
        raise


def train_ddp_cpu(
    problem: ProblemSpec,
    config: PINNConfig | None = None,
    world_size: int = 4,
    threads_per_worker: int = 1,
    p_core_only: bool = True,
    telemetry_interval_s: float = 0.05,
) -> ParallelTrainingResult:
    """Data-parallel multi-process CPU training using PyTorch DDP (Gloo backend, sample-weighted)."""
    enforce_tf32_off()
    cfg = _adam_cfg_for_benchmark(problem, config)
    set_seed(cfg.seed)
    scaling = problem.compute_scaling()
    batch_f32 = sample_collocation_batch(
        problem, cfg.n_interior, cfg.n_ic, cfg.n_bc_per_face, seed=cfg.seed, scaling=scaling,
        t_power=cfg.t_sample_power,
    ).to(torch.device("cpu"), torch.float32)
    step_params = asdict(resolve_step_lift_params(problem)) if cfg.model_type == "step_lifted" else None

    topo = detect_cpu_topology()
    core_ids = (
        list(topo.p_core_physical_ids[:world_size])
        if p_core_only and world_size <= len(topo.p_core_physical_ids)
        else [None] * world_size
    )

    ctx = mp.get_context("spawn")
    out_q = ctx.Queue()
    mon = TelemetryMonitor(interval_s=telemetry_interval_s, monitor_gpu=False).start()
    t_total0 = time.perf_counter()

    try:
        with tempfile.TemporaryDirectory() as td:
            init_file = str(Path(td) / "ddp_gloo_rendezvous")
            procs = [
                ctx.Process(
                    target=_ddp_cpu_worker,
                    args=(
                        r,
                        world_size,
                        init_file,
                        problem.dimension,
                        scaling.Fo_max,
                        cfg,
                        batch_f32,
                        threads_per_worker,
                        core_ids[r],
                        out_q,
                        step_params,
                    ),
                )
                for r in range(world_size)
            ]
            msgs: list[dict[str, Any]] = []
            try:
                for p in procs:
                    p.start()
                deadline = time.perf_counter() + 1800.0
                while len(msgs) < world_size:
                    try:
                        msg = out_q.get(timeout=0.1)
                        msgs.append(msg)
                        if not msg.get("ok"):
                            raise RuntimeError(f"DDP training worker error: {msg}")
                        continue
                    except queue.Empty:
                        pass  # nothing yet: check below that the workers are still alive
                    for p in procs:
                        if p.exitcode not in (None, 0):
                            # Drain any remaining error payload before raising
                            while not out_q.empty():
                                m = out_q.get_nowait()
                                if not m.get("ok"):
                                    raise RuntimeError(f"DDP training worker error: {m}")
                            raise RuntimeError(f"DDP worker exited abnormally with code {p.exitcode}.")
                    if time.perf_counter() > deadline:
                        raise TimeoutError("DDP training timed out after 1800s.")
                for p in procs:
                    p.join(timeout=30)
                    if p.exitcode != 0:
                        raise RuntimeError(f"DDP worker exited with code {p.exitcode}.")
            except BaseException:  # Ctrl+C too: a worker left behind would wait for its peers for ever
                for p in procs:
                    if p.is_alive():
                        p.terminate()
                        p.join(timeout=5)
                        if p.is_alive():
                            p.kill()
                            p.join(timeout=2)
                raise
    finally:
        tel = mon.stop(use_cuda=False)
        try:
            out_q.close()
            out_q.join_thread()
        except Exception as exc:
            log.warning("the training queue was not closed cleanly (%s)", type(exc).__name__)

    t_total1 = time.perf_counter()
    rank0 = next(m for m in msgs if "state_dict" in m)
    shas = {m["init_sha"] for m in msgs}
    if len(shas) != 1:
        raise RuntimeError(f"Initial weights diverged across DDP ranks: {shas}")

    model = build_pinn_model(problem.dimension, cfg, problem=problem, step_params=step_params)
    model.load_state_dict({k: torch.from_numpy(v) for k, v in rank0["state_dict"].items()}, strict=True)
    train_s = float(rank0["train_elapsed_s"])
    total_s = t_total1 - t_total0
    return ParallelTrainingResult(
        mode="train_ddp_cpu",
        model=model,
        config=cfg,
        workers=world_size,
        torch_num_threads=threads_per_worker,
        affinity_ids=[c for c in core_ids if c is not None],
        init_weights_sha256=rank0["init_sha"],
        startup_elapsed_s=max(0.0, total_s - train_s),
        train_elapsed_s=train_s,
        total_elapsed_s=total_s,
        history=rank0["history"],
        final_losses=rank0["final_losses"],
        telemetry=tel,
        global_counts=rank0["global_counts"],
        optimizer_note="PyTorch DDP (Gloo backend) with sample-count loss weighting (world_size * N_local / N_global); L-BFGS excluded cleanly.",
    )


def train_cuda_gpu(
    problem: ProblemSpec,
    config: PINNConfig | None = None,
    telemetry_interval_s: float = 0.05,
) -> ParallelTrainingResult:
    """Single-GPU RTX 5070 Adam training baseline matching CPU Adam schedule for fair comparison."""
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA requested for train_cuda_gpu, but torch.cuda.is_available() is False.")
    enforce_tf32_off()
    dev = torch.device("cuda")
    saved_aff = get_process_cpu_affinity()
    topo = detect_cpu_topology()
    # Kernel launches are issued by one host thread; keep it off E-cores so 1D (launch-bound) timing is stable
    active_aff = apply_process_cpu_affinity(list(topo.p_core_all_logical_ids)) if topo.e_core_ids else saved_aff
    try:
        return _train_cuda_gpu_pinned(problem, config, telemetry_interval_s, dev, active_aff)
    finally:
        restore_cpu_affinity(saved_aff)


def _train_cuda_gpu_pinned(
    problem: ProblemSpec,
    config: PINNConfig | None,
    telemetry_interval_s: float,
    dev: torch.device,
    active_aff: list[int],
) -> ParallelTrainingResult:
    cfg = _adam_cfg_for_benchmark(problem, config)
    set_seed(cfg.seed)
    scaling = problem.compute_scaling()

    t_setup0 = time.perf_counter()
    batch_f64 = sample_collocation_batch(
        problem, cfg.n_interior, cfg.n_ic, cfg.n_bc_per_face, seed=cfg.seed, scaling=scaling,
        t_power=cfg.t_sample_power,
    )
    batch = batch_f64.to(device=dev, dtype=torch.float32)

    model = build_pinn_model(problem.dimension, cfg, problem=problem)
    init_sha = _state_dict_sha256(model)
    model = model.to(device=dev, dtype=torch.float32)
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, T_max=cfg.adam_steps, eta_min=cfg.eta_min
    )
    torch.cuda.reset_peak_memory_stats(dev)
    torch.cuda.synchronize(dev)
    t_setup1 = time.perf_counter()

    mon = TelemetryMonitor(interval_s=telemetry_interval_s, monitor_gpu=True).start()
    try:
        torch.cuda.synchronize(dev)
        t0 = time.perf_counter()
        history: list[dict[str, float]] = []
        model.train()
        for step in range(1, cfg.adam_steps + 1):
            optimizer.zero_grad(set_to_none=True)
            loss, comps = compute_pinn_losses(model, batch, scaling.Fo_max, cfg)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=cfg.grad_clip_norm)
            optimizer.step()
            scheduler.step()
            if step == 1 or step % cfg.log_interval == 0 or step == cfg.adam_steps:
                if not torch.isfinite(loss):
                    raise FloatingPointError(f"Non-finite loss in train_cuda_gpu at step {step}: {loss}")
                torch.cuda.synchronize(dev)
                history.append(
                    {
                        "step": float(step),
                        "elapsed_s": time.perf_counter() - t0,
                        **{k: float(v.detach().cpu()) for k, v in comps.items()},
                    }
                )
        torch.cuda.synchronize(dev)
        t1 = time.perf_counter()
    finally:
        tel = mon.stop(use_cuda=True)

    _, final_comps = compute_pinn_losses(model, batch, scaling.Fo_max, cfg, create_graph=False)
    global_counts = {
        "pde": int(batch.z_interior.shape[0]),
        "ic": int(batch.z_ic.shape[0]),
        "bc_dir": int(batch.z_dir.shape[0]),
        "bc_neu": int(batch.z_neu.shape[0]),
        "bc_rob": int(batch.z_rob.shape[0]),
    }
    return ParallelTrainingResult(
        mode="train_cuda_gpu",
        model=model,
        config=cfg,
        workers=1,
        torch_num_threads=torch.get_num_threads(),
        affinity_ids=active_aff,
        init_weights_sha256=init_sha,
        startup_elapsed_s=t_setup1 - t_setup0,
        train_elapsed_s=t1 - t0,
        total_elapsed_s=(t1 - t0) + (t_setup1 - t_setup0),
        history=history,
        final_losses={k: float(v.detach().cpu()) for k, v in final_comps.items()},
        telemetry=tel,
        global_counts=global_counts,
        optimizer_note="Single-GPU CUDA SIMT kernel parallelism (Adam float32, TF32 off); periodic finiteness check at log_interval.",
    )
