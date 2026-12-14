"""Closed-form analytical and Crank-Nicolson numerical reference solvers."""

from .analytical import (
    evaluate_analytical,
    solve_case_0_analytical,
    solve_case_1a_analytical,
    solve_case_1b_analytical,
    solve_case_1c_analytical,
    solve_case_2a_analytical,
)
from .crank_nicolson import (
    ReferenceSolution,
    solve_1d_crank_nicolson,
    solve_2d_crank_nicolson,
    solve_reference,
)

__all__ = [
    "ReferenceSolution",
    "evaluate_analytical",
    "solve_1d_crank_nicolson",
    "solve_2d_crank_nicolson",
    "solve_case_0_analytical",
    "solve_case_1a_analytical",
    "solve_case_1b_analytical",
    "solve_case_1c_analytical",
    "solve_case_2a_analytical",
    "solve_reference",
]
