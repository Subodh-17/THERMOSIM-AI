"""Problem specification construction and runtime admission validation."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any

import numpy as np

from thermosim.physics import BoundaryCondition, MaterialProperties, ProblemSpec, get_canonical_case, resolve_step_lift_params
from thermosim.reference import ANALYTICAL_CASE_IDS

from .core import (
    CANONICAL_CHECKPOINT_CASES,
    BackendError,
    BackendSettings,
    CapabilityProvider,
    CheckpointCache,
    LocalCapabilityProvider,
    WorkerCapabilityProvider,
    estimate_job_memory_mb,
)
from .schemas import BoundaryConditionInput, InitialConditionInput, SimulationRunRequest


@dataclass
class ResolvedProblem:
    """Validated physical problem specification and runtime execution targets."""

    problem: ProblemSpec
    is_canonical: bool
    nx: int
    ny: int | None
    nt: int
    exec_mode: str
    target_device: str
    estimated_memory_mb: dict[str, float] = field(default_factory=dict)


def build_ic_callable(ic_in: InitialConditionInput, Lx: float, Ly: float | None, dim: int):
    """Build deterministic initial temperature callable matching API input shape."""
    cx = ic_in.center_x_m if ic_in.center_x_m is not None else 0.5 * Lx
    cy = ic_in.center_y_m if ic_in.center_y_m is not None else (0.5 * Ly if Ly is not None else 0.0)

    if ic_in.kind == "uniform":
        val = float(ic_in.t0_k)
        return (
            (lambda x: np.full_like(np.asarray(x, dtype=np.float64), val, dtype=np.float64))
            if dim == 1
            else (lambda x, y: np.full_like(np.asarray(x, dtype=np.float64), val, dtype=np.float64))
        )
    if ic_in.kind == "gaussian_hotspot":
        t0, amp, sig2 = float(ic_in.t0_k), float(ic_in.amplitude_k), float(ic_in.sigma_m) ** 2
        if dim == 1:
            return lambda x: t0 + amp * np.exp(-((np.asarray(x, dtype=np.float64) - cx) ** 2) / (2.0 * sig2))
        return lambda x, y: t0 + amp * np.exp(
            -(((np.asarray(x, dtype=np.float64) - cx) ** 2 + (np.asarray(y, dtype=np.float64) - cy) ** 2) / (2.0 * sig2))
        )
    # "sine"
    t0, amp = float(ic_in.t0_k), float(ic_in.amplitude_k)
    if dim == 1:
        return lambda x: t0 + amp * np.sin(math.pi * np.asarray(x, dtype=np.float64) / Lx)
    assert Ly is not None
    return lambda x, y: t0 + amp * np.sin(math.pi * np.asarray(x, dtype=np.float64) / Lx) * np.sin(
        math.pi * np.asarray(y, dtype=np.float64) / Ly
    )


def _sudden_wall_value(bc: BoundaryCondition) -> float | None:
    """Temperature the wall is suddenly exposed to at t = 0, or None if this face cannot start a jump."""
    if bc.kind == "dirichlet":
        return bc.value
    return bc.t_inf if bc.kind == "robin" and bc.h > 0.0 else None


def has_t0_boundary_ic_mismatch(
    dim: int,
    lx: float,
    ly: float | None,
    ic_fn: Any,
    bcs: dict[str, BoundaryCondition],
) -> bool:
    """Return True iff a fixed-temperature face, or the surroundings of a convective one, disagrees with the initial condition at t = 0.

    A constant heat flux switched on at t = 0 counts too: it starts with the same square-root-of-time transient.
    """
    if any(bc.kind == "neumann" and bc.value for bc in bcs.values()):
        return True
    n_samples = 17
    if dim == 1:
        probes: tuple[tuple[str, np.ndarray], ...] = (
            ("left", np.array([0.0], dtype=np.float64)),
            ("right", np.array([lx], dtype=np.float64)),
        )
        for face, x_pt in probes:
            bc = bcs[face]
            wall = _sudden_wall_value(bc)
            if wall is None:
                continue
            ic_val = float(np.asarray(ic_fn(x_pt), dtype=np.float64).reshape(-1)[0])
            bc_val = float(wall)
            tol = 1e-6 * max(1.0, abs(ic_val), abs(bc_val))
            if abs(ic_val - bc_val) > tol:
                return True
        return False

    assert ly is not None
    xs = np.linspace(0.0, lx, n_samples, dtype=np.float64)
    ys = np.linspace(0.0, float(ly), n_samples, dtype=np.float64)
    probes_2d: tuple[tuple[str, np.ndarray, np.ndarray], ...] = (
        ("left", np.zeros_like(ys), ys),
        ("right", np.full_like(ys, lx), ys),
        ("bottom", xs, np.zeros_like(xs)),
        ("top", xs, np.full_like(xs, float(ly))),
    )
    for face, x_pts, y_pts in probes_2d:
        bc = bcs[face]
        wall = _sudden_wall_value(bc)
        if wall is None:
            continue
        ic_vals = np.asarray(ic_fn(x_pts, y_pts), dtype=np.float64)
        bc_val = float(wall)
        tol = 1e-6 * max(1.0, float(np.max(np.abs(ic_vals))), abs(bc_val))
        if float(np.max(np.abs(ic_vals - bc_val))) > tol:
            return True
    return False


def bc_to_domain(bc_in: BoundaryConditionInput, is_si: bool) -> BoundaryCondition:
    """Convert validated boundary condition schema to physics domain BoundaryCondition."""
    if is_si and bc_in.kind == "dirichlet" and bc_in.value is not None and bc_in.value <= 0.0:
        raise BackendError(422, "invalid_physical_input", f"Dirichlet temperature must be > 0 K, got {bc_in.value}.")
    if is_si and bc_in.kind == "robin" and bc_in.t_inf is not None and bc_in.t_inf <= 0.0:
        raise BackendError(422, "invalid_physical_input", f"Robin ambient T_inf must be > 0 K, got {bc_in.t_inf}.")
    return BoundaryCondition(kind=bc_in.kind, value=bc_in.value, h=bc_in.h, t_inf=bc_in.t_inf)


class ProblemResolver:
    """Stateless problem builder and execution admission validator."""

    def __init__(
        self,
        settings: BackendSettings,
        checkpoint_cache: CheckpointCache | None = None,
        capability: CapabilityProvider | None = None,
    ) -> None:
        self.settings = settings
        self.checkpoint_cache = checkpoint_cache
        if capability is not None:
            self.capability: CapabilityProvider = capability
        elif checkpoint_cache is not None:
            self.capability = LocalCapabilityProvider(checkpoint_cache)
        else:
            raise ValueError("ProblemResolver requires checkpoint_cache or capability.")

    def build_problem_spec(self, req: SimulationRunRequest) -> tuple[ProblemSpec, bool]:
        """Reconstruct validated physical ProblemSpec and canonical flag without hardware/resource admission gates."""
        base_prob: ProblemSpec | None = None
        if req.case_id is not None:
            try:
                base_prob = get_canonical_case(req.case_id)
            except KeyError as exc:
                raise BackendError(404, "case_not_found", str(exc)) from exc

        has_overrides = any(
            x is not None
            for x in (
                req.dimension,
                req.geometry,
                req.t_max,
                req.material,
                req.initial_temperature,
                req.boundary_conditions,
            )
        )

        if not has_overrides and base_prob is not None:
            return base_prob, True

        dim = req.dimension or (base_prob.dimension if base_prob else 1)
        lx = req.geometry.Lx if req.geometry else (base_prob.Lx if base_prob else 0.4)
        ly = (req.geometry.Ly if req.geometry else (base_prob.Ly if base_prob else 0.3)) if dim == 2 else None
        if dim == 2 and ly is None:
            raise BackendError(422, "invalid_geometry", "2D custom configuration requires geometry.Ly > 0.")
        if dim == 1 and req.geometry is not None and req.geometry.Ly is not None:
            raise BackendError(422, "invalid_geometry", "1D simulation must not specify geometry.Ly.")
        if req.dimension is not None and base_prob is not None and req.dimension != base_prob.dimension:
            if req.boundary_conditions is None or req.initial_temperature is None:
                raise BackendError(
                    422,
                    "incompatible_overrides",
                    "Changing spatial dimension requires explicit boundary_conditions and initial_temperature.",
                )

        t_max = req.t_max if req.t_max is not None else (base_prob.t_max if base_prob else 1000.0)
        is_si = (
            (base_prob is None)
            or (base_prob.units != "Dimensionless (DeepXDE parity)")
            or (req.material is not None)
        )

        if req.material is not None:
            mat = MaterialProperties(
                name=req.material.name,
                k=req.material.k,
                rho=req.material.rho,
                cp=req.material.cp,
                source_citation="User-supplied via backend API",
            )
        else:
            assert base_prob is not None
            mat = base_prob.material

        if req.initial_temperature is not None:
            if is_si and req.initial_temperature.t0_k <= 0.0:
                raise BackendError(
                    422,
                    "invalid_physical_input",
                    f"Initial temperature baseline t0_k must be > 0 K, got {req.initial_temperature.t0_k}.",
                )
            if is_si and (req.initial_temperature.t0_k + min(0.0, req.initial_temperature.amplitude_k)) <= 0.0:
                raise BackendError(
                    422,
                    "invalid_physical_input",
                    "Initial temperature perturbation produces non-positive absolute Kelvin temperature.",
                )
            ic_fn = build_ic_callable(req.initial_temperature, lx, ly, dim)
            ic_unit = "K" if is_si else "dimensionless"
            ic_desc = (
                f"Custom {req.initial_temperature.kind} IC (T0={req.initial_temperature.t0_k} {ic_unit}, "
                f"amp={req.initial_temperature.amplitude_k} {ic_unit})"
            )
        else:
            assert base_prob is not None
            ic_fn = base_prob.ic_fn
            ic_desc = base_prob.ic_description

        if req.boundary_conditions is not None:
            expected_faces = {"left", "right"} if dim == 1 else {"left", "right", "bottom", "top"}
            if set(req.boundary_conditions.keys()) != expected_faces:
                raise BackendError(
                    422,
                    "invalid_boundary_conditions",
                    f"{dim}D problem requires exact boundary keys {sorted(expected_faces)}, "
                    f"got {sorted(req.boundary_conditions.keys())}.",
                )
            bcs = {k: bc_to_domain(v, is_si=is_si) for k, v in req.boundary_conditions.items()}
        else:
            assert base_prob is not None
            bcs = dict(base_prob.bcs)

        if base_prob and req.boundary_conditions is None and req.initial_temperature is None:
            is_step = bool(base_prob.is_step_discontinuous)
        else:
            is_step = has_t0_boundary_ic_mismatch(dim, lx, ly, ic_fn, bcs)
        cid = f"custom-{base_prob.case_id if base_prob else 'problem'}"
        try:
            prob = ProblemSpec(
                case_id=cid,
                description=f"Custom configuration based on {base_prob.case_id}" if base_prob else "Custom heat conduction setup",
                dimension=dim,
                Lx=lx,
                Ly=ly,
                t_max=t_max,
                material=mat,
                ic_fn=ic_fn,
                bcs=bcs,
                is_step_discontinuous=is_step,
                units=base_prob.units if (base_prob and req.material is None and not is_si) else "SI (m, s, K, W, kg, J)",
                ic_description=ic_desc,
                source_method="Backend custom specification (unvalidated)",
            )
        except Exception as exc:
            raise BackendError(422, "invalid_problem_spec", str(exc)) from exc
        return prob, False

    def resolve(self, req: SimulationRunRequest) -> ResolvedProblem:
        """Build ProblemSpec and validate grid, device, checkpoint, training, memory, and solver admission."""
        prob, is_canonical = self.build_problem_spec(req)

        # Resolve grid sizes BEFORE any allocation
        dim = prob.dimension
        nx = req.nx if req.nx is not None else (101 if dim == 1 else 51)
        if dim == 1:
            if req.ny is not None:
                raise BackendError(422, "invalid_grid", "1D simulation cannot specify 'ny'.")
            ny = None
        else:
            ny = req.ny if req.ny is not None else 51
        nt = req.nt

        exec_mode = "pinn_pretrained" if req.execution_mode == "pinn" else req.execution_mode

        if nx > self.settings.max_spatial_dim or (ny is not None and ny > self.settings.max_spatial_dim):
            raise BackendError(
                422,
                "resource_limit_exceeded",
                f"Spatial grid size exceeds max_spatial_dim={self.settings.max_spatial_dim}.",
            )
        if nt > self.settings.max_time_steps:
            raise BackendError(
                422,
                "resource_limit_exceeded",
                f"Temporal step count exceeds max_time_steps={self.settings.max_time_steps}.",
            )
        total_pts = nt * nx * (ny if ny is not None else 1)
        canonical_2d_admissible = (
            is_canonical
            and dim == 2
            and exec_mode in ("pinn_pretrained", "reference")
            and self.settings.max_total_grid_points >= 250_000
            and nx <= 101
            and (ny is not None and ny <= 101)
            and nt <= 101
            and total_pts <= self.settings.max_canonical_2d_grid_points
        )
        effective_grid_cap = (
            self.settings.max_canonical_2d_grid_points if canonical_2d_admissible else self.settings.max_total_grid_points
        )
        if total_pts > effective_grid_cap:
            msg = (
                f"Requested grid ({total_pts:,} points) exceeds canonical validated limit={effective_grid_cap:,}."
                if canonical_2d_admissible
                else (
                    f"Requested grid ({total_pts:,} points) exceeds general/custom limit="
                    f"{self.settings.max_total_grid_points:,} points"
                    + (
                        " (canonical 2D validated grid 101x101x101 is permitted only for unmodified Case-2A/2B in pinn_pretrained/reference mode)."
                        if dim == 2
                        else "."
                    )
                )
            )
            raise BackendError(422, "resource_limit_exceeded", msg)

        if req.parallel_backend == "cuda_gpu" and exec_mode == "reference":
            raise BackendError(
                422,
                "conflicting_device",
                "Reference analytical/Crank-Nicolson solvers run strictly on CPU; cannot combine with parallel_backend='cuda_gpu'.",
            )
        if req.device == "cuda" and not self.capability.cuda_available():
            raise BackendError(422, "cuda_unavailable", "CUDA device requested, but CUDA is not available.")
        if req.parallel_backend == "cuda_gpu" and not self.capability.cuda_available():
            raise BackendError(422, "cuda_unavailable", "cuda_gpu parallel_backend requested, but CUDA is not available.")
        if req.parallel_backend == "cuda_gpu" and req.device == "cpu":
            raise BackendError(422, "conflicting_device", "Cannot combine device='cpu' with parallel_backend='cuda_gpu'.")
        if req.parallel_backend in ("seq_cpu", "thread_cpu") and req.device == "cuda":
            raise BackendError(422, "conflicting_device", "Cannot combine device='cuda' with CPU parallel_backend.")

        # Analytical and sparse Crank-Nicolson reference solvers always execute on CPU; never misreport CUDA or bill VRAM.
        target_device = (
            "cpu"
            if exec_mode == "reference"
            else (
                "cuda"
                if (req.device == "cuda" or req.parallel_backend == "cuda_gpu")
                else (
                    "cpu"
                    if (req.device == "cpu" or req.parallel_backend in ("seq_cpu", "thread_cpu"))
                    else ("cuda" if self.capability.cuda_available() else "cpu")
                )
            )
        )

        if exec_mode == "pinn_pretrained":
            if not is_canonical:
                raise BackendError(
                    422,
                    "custom_pretrained_mismatch",
                    "Canonical pretrained weights cannot be applied to modified physical inputs; use execution_mode='pinn_train' or 'reference'.",
                )
            if not self.capability.checkpoint_exists(prob.case_id):
                if isinstance(self.capability, WorkerCapabilityProvider) and prob.case_id in CANONICAL_CHECKPOINT_CASES:
                    raise BackendError(
                        422,
                        "checkpoint_unavailable",
                        "The GPU workstation's networks do not match this release; it needs updating. Use execution_mode='reference' meanwhile.",
                    )
                raise BackendError(
                    422,
                    "checkpoint_unavailable",
                    f"No canonical PINN checkpoint exists for '{prob.case_id}'; use execution_mode='reference' or 'pinn_train'.",
                )

        n_coll_total = 0
        if exec_mode == "pinn_train":
            topts = req.training_options
            if topts is not None:
                if topts.adam_steps > self.settings.max_train_adam_steps:
                    raise BackendError(
                        422,
                        "resource_limit_exceeded",
                        f"adam_steps={topts.adam_steps} exceeds max_train_adam_steps={self.settings.max_train_adam_steps}.",
                    )
                n_coll_total = topts.n_interior + topts.n_ic + (2 if dim == 1 else 4) * topts.n_bc_per_face
                if n_coll_total > self.settings.max_train_collocation_points:
                    raise BackendError(
                        422,
                        "resource_limit_exceeded",
                        f"Collocation points ({n_coll_total}) exceed max_train_collocation_points={self.settings.max_train_collocation_points}.",
                    )
                if topts.model_type == "step_lifted":
                    try:
                        resolve_step_lift_params(prob)
                    except ValueError as exc:
                        raise BackendError(422, "step_lifted_inapplicable", str(exc)) from exc

        mem_est = estimate_job_memory_mb(
            nx=nx,
            ny=ny,
            nt=nt,
            exec_mode=exec_mode,
            target_device=target_device,
            n_collocation_total=n_coll_total,
        )
        if mem_est["estimated_ram_mb"] > self.settings.max_estimated_ram_mb:
            raise BackendError(
                422,
                "memory_budget_exceeded",
                f"Estimated host RAM ({mem_est['estimated_ram_mb']:.1f} MB) exceeds max_estimated_ram_mb={self.settings.max_estimated_ram_mb:.1f} MB.",
            )
        if mem_est["estimated_vram_mb"] > self.settings.max_estimated_vram_mb:
            raise BackendError(
                422,
                "memory_budget_exceeded",
                f"Estimated CUDA VRAM ({mem_est['estimated_vram_mb']:.1f} MB) exceeds max_estimated_vram_mb={self.settings.max_estimated_vram_mb:.1f} MB.",
            )

        if exec_mode == "reference" and req.reference_solver == "analytical":
            if not is_canonical or prob.case_id not in ANALYTICAL_CASE_IDS:
                raise BackendError(
                    422,
                    "analytical_unavailable",
                    f"Analytical solver is only available for unmodified {', '.join(ANALYTICAL_CASE_IDS)}; use 'crank_nicolson' or 'auto'.",
                )

        return ResolvedProblem(
            problem=prob,
            is_canonical=is_canonical,
            nx=nx,
            ny=ny,
            nt=nt,
            exec_mode=exec_mode,
            target_device=target_device,
            estimated_memory_mb=mem_est,
        )
