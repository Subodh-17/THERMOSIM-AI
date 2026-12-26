"""Scientific validation, reproducibility, and energy-conservation tests for HeatPINN."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import torch

from thermosim.physics import energy_refinement_levels, get_canonical_case
from thermosim.pinn import (
    PINNConfig,
    PINNModel,
    audit_pinn_energy_convergence,
    evaluate_pinn_against_reference,
    load_pinn_checkpoint,
    train_pinn,
)
from thermosim.pinn.config import resolve_device

REPO_ROOT = Path(__file__).resolve().parents[2]
OUTPUTS_DIR = REPO_ROOT / "experiments" / "pinn" / "outputs"


def _load_checkpoint_model(case_dir: Path, dimension: int) -> tuple[PINNModel, PINNConfig]:
    """Load saved HeatPINN or StepLiftedHeatPINN checkpoint and PINNConfig from a validated run directory."""
    manifest = json.loads((case_dir / "manifest.json").read_text(encoding="utf-8"))
    case_id = manifest.get("case", {}).get("case_id")
    prob = get_canonical_case(case_id) if case_id else None
    cfg_raw = PINNConfig(**manifest["pinn_config"])
    model, cfg, _ = load_pinn_checkpoint(case_dir, problem=prob, device=resolve_device(cfg_raw.device))
    assert model.dimension == dimension
    return model, cfg


def test_pinn_determinism_tf32_and_checkpoint_roundtrip(tmp_path: Path) -> None:
    """Verify fixed-seed determinism, TF32 off enforcement, and float32/float64 reload parity."""
    prob = get_canonical_case("Case-0")
    cfg = PINNConfig.for_problem(
        prob, adam_steps=150, lbfgs_mode="always", lbfgs_max_iter=10, device="auto", log_interval=50
    )

    res1 = train_pinn(prob, cfg, output_dir=tmp_path / "run1")
    res2 = train_pinn(prob, cfg, output_dir=tmp_path / "run2")

    assert res1.manifest["allow_tf32"] is False
    assert res1.manifest["fp32_matmul_precision"] == "highest"
    assert res1.manifest["init_weights_sha256"] == res2.manifest["init_weights_sha256"]
    assert res1.manifest["final_model_dtype"] == "torch.float64"
    assert (tmp_path / "run1" / "model.pt").exists()
    assert (tmp_path / "run1" / "manifest.json").exists()
    assert (tmp_path / "run1" / "history.json").exists()
    assert res1.final_losses["total"] < res1.history[0]["total"]

    eval1 = evaluate_pinn_against_reference(res1.model, prob, config=cfg, nx=51, nt=21)
    eval2 = evaluate_pinn_against_reference(res2.model, prob, config=cfg, nx=51, nt=21)
    assert float(np.max(np.abs(eval1.T_pinn - eval2.T_pinn))) <= 1e-5

    reloaded, reloaded_cfg = _load_checkpoint_model(tmp_path / "run1", prob.dimension)
    eval_reloaded = evaluate_pinn_against_reference(reloaded, prob, config=reloaded_cfg, nx=51, nt=21)
    assert float(np.max(np.abs(eval1.T_pinn - eval_reloaded.T_pinn))) <= 1e-6


def test_live_pinn_training_case_0() -> None:
    """Verify end-to-end live PINN training and analytical comparison on Case-0."""
    prob = get_canonical_case("Case-0")
    cfg = PINNConfig.for_problem(prob, adam_steps=3000, lbfgs_mode="auto", device="auto")
    train_res = train_pinn(prob, cfg)
    eval_res = evaluate_pinn_against_reference(train_res.model, prob, config=cfg, nt=101)

    assert eval_res.error_metrics.relative_l2_delta_t <= 0.01
    assert eval_res.heldout_residuals["pde"] <= 5e-4
    assert eval_res.energy_balance.max_imbalance <= 0.01


@pytest.mark.hardware
@pytest.mark.conservation
@pytest.mark.parametrize(
    "case_id,max_rel_l2,max_eps_e",
    [
        ("Case-0", 0.01, 0.01),
        ("Case-1A", 0.02, 0.01),
        ("Case-1B", 0.02, 0.005),
        ("Case-2A", 0.02, 0.01),
        ("Case-2B", 0.03, 0.015),
    ],
)
def test_canonical_checkpoints_scientific_and_conservation_gates(
    case_id: str,
    max_rel_l2: float,
    max_eps_e: float,
) -> None:
    """Evaluate all 5 trained canonical checkpoints strictly against analytical/FDM refs and Simpson balance."""
    case_dir = OUTPUTS_DIR / case_id
    if not (case_dir / "model.pt").exists():
        pytest.fail(f"Versioned checkpoint missing at {case_dir}; evidence must be committed (audit F-02)")

    prob = get_canonical_case(case_id)
    model, cfg = _load_checkpoint_model(case_dir, prob.dimension)
    eval_res = evaluate_pinn_against_reference(model, prob, config=cfg, nt=101)

    assert np.isfinite(eval_res.T_pinn).all()
    assert eval_res.error_metrics.relative_l2_delta_t <= max_rel_l2
    # Conservation gate on the converged evaluation (ADR-020, ADR-038), not on the coarse Nt=101 grid
    conv = audit_pinn_energy_convergence(model, prob, nt_levels=energy_refinement_levels(case_id))
    assert conv["converged"], f"Energy imbalance not converged in Nt: {conv}"
    assert conv["gated_value"] <= max_eps_e, f"Converged energy imbalance above gate: {conv}"
    assert eval_res.full_interval_max_energy_imbalance is not None
    assert np.isfinite(eval_res.heldout_residuals["pde"])
    # One held-out PDE cap for every case; the Case-2B-only 0.15 relaxation was removed with ADR-023 (audit F-10)
    assert eval_res.heldout_residuals["pde"] < 0.01
    if case_id == "Case-1B":
        assert max(eval_res.boundary_flux_rmse.values()) <= 15.0
