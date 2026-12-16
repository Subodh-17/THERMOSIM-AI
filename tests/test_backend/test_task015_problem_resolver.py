"""TASK 015 tests: ProblemResolver extraction, compatibility seams, and P3-L-2 compare-reload fix."""

from __future__ import annotations

import ast
import json
from pathlib import Path

from fastapi.testclient import TestClient
import numpy as np
import pytest
import torch

from thermosim.backend import BackendSettings, create_app
from thermosim.backend.core import BackendError, CheckpointCache
from thermosim.backend.problem_resolver import (
    ProblemResolver,
    ResolvedProblem,
    bc_to_domain,
    build_ic_callable,
    has_t0_dirichlet_ic_mismatch,
)
from thermosim.backend.schemas import (
    BoundaryConditionInput,
    GeometryInput,
    InitialConditionInput,
    MaterialInput,
    SimulationRunRequest,
)
from thermosim.backend.services import (
    BackendError as ServicesBackendError,
    SimulationManager,
    _ResolvedProblem,
    _bc_to_domain,
    _build_ic_callable,
    _has_t0_dirichlet_ic_mismatch,
)


def test_task015_problem_resolver_isolation_and_compatibility_seams() -> None:
    """Verify problem_resolver module has zero upward backend imports and preserves services aliases."""
    pr_path = Path(__file__).resolve().parents[2] / "src" / "thermosim" / "backend" / "problem_resolver.py"
    tree = ast.parse(pr_path.read_text(encoding="utf-8"))
    forbidden_rel = {"services", "store", "api", "app", "catalog"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level >= 1 and node.module in forbidden_rel:
            raise AssertionError(f"problem_resolver.py must not import .{node.module}")

    assert ServicesBackendError is BackendError
    assert _ResolvedProblem is ResolvedProblem
    assert _build_ic_callable is build_ic_callable
    assert _has_t0_dirichlet_ic_mismatch is has_t0_dirichlet_ic_mismatch
    assert _bc_to_domain is bc_to_domain


def test_task015_problem_resolver_direct_validation_and_build_separation() -> None:
    """build_problem_spec reconstructs canonical/custom ProblemSpec without runtime admission caps."""
    settings = BackendSettings(max_spatial_dim=11, max_time_steps=11, max_total_grid_points=50)
    cache = CheckpointCache(settings.outputs_dir)
    resolver = ProblemResolver(settings, cache)

    # Canonical Case-1C succeeds in build_problem_spec even though pinn_pretrained has no checkpoint
    req_1c_pinn = SimulationRunRequest(case_id="Case-1C", execution_mode="pinn_pretrained", nx=21, nt=21)
    prob_1c, is_canon = resolver.build_problem_spec(req_1c_pinn)
    assert is_canon is True
    assert prob_1c.case_id == "Case-1C"

    # Full resolve() enforces both grid caps and missing Case-1C checkpoint
    with pytest.raises(BackendError) as cap_exc:
        resolver.resolve(req_1c_pinn)
    assert cap_exc.value.status_code == 422
    assert cap_exc.value.code == "resource_limit_exceeded"

    resolver_wide = ProblemResolver(BackendSettings(), cache)
    with pytest.raises(BackendError) as ckpt_exc:
        resolver_wide.resolve(req_1c_pinn)
    assert ckpt_exc.value.status_code == 422
    assert ckpt_exc.value.code == "checkpoint_unavailable"

    # Custom problem with step discontinuity detection
    custom_req = SimulationRunRequest(
        case_id=None,
        execution_mode="reference",
        dimension=1,
        geometry=GeometryInput(Lx=0.25),
        t_max=50.0,
        nx=21,
        nt=21,
        material=MaterialInput(name="Al", k=205.0, rho=2700.0, cp=900.0),
        initial_temperature=InitialConditionInput(kind="uniform", t0_k=300.0),
        boundary_conditions={
            "left": BoundaryConditionInput(kind="dirichlet", value=360.0),
            "right": BoundaryConditionInput(kind="dirichlet", value=300.0),
        },
    )
    resolved = resolver_wide.resolve(custom_req)
    assert resolved.is_canonical is False
    assert resolved.problem.is_step_discontinuous is True
    assert resolved.target_device == "cpu"

    # Case-2B analytical rejected
    with pytest.raises(BackendError) as exc_2b:
        resolver_wide.resolve(
            SimulationRunRequest(case_id="Case-2B", execution_mode="reference", reference_solver="analytical", nx=11, ny=11, nt=11)
        )
    assert exc_2b.value.code == "analytical_unavailable"


def test_task015_p3_l2_reloaded_compare_ignores_changed_caps_and_runtime_gates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fix P3-L-2: /compare on reloaded jobs reconstructs ProblemSpec without re-running admission gates."""
    runs_dir = tmp_path / "runs"

    # 1. Run and persist two jobs on wide settings (Case-1A canonical pinn_pretrained + custom 1D reference)
    app1 = create_app(BackendSettings(runs_dir=runs_dir))
    with TestClient(app1) as c1:
        r1 = c1.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-1A",
                "execution_mode": "pinn_pretrained",
                "nx": 21,
                "nt": 21,
                "wait_for_completion": True,
            },
        )
        assert r1.status_code == 202
        sim_canon = r1.json()["simulation_id"]

        r2 = c1.post(
            "/api/simulations/run",
            json={
                "case_id": None,
                "execution_mode": "reference",
                "dimension": 1,
                "geometry": {"Lx": 0.2},
                "t_max": 100.0,
                "nx": 21,
                "nt": 21,
                "material": {"name": "Copper", "k": 401.0, "rho": 8960.0, "cp": 385.0},
                "initial_temperature": {"kind": "sine", "t0_k": 300.0, "amplitude_k": 50.0},
                "boundary_conditions": {
                    "left": {"kind": "dirichlet", "value": 300.0},
                    "right": {"kind": "dirichlet", "value": 300.0},
                },
                "wait_for_completion": True,
            },
        )
        assert r2.status_code == 202
        sim_custom = r2.json()["simulation_id"]

    # Patch persisted Case-1A request_json device='cuda' to simulate reloading a GPU run on a CPU-only host
    import sqlite3

    with sqlite3.connect(runs_dir / "index.db") as conn:
        row = conn.execute("SELECT request_json FROM jobs WHERE simulation_id = ?", (sim_canon,)).fetchone()
        req_dict = json.loads(row[0])
        req_dict["device"] = "cuda"
        conn.execute("UPDATE jobs SET request_json = ? WHERE simulation_id = ?", (json.dumps(req_dict), sim_canon))
        conn.commit()

    # 2. Restart with stricter caps (21x21 would fail submission), unavailable CUDA, and missing checkpoints
    app2 = create_app(
        BackendSettings(
            runs_dir=runs_dir,
            max_spatial_dim=11,
            max_time_steps=11,
            max_total_grid_points=50,
            max_estimated_ram_mb=1.0,
        )
    )
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with TestClient(app2) as c2:
        mgr2: SimulationManager = app2.state.manager
        monkeypatch.setattr(mgr2.runtime.cache, "checkpoint_exists", lambda _cid: False)

        cmp_canon = c2.post(f"/api/simulations/{sim_canon}/compare", json={"reference_solver": "analytical"})
        assert cmp_canon.status_code == 200
        assert cmp_canon.json()["metrics"]["relative_l2_delta_t"] < 0.05

        cmp_custom = c2.post(f"/api/simulations/{sim_custom}/compare", json={"reference_solver": "crank_nicolson"})
        assert cmp_custom.status_code == 200
        assert cmp_custom.json()["metrics"]["relative_l2_delta_t"] < 1e-10

    # 3. Verify SHA-256 tamper protection still fails closed with 409 on the same persisted run
    npz_path = runs_dir / "results" / f"{sim_canon}.npz"
    npz_path.write_bytes(b"corrupted-after-restart")
    app3 = create_app(BackendSettings(runs_dir=runs_dir))
    with TestClient(app3) as c3:
        bad_res = c3.get(f"/api/simulations/{sim_canon}/results")
        bad_cmp = c3.post(f"/api/simulations/{sim_canon}/compare", json={"reference_solver": "analytical"})
        assert bad_res.status_code == 409
        assert bad_res.json()["error"]["code"] == "simulation_results_corrupt"
        assert bad_cmp.status_code == 409
        assert bad_cmp.json()["error"]["code"] == "simulation_results_corrupt"
