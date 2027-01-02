"""Deterministic Sobol collocation sampling for dimensionless heat-conduction PINNs."""

from __future__ import annotations

from dataclasses import dataclass

import logging
import numpy as np
import torch
from scipy.stats.qmc import Sobol

from thermosim.physics.problem import BoundaryCondition, ProblemSpec, ScalingInfo

log = logging.getLogger("thermosim.pinn.sampling")


@dataclass
class CollocationBatch:
    """Dimensionless collocation points and targets stored in float64 prior to device/dtype cast."""

    z_interior: torch.Tensor  # (N_r, d_in)
    q_tilde_src: torch.Tensor  # (N_r, 1)
    z_ic: torch.Tensor  # (N_ic, d_in)
    theta_0: torch.Tensor  # (N_ic, 1)
    z_dir: torch.Tensor  # (N_D, d_in)
    theta_b: torch.Tensor  # (N_D, 1)
    z_neu: torch.Tensor  # (N_N, d_in)
    n_neu: torch.Tensor  # (N_N, dim)
    q_tilde_in: torch.Tensor  # (N_N, 1)
    z_rob: torch.Tensor  # (N_R, d_in)
    n_rob: torch.Tensor  # (N_R, dim)
    bi_rob: torch.Tensor  # (N_R, 1)
    theta_inf: torch.Tensor  # (N_R, 1)

    def to(self, device: torch.device, dtype: torch.dtype) -> "CollocationBatch":
        """Move all tensors to target device and floating dtype."""
        return CollocationBatch(
            z_interior=self.z_interior.to(device=device, dtype=dtype),
            q_tilde_src=self.q_tilde_src.to(device=device, dtype=dtype),
            z_ic=self.z_ic.to(device=device, dtype=dtype),
            theta_0=self.theta_0.to(device=device, dtype=dtype),
            z_dir=self.z_dir.to(device=device, dtype=dtype),
            theta_b=self.theta_b.to(device=device, dtype=dtype),
            z_neu=self.z_neu.to(device=device, dtype=dtype),
            n_neu=self.n_neu.to(device=device, dtype=dtype),
            q_tilde_in=self.q_tilde_in.to(device=device, dtype=dtype),
            z_rob=self.z_rob.to(device=device, dtype=dtype),
            n_rob=self.n_rob.to(device=device, dtype=dtype),
            bi_rob=self.bi_rob.to(device=device, dtype=dtype),
            theta_inf=self.theta_inf.to(device=device, dtype=dtype),
        )


def _sobol_unit(dim: int, n: int, seed: int) -> np.ndarray:
    """Draw n scrambled Sobol points in (0, 1)^dim strictly clipped away from {0, 1} corners."""
    sampler = Sobol(d=dim, scramble=True, seed=seed)
    pts = sampler.random(n).astype(np.float64)
    return np.clip(pts, 1e-6, 1.0 - 1e-6)


def _coerce_vectorized(raw: object, n: int) -> np.ndarray | None:
    """Validate vectorized scalar or 1D array output without masking runtime errors."""
    arr = np.asarray(raw, dtype=np.float64)
    if arr.ndim == 0:
        return np.full(n, float(arr), dtype=np.float64)
    flat = arr.reshape(-1)
    return flat if flat.shape[0] == n else None


def _eval_bc_safe(bc: BoundaryCondition, coords: np.ndarray, t_phys: np.ndarray) -> np.ndarray:
    """Evaluate BC across (N, dim) coordinates and (N,) physical times cleanly."""
    if bc.fn is None:
        return bc.eval_value(coords, 0.0)
    try:
        vec = _coerce_vectorized(bc.fn(coords, t_phys), coords.shape[0])
        if vec is not None:
            return vec
    except (TypeError, ValueError) as exc:
        log.debug("the boundary function takes one point at a time (%s)", type(exc).__name__)
    return np.array(
        [float(bc.eval_value(coords[i : i + 1], float(t_phys[i]))[0]) for i in range(coords.shape[0])],
        dtype=np.float64,
    )


def _eval_source_safe(problem: ProblemSpec, coords: np.ndarray, t_phys: np.ndarray) -> np.ndarray:
    """Evaluate volumetric heat source q''' across (N, dim) physical coordinates and (N,) times."""
    if problem.source_fn is None:
        return np.zeros(coords.shape[0], dtype=np.float64)
    try:
        vals = (
            problem.eval_source(coords[:, 0], t_phys)
            if problem.dimension == 1
            else problem.eval_source(coords[:, 0], t_phys, coords[:, 1])
        )
        vec = _coerce_vectorized(vals, coords.shape[0])
        if vec is not None:
            return vec
    except (TypeError, ValueError) as exc:
        log.debug("the heat source takes one point at a time (%s)", type(exc).__name__)
    return np.array(
        [
            float(
                (
                    problem.eval_source(coords[i : i + 1, 0], float(t_phys[i]))
                    if problem.dimension == 1
                    else problem.eval_source(coords[i : i + 1, 0], float(t_phys[i]), coords[i : i + 1, 1])
                )[0]
            )
            for i in range(coords.shape[0])
        ],
        dtype=np.float64,
    )


def sample_collocation_batch(
    problem: ProblemSpec,
    n_interior: int,
    n_ic: int,
    n_bc_per_face: int,
    seed: int = 42,
    scaling: ScalingInfo | None = None,
    t_power: float = 1.0,
) -> CollocationBatch:
    """Generate deterministic dimensionless Sobol collocation batch for 1D or 2D ProblemSpec.

    t_power > 1 grades interior and boundary times toward t~ = 0 (t~ = u**t_power); the IC is unaffected.
    """
    if t_power < 1.0:
        raise ValueError(f"t_power must be >= 1, got {t_power}.")

    def _grade_t(u: np.ndarray) -> np.ndarray:
        return u if t_power == 1.0 else u**t_power

    sc = scaling or problem.compute_scaling()
    dim = problem.dimension
    k = problem.material.k
    rho_cp = problem.material.rho * problem.material.cp
    lx_tilde = problem.Lx / sc.L_ref
    ly_tilde = (float(problem.Ly) / sc.L_ref) if dim == 2 else None

    # 1. Interior collocation
    u_int = _sobol_unit(dim + 1, n_interior, seed=seed * 100)
    z_int = np.empty_like(u_int)
    z_int[:, 0] = u_int[:, 0] * lx_tilde
    if dim == 2:
        assert ly_tilde is not None
        z_int[:, 1] = u_int[:, 1] * ly_tilde
    z_int[:, -1] = _grade_t(u_int[:, -1])  # tilde_t in (0, 1)

    coords_int_phys = z_int[:, :dim] * sc.L_ref
    t_int_phys = z_int[:, -1] * problem.t_max
    q_src_phys = _eval_source_safe(problem, coords_int_phys, t_int_phys)
    q_tilde_src = (problem.t_max / (rho_cp * sc.Delta_T_ref)) * q_src_phys

    # 2. Initial condition (tilde_t = 0)
    u_ic = _sobol_unit(dim, n_ic, seed=seed * 100 + 1)
    z_ic = np.zeros((n_ic, dim + 1), dtype=np.float64)
    z_ic[:, 0] = u_ic[:, 0] * lx_tilde
    if dim == 2:
        assert ly_tilde is not None
        z_ic[:, 1] = u_ic[:, 1] * ly_tilde
    coords_ic_phys = z_ic[:, :dim] * sc.L_ref
    t0_phys = (
        problem.eval_ic(coords_ic_phys[:, 0])
        if dim == 1
        else problem.eval_ic(coords_ic_phys[:, 0], coords_ic_phys[:, 1])
    )
    theta_0 = (t0_phys - sc.T_ref) / sc.Delta_T_ref

    # 3. Boundary conditions grouped by kind (dirichlet, neumann, robin)
    dir_z, dir_val = [], []
    neu_z, neu_n, neu_val = [], [], []
    rob_z, rob_n, rob_bi, rob_tinf = [], [], [], []

    face_order = ("left", "right") if dim == 1 else ("left", "right", "bottom", "top")
    for face_idx, face in enumerate(face_order):
        bc = problem.bcs[face]
        u_face = _sobol_unit(dim, n_bc_per_face, seed=seed * 100 + 10 + face_idx)
        z_f = np.empty((n_bc_per_face, dim + 1), dtype=np.float64)
        n_f = np.zeros((n_bc_per_face, dim), dtype=np.float64)

        if dim == 1:
            z_f[:, 0] = 0.0 if face == "left" else lx_tilde
            z_f[:, 1] = _grade_t(u_face[:, 0])
            n_f[:, 0] = -1.0 if face == "left" else 1.0
        else:
            assert ly_tilde is not None
            if face in ("left", "right"):
                z_f[:, 0] = 0.0 if face == "left" else lx_tilde
                z_f[:, 1] = u_face[:, 0] * ly_tilde
                n_f[:, 0] = -1.0 if face == "left" else 1.0
            else:
                z_f[:, 0] = u_face[:, 0] * lx_tilde
                z_f[:, 1] = 0.0 if face == "bottom" else ly_tilde
                n_f[:, 1] = -1.0 if face == "bottom" else 1.0
            z_f[:, 2] = _grade_t(u_face[:, 1])

        coords_f_phys = z_f[:, :dim] * sc.L_ref
        t_f_phys = z_f[:, -1] * problem.t_max
        raw_vals = _eval_bc_safe(bc, coords_f_phys, t_f_phys)

        if bc.kind == "dirichlet":
            dir_z.append(z_f)
            dir_val.append((raw_vals - sc.T_ref) / sc.Delta_T_ref)
        elif bc.kind == "neumann":
            neu_z.append(z_f)
            neu_n.append(n_f)
            neu_val.append((sc.L_ref / (k * sc.Delta_T_ref)) * raw_vals)
        else:  # robin
            rob_z.append(z_f)
            rob_n.append(n_f)
            rob_bi.append(np.full(n_bc_per_face, bc.h * sc.L_ref / k, dtype=np.float64))
            rob_tinf.append((raw_vals - sc.T_ref) / sc.Delta_T_ref)

    def _stack_or_empty(chunks: list[np.ndarray], cols: int) -> torch.Tensor:
        if not chunks:
            return torch.empty((0, cols), dtype=torch.float64)
        arr = np.concatenate(chunks, axis=0)
        if arr.ndim == 1:
            arr = arr[:, None]
        return torch.from_numpy(arr)

    return CollocationBatch(
        z_interior=torch.from_numpy(z_int),
        q_tilde_src=torch.from_numpy(q_tilde_src[:, None]),
        z_ic=torch.from_numpy(z_ic),
        theta_0=torch.from_numpy(theta_0[:, None]),
        z_dir=_stack_or_empty(dir_z, dim + 1),
        theta_b=_stack_or_empty(dir_val, 1),
        z_neu=_stack_or_empty(neu_z, dim + 1),
        n_neu=_stack_or_empty(neu_n, dim),
        q_tilde_in=_stack_or_empty(neu_val, 1),
        z_rob=_stack_or_empty(rob_z, dim + 1),
        n_rob=_stack_or_empty(rob_n, dim),
        bi_rob=_stack_or_empty(rob_bi, 1),
        theta_inf=_stack_or_empty(rob_tinf, 1),
    )
