"""Numbers quoted on the case cards and in the README must equal the committed evidence."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")


def _exporter():
    spec = importlib.util.spec_from_file_location("export_recorded_accuracy", ROOT / "scripts" / "export_recorded_accuracy.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_case_card_accuracy_matches_committed_results() -> None:
    mod = _exporter()
    assert mod.OUT.read_text(encoding="utf-8") == mod.render(mod.build()), "Run: python scripts/export_recorded_accuracy.py"


def test_readme_accuracy_table_matches_committed_results() -> None:
    for case_id, a in _exporter().build().items():
        row = next(line for line in README.splitlines() if line.startswith(f"| `{case_id}` |"))
        assert f"{a['relative_l2_delta_t'] * 100:.3f}%" in row, case_id
        assert (f"{a['l_inf']:.2f}" if a["l_inf"] >= 1 else f"{a['l_inf']:.2g}") in row, case_id
        training = json.loads((ROOT / "experiments/pinn/outputs" / case_id / "metrics.json").read_text(encoding="utf-8"))["total_elapsed_s"]
        assert f"{training:.0f} s" in row, case_id


def test_readme_solver_accuracy_matches_the_convergence_report() -> None:
    report = (ROOT / "reports/CONVERGENCE_REPORT.md").read_text(encoding="utf-8")
    for case_id in ("Case-0", "Case-1A", "Case-1B", "Case-2A"):
        row = next(line for line in README.splitlines() if line.startswith(f"| `{case_id}` |"))
        solver, network = float(row.split("|")[4].strip(" %")), float(row.split("|")[2].strip(" %"))
        recorded = next(line for line in report.splitlines() if line.startswith(f"| `{case_id}` |"))
        assert f"(`{row.split('|')[4].strip()}`)" in recorded, case_id
        # Case-1A's network has the exact start of the cooling built in (ADR-038); the README says it is the exception
        assert (solver < network) == (case_id != "Case-1A"), case_id
    assert "more accurate than the PINN on three of the four cases with a closed-form solution" in README


def test_readme_speedup_names_its_baseline_and_the_multithread_figure() -> None:
    rows = json.loads((ROOT / "experiments/benchmarks/outputs/benchmark_results.json").read_text(encoding="utf-8"))
    speedup = {r["mode"]: r["speedup_compute_vs_seq"] for r in rows if r["case_id"] == "Case-2B" and r["category"] == "prediction"}
    against_threads = speedup["cuda_gpu"] / speedup["thread_cpu_w16"]
    line = next(line for line in README.splitlines() if f"{speedup['cuda_gpu']:.2f}×" in line)
    assert "one CPU core" in line
    assert f"{against_threads:.1f}× against 16 CPU threads" in line


def test_readme_solver_advice_matches_the_recorded_run() -> None:
    run = json.loads((ROOT / "experiments/benchmarks/outputs/solver_comparison.json").read_text(encoding="utf-8"))
    cases = {c["case_id"]: c["methods"] for c in run["cases"]}
    for case_id, m in cases.items():
        assert (m["direct_cpu"]["relative_l2_delta_t"] < m["pinn_gpu"]["relative_l2_delta_t"]) == (case_id != "Case-1A"), case_id
    line = next(line for line in README.splitlines() if "Once trained, a network can be quicker" in line)
    for method in ("direct_cpu", "pinn_gpu", "pinn_cpu"):
        assert f"{cases['Case-2B'][method]['median_s']:.2f} s" in line, method
    assert run["environment"]["cpu_name"].split()[-1] in line and "RTX 5070" in line


def test_case_2b_reference_error_is_measured_and_quoted() -> None:
    """The recorded Case-2B error is mostly the reference's own. The figures in the README and in the app must match a fresh solve."""
    from thermosim.backend.validation import build_compare_limitations

    script = ROOT / "experiments" / "pinn" / "case2b_reference_error.py"
    rec = json.loads(script.with_suffix(".json").read_text(encoding="utf-8"))
    spec = importlib.util.spec_from_file_location("case2b_reference_error", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    now = mod.errors(mod.solve(101, 201), mod.solve(401, 1601))
    ref, net = rec["recorded_reference_101x101x201"], rec["network"]
    assert now == pytest.approx(ref, abs=0.011)
    assert ref["max_t0_K"] == pytest.approx(0.0, abs=1e-9)
    assert ref["max_all_t_K"] == pytest.approx(ref["max_K"], abs=1e-9)
    assert net["max_t0_K"] > net["max_K"] and net["max_all_t_K"] == pytest.approx(net["max_t0_K"], abs=1e-9)
    assert net["max_all_t_K"] < ref["max_K"] / 3 and rec["fine_grid_own_uncertainty_K"] < net["max_K"] / 3

    common = dict(is_canonical=True, is_step_discontinuous=True, ref_cfg={}, nx=101, ny=101, nt=201, dt=5.0, du_rel_diff=0.0)
    note = " ".join(build_compare_limitations(ref_quality_kind="validated_benchmark_exact", primary_is_prediction=True, **common))
    for text in (README, note):
        for value in (f"{ref['max_K']:.1f} K", f"{ref['max_from_10s_K']:.1f} K", f"{ref['max_from_50s_K']:.2f} K"):
            assert value in text, value
    assert f"{net['max_K']:.2f} K" in README and f"{net['max_K']:.1f} K" in note
    assert f"{net['max_t0_K']:.2f} K" in README and f"{net['max_t0_K']:.2f} K" in note
    assert "0.91 K" in README and "0.91 K" in note
    for kind, prediction in (("validated_benchmark_exact", False), ("analytical_exact", True)):
        assert "finer solution" not in " ".join(build_compare_limitations(ref_quality_kind=kind, primary_is_prediction=prediction, **common))
