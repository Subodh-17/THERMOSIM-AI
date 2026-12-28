"""Regression tests for Stage-2 L-BFGS/XPINN cancellation and BC callable validation."""

from __future__ import annotations

import numpy as np
import pytest

from thermosim.physics import BoundaryCondition, get_canonical_case
from thermosim.pinn.config import PINNConfig
from thermosim.pinn.domain_decomp import DomainDecompConfig, train_domain_decomposed_pinn
from thermosim.pinn.trainer import train_pinn
from thermosim.reference import evaluate_analytical


def test_train_pinn_cancels_inside_lbfgs_closure() -> None:
    prob = get_canonical_case("Case-0")
    cfg = PINNConfig.for_problem(
        prob,
        model_type="mlp",
        hidden_layers=(8, 8),
        adam_steps=2,
        n_interior=64,
        n_ic=16,
        n_bc_per_face=16,
        lbfgs_mode="always",
        lbfgs_max_iter=10,
        device="cpu",
        seed=7,
    )
    calls = [0]

    def _cancel_after_adam() -> bool:
        calls[0] += 1
        # Calls 1..2: Adam steps; call 3: L-BFGS entry guard; call 4: inside L-BFGS closure.
        return calls[0] >= 4

    with pytest.raises(InterruptedError, match="cancelled"):
        train_pinn(prob, cfg, output_dir=None, cancel_check=_cancel_after_adam)
    assert calls[0] == 4


def test_train_domain_decomposed_pinn_respects_cancel_check() -> None:
    prob = get_canonical_case("Case-0")
    cfg = DomainDecompConfig(
        n_subdomains=2,
        hidden_layers=(8, 8),
        adam_steps=3,
        lbfgs_max_iter=5,
        n_interior_per_sub=16,
        n_ic_per_sub=8,
        n_bc_per_end=8,
        n_interface_t=8,
        device="cpu",
        seed=11,
    )
    calls = [0]

    def _cancel_in_lbfgs() -> bool:
        calls[0] += 1
        # Calls 1..3: Adam steps; call 4: L-BFGS entry guard; call 5: inside L-BFGS closure.
        return calls[0] >= 5

    with pytest.raises(InterruptedError, match="cancelled"):
        train_domain_decomposed_pinn(
            prob, cfg, nx_eval=11, nt_eval=11, cancel_check=_cancel_in_lbfgs
        )
    assert calls[0] == 5


def test_boundary_condition_eval_value_validates_callable_shape() -> None:
    coords = np.zeros((5, 2), dtype=np.float64)
    t = np.zeros((5,), dtype=np.float64)

    bc_scalar = BoundaryCondition(kind="dirichlet", fn=lambda c, _t: 300.0)
    assert bc_scalar.eval_value(coords, t).shape == (5,)

    bc_col = BoundaryCondition(kind="dirichlet", fn=lambda c, _t: np.full((5, 1), 310.0))
    assert bc_col.eval_value(coords, t).shape == (5,)

    bc_wrong_len = BoundaryCondition(kind="dirichlet", fn=lambda c, _t: np.array([1.0, 2.0]))
    with pytest.raises(ValueError, match="returned 2 values for 5 boundary points"):
        bc_wrong_len.eval_value(coords, t)

    bc_wrong_shape = BoundaryCondition(kind="dirichlet", fn=lambda c, _t: np.zeros((5, 2)))
    with pytest.raises(ValueError, match="invalid shape"):
        bc_wrong_shape.eval_value(coords, t)


@pytest.mark.parametrize(
    "bad_fn",
    [
        lambda c, _t: float("nan"),
        lambda c, _t: float("inf"),
        lambda c, _t: float("-inf"),
        lambda c, _t: np.array([300.0, np.nan, 300.0, 300.0, 300.0]),
        lambda c, _t: np.array([300.0, 300.0, np.inf, 300.0, 300.0]),
        lambda c, _t: np.full((5, 1), -np.inf),
    ],
)
def test_boundary_condition_eval_value_rejects_non_finite_callable(bad_fn) -> None:
    coords = np.zeros((5, 2), dtype=np.float64)
    t = np.zeros((5,), dtype=np.float64)
    bc = BoundaryCondition(kind="dirichlet", fn=bad_fn)
    with pytest.raises(ValueError, match="non-finite"):
        bc.eval_value(coords, t)


def test_evaluate_analytical_rejects_callable_bc_fn_clearly() -> None:
    x = np.linspace(0.0, 0.1, 5)
    t = np.linspace(0.0, 1.0, 3)

    prob_1a = get_canonical_case("Case-1A")
    rb_fn = BoundaryCondition(kind="robin", h=prob_1a.bcs["right"].h, fn=lambda c, _t: 300.0)
    prob_1a_fn = prob_1a.model_copy(update={"bcs": {**prob_1a.bcs, "right": rb_fn}})
    with pytest.raises(ValueError, match="callable bc.fn is not supported"):
        evaluate_analytical(prob_1a_fn, x, t)

    prob_1c = get_canonical_case("Case-1C")
    lb_fn = BoundaryCondition(kind="dirichlet", fn=lambda c, _t: 400.0)
    prob_1c_fn = prob_1c.model_copy(update={"bcs": {**prob_1c.bcs, "left": lb_fn}})
    with pytest.raises(ValueError, match="callable bc.fn is not supported"):
        evaluate_analytical(prob_1c_fn, x, t)
