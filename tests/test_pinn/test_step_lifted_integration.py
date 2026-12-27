"""Regression tests for StepLiftedHeatPINN production factory, loader, parallel modes, and C3 compatibility."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pytest
import torch

from thermosim.backend.core import CheckpointCache
from thermosim.parallel import (
    MPPredictionPool,
    predict_cuda_gpu,
    predict_mp_cpu,
    predict_seq_cpu,
    predict_thread_cpu,
    train_cuda_gpu,
    train_ddp_cpu,
    train_seq_cpu,
)
from thermosim.physics import BoundaryCondition, ProblemSpec, get_canonical_case
from thermosim.pinn import (
    HeatPINN,
    PINNConfig,
    StepLiftParams,
    StepLiftedHeatPINN,
    build_pinn_model,
    clone_pinn_model,
    enforce_tf32_off,
    load_pinn_checkpoint,
    resolve_step_lift_params,
    set_seed,
    train_pinn,
)
from thermosim.pinn.evaluate import predict_T_grid
from thermosim.pinn.losses import compute_spatial_grad_and_laplacian
from thermosim.reference.analytical import solve_case_1a_analytical

REPO_ROOT = Path(__file__).resolve().parents[2]
OUTPUTS_DIR = REPO_ROOT / "experiments" / "pinn" / "outputs"


def test_step_lifted_save_load_strict_roundtrip(tmp_path: Path) -> None:
    """(a) Verify train_pinn saves StepLiftedHeatPINN buffers and load_pinn_checkpoint reloads strict=True."""
    prob = get_canonical_case("Case-2B")
    cfg = PINNConfig.for_problem(
        prob,
        model_type="step_lifted",
        hidden_layers=(16, 16),
        n_interior=64,
        n_ic=16,
        n_bc_per_face=16,
        adam_steps=10,
        lbfgs_mode="never",
    )
    res = train_pinn(prob, cfg, output_dir=tmp_path)
    assert isinstance(res.model, StepLiftedHeatPINN)
    assert res.manifest["step_lift_params"] is not None

    state = torch.load(tmp_path / "model.pt", map_location="cpu", weights_only=True)
    for key in ("fo_max", "delta_theta_step", "step_coord_tilde", "dist_sign", "step_axis"):
        assert key in state
    assert state["step_axis"].dtype == torch.int64

    loaded, loaded_cfg, _ = load_pinn_checkpoint(tmp_path, problem=prob, device="cpu")
    assert isinstance(loaded, StepLiftedHeatPINN)
    assert loaded_cfg.model_type == "step_lifted"

    rng = np.random.default_rng(7)
    z = torch.from_numpy(rng.random((64, 3), dtype=np.float32))
    with torch.inference_mode():
        y_orig = clone_pinn_model(res.model, "cpu", dtype=torch.float32)(z)
        y_load = loaded.to(dtype=torch.float32)(z)
    assert torch.allclose(y_orig, y_load, atol=1e-6, rtol=1e-6)

    # Also verify float64 L-BFGS step_lifted checkpoint retains float64 parameter dtype on reload
    lbfgs_dir = tmp_path / "lbfgs_f64"
    cfg_f64 = PINNConfig.for_problem(
        prob,
        model_type="step_lifted",
        hidden_layers=(16, 16),
        n_interior=64,
        n_ic=16,
        n_bc_per_face=16,
        adam_steps=5,
        lbfgs_mode="always",
        lbfgs_max_iter=3,
    )
    res_f64 = train_pinn(prob, cfg_f64, output_dir=lbfgs_dir)
    assert res_f64.manifest["final_model_dtype"] == "torch.float64"
    loaded_f64, _, _ = load_pinn_checkpoint(lbfgs_dir, problem=prob, device="cpu")
    assert next(loaded_f64.parameters()).dtype == torch.float64
    with torch.inference_mode():
        z64 = z.to(torch.float64)
        assert torch.allclose(res_f64.model.to("cpu")(z64), loaded_f64(z64), atol=1e-12, rtol=1e-12)


def test_loader_rejects_mismatched_state_dict_and_model_type(tmp_path: Path) -> None:
    """(b) Verify load_pinn_checkpoint rejects mismatched model_type vs checkpoint keys."""
    prob = get_canonical_case("Case-2B")
    # Save MLP manifest paired with StepLiftedHeatPINN weights
    step_model = build_pinn_model(
        prob.dimension,
        PINNConfig.for_problem(prob, model_type="step_lifted", hidden_layers=(16, 16)),
        problem=prob,
    )
    bad_dir_1 = tmp_path / "mlp_man_step_pt"
    bad_dir_1.mkdir()
    (bad_dir_1 / "manifest.json").write_text(
        json.dumps(
            {
                "case": prob.case_manifest(),
                "pinn_config": PINNConfig.for_problem(prob, model_type="mlp", hidden_layers=(16, 16)).model_dump(),
            }
        ),
        encoding="utf-8",
    )
    torch.save(step_model.state_dict(), bad_dir_1 / "model.pt")
    with pytest.raises(ValueError, match="residual_net"):
        load_pinn_checkpoint(bad_dir_1, problem=prob)

    # Save step_lifted manifest paired with plain HeatPINN weights
    mlp_model = HeatPINN(prob.dimension, hidden_layers=(16, 16))
    bad_dir_2 = tmp_path / "step_man_mlp_pt"
    bad_dir_2.mkdir()
    (bad_dir_2 / "manifest.json").write_text(
        json.dumps(
            {
                "case": prob.case_manifest(),
                "pinn_config": PINNConfig.for_problem(prob, model_type="step_lifted", hidden_layers=(16, 16)).model_dump(),
            }
        ),
        encoding="utf-8",
    )
    torch.save(mlp_model.state_dict(), bad_dir_2 / "model.pt")
    with pytest.raises(ValueError, match="plain HeatPINN keys"):
        load_pinn_checkpoint(bad_dir_2, problem=prob)

    # Explicit mlp with candidate_name='C3_*' must still reject residual_net.* weights
    bad_dir_3 = tmp_path / "explicit_mlp_c3_name"
    bad_dir_3.mkdir()
    (bad_dir_3 / "manifest.json").write_text(
        json.dumps(
            {
                "candidate_name": "C3_erfc_step_lifted",
                "case": prob.case_manifest(),
                "pinn_config": PINNConfig.for_problem(prob, model_type="mlp", hidden_layers=(16, 16)).model_dump(),
            }
        ),
        encoding="utf-8",
    )
    torch.save(step_model.state_dict(), bad_dir_3 / "model.pt")
    with pytest.raises(ValueError, match="residual_net"):
        load_pinn_checkpoint(bad_dir_3, problem=prob)

    with pytest.raises(ValueError):
        PINNConfig(model_type="unknown_arch")  # type: ignore[arg-type]


def test_step_lifted_rejects_non_step_or_missing_params() -> None:
    """(c) Verify non-step problems (Case-0, Case-2A) and incomplete configs fail cleanly."""
    for non_step_id in ("Case-0", "Case-2A"):
        prob = get_canonical_case(non_step_id)
        cfg = PINNConfig.for_problem(prob, model_type="step_lifted")
        with pytest.raises(ValueError, match="is_step_discontinuous"):
            build_pinn_model(prob.dimension, cfg, problem=prob)

    cfg_2b = PINNConfig.for_problem(get_canonical_case("Case-2B"), model_type="step_lifted")
    with pytest.raises(ValueError, match="requires either problem or explicit step_params"):
        build_pinn_model(2, cfg_2b)

    with pytest.raises(ValueError, match="dist_sign"):
        StepLiftedHeatPINN(dimension=2, fo_max=0.1, delta_theta_step=0.5, dist_sign=0.0)


def test_resolve_step_lift_params_all_faces_and_1d() -> None:
    """(d) Verify ProblemSpec step derivation for Case-2B, 1D Case-1C, and arbitrary right/top faces."""
    sp_2b = resolve_step_lift_params(get_canonical_case("Case-2B"))
    assert sp_2b.step_axis == 0
    assert sp_2b.face_name == "left"
    assert sp_2b.step_coord_tilde == pytest.approx(0.0)
    assert sp_2b.dist_sign == pytest.approx(1.0)
    assert sp_2b.delta_theta_step == pytest.approx(0.5, abs=1e-3)

    # Multi-Dirichlet Case-1C is rejected by single-step precondition
    with pytest.raises(ValueError, match="exactly one constant-temperature Dirichlet step face"):
        resolve_step_lift_params(get_canonical_case("Case-1C"))

    # Synthetic 1D step-Dirichlet-left with Neumann-right resolves cleanly
    base = get_canonical_case("Case-2B")
    step_1d = ProblemSpec(
        case_id="synthetic_1d_step",
        description="Synthetic 1D step Dirichlet left",
        dimension=1,
        Lx=0.1,
        Ly=None,
        t_max=10.0,
        material=base.material,
        ic_fn=lambda x: np.full_like(x, 300.0, dtype=np.float64),
        bcs={
            "left": BoundaryCondition(kind="dirichlet", value=400.0),
            "right": BoundaryCondition(kind="neumann", value=0.0),
        },
        is_step_discontinuous=True,
    )
    sp_1d = resolve_step_lift_params(step_1d)
    assert sp_1d.step_axis == 0
    assert sp_1d.face_name == "left"
    assert sp_1d.step_coord_tilde == pytest.approx(0.0)
    assert sp_1d.dist_sign == pytest.approx(1.0)
    assert sp_1d.delta_theta_step == pytest.approx(1.0)

    # Top-heated 2D slab (top face at y=Ly -> step_axis=1, dist_sign=-1.0)
    top_heated = ProblemSpec(
        case_id="synthetic_top",
        description="Synthetic 2D top-heated slab",
        dimension=2,
        Lx=base.Lx,
        Ly=0.05,
        t_max=base.t_max,
        material=base.material,
        ic_fn=lambda x, y: np.full_like(x, 300.0, dtype=np.float64),
        bcs={
            "left": BoundaryCondition(kind="neumann", value=0.0),
            "right": BoundaryCondition(kind="neumann", value=0.0),
            "bottom": BoundaryCondition(kind="neumann", value=0.0),
            "top": BoundaryCondition(kind="dirichlet", value=350.0),
        },
        is_step_discontinuous=True,
    )
    sp_top = resolve_step_lift_params(top_heated)
    sc_top = top_heated.compute_scaling()
    assert sp_top.step_axis == 1
    assert sp_top.face_name == "top"
    assert sp_top.step_coord_tilde == pytest.approx(float(top_heated.Ly) / sc_top.L_ref)
    assert sp_top.dist_sign == pytest.approx(-1.0)
    assert sp_top.delta_theta_step == pytest.approx(1.0)


def test_convective_step_lift_is_the_exact_short_time_solution(tmp_path: Path) -> None:
    """Case-1A: with a zeroed network the lift alone is the sudden-cooling solution, and its Biot number is saved and checked."""
    prob = get_canonical_case("Case-1A")
    sp = resolve_step_lift_params(prob)
    assert (sp.face_name, sp.dist_sign) == ("right", -1.0)
    assert sp.step_biot == pytest.approx(2.0)
    assert sp.delta_theta_step == pytest.approx(-1.0)
    assert resolve_step_lift_params(get_canonical_case("Case-2B")).step_biot is None

    cfg = PINNConfig.for_problem(prob, model_type="step_lifted", hidden_layers=(16, 16))
    model = build_pinn_model(1, cfg, problem=prob).to(dtype=torch.float64)
    with torch.no_grad():
        for p in model.residual_net.parameters():
            p.zero_()
    x, t = np.linspace(0.0, prob.Lx, 41), np.array([0.0, 0.01, 0.1, 1.0])
    # 2000 modes: the series needs many terms this early
    exact = solve_case_1a_analytical(x, t, n_eig=2000)
    lifted = prob.eval_ic(x) - 300.0 + predict_T_grid(model, prob, x, None, t, torch.device("cpu"), torch.float64)
    assert np.max(np.abs(lifted - exact)) < 1e-6
    assert np.all(lifted[0] == 400.0)

    for device, dtype, tol in (("cpu", torch.float64, 1e-9), ("cuda", torch.float32, 1e-4)):
        if device == "cuda" and not torch.cuda.is_available():
            continue
        m = clone_pinn_model(model, device=device, dtype=dtype)
        z = torch.tensor([[1.0, 1e-6], [1.0, 0.5], [0.4, 1e-6], [0.4, 0.5]], device=device, dtype=dtype, requires_grad=True)
        _, dt, _, lap = compute_spatial_grad_and_laplacian(m, z, create_graph=False)
        residual = torch.abs(dt - prob.compute_scaling().Fo_max * lap) / (1.0 + torch.abs(dt))
        assert torch.max(residual).item() < tol
        # Heat leaves from the first instant: outward slope = Bi * (theta - theta_inf), so 2.0 at t = 0
        z0 = torch.tensor([[1.0, 0.0], [0.5, 0.0]], device=device, dtype=dtype, requires_grad=True)
        slope = torch.autograd.grad(m(z0).sum(), z0)[0][:, 0]
        assert slope.tolist() == pytest.approx([-2.0, 0.0], abs=1e-6)

    torch.save(model.state_dict(), tmp_path / "model.pt")
    manifest = {"case": prob.case_manifest(), "pinn_config": cfg.model_dump(), "final_model_dtype": "torch.float64"}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    loaded, _, _ = load_pinn_checkpoint(tmp_path, problem=prob, device="cpu")
    assert loaded.export_step_params()["step_biot"] == pytest.approx(2.0)
    hotter = prob.model_copy(update={"bcs": {**prob.bcs, "right": BoundaryCondition(kind="robin", h=750.0, t_inf=300.0)}})
    with pytest.raises(ValueError, match="step_biot"):
        load_pinn_checkpoint(tmp_path, problem=hotter, device="cpu")
    pt, man = (tmp_path / "model.pt").read_bytes(), (tmp_path / "manifest.json").read_bytes()
    assert CheckpointCache._load_snapshot(pt, man, problem=prob, source_label="test")[0].step_biot is not None
    with pytest.raises(ValueError, match="step_biot"):
        CheckpointCache._load_snapshot(pt, man, problem=hotter, source_label="test")

    pool = predict_mp_cpu(loaded, np.array([[1.0, 0.0], [1.0, 0.2], [0.5, 0.2]]), num_workers=2)
    assert pool.theta[1] == pytest.approx(loaded(torch.tensor([[1.0, 0.2]], dtype=torch.float64)).item(), abs=1e-6)


def test_step_lifted_cpu_cuda_fp32_fp64_and_autograd_parity() -> None:
    """(e) Verify StepLiftedHeatPINN CPU/CUDA prediction parity and clean finite 2nd derivatives."""
    enforce_tf32_off()
    set_seed(11)
    prob = get_canonical_case("Case-2B")
    cfg = PINNConfig.for_problem(prob, model_type="step_lifted", hidden_layers=(32, 32))
    m_cpu64 = build_pinn_model(prob.dimension, cfg, problem=prob).to(dtype=torch.float64).eval()
    m_cpu32 = clone_pinn_model(m_cpu64, device="cpu", dtype=torch.float32).eval()

    # Clone and zero residual_net weights to verify exact analytical erfc(0) step lift at t>0 and 0 at t==0
    m_zero = clone_pinn_model(m_cpu64, device="cpu", dtype=torch.float64).eval()
    with torch.no_grad():
        for p in m_zero.residual_net.parameters():
            p.zero_()
    z_step_check = torch.tensor([[0.0, 0.5, 0.1], [0.0, 0.5, 0.0], [0.2, 0.5, 0.0]], dtype=torch.float64)
    with torch.inference_mode():
        y_step = m_zero(z_step_check).squeeze(-1)
    assert y_step[0].item() == pytest.approx(float(m_zero.delta_theta_step.item()), abs=1e-12)
    assert y_step[1].item() == pytest.approx(0.0, abs=1e-12)
    assert y_step[2].item() == pytest.approx(0.0, abs=1e-12)

    z_pts = torch.tensor([[0.05, 0.25, 0.01], [0.20, 0.50, 0.50], [0.0, 0.50, 0.10]], dtype=torch.float64)
    z_req = z_pts.clone().requires_grad_(True)
    theta, dt, grad_x, lap = compute_spatial_grad_and_laplacian(m_cpu64, z_req, create_graph=False)
    for t in (theta, dt, grad_x, lap):
        assert torch.all(torch.isfinite(t))

    with torch.inference_mode():
        y64 = m_cpu64(z_pts).numpy()
        y32 = m_cpu32(z_pts.to(torch.float32)).numpy().astype(np.float64)
    assert float(np.max(np.abs(y64 - y32))) <= 1e-5

    if torch.cuda.is_available():
        m_gpu32 = clone_pinn_model(m_cpu64, device="cuda", dtype=torch.float32).eval()
        m_gpu64 = clone_pinn_model(m_cpu64, device="cuda", dtype=torch.float64).eval()
        with torch.inference_mode():
            yg32 = m_gpu32(z_pts.to(device="cuda", dtype=torch.float32)).cpu().numpy().astype(np.float64)
            yg64 = m_gpu64(z_pts.to(device="cuda", dtype=torch.float64)).cpu().numpy()
        assert float(np.max(np.abs(yg32 - y32))) <= 1e-5
        assert float(np.max(np.abs(yg64 - y64))) <= 1e-12


def test_backward_compatibility_legacy_heatpinn_and_bufferless_c3() -> None:
    """(f) Verify existing HeatPINN checkpoints and bufferless Task 004F.6 C3 candidate load cleanly."""
    for case_id in ("Case-0", "Case-1B", "Case-2A"):
        cdir = OUTPUTS_DIR / case_id
        assert cdir.exists(), f"Missing canonical output {cdir}"
        prob = get_canonical_case(case_id)
        m, cfg, _ = load_pinn_checkpoint(cdir, problem=prob, device="cpu")
        assert isinstance(m, HeatPINN)
        assert cfg.model_type == "mlp"

    prob_2b = get_canonical_case("Case-2B")
    for rel_legacy in ("candidates_task004F5/Case-2B_p1_previous_canonical", "candidates_task004F5/Case-2B_p15"):
        ldir = OUTPUTS_DIR / rel_legacy
        assert ldir.exists(), f"Missing legacy Case-2B HeatPINN backup {ldir}"
        m_leg, cfg_leg, _ = load_pinn_checkpoint(ldir, problem=prob_2b, device="cpu")
        assert isinstance(m_leg, HeatPINN)
        assert cfg_leg.model_type == "mlp"

    c2b_dir = OUTPUTS_DIR / "Case-2B"
    m_2b, cfg_2b, _ = load_pinn_checkpoint(c2b_dir, problem=prob_2b, device="cpu")
    assert isinstance(m_2b, StepLiftedHeatPINN)
    assert cfg_2b.model_type == "step_lifted"

    c3_dir = OUTPUTS_DIR / "candidates_task004F6" / "C3_erfc_step_lifted"
    assert c3_dir.exists(), f"Missing Task 004F.6 candidate {c3_dir}"
    prob_2b = get_canonical_case("Case-2B")
    m_c3, cfg_c3, _ = load_pinn_checkpoint(c3_dir, problem=prob_2b, device="cpu")
    assert isinstance(m_c3, StepLiftedHeatPINN)
    assert cfg_c3.model_type == "step_lifted"
    z = torch.tensor([[0.1, 0.5, 0.2], [0.5, 0.5, 0.8]], dtype=next(m_c3.parameters()).dtype)
    with torch.inference_mode():
        out = m_c3(z)
    assert out.shape == (2, 1) and torch.all(torch.isfinite(out))


def test_parallel_prediction_modes_on_step_lifted_model() -> None:
    """(g) Verify seq_cpu, thread_cpu, mp_cpu, MPPool, and cuda_gpu parity on StepLiftedHeatPINN."""
    enforce_tf32_off()
    set_seed(42)
    prob = get_canonical_case("Case-2B")
    cfg = PINNConfig.for_problem(prob, model_type="step_lifted", hidden_layers=(32, 32))
    model = build_pinn_model(prob.dimension, cfg, problem=prob).to(dtype=torch.float64).eval()
    rng = np.random.default_rng(99)
    z_grid = rng.random((2051, 3), dtype=np.float32)

    r_seq = predict_seq_cpu(model, z_grid, chunk_size=512)
    r_thr = predict_thread_cpu(model, z_grid, num_workers=4, p_core_only=True, chunk_size=512)
    r_mp = predict_mp_cpu(model, z_grid, num_workers=2, chunk_size=512)
    with MPPredictionPool(model, n_points=len(z_grid), num_workers=2, chunk_size=512) as pool:
        r_pool = pool.predict(z_grid)

    assert r_seq.theta.shape == (2051,)
    assert np.all(np.isfinite(r_seq.theta))
    assert float(np.max(np.abs(r_thr.theta - r_seq.theta))) <= 1e-6
    assert float(np.max(np.abs(r_mp.theta - r_seq.theta))) <= 1e-6
    assert float(np.max(np.abs(r_pool.theta - r_seq.theta))) <= 1e-6
    if torch.cuda.is_available():
        r_gpu = predict_cuda_gpu(model, z_grid, batch_size=512)
        assert float(np.max(np.abs(r_gpu.theta - r_seq.theta))) <= 1e-5


def test_parallel_training_and_validation_runner_step_lifted(tmp_path: Path) -> None:
    """(h) Verify train_seq_cpu, train_ddp_cpu (w2), train_cuda_gpu, and run_validation_suite reeval on StepLiftedHeatPINN."""
    prob = get_canonical_case("Case-2B")
    cfg = PINNConfig.for_problem(
        prob,
        model_type="step_lifted",
        hidden_layers=(16, 16),
        n_interior=64,
        n_ic=16,
        n_bc_per_face=16,
        adam_steps=10,
        lbfgs_mode="never",
    )
    r_seq = train_seq_cpu(prob, cfg)
    r_ddp = train_ddp_cpu(prob, cfg, world_size=2, threads_per_worker=1, p_core_only=True)
    assert isinstance(r_seq.model, StepLiftedHeatPINN)
    assert isinstance(r_ddp.model, StepLiftedHeatPINN)
    assert r_seq.init_weights_sha256 == r_ddp.init_weights_sha256
    max_param_diff = max(
        float(torch.max(torch.abs(p1 - p2)).detach())
        for p1, p2 in zip(r_seq.model.parameters(), r_ddp.model.parameters())
    )
    assert max_param_diff <= 1e-5

    if torch.cuda.is_available():
        r_gpu = train_cuda_gpu(prob, cfg)
        assert isinstance(r_gpu.model, StepLiftedHeatPINN)
        assert r_gpu.init_weights_sha256 == r_seq.init_weights_sha256

    # Exercise experiments/pinn/run_validation_suite.py reeval_only loader on copied C3 checkpoint
    from experiments.pinn.run_validation_suite import run_case

    c3_src = OUTPUTS_DIR / "candidates_task004F6" / "C3_erfc_step_lifted"
    c3_dst = tmp_path / "Case-2B"
    shutil.copytree(c3_src, c3_dst)
    summary = run_case("Case-2B", None, tmp_path, reeval_only=True)
    assert summary["model_type"] == "step_lifted"
    assert summary["relative_l2_delta_t"] <= 0.03


def test_step_lifted_robin_edge_guards_and_custom_refinement() -> None:
    """Verify d_tilde < 0 has no NaN, t < 0 adds no slope, eps wall rounding works, Dirichlet beats Robin, and custom Robin gets (401, 801)."""
    from thermosim.physics.problem import BoundaryCondition, MaterialProperties, ProblemSpec
    from thermosim.physics.step_specs import energy_refinement_levels, resolve_step_lift_params

    prob = get_canonical_case("Case-1A")
    cfg = PINNConfig.for_problem(prob, model_type="step_lifted", hidden_layers=(8, 8))
    model = build_pinn_model(prob.dimension, cfg, problem=prob)

    # 1. Out-of-domain d_tilde < 0 (x_tilde > step_coord_tilde for right face) must stay finite (no 0*inf NaN)
    z_out = torch.tensor([[20.0, 0.5]], dtype=torch.float64)
    y_out = model.to(dtype=torch.float64)(z_out)
    assert torch.isfinite(y_out).all()

    # 2. Negative time must NOT receive the t=0 boundary slope hack; near-zero wall rounding at t=0 MUST
    x_coord = float(model.step_coord_tilde.item())
    z_neg = torch.tensor([[x_coord, -0.1]], dtype=torch.float64, requires_grad=True)
    out_neg = model(z_neg)
    grad_neg = torch.autograd.grad(out_neg.sum(), z_neg)[0]
    res_neg = torch.autograd.grad(model.residual_net(z_neg).sum(), z_neg)[0]
    assert torch.allclose(grad_neg, res_neg, atol=1e-12)

    z_eps = torch.tensor([[x_coord - 1e-16, 0.0]], dtype=torch.float64, requires_grad=True)
    out_eps = model(z_eps)
    grad_eps = torch.autograd.grad(out_eps.sum(), z_eps)[0]
    res_eps = torch.autograd.grad(model.residual_net(z_eps).sum(), z_eps)[0]
    expected_slope_delta = -float(model.dist_sign.item() * model.delta_theta_step.item() * model.step_biot.item())
    assert torch.allclose(grad_eps[:, 0] - res_eps[:, 0], torch.full_like(grad_eps[:, 0], expected_slope_delta), atol=1e-10)

    # 3. Simultaneous constant Dirichlet + constant Robin (as in Case-2B) chooses Dirichlet cleanly
    mat = MaterialProperties(name="Steel", k=50.0, rho=7800.0, cp=500.0)
    mixed = ProblemSpec(
        case_id="Custom-Mixed",
        description="Mixed test",
        dimension=1,
        Lx=0.2,
        t_max=100.0,
        material=mat,
        ic_fn=lambda x: np.full_like(x, 400.0, dtype=np.float64),
        bcs={
            "left": BoundaryCondition(kind="dirichlet", value=300.0),
            "right": BoundaryCondition(kind="robin", h=500.0, t_inf=300.0),
        },
        is_step_discontinuous=True,
    )
    sp = resolve_step_lift_params(mixed)
    assert sp.face_name == "left" and sp.step_biot is None

    # 4. Two constant Dirichlet faces are genuinely ambiguous and must raise ValueError
    two_dir = ProblemSpec(
        case_id="Custom-TwoDir",
        description="Two Dirichlet",
        dimension=1,
        Lx=0.2,
        t_max=100.0,
        material=mat,
        ic_fn=lambda x: np.full_like(x, 400.0, dtype=np.float64),
        bcs={
            "left": BoundaryCondition(kind="dirichlet", value=300.0),
            "right": BoundaryCondition(kind="dirichlet", value=350.0),
        },
        is_step_discontinuous=True,
    )
    with pytest.raises(ValueError, match="exactly one"):
        resolve_step_lift_params(two_dir)

    # 5. Custom sudden Robin problem receives (401, 801) refinement pair via problem parameter
    custom_rob = ProblemSpec(
        case_id="Custom-Robin",
        description="Custom Robin",
        dimension=1,
        Lx=0.2,
        t_max=100.0,
        material=mat,
        ic_fn=lambda x: np.full_like(x, 400.0, dtype=np.float64),
        bcs={
            "left": BoundaryCondition(kind="neumann", value=0.0),
            "right": BoundaryCondition(kind="robin", h=500.0, t_inf=300.0),
        },
        is_step_discontinuous=True,
    )
    assert energy_refinement_levels("Custom-Robin", custom_rob) == (401, 801)


def test_validate_step_lift_state_buffers_shared_helper_and_none_biot_guard() -> None:
    """Shared validate_step_lift_state_buffers enforces exact step_biot presence/absence across model.py and core.py."""
    import io
    import json
    from thermosim.backend.core import CheckpointCache
    from thermosim.pinn.model import validate_step_lift_state_buffers

    # 1. Valid Case-1A (Robin step_biot=2.0) passes and round-trips through CheckpointCache._load_snapshot
    prob_rob = get_canonical_case("Case-1A")
    cfg_rob = PINNConfig.for_problem(prob_rob, model_type="step_lifted", hidden_layers=(8, 8))
    model_rob = build_pinn_model(prob_rob.dimension, cfg_rob, problem=prob_rob)
    state_rob = model_rob.state_dict()
    sp = validate_step_lift_state_buffers(state_rob, prob_rob)
    assert sp is not None and sp["step_biot"] is not None

    buf = io.BytesIO()
    torch.save(state_rob, buf)
    man = json.dumps({"case": {"dimension": 1}, "pinn_config": cfg_rob.model_dump(mode="json")}).encode("utf-8")
    loaded, _cfg, _man = CheckpointCache._load_snapshot(buf.getvalue(), man, problem=prob_rob, source_label="mem:1A")
    assert isinstance(loaded, type(model_rob)) and loaded.step_biot is not None

    # 2. Removing step_biot from a Robin state_dict MUST fail (None vs positive Biot mismatch)
    state_no_biot = {k: v for k, v in state_rob.items() if k != "step_biot"}
    with pytest.raises(ValueError, match="step_biot"):
        validate_step_lift_state_buffers(state_no_biot, prob_rob)

    # 3. Adding even a tiny step_biot (1e-15) to a Dirichlet Case-2B state_dict MUST fail (not swallowed by atol=1e-12)
    prob_dir = get_canonical_case("Case-2B")
    cfg_dir = PINNConfig.for_problem(prob_dir, model_type="step_lifted", hidden_layers=(8, 8))
    state_dir = build_pinn_model(prob_dir.dimension, cfg_dir, problem=prob_dir).state_dict()
    state_dir["step_biot"] = torch.tensor(1e-15, dtype=torch.float64)
    with pytest.raises(ValueError, match="step_biot"):
        validate_step_lift_state_buffers(state_dir, prob_dir)
