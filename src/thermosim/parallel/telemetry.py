"""Out-of-band CPU, process-tree RAM RSS, and Windows NVML GPU utilization telemetry."""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from dataclasses import dataclass, field

import psutil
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


class _NvmlUtilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _NvmlReader:
    """Lightweight ctypes reader for Windows nvml.dll GPU utilization (no CLI subprocesses)."""

    def __init__(self) -> None:
        self._lib: ctypes.CDLL | None = None
        self._handle = ctypes.c_void_p()
        self._active = False
        self._lock = threading.Lock()
        if sys.platform != "win32":
            return
        try:
            lib = ctypes.CDLL(r"C:\Windows\System32\nvml.dll")
            if lib.nvmlInit_v2() != 0:
                return
            if lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self._handle)) != 0:
                lib.nvmlShutdown()
                return
            self._lib = lib
            self._active = True
        except OSError:
            self._active = False

    @property
    def active(self) -> bool:
        return self._active

    def read_gpu_util(self) -> float | None:
        with self._lock:
            if not self._active or self._lib is None:
                return None
            util = _NvmlUtilization()
            rc = self._lib.nvmlDeviceGetUtilizationRates(self._handle, ctypes.byref(util))
            return float(util.gpu) if rc == 0 else None

    def close(self) -> None:
        with self._lock:
            if self._active and self._lib is not None:
                try:
                    self._lib.nvmlShutdown()
                except OSError:
                    pass
                self._active = False


class TelemetryMonitor:
    """Background resource monitor polling process-tree RSS, host CPU%, and NVML GPU%."""

    def __init__(self, interval_s: float = 0.05, monitor_gpu: bool = False) -> None:
        self.interval_s = interval_s
        self.monitor_gpu = monitor_gpu
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._proc = psutil.Process()
        self._nvml = _NvmlReader() if monitor_gpu else None
        self._cpu_samples: list[float] = []
        self._rss_mb_samples: list[float] = []
        self._gpu_samples: list[float] = []

    def _sample_once(self, include_cpu: bool = True) -> None:
        try:
            rss = self._proc.memory_info().rss
            for child in self._proc.children(recursive=True):
                try:
                    rss += child.memory_info().rss
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            self._rss_mb_samples.append(rss / (1024.0 * 1024.0))
            if include_cpu:
                self._cpu_samples.append(float(psutil.cpu_percent(interval=None)))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

        if self._nvml is not None and self._nvml.active:
            g = self._nvml.read_gpu_util()
            if g is not None:
                self._gpu_samples.append(g)

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_s):
            self._sample_once(include_cpu=True)

    def start(self) -> "TelemetryMonitor":
        psutil.cpu_percent(interval=None)  # prime non-blocking differential counter without recording 0.0%
        self._sample_once(include_cpu=False)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def stop(self, use_cuda: bool = False) -> ResourceTelemetry:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self._sample_once()

        unavailable: list[str] = []
        cpu_mean = float(sum(self._cpu_samples) / len(self._cpu_samples)) if self._cpu_samples else None
        cpu_max = float(max(self._cpu_samples)) if self._cpu_samples else None
        peak_rss = float(max(self._rss_mb_samples)) if self._rss_mb_samples else 0.0

        gpu_mean: float | None = None
        gpu_max: float | None = None
        peak_alloc: float | None = None
        peak_res: float | None = None
        if use_cuda and torch.cuda.is_available():
            peak_alloc = float(torch.cuda.max_memory_allocated() / (1024.0 * 1024.0))
            peak_res = float(torch.cuda.max_memory_reserved() / (1024.0 * 1024.0))
            if self._gpu_samples:
                gpu_mean = float(sum(self._gpu_samples) / len(self._gpu_samples))
                gpu_max = float(max(self._gpu_samples))
            else:
                unavailable.append("gpu_util_pct")
        else:
            unavailable.extend(["gpu_util_pct", "peak_vram_allocated_mb", "peak_vram_reserved_mb"])

        src = "psutil" + (" + nvml.dll + torch.cuda" if (use_cuda and self._nvml and self._nvml.active) else (" + torch.cuda" if use_cuda else ""))
        if self._nvml is not None:
            self._nvml.close()

        return ResourceTelemetry(
            cpu_util_pct_mean=cpu_mean,
            cpu_util_pct_max=cpu_max,
            peak_ram_rss_mb=peak_rss,
            gpu_util_pct_mean=gpu_mean,
            gpu_util_pct_max=gpu_max,
            peak_vram_allocated_mb=peak_alloc,
            peak_vram_reserved_mb=peak_res,
            sample_count=len(self._rss_mb_samples),
            telemetry_source=src,
            unavailable_metrics=unavailable,
        )
