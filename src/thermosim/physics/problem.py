"""Domain schemas, boundary conditions, material properties, and dimensionless scaling."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator


class MaterialProperties(BaseModel):
    """Homogeneous isotropic solid thermal properties in SI units."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    name: str
    k: float = Field(..., gt=0.0, description="Thermal conductivity [W/(m*K)]")
    rho: float = Field(..., gt=0.0, description="Density [kg/m^3]")
    cp: float = Field(..., gt=0.0, description="Specific heat capacity [J/(kg*K)]")
    source_citation: str = "Standard engineering thermal property table"

    @property
    def alpha(self) -> float:
        """Thermal diffusivity alpha = k / (rho * cp) [m^2/s]."""
        return self.k / (self.rho * self.cp)


class BoundaryCondition(BaseModel):
    """Thermal boundary condition (Dirichlet, inward-flux Neumann, or Robin convection)."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True, allow_inf_nan=False)

    kind: Literal["dirichlet", "neumann", "robin"]
    value: float | None = Field(
        default=None,
        description="Prescribed boundary temperature [K] for Dirichlet, or inward heat flux q''_in [W/m^2] for Neumann.",
    )
    h: float = Field(default=0.0, ge=0.0, description="Convective coefficient [W/(m^2*K)] for Robin.")
    t_inf: float | None = Field(default=None, description="Ambient temperature [K] for Robin.")
    fn: Callable[..., np.ndarray | float] | None = Field(
        default=None,
        description="Optional callable fn(coords, t) returning boundary temperature, inward flux, or T_inf.",
    )

    @model_validator(mode="after")
    def _validate_fields(self) -> "BoundaryCondition":
        if self.kind == "dirichlet" and self.value is None and self.fn is None:
            raise ValueError("Dirichlet BC requires 'value' or 'fn'.")
        if self.kind == "neumann" and self.value is None and self.fn is None:
            raise ValueError("Neumann BC requires inward flux 'value' (0.0 for adiabatic) or 'fn'.")
        if self.kind == "robin" and self.t_inf is None and self.fn is None:
            raise ValueError("Robin BC requires 't_inf' or 'fn'.")
        return self

    def eval_value(self, coords: np.ndarray, t: float | np.ndarray) -> np.ndarray:
        """Evaluate prescribed T_b (Dirichlet), q''_in (Neumann), or T_inf (Robin) on boundary points."""
        if self.fn is not None:
            res = np.asarray(self.fn(coords, t), dtype=np.float64)
            if res.ndim == 0:
                return np.full(coords.shape[0], float(res), dtype=np.float64)
            return res.reshape(-1).astype(np.float64)
        scalar = self.t_inf if self.kind == "robin" else self.value
        assert scalar is not None
        return np.full(coords.shape[0], float(scalar), dtype=np.float64)


@dataclass(frozen=True)
class ScalingInfo:
    """Deterministic dimensionless reference scales per MATHEMATICAL_SPECIFICATION.md Sec. 3."""

    L_ref: float
    T_ref: float
    Delta_T_ref: float
    T_base: float
    Fo_max: float


class ProblemSpec(BaseModel):
    """Complete heat-conduction problem specification with Section 3.5 provenance metadata."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True, allow_inf_nan=False)

    case_id: str
    description: str
    dimension: Literal[1, 2]
    Lx: float = Field(..., gt=0.0, description="Domain length along x [m] (or dimensionless for Case-0)")
    Ly: float | None = Field(default=None, gt=0.0, description="Domain length along y [m] for 2D")
    t_max: float = Field(..., gt=0.0, description="Simulation duration [s] (or dimensionless for Case-0)")
    material: MaterialProperties
    ic_fn: Callable[..., np.ndarray | float]
    bcs: dict[str, BoundaryCondition]
    source_fn: Callable[..., np.ndarray | float] | None = None
    is_step_discontinuous: bool = False
    units: str = "SI (m, s, K, W, kg, J)"
    t_ref_override: float | None = None
    delta_t_ref_override: float | None = None
    source_method: str = "Team-defined physical specification"

    @model_validator(mode="after")
    def _validate_problem(self) -> "ProblemSpec":
        if (self.t_ref_override is None) != (self.delta_t_ref_override is None):
            raise ValueError("Provide both t_ref_override and delta_t_ref_override together, or neither.")
        if self.delta_t_ref_override is not None and self.delta_t_ref_override <= 0.0:
            raise ValueError("delta_t_ref_override must be strictly positive.")
        if self.dimension == 1:
            expected = {"left", "right"}
            if set(self.bcs.keys()) != expected:
                raise ValueError(f"1D problem requires BCs for {expected}, got {set(self.bcs.keys())}.")
        else:
            if self.Ly is None:
                raise ValueError("2D problem requires Ly > 0.")
            expected = {"left", "right", "bottom", "top"}
            if set(self.bcs.keys()) != expected:
                raise ValueError(f"2D problem requires BCs for {expected}, got {set(self.bcs.keys())}.")
        return self

    def eval_ic(self, x: np.ndarray, y: np.ndarray | None = None) -> np.ndarray:
        """Evaluate initial temperature T_0 on grid/points."""
        if self.dimension == 1:
            res = np.asarray(self.ic_fn(x), dtype=np.float64)
            return np.full_like(x, float(res), dtype=np.float64) if res.ndim == 0 else res
        if y is None:
            raise ValueError("2D eval_ic requires y coordinates.")
        res = np.asarray(self.ic_fn(x, y), dtype=np.float64)
        return np.full_like(x, float(res), dtype=np.float64) if res.ndim == 0 else res

    def eval_source(self, x: np.ndarray, t: float | np.ndarray, y: np.ndarray | None = None) -> np.ndarray:
        """Evaluate volumetric internal heat generation q''' [W/m^3] (scalar or vectorized t)."""
        if self.source_fn is None:
            return np.zeros_like(x, dtype=np.float64)
        if self.dimension == 1:
            res = np.asarray(self.source_fn(x, t), dtype=np.float64)
            return np.full_like(x, float(res), dtype=np.float64) if res.ndim == 0 else res
        if y is None:
            raise ValueError("2D eval_source requires y coordinates.")
        res = np.asarray(self.source_fn(x, y, t), dtype=np.float64)
        return np.full_like(x, float(res), dtype=np.float64) if res.ndim == 0 else res

    def compute_scaling(self) -> ScalingInfo:
        """Compute deterministic scaling constants per MATHEMATICAL_SPECIFICATION.md Sec. 3."""
        L_ref = self.Lx if self.dimension == 1 else max(self.Lx, float(self.Ly))
        Fo_max = self.material.alpha * self.t_max / (L_ref**2)

        if self.t_ref_override is not None and self.delta_t_ref_override is not None:
            return ScalingInfo(
                L_ref=L_ref,
                T_ref=self.t_ref_override,
                Delta_T_ref=self.delta_t_ref_override,
                T_base=self.t_ref_override,
                Fo_max=Fo_max,
            )

        t_probes = np.linspace(0.0, self.t_max, 9)
        if self.dimension == 1:
            xs = np.linspace(0.0, self.Lx, 101)
            T0_vals = self.eval_ic(xs)
            q_src_max = max(float(np.max(np.abs(self.eval_source(xs, float(ts))))) for ts in t_probes)
        else:
            xs = np.linspace(0.0, self.Lx, 41)
            ys = np.linspace(0.0, float(self.Ly), 41)
            X, Y = np.meshgrid(xs, ys, indexing="ij")
            T0_vals = self.eval_ic(X, Y)
            q_src_max = max(float(np.max(np.abs(self.eval_source(X, float(ts), Y)))) for ts in t_probes)

        lows = [float(np.min(T0_vals))]
        highs = [float(np.max(T0_vals))]
        q_in_max = 0.0

        for face, bc in self.bcs.items():
            pts = self._face_sample_coords(face)
            for ts in t_probes:
                vals = bc.eval_value(pts, float(ts))
                if bc.kind in ("dirichlet", "robin"):
                    lows.append(float(np.min(vals)))
                    highs.append(float(np.max(vals)))
                else:
                    q_in_max = max(q_in_max, float(np.max(np.abs(vals))))

        T_ref = min(lows)
        T_hi = max(highs)
        delta_T_ref = max(
            T_hi - T_ref,
            q_src_max * (L_ref**2) / self.material.k,
            q_in_max * L_ref / self.material.k,
            1.0,
        )
        return ScalingInfo(
            L_ref=L_ref,
            T_ref=T_ref,
            Delta_T_ref=delta_T_ref,
            T_base=T_ref,
            Fo_max=Fo_max,
        )

    def _face_sample_coords(self, face: str) -> np.ndarray:
        if self.dimension == 1:
            return np.array([[0.0 if face == "left" else self.Lx]], dtype=np.float64)
        Ly = float(self.Ly)
        n = 41
        if face in ("left", "right"):
            x_val = 0.0 if face == "left" else self.Lx
            return np.column_stack([np.full(n, x_val), np.linspace(0.0, Ly, n)])
        y_val = 0.0 if face == "bottom" else Ly
        return np.column_stack([np.linspace(0.0, self.Lx, n), np.full(n, y_val)])

    def case_manifest(self) -> dict[str, Any]:
        """Return Section 3.5 data provenance manifest."""
        scaling = self.compute_scaling()
        return {
            "case_id": self.case_id,
            "description": self.description,
            "governing_equation": "rho * cp * dT/dt = div(k * grad(T)) + q'''",
            "dimension": self.dimension,
            "geometry": {"Lx": self.Lx, "Ly": self.Ly},
            "t_max": self.t_max,
            "material": self.material.model_dump(),
            "alpha": self.material.alpha,
            "boundary_conditions": {
                k: {
                    "kind": v.kind,
                    "value": v.value,
                    "h": v.h,
                    "t_inf": v.t_inf,
                    "has_callable": v.fn is not None,
                }
                for k, v in self.bcs.items()
            },
            "has_source": self.source_fn is not None,
            "units": self.units,
            "scaling": {
                "L_ref": scaling.L_ref,
                "T_ref": scaling.T_ref,
                "Delta_T_ref": scaling.Delta_T_ref,
                "T_base": scaling.T_base,
                "Fo_max": scaling.Fo_max,
            },
            "is_step_discontinuous": self.is_step_discontinuous,
            "source_method": self.source_method,
        }
