"""How much of the recorded Case-2B error belongs to the reference solver rather than to the network?

Case-2B has no exact solution, so the network is scored against Crank-Nicolson at 101 x 101 points and 5 s steps. This script solves the case on a
much finer grid and measures both against it. It changes no recorded evidence; it writes case2b_reference_error.json next to itself.

    python experiments/pinn/case2b_reference_error.py            (about 15 seconds, CPU)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from thermosim.physics.cases import get_canonical_case  # noqa: E402
from thermosim.reference import solve_reference  # noqa: E402

NY = 21  # keeps the fine solve small; `grid_check` in the output says what the missing points in y are worth


def solve(nx: int, nt: int, ny: int = NY) -> np.ndarray:
    """Case-2B on the 101 x 21 points and 201 times shared by every run."""
    sol = solve_reference(get_canonical_case("Case-2B"), nx=nx, ny=ny, nt=nt)
    return sol.T[:: (nt - 1) // 200, :: (nx - 1) // 100, :: (ny - 1) // (NY - 1)]


def errors(field: np.ndarray, truth: np.ndarray) -> dict[str, float]:
    e = np.abs(field - truth)
    return {
        "relative_l2_percent": round(float(np.linalg.norm(field - truth) / np.linalg.norm(truth - 300.0) * 100), 3),
        "max_t0_K": round(float(e[0].max()), 2),  # initial condition error against exact IC
        "max_all_t_K": round(float(e.max()), 2),  # maximum across all times including t = 0
        "max_K": round(float(e[1:].max()), 2),  # t >= 5 s (excludes t = 0 initial condition)
        "max_from_10s_K": round(float(e[2:].max()), 2),
        "max_from_50s_K": round(float(e[10:].max()), 2),
    }


def network() -> np.ndarray:
    import torch

    from thermosim.pinn.evaluate import predict_T_grid
    from thermosim.pinn.model import load_pinn_checkpoint

    prob = get_canonical_case("Case-2B")
    model, _, _ = load_pinn_checkpoint(ROOT / "experiments/pinn/outputs/Case-2B", problem=prob, device="cpu", dtype=torch.float64)
    axes = np.linspace(0, prob.Lx, 101), np.linspace(0, prob.Ly, NY), np.linspace(0, prob.t_max, 201)
    return predict_T_grid(model, prob, *axes, torch.device("cpu"), torch.float64)


if __name__ == "__main__":
    fine, coarser = solve(401, 1601), solve(201, 801)
    out = {
        "fine_grid": "401 x 21 points, 1601 times",
        "fine_grid_own_uncertainty_K": round(float(np.abs(fine - coarser)[1:].max()), 2),
        "grid_check_101_vs_21_points_in_y_K": round(float(np.abs(solve(101, 201, 101) - solve(101, 201))[1:].max()), 4),
        "recorded_reference_101x101x201": errors(solve(101, 201), fine),
        "network": errors(network(), fine),
    }
    Path(__file__).with_suffix(".json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
