"""1D and 2D Crank-Nicolson finite difference solvers with 2nd-order ghost nodes and Rannacher smoothing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import numpy as np
from scipy.linalg import solve_banded
from scipy.sparse import csc_matrix, eye
from scipy.sparse.linalg import splu

from thermosim.physics.problem import BoundaryCondition, ProblemSpec


@dataclass(frozen=True)
class ReferenceSolution:
    """Numerical FDM reference field and metadata."""

    x: np.ndarray
    y: np.ndarray | None
    t: np.ndarray
    T: np.ndarray
    metadata: dict[str, Any]


def _assemble_1d_operator(
    nx: int,
    dx: float,
    k: float,
    bc_left: BoundaryCondition,
    bc_right: BoundaryCondition,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build 1D discrete Laplacian L_bc (Nx x Nx) with 2nd-order ghost-node elimination.

    Returns (lower_diag, main_diag, upper_diag) of L_bc; Dirichlet rows are zeroed
    and handled directly via identity rows in the time-step matrix.
    """
    inv_dx2 = 1.0 / (dx * dx)
    main = np.full(nx, -2.0 * inv_dx2, dtype=np.float64)
    upper = np.full(nx - 1, inv_dx2, dtype=np.float64)
    lower = np.full(nx - 1, inv_dx2, dtype=np.float64)

    # Left node i = 0
    if bc_left.kind == "dirichlet":
        main[0] = 0.0
        upper[0] = 0.0
    elif bc_left.kind == "neumann":
        main[0] = -2.0 * inv_dx2
        upper[0] = 2.0 * inv_dx2
    else:  # robin
        main[0] = -2.0 * (1.0 + bc_left.h * dx / k) * inv_dx2
        upper[0] = 2.0 * inv_dx2

    # Right node i = nx - 1
    if bc_right.kind == "dirichlet":
        main[-1] = 0.0
        lower[-1] = 0.0
    elif bc_right.kind == "neumann":
        main[-1] = -2.0 * inv_dx2
        lower[-1] = 2.0 * inv_dx2
    else:  # robin
        main[-1] = -2.0 * (1.0 + bc_right.h * dx / k) * inv_dx2
        lower[-1] = 2.0 * inv_dx2

    return lower, main, upper


def _eval_1d_forcing(
    x: np.ndarray,
    t_val: float,
    dx: float,
    problem: ProblemSpec,
) -> np.ndarray:
    """Evaluate combined boundary flux forcing alpha*F_bc(t) + q'''(x, t)/(rho*cp)."""
    k = problem.material.k
    rho_cp = problem.material.rho * problem.material.cp
    alpha = problem.material.alpha
    g = problem.eval_source(x, t_val) / rho_cp

    bc_left = problem.bcs["left"]
    bc_right = problem.bcs["right"]
    if bc_left.kind == "neumann":
        val = float(bc_left.eval_value(np.array([[0.0]]), t_val)[0])
        g[0] += alpha * (2.0 / (k * dx)) * val
    elif bc_left.kind == "robin":
        t_inf = float(bc_left.eval_value(np.array([[0.0]]), t_val)[0])
        g[0] += alpha * (2.0 * bc_left.h / (k * dx)) * t_inf

    if bc_right.kind == "neumann":
        val = float(bc_right.eval_value(np.array([[problem.Lx]]), t_val)[0])
        g[-1] += alpha * (2.0 / (k * dx)) * val
    elif bc_right.kind == "robin":
        t_inf = float(bc_right.eval_value(np.array([[problem.Lx]]), t_val)[0])
        g[-1] += alpha * (2.0 * bc_right.h / (k * dx)) * t_inf

    return g


def _build_1d_banded(
    lower: np.ndarray,
    main: np.ndarray,
    upper: np.ndarray,
    coeff: float,
    left_dirichlet: bool,
    right_dirichlet: bool,
) -> np.ndarray:
    """Build banded storage for (I - coeff * L_bc) with Dirichlet identity rows."""
    nx = main.shape[0]
    ab = np.zeros((3, nx), dtype=np.float64)
    ab[1, :] = 1.0 - coeff * main
    ab[0, 1:] = -coeff * upper
    ab[2, :-1] = -coeff * lower
    if left_dirichlet:
        ab[1, 0] = 1.0
        ab[0, 1] = 0.0
    if right_dirichlet:
        ab[1, -1] = 1.0
        ab[2, -2] = 0.0
    return ab


def _apply_1d_operator(
    lower: np.ndarray,
    main: np.ndarray,
    upper: np.ndarray,
    vec: np.ndarray,
) -> np.ndarray:
    out = main * vec
    out[:-1] += upper * vec[1:]
    out[1:] += lower * vec[:-1]
    return out


def solve_1d_crank_nicolson(
    problem: ProblemSpec,
    nx: int = 201,
    nt: int = 201,
    check_abort: Callable[[], None] | None = None,
) -> ReferenceSolution:
    """Solve 1D transient heat conduction using 2nd-order Crank-Nicolson (with Rannacher start-up if discontinuous)."""
    if problem.dimension != 1:
        raise ValueError("solve_1d_crank_nicolson requires a 1D ProblemSpec.")
    if nx < 3 or nt < 2:
        raise ValueError(f"1D Crank-Nicolson requires nx >= 3 and nt >= 2, got nx={nx}, nt={nt}.")
    x = np.linspace(0.0, problem.Lx, nx, dtype=np.float64)
    t = np.linspace(0.0, problem.t_max, nt, dtype=np.float64)
    dx = float(x[1] - x[0])
    dt = float(t[1] - t[0])
    alpha = problem.material.alpha

    bc_left = problem.bcs["left"]
    bc_right = problem.bcs["right"]
    left_dir = bc_left.kind == "dirichlet"
    right_dir = bc_right.kind == "dirichlet"

    lower, main, upper = _assemble_1d_operator(nx, dx, problem.material.k, bc_left, bc_right)
    ab_cn = _build_1d_banded(lower, main, upper, 0.5 * alpha * dt, left_dir, right_dir)
    ab_be_half = (
        _build_1d_banded(lower, main, upper, alpha * (0.5 * dt), left_dir, right_dir)
        if problem.is_step_discontinuous
        else None
    )

    T_hist = np.empty((nt, nx), dtype=np.float64)
    T_curr = problem.eval_ic(x).astype(np.float64, copy=True)
    T_hist[0] = T_curr

    def apply_dirichlet_rhs(rhs_vec: np.ndarray, t_next: float) -> None:
        if left_dir:
            rhs_vec[0] = float(bc_left.eval_value(np.array([[0.0]]), t_next)[0])
        if right_dir:
            rhs_vec[-1] = float(bc_right.eval_value(np.array([[problem.Lx]]), t_next)[0])

    g_prev = _eval_1d_forcing(x, 0.0, dx, problem)
    start_step = 0
    if problem.is_step_discontinuous and nt >= 3:
        # 4 Backward Euler half-steps over [0, 2*dt]
        assert ab_be_half is not None
        h_dt = 0.5 * dt
        for step_idx in range(2):
            t_base = t[step_idx]
            for sub in (1, 2):
                t_sub = t_base + sub * h_dt
                g_sub = _eval_1d_forcing(x, t_sub, dx, problem)
                rhs = T_curr + h_dt * g_sub
                apply_dirichlet_rhs(rhs, t_sub)
                T_curr = solve_banded((1, 1), ab_be_half, rhs)
            T_hist[step_idx + 1] = T_curr
        g_prev = _eval_1d_forcing(x, float(t[2]), dx, problem)
        start_step = 2

    for n in range(start_step, nt - 1):
        t_next = float(t[n + 1])
        if check_abort is not None:
            check_abort()
        g_next = _eval_1d_forcing(x, t_next, dx, problem)
        rhs = T_curr + 0.5 * alpha * dt * _apply_1d_operator(lower, main, upper, T_curr) + 0.5 * dt * (
            g_prev + g_next
        )
        apply_dirichlet_rhs(rhs, t_next)
        T_curr = solve_banded((1, 1), ab_cn, rhs)
        T_hist[n + 1] = T_curr
        g_prev = g_next

    return ReferenceSolution(
        x=x,
        y=None,
        t=t,
        T=T_hist,
        metadata={
            "solver": "1D Crank-Nicolson (solve_banded)",
            "nx": nx,
            "nt": nt,
            "dx": dx,
            "dt": dt,
            "rannacher_startup": bool(problem.is_step_discontinuous and nt >= 3),
        },
    )


def _assemble_2d_operator(
    nx: int,
    ny: int,
    dx: float,
    dy: float,
    k: float,
    bcs: dict[str, BoundaryCondition],
) -> tuple[csc_matrix, np.ndarray]:
    """Assemble sparse 2D Laplacian L_bc (N x N) with 2nd-order ghost nodes & corner precedence."""
    n_tot = nx * ny
    inv_dx2 = 1.0 / (dx * dx)
    inv_dy2 = 1.0 / (dy * dy)

    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []
    dirichlet_mask = np.zeros(n_tot, dtype=bool)

    bc_l, bc_r = bcs["left"], bcs["right"]
    bc_b, bc_t = bcs["bottom"], bcs["top"]

    for i in range(nx):
        for j in range(ny):
            p = i * ny + j
            on_l = i == 0
            on_r = i == nx - 1
            on_b = j == 0
            on_t = j == ny - 1

            is_dir = (
                (on_l and bc_l.kind == "dirichlet")
                or (on_r and bc_r.kind == "dirichlet")
                or (on_b and bc_b.kind == "dirichlet")
                or (on_t and bc_t.kind == "dirichlet")
            )
            if is_dir:
                dirichlet_mask[p] = True
                continue

            diag = 0.0
            # x-direction contribution
            if on_l:
                diag += -2.0 * (1.0 + (bc_l.h * dx / k if bc_l.kind == "robin" else 0.0)) * inv_dx2
                rows.append(p)
                cols.append((i + 1) * ny + j)
                vals.append(2.0 * inv_dx2)
            elif on_r:
                diag += -2.0 * (1.0 + (bc_r.h * dx / k if bc_r.kind == "robin" else 0.0)) * inv_dx2
                rows.append(p)
                cols.append((i - 1) * ny + j)
                vals.append(2.0 * inv_dx2)
            else:
                diag += -2.0 * inv_dx2
                rows.extend([p, p])
                cols.extend([(i - 1) * ny + j, (i + 1) * ny + j])
                vals.extend([inv_dx2, inv_dx2])

            # y-direction contribution
            if on_b:
                diag += -2.0 * (1.0 + (bc_b.h * dy / k if bc_b.kind == "robin" else 0.0)) * inv_dy2
                rows.append(p)
                cols.append(i * ny + (j + 1))
                vals.append(2.0 * inv_dy2)
            elif on_t:
                diag += -2.0 * (1.0 + (bc_t.h * dy / k if bc_t.kind == "robin" else 0.0)) * inv_dy2
                rows.append(p)
                cols.append(i * ny + (j - 1))
                vals.append(2.0 * inv_dy2)
            else:
                diag += -2.0 * inv_dy2
                rows.extend([p, p])
                cols.extend([i * ny + (j - 1), i * ny + (j + 1)])
                vals.extend([inv_dy2, inv_dy2])

            rows.append(p)
            cols.append(p)
            vals.append(diag)

    L_mat = csc_matrix((vals, (rows, cols)), shape=(n_tot, n_tot), dtype=np.float64)
    return L_mat, dirichlet_mask


def _eval_2d_forcing(
    X: np.ndarray,
    Y: np.ndarray,
    x: np.ndarray,
    y: np.ndarray,
    t_val: float,
    dx: float,
    dy: float,
    problem: ProblemSpec,
    dirichlet_mask: np.ndarray,
) -> np.ndarray:
    """Evaluate 2D forcing alpha*F_bc(t) + q'''/(rho*cp) flattened in row-major order."""
    nx, ny = X.shape
    k = problem.material.k
    rho_cp = problem.material.rho * problem.material.cp
    alpha = problem.material.alpha

    g = (problem.eval_source(X, t_val, Y) / rho_cp).copy()
    bc_l, bc_r = problem.bcs["left"], problem.bcs["right"]
    bc_b, bc_t = problem.bcs["bottom"], problem.bcs["top"]

    if bc_l.kind == "neumann":
        pts = np.column_stack([np.zeros(ny), y])
        g[0, :] += alpha * (2.0 / (k * dx)) * bc_l.eval_value(pts, t_val)
    elif bc_l.kind == "robin":
        pts = np.column_stack([np.zeros(ny), y])
        g[0, :] += alpha * (2.0 * bc_l.h / (k * dx)) * bc_l.eval_value(pts, t_val)

    if bc_r.kind == "neumann":
        pts = np.column_stack([np.full(ny, problem.Lx), y])
        g[-1, :] += alpha * (2.0 / (k * dx)) * bc_r.eval_value(pts, t_val)
    elif bc_r.kind == "robin":
        pts = np.column_stack([np.full(ny, problem.Lx), y])
        g[-1, :] += alpha * (2.0 * bc_r.h / (k * dx)) * bc_r.eval_value(pts, t_val)

    if bc_b.kind == "neumann":
        pts = np.column_stack([x, np.zeros(nx)])
        g[:, 0] += alpha * (2.0 / (k * dy)) * bc_b.eval_value(pts, t_val)
    elif bc_b.kind == "robin":
        pts = np.column_stack([x, np.zeros(nx)])
        g[:, 0] += alpha * (2.0 * bc_b.h / (k * dy)) * bc_b.eval_value(pts, t_val)

    if bc_t.kind == "neumann":
        pts = np.column_stack([x, np.full(nx, float(problem.Ly))])
        g[:, -1] += alpha * (2.0 / (k * dy)) * bc_t.eval_value(pts, t_val)
    elif bc_t.kind == "robin":
        pts = np.column_stack([x, np.full(nx, float(problem.Ly))])
        g[:, -1] += alpha * (2.0 * bc_t.h / (k * dy)) * bc_t.eval_value(pts, t_val)

    g_flat = g.reshape(-1)
    g_flat[dirichlet_mask] = 0.0
    return g_flat


def _eval_2d_dirichlet_values(
    x: np.ndarray,
    y: np.ndarray,
    t_val: float,
    problem: ProblemSpec,
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Return (flat_indices, values) for all Dirichlet edges in corner-precedence order."""
    nx, ny = x.shape[0], y.shape[0]
    Ly = float(problem.Ly)
    updates: list[tuple[np.ndarray, np.ndarray]] = []
    bcs = problem.bcs

    if bcs["left"].kind == "dirichlet":
        idx = np.arange(ny)
        pts = np.column_stack([np.zeros(ny), y])
        updates.append((idx, bcs["left"].eval_value(pts, t_val)))
    if bcs["right"].kind == "dirichlet":
        idx = (nx - 1) * ny + np.arange(ny)
        pts = np.column_stack([np.full(ny, problem.Lx), y])
        updates.append((idx, bcs["right"].eval_value(pts, t_val)))
    if bcs["bottom"].kind == "dirichlet":
        idx = np.arange(nx) * ny
        pts = np.column_stack([x, np.zeros(nx)])
        updates.append((idx, bcs["bottom"].eval_value(pts, t_val)))
    if bcs["top"].kind == "dirichlet":
        idx = np.arange(nx) * ny + (ny - 1)
        pts = np.column_stack([x, np.full(nx, Ly)])
        updates.append((idx, bcs["top"].eval_value(pts, t_val)))
    return updates


def solve_2d_crank_nicolson(
    problem: ProblemSpec,
    nx: int = 101,
    ny: int = 101,
    nt: int = 201,
    check_abort: Callable[[], None] | None = None,
) -> ReferenceSolution:
    """Solve 2D transient heat conduction using sparse Crank-Nicolson (splu) with Rannacher option."""
    if problem.dimension != 2 or problem.Ly is None:
        raise ValueError("solve_2d_crank_nicolson requires a 2D ProblemSpec.")
    if nx < 3 or ny < 3 or nt < 2:
        raise ValueError(
            f"2D Crank-Nicolson requires nx >= 3, ny >= 3, and nt >= 2, got nx={nx}, ny={ny}, nt={nt}."
        )

    x = np.linspace(0.0, problem.Lx, nx, dtype=np.float64)
    y = np.linspace(0.0, problem.Ly, ny, dtype=np.float64)
    t = np.linspace(0.0, problem.t_max, nt, dtype=np.float64)
    dx = float(x[1] - x[0])
    dy = float(y[1] - y[0])
    dt = float(t[1] - t[0])
    alpha = problem.material.alpha

    X, Y = np.meshgrid(x, y, indexing="ij")
    L_mat, dir_mask = _assemble_2d_operator(nx, ny, dx, dy, problem.material.k, problem.bcs)
    I_mat = eye(nx * ny, format="csc", dtype=np.float64)

    # Note: Dirichlet rows already have zero rows in L_mat, so (I - c * L_mat) has exact 1.0 on Dirichlet diagonal!
    A_cn = (I_mat - 0.5 * alpha * dt * L_mat).tocsc()
    if check_abort is not None:
        check_abort()
    lu_cn = splu(A_cn)
    B_cn = (I_mat + 0.5 * alpha * dt * L_mat).tocsc()

    if problem.is_step_discontinuous and nt >= 3:
        if check_abort is not None:
            check_abort()
        lu_be_half = splu((I_mat - alpha * (0.5 * dt) * L_mat).tocsc())
    else:
        lu_be_half = None

    T_hist = np.empty((nt, nx, ny), dtype=np.float64)
    T_curr = problem.eval_ic(X, Y).reshape(-1).astype(np.float64, copy=True)
    T_hist[0] = T_curr.reshape(nx, ny)

    def apply_dirichlet_rhs(rhs_vec: np.ndarray, t_next: float) -> None:
        for idx, vals in _eval_2d_dirichlet_values(x, y, t_next, problem):
            rhs_vec[idx] = vals

    g_prev = _eval_2d_forcing(X, Y, x, y, 0.0, dx, dy, problem, dir_mask)
    start_step = 0
    if lu_be_half is not None:
        h_dt = 0.5 * dt
        for step_idx in range(2):
            t_base = float(t[step_idx])
            for sub in (1, 2):
                if check_abort is not None:
                    check_abort()
                t_sub = t_base + sub * h_dt
                g_sub = _eval_2d_forcing(X, Y, x, y, t_sub, dx, dy, problem, dir_mask)
                rhs = T_curr + h_dt * g_sub
                apply_dirichlet_rhs(rhs, t_sub)
                T_curr = lu_be_half.solve(rhs)
            T_hist[step_idx + 1] = T_curr.reshape(nx, ny)
        g_prev = _eval_2d_forcing(X, Y, x, y, float(t[2]), dx, dy, problem, dir_mask)
        start_step = 2

    for n in range(start_step, nt - 1):
        t_next = float(t[n + 1])
        if check_abort is not None:
            check_abort()
        g_next = _eval_2d_forcing(X, Y, x, y, t_next, dx, dy, problem, dir_mask)
        rhs = B_cn @ T_curr + 0.5 * dt * (g_prev + g_next)
        apply_dirichlet_rhs(rhs, t_next)
        T_curr = lu_cn.solve(rhs)
        T_hist[n + 1] = T_curr.reshape(nx, ny)
        g_prev = g_next

    return ReferenceSolution(
        x=x,
        y=y,
        t=t,
        T=T_hist,
        metadata={
            "solver": "2D Sparse Crank-Nicolson (splu)",
            "nx": nx,
            "ny": ny,
            "nt": nt,
            "dx": dx,
            "dy": dy,
            "dt": dt,
            "rannacher_startup": bool(lu_be_half is not None),
        },
    )


def solve_reference(
    problem: ProblemSpec,
    nx: int | None = None,
    ny: int | None = None,
    nt: int = 201,
    check_abort: Callable[[], None] | None = None,
) -> ReferenceSolution:
    """Unified dispatcher for 1D and 2D Crank-Nicolson reference solutions.

    ``check_abort`` is called before each time step and stops the solve by raising.
    """
    if problem.dimension == 1:
        return solve_1d_crank_nicolson(problem, nx=nx or 201, nt=nt, check_abort=check_abort)
    return solve_2d_crank_nicolson(problem, nx=nx or 101, ny=ny or 101, nt=nt, check_abort=check_abort)
