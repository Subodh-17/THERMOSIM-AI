"""Canonical 1D and 2D heat-conduction benchmark cases per MATHEMATICAL_SPECIFICATION.md Sec. 4.2."""

from __future__ import annotations

import numpy as np

from .problem import BoundaryCondition, MaterialProperties, ProblemSpec

CARBON_STEEL = MaterialProperties(
    name="Carbon Steel",
    k=50.0,
    rho=7850.0,
    cp=460.0,
    source_citation="Nominal carbon steel engineering properties (Rev 2 Math Spec Sec. 4.2)",
)

COPPER = MaterialProperties(
    name="Copper",
    k=401.0,
    rho=8960.0,
    cp=385.0,
    source_citation="Nominal pure copper engineering properties (Rev 2 Math Spec Sec. 4.2)",
)

DIMENSIONLESS_UNIT = MaterialProperties(
    name="Dimensionless Parity Medium (alpha=0.4)",
    k=0.4,
    rho=1.0,
    cp=1.0,
    source_citation="DeepXDE Heat Equation Demo (https://deepxde.readthedocs.io/en/stable/demos/pinn_forward/heat.html)",
)


def make_case_0() -> ProblemSpec:
    """DeepXDE 1D dimensionless heat equation parity case."""
    return ProblemSpec(
        case_id="Case-0",
        description="DeepXDE 1D dimensionless transient heat equation parity benchmark (alpha=0.4)",
        dimension=1,
        Lx=1.0,
        t_max=1.0,
        material=DIMENSIONLESS_UNIT,
        ic_fn=lambda x: np.sin(np.pi * x),
        bcs={
            "left": BoundaryCondition(kind="dirichlet", value=0.0),
            "right": BoundaryCondition(kind="dirichlet", value=0.0),
        },
        units="Dimensionless (DeepXDE parity)",
        t_ref_override=0.0,
        delta_t_ref_override=1.0,
        source_method="DeepXDE heat.html exact analytical setup",
    )


def make_case_1a() -> ProblemSpec:
    """1D Carbon Steel rod with insulated left face and Bi=2.0 Robin cooling on right face."""
    L = 0.2
    return ProblemSpec(
        case_id="Case-1A",
        description="1D Carbon Steel slab with insulated left boundary and Bi=2.0 Robin convective cooling on right boundary",
        dimension=1,
        Lx=L,
        t_max=1000.0,
        material=CARBON_STEEL,
        ic_fn=lambda x: np.full_like(x, 400.0, dtype=np.float64),
        bcs={
            "left": BoundaryCondition(kind="neumann", value=0.0),
            "right": BoundaryCondition(kind="robin", h=500.0, t_inf=300.0),
        },
        is_step_discontinuous=True,
        source_method="Analytical Robin eigenvalue series + 1D Crank-Nicolson",
    )


def make_case_1b() -> ProblemSpec:
    """1D Carbon Steel adiabatic cosine redistribution (strict energy conservation audit case)."""
    L = 0.5
    return ProblemSpec(
        case_id="Case-1B",
        description="1D Carbon Steel insulated rod cosine temperature redistribution (strict Delta U = 0)",
        dimension=1,
        Lx=L,
        t_max=2000.0,
        material=CARBON_STEEL,
        ic_fn=lambda x: 350.0 + 50.0 * np.cos(np.pi * x / L),
        bcs={
            "left": BoundaryCondition(kind="neumann", value=0.0),
            "right": BoundaryCondition(kind="neumann", value=0.0),
        },
        source_method="Exact single-mode analytical solution + 1D Crank-Nicolson",
    )


def make_case_1c() -> ProblemSpec:
    """1D Copper rod with step Dirichlet boundaries (evaluated at t >= t_min=0.5s)."""
    L = 0.5
    return ProblemSpec(
        case_id="Case-1C",
        description="1D Copper rod with step Dirichlet heating (T_L=400 K, T_R=300 K, T_0=300 K)",
        dimension=1,
        Lx=L,
        t_max=600.0,
        material=COPPER,
        ic_fn=lambda x: np.full_like(x, 300.0, dtype=np.float64),
        bcs={
            "left": BoundaryCondition(kind="dirichlet", value=400.0),
            "right": BoundaryCondition(kind="dirichlet", value=300.0),
        },
        is_step_discontinuous=True,
        source_method="Fourier sine series (t >= 0.5s) + Rannacher Crank-Nicolson",
    )


def make_case_2a() -> ProblemSpec:
    """2D Carbon Steel rectangular plate sinusoidal decay with Dirichlet boundaries."""
    Lx, Ly = 0.4, 0.3
    return ProblemSpec(
        case_id="Case-2A",
        description="2D Carbon Steel non-square plate sinusoidal decay with uniform Dirichlet edges",
        dimension=2,
        Lx=Lx,
        Ly=Ly,
        t_max=1000.0,
        material=CARBON_STEEL,
        ic_fn=lambda x, y: 300.0 + 100.0 * np.sin(np.pi * x / Lx) * np.sin(np.pi * y / Ly),
        bcs={
            "left": BoundaryCondition(kind="dirichlet", value=300.0),
            "right": BoundaryCondition(kind="dirichlet", value=300.0),
            "bottom": BoundaryCondition(kind="dirichlet", value=300.0),
            "top": BoundaryCondition(kind="dirichlet", value=300.0),
        },
        source_method="Exact 2D analytical solution + 2D Sparse Crank-Nicolson (splu)",
    )


def make_case_2b() -> ProblemSpec:
    """2D Carbon Steel plate with Gaussian hotspot IC and mixed Dirichlet/Neumann/Robin BCs."""
    Lx, Ly = 0.4, 0.3
    return ProblemSpec(
        case_id="Case-2B",
        description="2D Carbon Steel plate with Gaussian hotspot IC, left Dirichlet 350 K, insulated top/bottom, right Robin Bi=2.0",
        dimension=2,
        Lx=Lx,
        Ly=Ly,
        t_max=1000.0,
        material=CARBON_STEEL,
        ic_fn=lambda x, y: 300.0 + 100.0 * np.exp(-((x - 0.2) ** 2 + (y - 0.15) ** 2) / 0.005),
        bcs={
            "left": BoundaryCondition(kind="dirichlet", value=350.0),
            "right": BoundaryCondition(kind="robin", h=250.0, t_inf=300.0),
            "bottom": BoundaryCondition(kind="neumann", value=0.0),
            "top": BoundaryCondition(kind="neumann", value=0.0),
        },
        is_step_discontinuous=True,
        source_method="2D Sparse Crank-Nicolson (splu) with Rannacher start-up",
    )


_CASE_FACTORIES = {
    "Case-0": make_case_0,
    "Case-1A": make_case_1a,
    "Case-1B": make_case_1b,
    "Case-1C": make_case_1c,
    "Case-2A": make_case_2a,
    "Case-2B": make_case_2b,
}


def list_canonical_cases() -> list[str]:
    """Return available canonical benchmark case IDs."""
    return list(_CASE_FACTORIES.keys())


def get_canonical_case(case_id: str) -> ProblemSpec:
    """Instantiate a canonical benchmark case by ID."""
    if case_id not in _CASE_FACTORIES:
        raise KeyError(f"Unknown case_id '{case_id}'. Valid options: {list(_CASE_FACTORIES.keys())}")
    return _CASE_FACTORIES[case_id]()
