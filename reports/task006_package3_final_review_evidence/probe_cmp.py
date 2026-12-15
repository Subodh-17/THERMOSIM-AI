"""Compare admission under client disconnect (real uvicorn in-process) + exception release."""
import shutil, sys, threading, time
from pathlib import Path
import httpx, uvicorn
from thermosim.backend import BackendSettings, create_app
app = create_app(BackendSettings(max_concurrent_compares=2))
srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8766, log_level="warning"))
th = threading.Thread(target=srv.run, daemon=True); th.start()
B = "http://127.0.0.1:8766"
while True:
    try:
        if httpx.get(B + "/api/health").status_code == 200: break
    except Exception: time.sleep(0.1)
sid = httpx.post(B + "/api/simulations/run", json={"case_id": "Case-1A", "execution_mode": "reference", "nx": 51, "nt": 51, "wait_for_completion": True}, timeout=30).json()["simulation_id"]
m = app.state.manager; gate = threading.Event(); running = [0]; peak = [0]; lk = threading.Lock(); orig = m._solve_reference_grid
def gated(*a, **k):
    with lk: running[0] += 1; peak[0] = max(peak[0], running[0])
    try: gate.wait(20); return orig(*a, **k)
    finally:
        with lk: running[0] -= 1
m._solve_reference_grid = gated
def cmp(timeout):
    try: return httpx.post(f"{B}/api/simulations/{sid}/compare", json={"reference_solver": "crank_nicolson"}, timeout=timeout).status_code
    except httpx.TimeoutException: return "client-timeout(disconnect)"
print("round 1 (clients give up after 0.5 s):", [cmp(0.5) for _ in range(2)])
time.sleep(0.5)
print(f"  after disconnect: health.compares_in_flight={httpx.get(B+'/api/health').json()['compares_in_flight']}, solver threads still running={running[0]}")
res = []
ts = [threading.Thread(target=lambda: res.append(cmp(0.5))) for _ in range(4)]; [t.start() for t in ts]; [t.join() for t in ts]
time.sleep(0.5)
print("round 2 (4 more, give up after 0.5 s):", res, f"-> peak concurrent solver threads={peak[0]} (limit 2)")
gate.set(); time.sleep(2)
print(f"released: health.compares_in_flight={httpx.get(B+'/api/health').json()['compares_in_flight']}")
srv.should_exit = True; th.join(10)
