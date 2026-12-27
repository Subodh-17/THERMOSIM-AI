"""The Benchmarks page's recorded evidence must equal the committed result files."""

from __future__ import annotations

import hashlib
import importlib.util
import json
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


RESOURCES = ("cpu_util_pct_mean", "gpu_util_pct_mean", "peak_ram_rss_mb", "peak_vram_allocated_mb")


def test_recorded_resource_use_is_exported_and_missing_values_stay_missing() -> None:
    mod = _exporter()
    source = json.loads(mod.BENCH.read_text(encoding="utf-8"))
    exported = mod.build()["parallel"]
    assert [{k: r[k] for k in RESOURCES} for r in exported] == [{k: r[k] for k in RESOURCES} for r in source]
    assert any(r["gpu_util_pct_mean"] is None for r in exported) and any(r["gpu_util_pct_mean"] for r in exported)


def test_solver_comparison_equals_its_recorded_run() -> None:
    mod = _exporter()
    run = json.loads((ROOT / "experiments/benchmarks/outputs/solver_comparison.json").read_text(encoding="utf-8"))
    exported = mod.build()["solver_comparison"]
    env = exported["environment"]
    assert env and all(env[k] == run["environment"][k] for k in env) and env["cpu_name"] and env["gpu_name"]
    assert exported["started_utc"] == run["started_utc"]
    assert [c["case_id"] for c in exported["cases"]] == [c["case_id"] for c in run["cases"]]
    for shown, case in zip(exported["cases"], run["cases"]):
        assert shown["grid"] == case["grid"] and shown["training_s"] == case["training"]["elapsed_s"]
        assert set(shown["methods"]) == set(case["methods"]) == {"direct_cpu", "direct_cpu_same_error", "pinn_cpu", "pinn_gpu"}
        for name, m in shown["methods"].items():
            assert m == {k: case["methods"][name][k] for k in ("median_s", "min_s", "max_s", "relative_l2_delta_t", "l_inf")}


def test_solver_comparison_timed_the_canonical_networks() -> None:
    run = json.loads((ROOT / "experiments/benchmarks/outputs/solver_comparison.json").read_text(encoding="utf-8"))
    for case in run["cases"]:
        folder = ROOT / "experiments/pinn/outputs" / case["case_id"]
        assert hashlib.sha256((folder / "model.pt").read_bytes()).hexdigest() == case["checkpoint_sha256"]
        assert json.loads((folder / "metrics.json").read_text(encoding="utf-8"))["total_elapsed_s"] == case["training"]["elapsed_s"]


def test_case_1a_timings_belong_to_its_previous_network() -> None:
    """The Benchmarks page says so, because the network was replaced after the timings (ADR-038)."""
    rows = json.loads((ROOT / "experiments/benchmarks/outputs/benchmark_results.json").read_text(encoding="utf-8"))
    timed = {r["checkpoint_sha256"] for r in rows if r["case_id"] == "Case-1A" and r["category"] == "prediction"}
    previous = ROOT / "experiments/pinn/outputs/candidates_case1a/Case-1A_mlp_previous_canonical/model.pt"
    assert timed == {hashlib.sha256(previous.read_bytes()).hexdigest()}
