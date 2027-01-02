"""Hardware topology detection, CPU core affinity, and parallel benchmark configurations."""

from __future__ import annotations

import ctypes
import logging
import sys
from dataclasses import dataclass
from typing import Literal

import psutil
from pydantic import BaseModel, ConfigDict, Field

log = logging.getLogger("thermosim.parallel.config")

PredictionMode = Literal["seq_cpu", "thread_cpu", "mp_cpu", "cuda_gpu"]
TrainingMode = Literal["train_seq_cpu", "train_ddp_cpu", "train_cuda_gpu"]


@dataclass(frozen=True)
class CpuTopology:
    """Detected host CPU physical/logical topology and hybrid P/E core IDs."""

    physical_cores: int
    logical_cores: int
    p_core_physical_ids: tuple[int, ...]
    p_core_all_logical_ids: tuple[int, ...]
    e_core_ids: tuple[int, ...]
    detection_method: str


def detect_cpu_topology() -> CpuTopology:
    """Detect physical, logical, and Windows hybrid P-core / E-core processor indices."""
    phys = psutil.cpu_count(logical=False) or 1
    logi = psutil.cpu_count(logical=True) or phys

    if sys.platform == "win32":
        try:
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            buf_len = ctypes.c_ulong(0)
            k32.GetLogicalProcessorInformationEx(0, None, ctypes.byref(buf_len))
            if buf_len.value > 0:
                buf = (ctypes.c_ubyte * buf_len.value)()
                if k32.GetLogicalProcessorInformationEx(0, buf, ctypes.byref(buf_len)):
                    p_phys: list[int] = []
                    p_all: list[int] = []
                    e_all: list[int] = []
                    off = 0
                    while off + 4 <= buf_len.value:
                        size = ctypes.c_uint32.from_buffer(buf, off + 4).value
                        if size == 0 or off + size > buf_len.value:
                            break
                        eff = buf[off + 9]  # ProcessorRelationship.EfficiencyClass
                        mask = ctypes.c_uint64.from_buffer(buf, off + 32).value
                        cpus = [i for i in range(64) if (mask >> i) & 1]
                        if eff > 0:
                            if cpus:
                                p_phys.append(cpus[0])
                            p_all.extend(cpus)
                        else:
                            e_all.extend(cpus)
                        off += size
                    if p_phys:
                        return CpuTopology(
                            physical_cores=phys,
                            logical_cores=logi,
                            p_core_physical_ids=tuple(p_phys),
                            p_core_all_logical_ids=tuple(p_all),
                            e_core_ids=tuple(e_all),
                            detection_method="win32 GetLogicalProcessorInformationEx",
                        )
        except OSError as exc:
            log.info("the processor layout could not be read; cores are treated as equal (%s)", type(exc).__name__)

    all_ids = tuple(range(logi))
    step = max(1, logi // phys)
    return CpuTopology(
        physical_cores=phys,
        logical_cores=logi,
        p_core_physical_ids=tuple(all_ids[::step][:phys]),
        p_core_all_logical_ids=all_ids,
        e_core_ids=(),
        detection_method="psutil.cpu_count fallback",
    )


def get_process_cpu_affinity() -> list[int]:
    """Return current process logical CPU affinity list if supported."""
    proc = psutil.Process()
    return list(proc.cpu_affinity()) if hasattr(proc, "cpu_affinity") else list(range(psutil.cpu_count() or 1))


def apply_process_cpu_affinity(cpu_ids: list[int] | tuple[int, ...] | None) -> list[int]:
    """Pin current process to specific logical CPU IDs if supported, returning active affinity."""
    proc = psutil.Process()
    if cpu_ids and hasattr(proc, "cpu_affinity"):
        proc.cpu_affinity(list(cpu_ids))
    return get_process_cpu_affinity()


def restore_cpu_affinity(saved_affinity: list[int] | None) -> None:
    """Restore previously saved logical CPU affinity safely."""
    if not saved_affinity:
        return
    proc = psutil.Process()
    if hasattr(proc, "cpu_affinity"):
        try:
            proc.cpu_affinity(list(saved_affinity))
        except (psutil.Error, ValueError, OSError) as exc:
            log.warning("the processor cores of this program were not restored (%s)", type(exc).__name__)


class ParallelBenchmarkConfig(BaseModel):
    """Configuration for synchronized Phase B/C/D parallel benchmarks."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    seed: int = Field(default=42, ge=0)
    thread_workers: int = Field(default=8, ge=1)
    mp_workers: int = Field(default=8, ge=1)
    ddp_workers: int = Field(default=4, ge=1)
    p_core_only: bool = True
    cuda_batch_size: int = Field(default=524288, ge=1024)
    cpu_chunk_size: int = Field(default=65536, ge=256)
    inference_repeats: int = Field(default=5, ge=1)
    training_repeats: int = Field(default=3, ge=1)
    telemetry_interval_s: float = Field(default=0.25, gt=0.05)
