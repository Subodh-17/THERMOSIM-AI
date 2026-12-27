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

from scipy.interpolate import CubicSpline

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
COARSER = ((10, 10), (10, 5), (5, 5), (5, 4), (5, 2), (4, 4), (4, 2), (2, 2), (4, 1), (2, 1), (1, 1))  # grid spacing in space and time, coarsest first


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


def _solve_coarse(problem, x, y, t, f_space: int, f_time: int) -> np.ndarray:
    """Direct solve on every f-th grid point, then cubic interpolation to the full grid."""
    nx, ny, nt = (len(x) - 1) // f_space + 1, None if y is None else (len(y) - 1) // f_space + 1, (len(t) - 1) // f_time + 1
    field = solve_reference(problem, nx=nx, ny=ny, nt=nt).T
    for axis, (points, f) in enumerate([(t, f_time), (x, f_space)] + ([] if y is None else [(y, f_space)])):
        if f > 1:
            field = CubicSpline(points[::f], field, axis=axis)(points)
    return field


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

    # The fair speed question: how fast is the direct solver when it only has to be as accurate as the network?
    reference, reference_source = _reference(problem, x, y, t)
    t_base = problem.compute_scaling().T_base
    allowed = compute_error_metrics(methods["pinn_gpu"](), reference, t_base=t_base).relative_l2_delta_t
    f_space, f_time = next(
        f for f in COARSER
        if f == (1, 1) or compute_error_metrics(_solve_coarse(problem, x, y, t, *f), reference, t_base=t_base).relative_l2_delta_t <= allowed
    )
    methods["direct_cpu_same_error"] = lambda: _solve_coarse(problem, x, y, t, f_space, f_time)

    seconds: dict[str, list[float]] = {name: [] for name in methods}
    fields: dict[str, np.ndarray] = {}
    names = list(methods)
    for i in range(ROUNDS + 1):  # the first round is the cold one
        for name in names[i % len(names):] + names[: i % len(names)]:
            start = time.perf_counter()
            fields[name] = methods[name]()
            seconds[name].append(time.perf_counter() - start)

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
        "same_error_grid": {"every_nth_point": f_space, "every_nth_time": f_time},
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
