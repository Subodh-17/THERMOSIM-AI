"""Time the direct solver and the trained PINN on the same grids, in one run on one computer. No training.

Each timing starts with the problem (or the loaded network) in memory and ends with the full temperature
field in CPU memory, so GPU transfers count. The methods take turns within every round, so a change in clock
speed or background load reaches all of them. Results go to ``outputs/solver_comparison.json``.

Usage: python experiments/benchmarks/run_solver_comparison.py
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import sys
import time

import numpy as np
import scipy
import torch

from thermosim.parallel.benchmark import _host_env_summary
from thermosim.parallel.results import summarize_timings
from thermosim.physics import get_canonical_case
from thermosim.physics.metrics import compute_error_metrics
from thermosim.pinn.config import enforce_tf32_off
from thermosim.pinn.evaluate import predict_T_grid
from thermosim.pinn.model import load_pinn_checkpoint
from thermosim.reference.analytical import evaluate_analytical
from thermosim.reference.crank_nicolson import solve_reference

ROOT = Path(__file__).resolve().parents[2]
CHECKPOINTS = ROOT / "experiments" / "pinn" / "outputs"
OUT = ROOT / "experiments" / "benchmarks" / "outputs" / "solver_comparison.json"
CASES = ("Case-0", "Case-1A", "Case-1B", "Case-2A", "Case-2B")
ROUNDS = 9


def _cpu_name() -> str:
    if sys.platform == "win32":
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
    return platform.processor()


def _reference(problem, x, y, t) -> tuple[np.ndarray, str]:
    if problem.case_id != "Case-2B":
        return evaluate_analytical(problem, x, t, y=y), "closed-form solution"
    fine = solve_reference(problem, nx=2 * len(x) - 1, ny=2 * len(y) - 1, nt=2 * len(t) - 1)
    return fine.T[::2, ::2, ::2], "direct solver on a grid twice as fine in space and time"


def run_case(case_id: str) -> dict:
    problem = get_canonical_case(case_id)
    nx, ny, nt = (201, None, 201) if problem.dimension == 1 else (101, 101, 201)
    x = np.linspace(0.0, problem.Lx, nx)
    y = None if ny is None else np.linspace(0.0, float(problem.Ly), ny)
    t = np.linspace(0.0, problem.t_max, nt)

    methods = {"direct_cpu": lambda: solve_reference(problem, nx=nx, ny=ny, nt=nt).T}
    for name, device in (("pinn_cpu", "cpu"), ("pinn_gpu", "cuda")):
        model, _, _ = load_pinn_checkpoint(CHECKPOINTS / case_id, problem=problem, device=device, dtype=torch.float32)
        methods[name] = lambda m=model, d=torch.device(device): predict_T_grid(m, problem, x, y, t, d, torch.float32)

    seconds: dict[str, list[float]] = {name: [] for name in methods}
    fields: dict[str, np.ndarray] = {}
    names = list(methods)
    for i in range(ROUNDS + 1):  # the first round is the cold one
        for name in names[i % len(names):] + names[: i % len(names)]:
            start = time.perf_counter()
            fields[name] = methods[name]()
            seconds[name].append(time.perf_counter() - start)

    reference, reference_source = _reference(problem, x, y, t)
    t_base = problem.compute_scaling().T_base
    results = {}
    for name, field in fields.items():
        error = compute_error_metrics(field, reference, t_base=t_base)
        stats = summarize_timings(seconds[name][0], seconds[name][1:])
        results[name] = {
            "cold_s": stats.cold_s,
            "warm_samples_s": stats.warm_samples_s,
            "median_s": stats.median_s,
            "min_s": stats.min_s,
            "max_s": stats.max_s,
            "relative_l2_delta_t": error.relative_l2_delta_t,
            "l_inf": error.l_inf,
        }
    metrics = json.loads((CHECKPOINTS / case_id / "metrics.json").read_text(encoding="utf-8"))
    return {
        "case_id": case_id,
        "grid": {"nx": nx, "ny": ny, "nt": nt},
        "n_points": int(reference.size),
        "error_against": reference_source,
        "checkpoint_sha256": hashlib.sha256((CHECKPOINTS / case_id / "model.pt").read_bytes()).hexdigest(),
        "training": {"elapsed_s": metrics["total_elapsed_s"], "device": metrics["device"], "note": "from metrics.json, an earlier run"},
        "methods": results,
    }


def main() -> None:
    if not torch.cuda.is_available():
        raise SystemExit("This comparison needs a CUDA GPU; nothing was written.")
    enforce_tf32_off()
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    result = {
        "started_utc": started,
        "environment": {
            **_host_env_summary(),
            "cpu_name": _cpu_name(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "torch_cpu_threads": torch.get_num_threads(),
        },
        "warm_rounds": ROUNDS,
        "timing_scope": "problem or loaded network in memory, to the full temperature field in CPU memory; "
        "excludes imports, checkpoint loading and training",
        "cases": [run_case(c) for c in CASES],
    }
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    for case in result["cases"]:
        for name, m in case["methods"].items():
            print(f"{case['case_id']:8} {name:10} median {m['median_s'] * 1000:8.1f} ms  [{m['min_s'] * 1000:.1f}-{m['max_s'] * 1000:.1f}]  "
                  f"rel L2 {m['relative_l2_delta_t'] * 100:.4f}%  largest {m['l_inf']:.4g}")


if __name__ == "__main__":
    main()
