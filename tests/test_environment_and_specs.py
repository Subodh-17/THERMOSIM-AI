"""Environment, dependency, and ProblemSpec schema validation tests."""

from __future__ import annotations

import math
import sys

import numpy as np
import pytest
import torch
from pydantic import ValidationError

from thermosim.physics import (
    BoundaryCondition,
    MaterialProperties,
    ProblemSpec,
    get_canonical_case,
    list_canonical_cases,
)
from thermosim.physics.cases import CARBON_STEEL


def test_python_311_and_tf32_policy() -> None:
    """Verify Python 3.11 and TF32 disablement (CUDA checked when available)."""
    assert sys.version_info[:2] == (3, 11)
    if torch.cuda.is_available():
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
        torch.set_float32_matmul_precision("highest")
        assert torch.backends.cuda.matmul.allow_tf32 is False
        assert torch.get_float32_matmul_precision() == "highest"


@pytest.mark.hardware
def test_cuda_rtx_5070_hardware() -> None:
    """Verify local NVIDIA GeForce RTX 5070 Laptop GPU availability."""
    assert torch.cuda.is_available(), "CUDA must be available on RTX 5070 Laptop GPU"
    assert "RTX 5070" in torch.cuda.get_device_name(0)


def test_material_and_bc_validation() -> None:
    """Verify invalid, NaN/Inf, or partial physical parameters raise errors."""
    with pytest.raises(ValidationError):
        MaterialProperties(name="BadK", k=-1.0, rho=1000.0, cp=500.0)
    with pytest.raises(ValidationError):
        MaterialProperties(name="NaNK", k=math.nan, rho=1000.0, cp=500.0)
    with pytest.raises(ValidationError):
        MaterialProperties(name="ZeroRho", k=10.0, rho=0.0, cp=500.0)
    with pytest.raises(ValidationError):
        BoundaryCondition(kind="robin", h=-5.0, t_inf=300.0)
    with pytest.raises(ValidationError):
        BoundaryCondition(kind="dirichlet")
    with pytest.raises(ValidationError):
        ProblemSpec(
            case_id="BadOverride",
            description="Partial scaling override",
            dimension=1,
            Lx=0.2,
            t_max=10.0,
            material=CARBON_STEEL,
            ic_fn=lambda x: 300.0,
            bcs={
                "left": BoundaryCondition(kind="dirichlet", value=300.0),
                "right": BoundaryCondition(kind="dirichlet", value=300.0),
            },
            t_ref_override=300.0,
        )


def test_compute_scaling_captures_time_varying_source() -> None:
    """Verify compute_scaling probes q'''(x, t) across t > 0, not only t = 0."""
    prob = ProblemSpec(
        case_id="DelayedSource",
        description="Source starts at 0 at t=0 and peaks at t_max/2",
        dimension=1,
        Lx=0.5,
        t_max=100.0,
        material=CARBON_STEEL,
        ic_fn=lambda x: np.full_like(x, 300.0),
        bcs={
            "left": BoundaryCondition(kind="dirichlet", value=300.0),
            "right": BoundaryCondition(kind="dirichlet", value=300.0),
        },
        source_fn=lambda x, t: 1.0e5 * np.sin(np.pi * t / 100.0) * np.ones_like(x),
    )
    sc = prob.compute_scaling()
    expected_dt = 1.0e5 * (0.5**2) / CARBON_STEEL.k  # 500.0 K
    assert sc.Delta_T_ref >= 0.99 * expected_dt
    # Vectorized eval_source support for TASK 004 collocation batches
    xs = np.array([0.1, 0.25, 0.4])
    ts = np.array([0.0, 50.0, 100.0])
    q_vec = prob.eval_source(xs, ts)
    assert q_vec.shape == (3,)
    assert q_vec[1] > 9.9e4


def test_canonical_cases_manifests_and_scaling() -> None:
    """Verify all 6 canonical cases build valid Section 3.5 manifests and positive scaling."""
    ids = list_canonical_cases()
    assert ids == ["Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A", "Case-2B"]
    for cid in ids:
        prob = get_canonical_case(cid)
        manifest = prob.case_manifest()
        assert manifest["case_id"] == cid
        assert manifest["governing_equation"]
        assert manifest["material"]["name"]
        assert manifest["material"]["rho"] > 0.0
        assert manifest["material"]["cp"] > 0.0
        assert manifest["material"]["k"] > 0.0
        assert manifest["alpha"] > 0.0
        assert manifest["geometry"]["Lx"] > 0.0
        assert manifest["coordinate_units"] in ("m", "dimensionless")
        assert manifest["time_units"] in ("s", "dimensionless")
        assert manifest["temperature_units"] in ("K", "dimensionless")
        ic_meta = manifest["initial_temperature"]
        assert ic_meta["description"]
        assert ic_meta["units"] == manifest["temperature_units"]
        assert ic_meta["min"] <= ic_meta["mean"] <= ic_meta["max"]
        if cid in ("Case-0", "Case-1B", "Case-2A", "Case-2B"):
            assert ic_meta["is_uniform"] is False
        else:
            assert ic_meta["is_uniform"] is True
        for bc_entry in manifest["boundary_conditions"].values():
            assert bc_entry["kind"] in ("dirichlet", "neumann", "robin")
            assert bc_entry["units"]
        assert "active" in manifest["source_terms"]
        assert manifest["source_method"]
        assert manifest["scaling"]["Delta_T_ref"] >= 1.0
        assert manifest["scaling"]["Fo_max"] > 0.0
