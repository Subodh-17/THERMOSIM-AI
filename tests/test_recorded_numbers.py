"""Numbers quoted on the case cards and in the README must equal the committed evidence."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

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
        if case_id == "Case-1A":
            assert a["l_inf_time"] == 0.0 and "8.47 K at time zero" in row


def test_readme_solver_accuracy_matches_the_convergence_report() -> None:
    report = (ROOT / "reports/CONVERGENCE_REPORT.md").read_text(encoding="utf-8")
    for case_id in ("Case-0", "Case-1A", "Case-1B", "Case-2A"):
        row = next(line for line in README.splitlines() if line.startswith(f"| `{case_id}` |"))
        solver, network = float(row.split("|")[4].strip(" %")), float(row.split("|")[2].strip(" %"))
        recorded = next(line for line in report.splitlines() if line.startswith(f"| `{case_id}` |"))
        assert f"(`{row.split('|')[4].strip()}`)" in recorded, case_id
        assert solver < network, case_id


def test_readme_speedup_names_its_baseline_and_the_multithread_figure() -> None:
    rows = json.loads((ROOT / "experiments/benchmarks/outputs/benchmark_results.json").read_text(encoding="utf-8"))
    speedup = {r["mode"]: r["speedup_compute_vs_seq"] for r in rows if r["case_id"] == "Case-2B" and r["category"] == "prediction"}
    against_threads = speedup["cuda_gpu"] / speedup["thread_cpu_w16"]
    line = next(line for line in README.splitlines() if f"{speedup['cuda_gpu']:.2f}×" in line)
    assert "one CPU core" in line
    assert f"{against_threads:.1f}× against 16 CPU threads" in line
