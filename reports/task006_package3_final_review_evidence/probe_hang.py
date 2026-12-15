"""Uninterruptible ('native hang') stage: lifespan exit time vs whole-interpreter exit time."""
import sys, threading, time
from pathlib import Path
from fastapi.testclient import TestClient
from thermosim.backend import BackendSettings, create_app
T0 = time.perf_counter()
app = create_app(BackendSettings(max_workers=1, job_timeout_s=60.0, shutdown_grace_s=1.0, runs_dir=Path(sys.argv[1])))
started = threading.Event()
with TestClient(app) as c:
    m = app.state.manager
    def hung(prob, x, y, t, solver):  # ignores abort, like a stuck native call
        started.set(); time.sleep(15.0); raise RuntimeError("never mind")
    m._solve_reference_grid = hung
    c.post("/api/simulations/run", json={"case_id": "Case-0", "execution_mode": "reference", "nx": 11, "nt": 11})
    started.wait(5); t_exit = time.perf_counter()
print(f"lifespan exit after {time.perf_counter()-t_exit:.2f}s (grace 1.0s); script end reached at {time.perf_counter()-T0:.2f}s", flush=True)
