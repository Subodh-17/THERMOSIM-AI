"""Closed-form analytical reference solutions per REFERENCE_SOLVER_SPECIFICATION.md Sec. 1."""

from __future__ import annotations

import numpy as np
from scipy.optimize import brentq

from thermosim.physics.problem import ProblemSpec

ANALYTICAL_CASE_IDS: tuple[str, ...] = ("Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A")


def solve_case_0_analytical(x: np.ndarray, t: np.ndarray, alpha: float = 0.4) -> np.ndarray:
    """DeepXDE 1D parity exact solution u(x, t) = exp(-pi^2 * alpha * t) * sin(pi * x)."""
    T_grid, X_grid = np.meshgrid(t, x, indexing="ij")
    return np.exp(-(np.pi**2) * alpha * T_grid) * np.sin(np.pi * X_grid)


def _robin_eigenvalues(bi: float, n_eig: int) -> np.ndarray:
    """Find first n_eig positive roots of lambda * sin(lambda) - Bi * cos(lambda) = 0."""
    roots = np.empty(n_eig, dtype=np.float64)
    for m in range(1, n_eig + 1):
        a = (m - 1) * np.pi
        b = (m - 0.5) * np.pi
        roots[m - 1] = brentq(lambda lam: lam * np.sin(lam) - bi * np.cos(lam), a, b, xtol=1e-14)
    return roots


def solve_case_1a_analytical(
    x: np.ndarray,
    t: np.ndarray,
    L: float = 0.2,
    k: float = 50.0,
    alpha: float = 50.0 / (7850.0 * 460.0),
    h: float = 500.0,
    T0: float = 400.0,
    T_inf: float = 300.0,
    n_eig: int = 100,
) -> np.ndarray:
    """1D slab with insulated left boundary and Robin cooling on right boundary."""
    t_arr = np.asarray(t, dtype=np.float64)
    if h == 0.0:
        return np.full((t_arr.shape[0], x.shape[0]), T0, dtype=np.float64)
    bi = h * L / k
    lambdas = _robin_eigenvalues(bi, n_eig)
    coeffs = (T0 - T_inf) * (4.0 * np.sin(lambdas)) / (2.0 * lambdas + np.sin(2.0 * lambdas))

    # Shape: (M, Nx) and (M, Nt)
    cos_terms = np.cos(lambdas[:, None] * (x[None, :] / L))
    exp_terms = np.exp(-((lambdas[:, None] / L) ** 2) * alpha * t_arr[None, :])
    out = T_inf + np.einsum("m,mx,mt->tx", coeffs, cos_terms, exp_terms)
    out[t_arr == 0.0] = T0
    return out


def solve_case_1b_analytical(
    x: np.ndarray,
    t: np.ndarray,
    L: float = 0.5,
    alpha: float = 50.0 / (7850.0 * 460.0),
    T_mean: float = 350.0,
    delta_T0: float = 50.0,
) -> np.ndarray:
    """1D insulated cosine redistribution exact solution."""
    T_grid, X_grid = np.meshgrid(t, x, indexing="ij")
    return T_mean + delta_T0 * np.exp(-((np.pi / L) ** 2) * alpha * T_grid) * np.cos(np.pi * X_grid / L)


def solve_case_1c_analytical(
    x: np.ndarray,
    t: np.ndarray,
    L: float = 0.5,
    alpha: float = 401.0 / (8960.0 * 385.0),
    T0: float = 300.0,
    TL: float = 400.0,
    TR: float = 300.0,
    n_modes: int = 250,
    t_min: float = 0.5,
) -> np.ndarray:
    """1D step-Dirichlet Fourier sine series evaluated at t=0 (exact T0) or t >= t_min."""
    t_arr = np.asarray(t, dtype=np.float64)
    nonzero_pos = t_arr[t_arr > 0.0]
    if nonzero_pos.size > 0 and float(np.min(nonzero_pos)) < t_min:
        raise ValueError(
            f"Case-1C series evaluation requires t == 0 or t >= t_min={t_min}s to avoid Gibbs ringing; "
            f"got min positive t={float(np.min(nonzero_pos))}s."
        )

    modes = np.arange(1, n_modes + 1, dtype=np.float64)
    sign_m = (-1.0) ** modes
    bm = (2.0 / (modes * np.pi)) * ((T0 - TL) * (1.0 - sign_m) + (TR - TL) * sign_m)

    steady = TL + (TR - TL) * (x / L)
    sin_terms = np.sin(modes[:, None] * np.pi * x[None, :] / L)

    out = np.empty((t_arr.shape[0], x.shape[0]), dtype=np.float64)
    for idx, tv in enumerate(t_arr):
        if tv == 0.0:
            out[idx] = T0
        else:
            decay = np.exp(-((modes * np.pi / L) ** 2) * alpha * tv)
            out[idx] = steady + (bm * decay) @ sin_terms
    return out


def solve_case_2a_analytical(
    x: np.ndarray,
    y: np.ndarray,
    t: np.ndarray,
    Lx: float = 0.4,
    Ly: float = 0.3,
    alpha: float = 50.0 / (7850.0 * 460.0),
    T_wall: float = 300.0,
    delta_T0: float = 100.0,
) -> np.ndarray:
    """2D rectangular plate sinusoidal decay exact solution with shape (Nt, Nx, Ny)."""
    T_grid, X_grid, Y_grid = np.meshgrid(t, x, y, indexing="ij")
    rate = alpha * (np.pi**2) * (1.0 / (Lx**2) + 1.0 / (Ly**2))
    return T_wall + delta_T0 * np.sin(np.pi * X_grid / Lx) * np.sin(np.pi * Y_grid / Ly) * np.exp(
        -rate * T_grid
    )


def evaluate_analytical(
    problem: ProblemSpec,
    x: np.ndarray,
    t: np.ndarray,
    y: np.ndarray | None = None,
) -> np.ndarray:
    """Dispatch closed-form analytical solution for supported canonical problems."""
    cid = problem.case_id
    alpha = problem.material.alpha
    if cid == "Case-0":
        return solve_case_0_analytical(x, t, alpha=alpha)
    if cid == "Case-1A":
        rb = problem.bcs["right"]
        if rb.fn is not None or rb.t_inf is None:
            raise ValueError(
                "evaluate_analytical('Case-1A') requires a constant scalar Robin t_inf; callable bc.fn is not supported."
            )
        return solve_case_1a_analytical(
            x,
            t,
            L=problem.Lx,
            k=problem.material.k,
            alpha=alpha,
            h=rb.h,
            T0=float(problem.eval_ic(np.array([0.0]))[0]),
            T_inf=float(rb.t_inf),
        )
    if cid == "Case-1B":
        return solve_case_1b_analytical(x, t, L=problem.Lx, alpha=alpha)
    if cid == "Case-1C":
        lb = problem.bcs["left"]
        rb = problem.bcs["right"]
        if lb.fn is not None or rb.fn is not None or lb.value is None or rb.value is None:
            raise ValueError(
                "evaluate_analytical('Case-1C') requires constant scalar Dirichlet boundary values; callable bc.fn is not supported."
            )
        return solve_case_1c_analytical(
            x,
            t,
            L=problem.Lx,
            alpha=alpha,
            T0=float(problem.eval_ic(np.array([0.0]))[0]),
            TL=float(lb.value),
            TR=float(rb.value),
        )
    if cid == "Case-2A":
        assert y is not None and problem.Ly is not None
        return solve_case_2a_analytical(
            x, t=t, y=y, Lx=problem.Lx, Ly=problem.Ly, alpha=alpha
        )
    raise ValueError(f"No closed-form analytical solution defined for '{cid}'.")
