"""Live uvicorn: graceful CTRL_BREAK shutdown with running training, log visibility, restart readiness time."""
import json, os, signal, sqlite3, subprocess, sys, time
from pathlib import Path
import httpx
W = Path(sys.argv[1]); W.mkdir(parents=True, exist_ok=True)
REPO = Path(r"F:/wce 2027 thermosim AI")
TRAIN = {"case_id": "Case-0", "execution_mode": "pinn_train", "device": "cpu", "nx": 101, "nt": 201,
         "training_options": {"adam_steps": 2000, "n_interior": 3584, "n_ic": 256, "n_bc_per_face": 128, "hidden_layers": [64, 64, 64, 64]}}
def start(port, runs, log):
    env = os.environ.copy(); env["PYTHONPATH"] = str(REPO / "src"); env["THERMOSIM_RUNS_DIR"] = str(runs); env["PYTHONUNBUFFERED"] = "1"
    t0 = time.perf_counter()
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(port)],
                         cwd=REPO, env=env, stdout=open(log, "wb"), stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    while True:
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=1).status_code == 200: break
        except Exception: pass
        if p.poll() is not None: raise SystemExit("server died")
        time.sleep(0.05)
    return p, time.perf_counter() - t0
runs = W / "runs"
for k in range(3):
    p, ready = start(8765, runs, W / f"u{k}.log"); print(f"cold start #{k} -> healthy after {ready:.2f}s"); 
    if k < 2: p.send_signal(signal.CTRL_BREAK_EVENT); p.wait(30)
base = "http://127.0.0.1:8765"
sid = httpx.post(f"{base}/api/simulations/run", json=TRAIN, timeout=5).json()["simulation_id"]
while httpx.get(f"{base}/api/simulations/{sid}/status").json()["stage"] != "training_pinn": time.sleep(0.05)
time.sleep(0.5)
t0 = time.perf_counter(); p.send_signal(signal.CTRL_BREAK_EVENT)
try: rc = p.wait(30); print(f"graceful CTRL_BREAK with running training: process exited rc={rc} after {time.perf_counter()-t0:.2f}s")
except subprocess.TimeoutExpired: print("graceful CTRL_BREAK: process did NOT exit within 30s"); p.kill()
con = sqlite3.connect(runs / "index.db"); row = con.execute("select status, stage, error_json from jobs where simulation_id=?", (sid,)).fetchone(); con.close()
print("DB row after graceful shutdown:", row)
log = (W / "u2.log").read_text(errors="replace")
import collections
ev = collections.Counter(l.split("[thermosim.backend] ")[1].split(" ")[0] for l in log.splitlines() if "[thermosim.backend] " in l)
print("thermosim.backend events in uvicorn log (event -> count):", dict(ev))
print("raw lines lacking the handler format but naming an event:", [l for l in log.splitlines() if l.split(" ")[0] in ev])
print("--- tail of uvicorn log ---"); print("\n".join(log.splitlines()[-14:]))
p, ready = start(8765, runs, W / "u3.log"); h = httpx.get(f"{base}/api/health").json(); st = httpx.get(f"{base}/api/simulations/{sid}/status").json()
print(f"restart healthy after {ready:.2f}s; health.recovered_interrupted_jobs={h['recovered_interrupted_jobs']} store={h['store']}; job -> {st['status']}/{st['stage']}/{(st['error'] or {}).get('code')}")
p.send_signal(signal.CTRL_BREAK_EVENT); p.wait(30)
