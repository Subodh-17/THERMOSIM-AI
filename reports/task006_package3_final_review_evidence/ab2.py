import sys, time, warnings
warnings.filterwarnings("ignore")
from pathlib import Path
from fastapi.testclient import TestClient
import thermosim.backend.services as S
from thermosim.backend import BackendSettings, create_app
orig = S.train_pinn; tt = []; cc = [0]
def timed(*a, **k):
    cb = k.get("cancel_check")
    if cb:
        def wrap(): cc[0] += 1; return cb()
        k["cancel_check"] = wrap
    t = time.perf_counter(); r = orig(*a, **k); tt.append(time.perf_counter() - t); return r
S.train_pinn = timed
body = {"case_id": "Case-0", "execution_mode": "pinn_train", "device": "cpu", "nx": 101, "nt": 201, "training_options": {"adam_steps": 300, "n_interior": 2048, "hidden_layers": [64, 64, 64, 64]}, "wait_for_completion": True}
with TestClient(create_app(BackendSettings(outputs_dir=Path(r"F:/wce 2027 thermosim AI/experiments/pinn/outputs")))) as c:
    for _ in range(2):
        r = c.post("/api/simulations/run", json=body).json()
        print(sys.argv[1], f"exec={r['execution_time_s']:.2f} train_pinn={tt[-1]:.2f} cancel_checks={cc[0]}", flush=True)
