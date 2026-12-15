"""Out-of-process CPU, process-tree RAM RSS, and Windows NVML GPU telemetry."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from dataclasses import dataclass, field

import torch


@dataclass(frozen=True)
class ResourceTelemetry:
    """Measured computational resource utilization during an isolated run."""

    cpu_util_pct_mean: float | None
    cpu_util_pct_max: float | None
    peak_ram_rss_mb: float
    gpu_util_pct_mean: float | None
    gpu_util_pct_max: float | None
    peak_vram_allocated_mb: float | None
    peak_vram_reserved_mb: float | None
    sample_count: int
    telemetry_source: str
    unavailable_metrics: list[str] = field(default_factory=list)
    gpu_temp_c_start: float | None = None
    gpu_temp_c_max: float | None = None
    gpu_sm_clock_mhz_mean: float | None = None


_SAMPLER = Path(__file__).with_name("_telemetry_proc.py")
_NVML_MIN_WINDOW_S = 1.0


def _monitor_cpu_id() -> int:
    """Last E-core if the CPU is hybrid, else the last logical CPU: never a timed P-core baseline core."""
    from .config import detect_cpu_topology

    topo = detect_cpu_topology()
    if topo.e_core_ids:
        return int(topo.e_core_ids[-1])
    return int(topo.logical_cores) - 1


class TelemetryMonitor:
    """Resource monitor running in a separate OS process pinned to its own logical CPU (audit F-07).

    CPU % is process-tree CPU time over wall time (100 = one logical core), not host-wide load.
    GPU % is NVML "utilization.gpu", i.e. the fraction of time a kernel was running (busy %), not SM occupancy.
    """

    def __init__(self, interval_s: float = 0.05, monitor_gpu: bool = False) -> None:
        self.interval_s = interval_s
        self.monitor_gpu = monitor_gpu
        self._proc: subprocess.Popen[str] | None = None
        self._cpu_id = -1

    def start(self) -> "TelemetryMonitor":
        self._cpu_id = _monitor_cpu_id()
        self._proc = subprocess.Popen(
            [sys.executable, "-P", str(_SAMPLER), str(os.getpid()), str(self.interval_s),
             "1" if self.monitor_gpu else "0", str(self._cpu_id)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert self._proc.stdout is not None
        ready = self._proc.stdout.readline().strip()
        if ready != "ready":
            self._proc.kill()
            err = self._proc.communicate()[1]
            raise RuntimeError(f"Telemetry sampler failed to start: {ready!r} {err}")
        return self

    def stop(self, use_cuda: bool = False) -> ResourceTelemetry:
        if self._proc is None:
            raise RuntimeError("TelemetryMonitor.stop() called before start().")
        try:
            out, err = self._proc.communicate("stop\n", timeout=30)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            raise
        if self._proc.returncode != 0:
            raise RuntimeError(f"Telemetry sampler exited with {self._proc.returncode}: {err}")
        data = json.loads(out.strip().splitlines()[-1])

        unavailable: list[str] = []
        cpu_samples = data["cpu_pct_samples"]
        gpu_samples = data["gpu_busy_samples"]
        gpu_mean: float | None = None
        gpu_max: float | None = None
        peak_alloc: float | None = None
        peak_res: float | None = None
        if use_cuda and torch.cuda.is_available():
            peak_alloc = float(torch.cuda.max_memory_allocated() / (1024.0 * 1024.0))
            peak_res = float(torch.cuda.max_memory_reserved() / (1024.0 * 1024.0))
            if data.get("wall_s", 0.0) < _NVML_MIN_WINDOW_S:
                # NVML busy% is averaged over a window longer than this run, so it would read ~0 regardless
                unavailable.append("gpu_util_pct (run shorter than NVML averaging window)")
            elif gpu_samples:
                gpu_mean = float(sum(gpu_samples) / len(gpu_samples))
                gpu_max = float(max(gpu_samples))
            else:
                unavailable.append("gpu_util_pct")
        else:
            unavailable.extend(["gpu_util_pct", "peak_vram_allocated_mb", "peak_vram_reserved_mb"])

        return ResourceTelemetry(
            cpu_util_pct_mean=float(data["cpu_pct_run"]),
            cpu_util_pct_max=float(max(cpu_samples)) if cpu_samples else None,
            peak_ram_rss_mb=float(max(data["rss_mb_samples"])),
            gpu_util_pct_mean=gpu_mean,
            gpu_util_pct_max=gpu_max,
            peak_vram_allocated_mb=peak_alloc,
            peak_vram_reserved_mb=peak_res,
            sample_count=len(data["rss_mb_samples"]),
            telemetry_source=(
                f"out-of-process psutil sampler on logical CPU {self._cpu_id} "
                "(cpu% = process-tree CPU time / wall, 100 = one core)"
                + (" + NVML busy%" if self.monitor_gpu else "")
                + (" + torch.cuda peak memory" if use_cuda else "")
            ),
            unavailable_metrics=unavailable,
            gpu_temp_c_start=data["gpu_temp_c_start"],
            gpu_temp_c_max=data["gpu_temp_c_max"],
            gpu_sm_clock_mhz_mean=data["gpu_sm_clock_mhz_mean"],
        )
