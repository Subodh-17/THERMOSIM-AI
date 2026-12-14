"""First-Law integral energy conservation auditing using odd-grid Simpson 1/3 quadrature."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .problem import ProblemSpec


def simpson_weights_1d(coords: np.ndarray) -> np.ndarray:
    """Return composite Simpson 1/3 quadrature weights on an odd-length uniform 1D grid."""
    n = coords.shape[0]
    if n < 3 or n % 2 == 0:
        raise ValueError(f"Composite Simpson quadrature requires odd grid size >= 3, got {n}.")
    dx = float(coords[1] - coords[0])
    if not np.allclose(np.diff(coords), dx, rtol=1e-6, atol=1e-12):
        raise ValueError("Composite Simpson quadrature requires a uniform grid.")
    w = np.ones(n, dtype=np.float64)
    w[1:-1:2] = 4.0
    w[2:-2:2] = 2.0
    return w * (dx / 3.0)


def _cum_simpson_time(t: np.ndarray, rate: np.ndarray) -> np.ndarray:
    """Compute cumulative integral int_0^{t_m} rate(tau) dtau on an odd-length uniform time grid.

    Uses Simpson 1/3 on every even-indexed node (2k) and trapezoidal+Simpson correction
    for intermediate odd nodes so the entire trajectory uses exact O(dt^4) endpoints at
    even steps without dropping O(dt^2) resolution at odd steps.
    """
    nt = t.shape[0]
    if nt < 3 or nt % 2 == 0:
        raise ValueError(f"Time grid must have odd length >= 3 for Simpson quadrature, got {nt}.")
    dt = float(t[1] - t[0])
    if not np.allclose(np.diff(t), dt, rtol=1e-6, atol=1e-12):
        raise ValueError("Time grid must be uniform.")
    cum = np.zeros(nt, dtype=np.float64)
    for m in range(2, nt, 2):
        cum[m] = cum[m - 2] + (dt / 3.0) * (rate[m - 2] + 4.0 * rate[m - 1] + rate[m])
    # Interpolate odd indices using 3/8-like cubic Lagrange / Simpson complement
    for m in range(1, nt, 2):
        if m == 1:
            # Quadratic fit over (0, 1, 2) integrated on [0, dt]
            cum[1] = (dt / 12.0) * (5.0 * rate[0] + 8.0 * rate[1] - rate[2])
        else:
            # Simpson up to m-1 plus quadratic fit over (m-2, m-1, m) on [t_{m-1}, t_m]
            cum[m] = cum[m - 1] + (dt / 12.0) * (-rate[m - 2] + 8.0 * rate[m - 1] + 5.0 * rate[m])
    return cum


@dataclass(frozen=True)
class EnergyBalanceResult:
    """Integral thermal energy balance audit across time."""

    t: np.ndarray
    U: np.ndarray
    delta_U: np.ndarray
    Q_bdry_net: np.ndarray
    Q_gen: np.ndarray
    imbalance_ratio: np.ndarray
    max_imbalance: float
    E_scale: float


def _second_order_outward_normal_deriv_1d(T_slice: np.ndarray, dx: float) -> tuple[float, float]:
    """Return (dT/dn at x=0, dT/dn at x=L) using 2nd-order one-sided differences."""
    dT_dx_left = (-3.0 * T_slice[0] + 4.0 * T_slice[1] - T_slice[2]) / (2.0 * dx)
    dT_dx_right = (3.0 * T_slice[-1] - 4.0 * T_slice[-2] + T_slice[-3]) / (2.0 * dx)
    # Outward normals: n_x(0) = -1, n_x(L) = +1
    return -float(dT_dx_left), float(dT_dx_right)


def audit_energy_conservation(
    problem: ProblemSpec,
    x: np.ndarray,
    t: np.ndarray,
    T_field: np.ndarray,
    y: np.ndarray | None = None,
    dT_dn_bdry: dict[str, np.ndarray] | None = None,
) -> EnergyBalanceResult:
    """Audit First-Law thermal energy balance per MATHEMATICAL_SPECIFICATION.md Sec. 5.

    Args:
        problem: ProblemSpec defining material, geometry, and scaling.
        x: Uniform 1D spatial grid (odd length >= 3).
        t: Uniform 1D time grid (odd length >= 3).
        T_field: Shape (Nt, Nx) for 1D or (Nt, Nx, Ny) for 2D.
        y: Uniform 1D spatial grid along y for 2D (odd length >= 3).
        dT_dn_bdry: Optional exact outward normal derivative arrays on boundaries
            (e.g. from PINN autograd). If omitted, 2nd-order one-sided FD is used.
    """
    T_arr = np.asarray(T_field, dtype=np.float64)
    scaling = problem.compute_scaling()
    rho_cp = problem.material.rho * problem.material.cp
    k = problem.material.k
    wt = _cum_simpson_time  # alias
    nt = t.shape[0]
    wx = simpson_weights_1d(x)
    dx = float(x[1] - x[0])

    if problem.dimension == 1:
        if T_arr.shape != (nt, x.shape[0]):
            raise ValueError(f"Expected T_field shape {(nt, x.shape[0])}, got {T_arr.shape}.")
        if dT_dn_bdry is not None:
            for face in ("left", "right"):
                if face not in dT_dn_bdry or np.asarray(dT_dn_bdry[face]).shape != (nt,):
                    raise ValueError(f"dT_dn_bdry['{face}'] must have shape {(nt,)}.")
        domain_measure = problem.Lx  # unit cross-section A_c = 1 m^2
        U = rho_cp * ((T_arr - scaling.T_base) @ wx)

        q_bdry_rate = np.zeros(nt, dtype=np.float64)
        q_gen_rate = np.zeros(nt, dtype=np.float64)
        for m in range(nt):
            if dT_dn_bdry is not None:
                dn_left = float(dT_dn_bdry["left"][m])
                dn_right = float(dT_dn_bdry["right"][m])
            else:
                dn_left, dn_right = _second_order_outward_normal_deriv_1d(T_arr[m], dx)
            q_bdry_rate[m] = k * (dn_left + dn_right)
            if problem.source_fn is not None:
                q_gen_rate[m] = float(problem.eval_source(x, float(t[m])) @ wx)
    else:
        if y is None:
            raise ValueError("2D energy conservation audit requires y coordinates.")
        if T_arr.shape != (nt, x.shape[0], y.shape[0]):
            raise ValueError(
                f"Expected T_field shape {(nt, x.shape[0], y.shape[0])}, got {T_arr.shape}."
            )
        if dT_dn_bdry is not None:
            expected_shapes = {
                "left": (nt, y.shape[0]),
                "right": (nt, y.shape[0]),
                "bottom": (nt, x.shape[0]),
                "top": (nt, x.shape[0]),
            }
            for face, exp_shape in expected_shapes.items():
                if face not in dT_dn_bdry or np.asarray(dT_dn_bdry[face]).shape != exp_shape:
                    raise ValueError(f"dT_dn_bdry['{face}'] must have shape {exp_shape}.")
        wy = simpson_weights_1d(y)
        dy = float(y[1] - y[0])
        domain_measure = problem.Lx * float(problem.Ly)  # unit thickness H_z = 1 m
        # 2D integral: contract along x then y
        U = rho_cp * np.einsum("txy,x,y->t", T_arr - scaling.T_base, wx, wy)

        q_bdry_rate = np.zeros(nt, dtype=np.float64)
        q_gen_rate = np.zeros(nt, dtype=np.float64)
        X, Y = np.meshgrid(x, y, indexing="ij") if problem.source_fn is not None else (None, None)

        for m in range(nt):
            Tm = T_arr[m]
            if dT_dn_bdry is not None:
                dn_left = dT_dn_bdry["left"][m]
                dn_right = dT_dn_bdry["right"][m]
                dn_bottom = dT_dn_bdry["bottom"][m]
                dn_top = dT_dn_bdry["top"][m]
            else:
                # Outward normal derivatives along each edge
                dn_left = -(-3.0 * Tm[0, :] + 4.0 * Tm[1, :] - Tm[2, :]) / (2.0 * dx)
                dn_right = (3.0 * Tm[-1, :] - 4.0 * Tm[-2, :] + Tm[-3, :]) / (2.0 * dx)
                dn_bottom = -(-3.0 * Tm[:, 0] + 4.0 * Tm[:, 1] - Tm[:, 2]) / (2.0 * dy)
                dn_top = (3.0 * Tm[:, -1] - 4.0 * Tm[:, -2] + Tm[:, -3]) / (2.0 * dy)

            q_bdry_rate[m] = k * (
                float((dn_left + dn_right) @ wy) + float((dn_bottom + dn_top) @ wx)
            )
            if problem.source_fn is not None:
                assert X is not None and Y is not None
                src = problem.eval_source(X, float(t[m]), Y)
                q_gen_rate[m] = float(np.einsum("xy,x,y->", src, wx, wy))

    delta_U = U - U[0]
    Q_bdry_net = wt(t, q_bdry_rate)
    Q_gen = wt(t, q_gen_rate)
    E_scale = rho_cp * domain_measure * scaling.Delta_T_ref

    numerator = np.abs(delta_U - (Q_bdry_net + Q_gen))
    flux_mag = np.abs(Q_bdry_net) + np.abs(Q_gen)
    active_mask = flux_mag > (0.01 * E_scale)
    denom = np.where(active_mask, np.maximum(np.abs(delta_U), flux_mag), E_scale)
    imbalance_ratio = numerator / denom

    return EnergyBalanceResult(
        t=t,
        U=U,
        delta_U=delta_U,
        Q_bdry_net=Q_bdry_net,
        Q_gen=Q_gen,
        imbalance_ratio=imbalance_ratio,
        max_imbalance=float(np.max(imbalance_ratio)),
        E_scale=E_scale,
    )


def compute_boundary_flux_mismatch(
    problem: ProblemSpec,
    x: np.ndarray,
    t: np.ndarray,
    T_field: np.ndarray,
    dT_dn_bdry: dict[str, np.ndarray],
    y: np.ndarray | None = None,
) -> dict[str, float]:
    """Cross-check evaluated k*dT/dn against prescribed Neumann/Robin target fluxes [W/m^2]."""
    T_arr = np.asarray(T_field, dtype=np.float64)
    k = problem.material.k
    mismatches: dict[str, float] = {}
    for face, bc in problem.bcs.items():
        if bc.kind == "dirichlet":
            continue
        coords = problem._face_sample_coords(face)
        if problem.dimension == 1:
            t_bdry = T_arr[:, 0] if face == "left" else T_arr[:, -1]
            q_pred = k * np.asarray(dT_dn_bdry[face], dtype=np.float64)
            q_target = np.array(
                [
                    float(bc.eval_value(coords, float(tv))[0])
                    if bc.kind == "neumann"
                    else -bc.h * (float(t_bdry[m]) - float(bc.eval_value(coords, float(tv))[0]))
                    for m, tv in enumerate(t)
                ],
                dtype=np.float64,
            )
        else:
            if y is None:
                raise ValueError("2D boundary flux check requires y coordinates.")
            if face == "left":
                coords = np.column_stack([np.zeros(y.shape[0]), y])
                t_bdry = T_arr[:, 0, :]
            elif face == "right":
                coords = np.column_stack([np.full(y.shape[0], problem.Lx), y])
                t_bdry = T_arr[:, -1, :]
            elif face == "bottom":
                coords = np.column_stack([x, np.zeros(x.shape[0])])
                t_bdry = T_arr[:, :, 0]
            else:
                coords = np.column_stack([x, np.full(x.shape[0], float(problem.Ly))])
                t_bdry = T_arr[:, :, -1]
            q_pred = k * np.asarray(dT_dn_bdry[face], dtype=np.float64)
            q_target = np.vstack(
                [
                    bc.eval_value(coords, float(tv))
                    if bc.kind == "neumann"
                    else -bc.h * (t_bdry[m] - bc.eval_value(coords, float(tv)))
                    for m, tv in enumerate(t)
                ]
            )
        mismatches[face] = float(np.sqrt(np.mean((q_pred - q_target) ** 2)))
    return mismatches
