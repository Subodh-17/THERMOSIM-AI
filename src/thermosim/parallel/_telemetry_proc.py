"""Out-of-process telemetry sampler.

Run as a plain script (`python -P _telemetry_proc.py <pid> <interval_s> <gpu 0|1> <cpu_id>`): it imports
neither torch nor thermosim, pins itself to its own logical CPU, and samples the target process tree so the
timed benchmark never shares a core with the sampler. Protocol: prints "ready" once primed, samples until a
line arrives on stdin, then prints one JSON object and exits.
"""

from __future__ import annotations

import ctypes
import json
import logging
import sys
import threading
import time

import psutil

log = logging.getLogger("thermosim.telemetry")


class _Nvml:
    def __init__(self) -> None:
        self.lib = None
        self.h = ctypes.c_void_p()
        if sys.platform != "win32":
            return
        try:
            lib = ctypes.CDLL(r"C:\Windows\System32\nvml.dll")
            if lib.nvmlInit_v2() == 0 and lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self.h)) == 0:
                self.lib = lib
        except OSError:
            self.lib = None

    def _uint(self, fn: str, *args: int) -> float | None:
        if self.lib is None:
            return None
        v = ctypes.c_uint()
        return float(v.value) if getattr(self.lib, fn)(self.h, *args, ctypes.byref(v)) == 0 else None

    def busy_pct(self) -> float | None:
        if self.lib is None:
            return None
        u = (ctypes.c_uint * 2)()  # nvmlUtilization_t {gpu, memory}
        return float(u[0]) if self.lib.nvmlDeviceGetUtilizationRates(self.h, ctypes.byref(u)) == 0 else None

    def temp_c(self) -> float | None:
        return self._uint("nvmlDeviceGetTemperature", 0)  # NVML_TEMPERATURE_GPU

    def sm_clock_mhz(self) -> float | None:
        return self._uint("nvmlDeviceGetClockInfo", 1)  # NVML_CLOCK_SM

    def close(self) -> None:
        if self.lib is not None:
            self.lib.nvmlShutdown()


def main() -> None:
    pid, interval, gpu, cpu_id = int(sys.argv[1]), float(sys.argv[2]), sys.argv[3] == "1", int(sys.argv[4])
    me = psutil.Process()
    if cpu_id >= 0 and hasattr(me, "cpu_affinity"):
        try:
            me.cpu_affinity([cpu_id])
        except (psutil.Error, ValueError) as exc:
            log.warning("the measuring process could not be moved to its own core (%s)", type(exc).__name__)
    target = psutil.Process(pid)
    nvml = _Nvml() if gpu else None
    cpu_seen: dict[int, float] = {}  # last cumulative user+system CPU seconds per pid (exited ranks keep theirs)

    def sample() -> tuple[float, float]:
        procs = [target]
        try:
            procs += [c for c in target.children(recursive=True) if c.pid != me.pid]
        except psutil.Error as exc:
            log.debug("child processes were not listed (%s)", type(exc).__name__)
        rss = 0.0
        for pr in procs:
            try:
                with pr.oneshot():
                    rss += pr.memory_info().rss
                    ct = pr.cpu_times()
                    cpu_seen[pr.pid] = ct.user + ct.system
            except psutil.Error as exc:
                log.debug("a process ended before it was measured (%s)", type(exc).__name__)
        return rss / (1024.0 * 1024.0), sum(cpu_seen.values())

    stop = threading.Event()
    threading.Thread(target=lambda: (sys.stdin.readline(), stop.set()), daemon=True).start()

    rss0, cpu0 = sample()
    w0 = time.perf_counter()
    rss_s, cpu_pct_s, gpu_s, temp_s, clk_s = [rss0], [], [], [], []
    temp_start = nvml.temp_c() if nvml else None
    print("ready", flush=True)

    last_cpu, last_w = cpu0, w0
    while True:
        done = stop.wait(interval)
        rss, cpu = sample()
        w = time.perf_counter()
        rss_s.append(rss)
        if w - last_w > 1e-6:
            cpu_pct_s.append(100.0 * (cpu - last_cpu) / (w - last_w))
        last_cpu, last_w = cpu, w
        if nvml is not None:
            for vals, v in ((gpu_s, nvml.busy_pct()), (temp_s, nvml.temp_c()), (clk_s, nvml.sm_clock_mhz())):
                if v is not None:
                    vals.append(v)
        if done:
            break

    wall = max(last_w - w0, 1e-9)
    out = {
        "cpu_pct_run": 100.0 * (last_cpu - cpu0) / wall,  # process-tree CPU, 100 = one logical core
        "cpu_pct_samples": cpu_pct_s,
        "rss_mb_samples": rss_s,
        "gpu_busy_samples": gpu_s,
        "gpu_temp_c_start": temp_start,
        "gpu_temp_c_max": max(temp_s) if temp_s else None,
        "gpu_sm_clock_mhz_mean": sum(clk_s) / len(clk_s) if clk_s else None,
        "monitor_cpu_id": cpu_id,
        "wall_s": wall,
    }
    if nvml is not None:
        nvml.close()
    print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
