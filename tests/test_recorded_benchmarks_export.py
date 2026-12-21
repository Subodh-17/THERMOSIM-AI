"""The Benchmarks page's recorded evidence must equal the committed result files."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _exporter():
    spec = importlib.util.spec_from_file_location("export_recorded_benchmarks", ROOT / "experiments" / "benchmarks" / "export_recorded_benchmarks.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_frontend_recorded_benchmarks_match_committed_results() -> None:
    mod = _exporter()
    expected = mod.render(mod.build())
    actual = mod.OUT.read_text(encoding="utf-8")
    assert actual == expected, "Run: python experiments/benchmarks/export_recorded_benchmarks.py"


def test_recorded_benchmarks_keep_ddp_and_domain_decomposition_apart() -> None:
    data = _exporter().build()
    ddp = [r for r in data["parallel"] if "ddp" in r["mode"]]
    # DDP appears only as training (sample parallelism); the rendered wording is checked in
    # frontend/src/__tests__/recordedBenchmarks.test.tsx (IR-LOW-06).
    assert ddp and all(r["category"] == "training" and "DDP" in r["notes"] for r in ddp)
    assert not any("ddp" in r["mode"] for r in data["parallel"] if r["category"] != "training")
    dd = data["domain_decomposition"]
    assert dd["xpinn"]["n_subdomains"] == 2 and dd["single_domain"]["n_subdomains"] == 1
    assert dd["xpinn"]["seeds"] == dd["single_domain"]["seeds"] == 3
