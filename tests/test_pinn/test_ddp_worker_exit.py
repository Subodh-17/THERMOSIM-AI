"""A finished DDP worker must not leave Gloo threads behind: one that is still cleaning up when Python shuts down aborts it (exit code -6)."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]

# In its own process, because the worker changes process-wide torch settings.
WORKER = """
import queue, sys, psutil, torch, torch.distributed as dist
from thermosim.parallel.training import _ddp_cpu_worker
from thermosim.physics import get_canonical_case
from thermosim.pinn import PINNConfig
from thermosim.pinn.sampling import sample_collocation_batch

destroy, threads, before = dist.destroy_process_group, psutil.Process().num_threads, []
def counted():
    before.append(threads())
    destroy()
dist.destroy_process_group = counted

prob = get_canonical_case("Case-1A")
cfg = PINNConfig.for_problem(prob, hidden_layers=(8, 8), n_interior=64, n_ic=16, n_bc_per_face=16, adam_steps=2, lbfgs_mode="never")
scaling, out = prob.compute_scaling(), queue.Queue()
batch = sample_collocation_batch(prob, 64, 16, 16, seed=0, scaling=scaling).to(torch.device("cpu"), torch.float32)
_ddp_cpu_worker(0, 1, sys.argv[1], prob.dimension, scaling.Fo_max, cfg, batch, 1, None, out)
assert out.get_nowait()["ok"]
print("THREADS", before[0], threads())
"""


def test_finished_worker_leaves_no_gloo_threads(tmp_path: Path) -> None:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    run = subprocess.run(
        [sys.executable, "-c", WORKER, str(tmp_path / "rendezvous")], env=env, capture_output=True, text=True, timeout=120, check=False
    )
    assert run.returncode == 0, run.stderr[-2000:]
    before, after = map(int, run.stdout.split("THREADS")[1].split())
    assert after < before, f"Gloo threads outlived the worker: {before} before destroy_process_group(), {after} after the worker returned"


# Run as a script, because a spawned worker imports the script again: that is how the failure reaches it.
FAILURE = """
import _thread, os, sys, threading, time
import psutil
import thermosim.parallel.training as training
from thermosim.physics import get_canonical_case
from thermosim.pinn import PINNConfig

mode, real = sys.argv[1], training._ddp_cpu_worker

def failing_worker(rank, *args):
    if mode == "error" and rank == 1:
        args = (*args[:4], None, *args[5:])  # no settings: this worker fails while the other one waits for it
    if mode == "killed" and rank == 1:
        os._exit(77)  # what the parent sees when the system kills a worker: an exit code and no message
    if mode == "cancelled":
        time.sleep(40)
    real(rank, *args)

if __name__ == "__main__":
    training._ddp_cpu_worker = failing_worker
    if mode == "cancelled":
        threading.Timer(4, _thread.interrupt_main).start()  # Ctrl+C
    prob = get_canonical_case("Case-1A")
    cfg = PINNConfig.for_problem(prob, hidden_layers=(8, 8), n_interior=64, n_ic=16, n_bc_per_face=16, adam_steps=2, lbfgs_mode="never")
    try:
        for _ in range(3):
            training.train_ddp_cpu(prob, cfg, world_size=2)
        print("RESULT finished")
    except BaseException as exc:
        print("RESULT", type(exc).__name__, exc)
    print("LEFT", sum("spawn_main" in " ".join(p.cmdline()) for p in psutil.Process().children(recursive=True) if p.is_running()), flush=True)
"""


@pytest.mark.parametrize(
    ("mode", "result"),
    [
        ("repeated", "RESULT finished"),
        ("error", "RESULT RuntimeError DDP training worker error: {'ok': False, 'rank': 1, 'error': "),
        ("killed", "RESULT RuntimeError DDP worker exited abnormally with code 77"),
        ("cancelled", "RESULT KeyboardInterrupt"),
    ],
)
def test_no_worker_outlives_the_training(tmp_path: Path, mode: str, result: str) -> None:
    """Whatever ends the training, the caller learns why and every worker process is gone."""
    script = tmp_path / "train.py"
    script.write_text(FAILURE, encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    run = subprocess.run([sys.executable, str(script), mode], env=env, capture_output=True, text=True, timeout=120, check=False)
    assert run.returncode == 0, run.stderr[-2000:]
    assert result in run.stdout, run.stdout + run.stderr[-2000:]
    assert "LEFT 0" in run.stdout, run.stdout
