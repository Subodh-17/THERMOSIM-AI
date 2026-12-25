"""The public sample result must equal the committed evidence it says it came from."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _exporter():
    spec = importlib.util.spec_from_file_location("export_sample_fields", ROOT / "scripts" / "export_sample_fields.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_published_sample_matches_recorded_fields() -> None:
    mod = _exporter()
    assert mod.OUT.read_text(encoding="utf-8") == mod.render(mod.build()), "Run: python scripts/export_sample_fields.py"
    assert mod.OUT.stat().st_size < 500_000


def test_published_sample_keeps_the_recorded_error() -> None:
    sample = json.loads(_exporter().OUT.read_text(encoding="utf-8"))
    pinn, ref = np.array(sample["T_pinn_K"]), np.array(sample["T_ref_K"])
    assert pinn.shape == ref.shape == (len(sample["t_s"]), len(sample["x_m"]))
    shown = float(np.abs(pinn - ref).max())
    assert 0 < shown <= sample["accuracy_full_resolution"]["l_inf_K"] + 10 ** -sample["downsampling"]["decimals"]
