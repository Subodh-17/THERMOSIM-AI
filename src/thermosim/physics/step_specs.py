"""Pure-NumPy problem specification helpers for sudden wall-temperature or cooling lifting and energy audit windows."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .problem import ProblemSpec


@dataclass(frozen=True)
class StepLiftParams:
    """Problem-derived dimensionless parameters for step similarity lifting.

    step_biot is h*L_ref/k for a suddenly applied Robin face, or None for a sudden Dirichlet wall temperature.
    """

    fo_max: float
    delta_theta_step: float
    step_axis: int
    step_coord_tilde: float
    dist_sign: float
    face_name: str
    step_biot: float | None = None


def resolve_step_lift_params(problem: ProblemSpec) -> StepLiftParams:
    """Derive exact similarity step-lift geometry and amplitude from a validated ProblemSpec."""
    if not problem.is_step_discontinuous:
        raise ValueError(
            f"Case '{problem.case_id}' does not declare is_step_discontinuous=True; cannot build StepLiftedHeatPINN."
        )

    const_dirichlet = [
        (fname, bc)
        for fname, bc in problem.bcs.items()
        if bc.kind == "dirichlet" and bc.fn is None and bc.value is not None
    ]
    const_robin = [
        (fname, bc)
        for fname, bc in problem.bcs.items()
        if bc.kind == "robin" and bc.fn is None and bc.t_inf is not None and bc.h > 0.0
    ]
    # A Dirichlet step (temperature jump) is stronger than a Robin step (sqrt(t) flux transient);
    # Case-2B intentionally has both (left Dirichlet 350 K, right Robin), so Dirichlet takes precedence.
    step_faces = const_dirichlet or const_robin
    if len(step_faces) != 1:
        raise ValueError(
            f"StepLiftedHeatPINN requires exactly one constant-temperature Dirichlet step face "
            f"(or, without one, exactly one constant Robin face); "
            f"case '{problem.case_id}' has {[f for f, _ in step_faces]}."
        )

    fname, bc = step_faces[0]
    step_target = bc.t_inf if bc.kind == "robin" else bc.value
    assert step_target is not None
    sc = problem.compute_scaling()
    step_biot = float(bc.h * sc.L_ref / problem.material.k) if bc.kind == "robin" else None
    lx_tilde = problem.Lx / sc.L_ref

    if problem.dimension == 1:
        if fname not in ("left", "right"):
            raise ValueError(f"Invalid 1D step face '{fname}'.")
        x_face = 0.0 if fname == "left" else problem.Lx
        t0_face = problem.eval_ic(np.array([x_face], dtype=np.float64))
        step_axis = 0
        step_coord_tilde = 0.0 if fname == "left" else lx_tilde
        dist_sign = 1.0 if fname == "left" else -1.0
    else:
        assert problem.Ly is not None
        ly_tilde = float(problem.Ly) / sc.L_ref
        if fname in ("left", "right"):
            step_axis = 0
            x_face = 0.0 if fname == "left" else problem.Lx
            y_pts = np.linspace(0.0, float(problem.Ly), 65, dtype=np.float64)
            x_pts = np.full_like(y_pts, x_face)
            t0_face = problem.eval_ic(x_pts, y_pts)
            step_coord_tilde = 0.0 if fname == "left" else lx_tilde
            dist_sign = 1.0 if fname == "left" else -1.0
        elif fname in ("bottom", "top"):
            step_axis = 1
            y_face = 0.0 if fname == "bottom" else float(problem.Ly)
            x_pts = np.linspace(0.0, problem.Lx, 65, dtype=np.float64)
            y_pts = np.full_like(x_pts, y_face)
            t0_face = problem.eval_ic(x_pts, y_pts)
            step_coord_tilde = 0.0 if fname == "bottom" else ly_tilde
            dist_sign = 1.0 if fname == "bottom" else -1.0
        else:
            raise ValueError(f"Unknown 2D boundary face '{fname}'.")

    # Baseline IC along step wall (median captures constant far-wall baseline robustly vs small tail decay)
    t0_wall = float(np.median(t0_face))
    delta_theta_step = float((float(step_target) - t0_wall) / sc.Delta_T_ref)
    return StepLiftParams(
        fo_max=float(sc.Fo_max),
        delta_theta_step=delta_theta_step,
        step_axis=step_axis,
        step_coord_tilde=float(step_coord_tilde),
        dist_sign=float(dist_sign),
        face_name=fname,
        step_biot=step_biot,
    )


def energy_window_start(problem: ProblemSpec, t: np.ndarray) -> tuple[int, str]:
    """Start index of the gated energy window: post-step (odd length) for step-Dirichlet cases, else 0."""
    nt = t.shape[0]
    has_dirichlet = any(bc.kind == "dirichlet" for bc in problem.bcs.values())
    if not (problem.is_step_discontinuous and has_dirichlet):
        return 0, f"Full interval t in [0, {problem.t_max}]s"
    t_cut = 1.0 if problem.dimension == 1 else 20.0
    start_idx = min(int(np.searchsorted(t, t_cut)), nt - 3)
    if (nt - start_idx) % 2 == 0:
        start_idx = max(0, start_idx - 1) if start_idx + 1 > nt - 3 else start_idx + 1
    return start_idx, f"Post-step window t >= {t[start_idx]:.2f}s (odd Nt={nt - start_idx})"


def energy_refinement_levels(case_id: str, problem: ProblemSpec | None = None) -> tuple[int, int]:
    """(comparison Nt, gated Nt) of the energy convergence check (ADR-020, ADR-038).

    Sudden Robin cooling (e.g., Case-1A) starts with a sqrt(t) heat-flow transient: even its exact
    solution does not agree within tolerance between Nt = 201 and 401, so it is checked one refinement further.
    """
    if problem is not None:
        has_dir = any(bc.kind == "dirichlet" for bc in problem.bcs.values())
        has_rob = any(bc.kind == "robin" and bc.h > 0.0 for bc in problem.bcs.values())
        return (401, 801) if (problem.is_step_discontinuous and has_rob and not has_dir) else (201, 401)
    return (401, 801) if case_id == "Case-1A" else (201, 401)


def validation_axes(
    problem: ProblemSpec, nx: int | None, ny: int | None, nt: int
) -> tuple[np.ndarray, np.ndarray | None, np.ndarray]:
    """Odd-count uniform (x, y, t) validation axes required by Simpson energy quadrature."""
    nx_val = (201 if problem.dimension == 1 else 101) if nx is None else nx
    ny_val = (101 if ny is None else ny) if problem.dimension == 2 else None
    if nx_val < 3 or nx_val % 2 == 0:
        raise ValueError(f"nx must be odd >= 3 for Simpson energy quadrature, got {nx_val}.")
    if ny_val is not None and (ny_val < 3 or ny_val % 2 == 0):
        raise ValueError(f"ny must be odd >= 3 for Simpson energy quadrature, got {ny_val}.")
    if nt < 3 or nt % 2 == 0:
        raise ValueError(f"nt must be odd >= 3 for Simpson energy quadrature, got {nt}.")
    x = np.linspace(0.0, problem.Lx, nx_val, dtype=np.float64)
    y = np.linspace(0.0, float(problem.Ly), ny_val, dtype=np.float64) if ny_val is not None else None
    t = np.linspace(0.0, problem.t_max, nt, dtype=np.float64)
    return x, y, t
