"""Environment, dependency, and ProblemSpec schema validation tests."""

from __future__ import annotations

import sys

import pytest
import torch
from pydantic import ValidationError

from thermosim.physics import (
    BoundaryCondition,
    MaterialProperties,
    get_canonical_case,
    list_canonical_cases,
)


def test_python_311_and_cuda_rtx_5070() -> None:
    """Verify project runs on Python 3.11 with CUDA-capable PyTorch and TF32 off."""
    assert sys.version_info[:2] == (3, 11)
    assert torch.cuda.is_available(), "CUDA must be available on RTX 5070 Laptop GPU"
    assert "RTX 5070" in torch.cuda.get_device_name(0)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.set_float32_matmul_precision("highest")
    assert torch.backends.cuda.matmul.allow_tf32 is False
    assert torch.get_float32_matmul_precision() == "highest"


def test_material_and_bc_validation() -> None:
    """Verify invalid physical parameters raise Pydantic ValidationError."""
    with pytest.raises(ValidationError):
        MaterialProperties(name="BadK", k=-1.0, rho=1000.0, cp=500.0)
    with pytest.raises(ValidationError):
        MaterialProperties(name="ZeroRho", k=10.0, rho=0.0, cp=500.0)
    with pytest.raises(ValidationError):
        BoundaryCondition(kind="robin", h=-5.0, t_inf=300.0)
    with pytest.raises(ValidationError):
        BoundaryCondition(kind="dirichlet")


def test_canonical_cases_manifests_and_scaling() -> None:
    """Verify all 6 canonical cases build valid Section 3.5 manifests and positive scaling."""
    ids = list_canonical_cases()
    assert ids == ["Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A", "Case-2B"]
    for cid in ids:
        prob = get_canonical_case(cid)
        manifest = prob.case_manifest()
        assert manifest["case_id"] == cid
        assert manifest["alpha"] > 0.0
        assert manifest["scaling"]["Delta_T_ref"] >= 1.0
        assert manifest["scaling"]["Fo_max"] > 0.0
