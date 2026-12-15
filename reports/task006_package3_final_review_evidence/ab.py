import sys, time, warnings
warnings.filterwarnings("ignore")
from fastapi.testclient import TestClient
from thermosim.backend import BackendSettings, create_app
import thermosim.backend as B
J = [("train300", {"case_id": "Case-0", "execution_mode": "pinn_train", "device": "cpu", "nx": 101, "nt": 201, "training_options": {"adam_steps": 300, "n_interior": 2048, "hidden_layers": [64, 64, 64, 64]}, "wait_for_completion": True}),
     ("2B-pinn-cpu", {"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "ny": 101, "nt": 101, "wait_for_completion": True}),
     ("2B-ref", {"case_id": "Case-2B", "execution_mode": "reference", "nx": 101, "ny": 101, "nt": 101, "wait_for_completion": True})]
out = []
with TestClient(create_app(BackendSettings(outputs_dir=__import__("pathlib").Path(r"F:/wce 2027 thermosim AI/experiments/pinn/outputs")))) as c:
    c.post("/api/simulations/run", json=J[1][1])
    for name, body in J:
        r = c.post("/api/simulations/run", json=body).json(); out.append(f"{name}={r['execution_time_s']:.2f}")
print(sys.argv[1], " ".join(out), flush=True)
