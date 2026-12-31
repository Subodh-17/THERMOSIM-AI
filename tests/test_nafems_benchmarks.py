"""The solver against two heat-transfer benchmarks published by NAFEMS, an independent engineering body.

NAFEMS, "The Standard NAFEMS Benchmarks" (TNSB, 1990), tests T3 and T4. The targets are the published ones, not computed here.
"""
import numpy as np
import pytest

from thermosim.physics.problem import BoundaryCondition, MaterialProperties, ProblemSpec
from thermosim.reference.crank_nicolson import solve_1d_crank_nicolson, solve_2d_crank_nicolson

INSULATED = BoundaryCondition(kind="neumann", value=0.0)
KELVIN = 273.15


def test_t3_one_dimensional_transient_conduction():
    """0.1 m bar at 0 C; one end held at 0 C, the other follows 100 sin(pi t / 40) C. Target: 36.60 C at x = 0.08 m, t = 32 s."""
    problem = ProblemSpec(
        case_id="NAFEMS-T3", description="1D transient conduction", dimension=1, Lx=0.1, t_max=32.0,
        material=MaterialProperties(name="NAFEMS T3", k=35.0, rho=7200.0, cp=440.5),
        ic_fn=lambda x: np.full_like(x, KELVIN),
        bcs={"left": BoundaryCondition(kind="dirichlet", value=KELVIN),
             "right": BoundaryCondition(kind="dirichlet", fn=lambda _c, t: KELVIN + 100.0 * np.sin(np.pi * t / 40.0))},
    )
    r = solve_1d_crank_nicolson(problem, nx=101, nt=321)
    assert r.x[80] == pytest.approx(0.08) and r.t[-1] == pytest.approx(32.0)
    assert r.T[-1, 80] - KELVIN == pytest.approx(36.60, abs=0.05)


def test_t4_two_dimensional_conduction_with_convection():
    """0.6 x 1.0 m plate: bottom 100 C, left insulated, right and top cooled by air at 0 C. Target: 18.3 C at (0.6, 0.2) m."""
    air = BoundaryCondition(kind="robin", h=750.0, t_inf=KELVIN)
    problem = ProblemSpec(
        case_id="NAFEMS-T4", description="2D steady conduction with convection", dimension=2, Lx=0.6, Ly=1.0, t_max=60000.0,
        material=MaterialProperties(name="NAFEMS T4", k=52.0, rho=7850.0, cp=460.0),  # the steady answer does not depend on rho and cp
        ic_fn=lambda x, y: np.full_like(x, KELVIN),
        bcs={"left": INSULATED, "right": air, "top": air, "bottom": BoundaryCondition(kind="dirichlet", value=KELVIN + 100.0)},
    )
    r = solve_2d_crank_nicolson(problem, nx=61, ny=101, nt=301)
    assert r.T[-1][60, 20] - KELVIN == pytest.approx(18.3, abs=0.1)
