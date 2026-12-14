"""Parallel prediction, DDP training, telemetry, and benchmark harness for THERMOSIM AI."""

from __future__ import annotations

import importlib
from typing import Any

_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "BenchmarkRecord": (".results", "BenchmarkRecord"),
    "CpuTopology": (".config", "CpuTopology"),
    "MPPredictionPool": (".prediction", "MPPredictionPool"),
    "ParallelBenchmarkConfig": (".config", "ParallelBenchmarkConfig"),
    "ParallelTrainingResult": (".training", "ParallelTrainingResult"),
    "PredictionMode": (".config", "PredictionMode"),
    "PredictionRunResult": (".prediction", "PredictionRunResult"),
    "ResourceTelemetry": (".telemetry", "ResourceTelemetry"),
    "TelemetryMonitor": (".telemetry", "TelemetryMonitor"),
    "TimingStats": (".results", "TimingStats"),
    "TrainingMode": (".config", "TrainingMode"),
    "apply_process_cpu_affinity": (".config", "apply_process_cpu_affinity"),
    "compute_sample_weighted_pinn_loss": (".training", "compute_sample_weighted_pinn_loss"),
    "detect_cpu_topology": (".config", "detect_cpu_topology"),
    "partition_collocation_batch": (".training", "partition_collocation_batch"),
    "predict_cuda_gpu": (".prediction", "predict_cuda_gpu"),
    "predict_mp_cpu": (".prediction", "predict_mp_cpu"),
    "predict_seq_cpu": (".prediction", "predict_seq_cpu"),
    "predict_thread_cpu": (".prediction", "predict_thread_cpu"),
    "restore_cpu_affinity": (".config", "restore_cpu_affinity"),
    "run_prediction_benchmark_suite": (".benchmark", "run_prediction_benchmark_suite"),
    "run_training_benchmark_suite": (".benchmark", "run_training_benchmark_suite"),
    "save_benchmark_json_and_csv": (".results", "save_benchmark_json_and_csv"),
    "summarize_timings": (".results", "summarize_timings"),
    "train_cuda_gpu": (".training", "train_cuda_gpu"),
    "train_ddp_cpu": (".training", "train_ddp_cpu"),
    "train_seq_cpu": (".training", "train_seq_cpu"),
    "verify_partition_coverage": (".prediction", "verify_partition_coverage"),
}


def __getattr__(name: str) -> Any:
    """Lazy attribute loader so `python -m thermosim.parallel._cli` sets env vars before importing torch."""
    if name in _EXPORT_MAP:
        mod_name, attr_name = _EXPORT_MAP[name]
        mod = importlib.import_module(mod_name, __name__)
        return getattr(mod, attr_name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = list(_EXPORT_MAP.keys())
