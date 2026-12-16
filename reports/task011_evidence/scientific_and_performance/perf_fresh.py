"""TASK 011 fresh, small-scope performance probe (in-process TestClient, scratch runs dir). Not comparable to historical benchmarks."""
import json, statistics, sys, time
from pathlib import Path
sys.path.insert(0, r"F:/wce 2027 thermosim AI")
from fastapi.testclient import TestClient
from thermosim.backend.app import create_app
from thermosim.backend.core import BackendSettings

out = Path(sys.argv[1]); res = {}
app = create_app(BackendSettings(runs_dir=out.parent / "_perf_runs"))
with TestClient(app) as c:
    for dev in ("cpu", "cuda"):
        times = []
        for _ in range(4):
            t0 = time.perf_counter()
            r = c.post("/api/simulations/run", json={"case_id": "Case-2A", "execution_mode": "pinn_pretrained", "device": dev,
                                                    "nx": 101, "ny": 101, "nt": 101, "wait_for_completion": True})
            wall = time.perf_counter() - t0
            sid = r.json()["simulation_id"]; st = c.get(f"/api/simulations/{sid}/status").json()
            assert st["status"] == "completed", st
            times.append({"wall_s": wall, "exec_s": st["execution_time_s"]})
        warm = times[1:]
        res[f"case2a_101cubed_pinn_pretrained_{dev}"] = {"runs": times, "median_warm_wall_s": statistics.median(t["wall_s"] for t in warm),
                                                         "median_warm_exec_s": statistics.median(t["exec_s"] for t in warm)}
    sizes = {}
    for label, params in (("json_downsampled", {"auto_downsample": True}),
                          ("binary_f32_downsampled", {"auto_downsample": True, "encoding": "binary", "dtype": "float32"}),
                          ("binary_f64_downsampled", {"auto_downsample": True, "encoding": "binary", "dtype": "float64"}),
                          ("binary_f32_full", {"auto_downsample": False, "encoding": "binary", "dtype": "float32"})):
        t0 = time.perf_counter(); rr = c.get(f"/api/simulations/{sid}/results", params=params)
        sizes[label] = {"status": rr.status_code, "bytes": len(rr.content), "seconds": time.perf_counter() - t0}
    sizes["reduction_f32_vs_json_pct"] = 100 * (1 - sizes["binary_f32_downsampled"]["bytes"] / sizes["json_downsampled"]["bytes"])
    res["results_payload_case2a"] = sizes
import torch
res["env"] = {"torch": torch.__version__, "gpu": torch.cuda.get_device_name(0), "method": "in-process FastAPI TestClient, wait_for_completion=True, run 1 = cold (excluded from median)"}
out.write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1))
