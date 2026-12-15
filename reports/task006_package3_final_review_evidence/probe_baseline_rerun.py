"""Package 3 baseline: measure reliability behaviours of the current backend (scratch outputs copy, read-only canonical)."""
import json, shutil, sys, threading, time
from dataclasses import replace
from pathlib import Path
import psutil, torch
from fastapi.testclient import TestClient
from thermosim.backend import BackendSettings, create_app

SRC = Path(r"F:/wce 2027 thermosim AI/experiments/pinn/outputs"); W = Path(sys.argv[1]); W.mkdir(parents=True, exist_ok=True)
for c in ("Case-0", "Case-1A", "Case-1B", "Case-2A", "Case-2B"):
    (W / c).mkdir(exist_ok=True)
    for f in ("metrics.json", "eval_manifest.json", "manifest.json", "model.pt"):
        if not (W / c / f).exists(): shutil.copy2(SRC / c / f, W / c / f)
S = BackendSettings(outputs_dir=W, runs_dir=W / "runs")
proc = psutil.Process()
def terminal(c, sid, limit=300):
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < limit:
        s = c.get(f"/api/simulations/{sid}/status").json()
        if s["status"] in ("completed", "failed", "cancelled"): return s, time.perf_counter() - t0
        time.sleep(0.05)
    return s, None
TRAIN = {"case_id": "Case-0", "execution_mode": "pinn_train", "nx": 101, "nt": 201,
         "training_options": {"adam_steps": 2000, "n_interior": 3584, "n_ic": 256, "n_bc_per_face": 128, "hidden_layers": [64, 64, 64, 64]}}
R2B = {"case_id": "Case-2B", "execution_mode": "reference", "nx": 101, "ny": 101, "nt": 101}
P2B = {"case_id": "Case-2B", "execution_mode": "pinn_pretrained", "nx": 101, "ny": 101, "nt": 101}

print("== 1. durations (sequential, idle) ==")
with TestClient(create_app(S)) as c:
    for tag, body in [("Case-2B reference 101^3", R2B), ("Case-2B pinn cpu 101^3", {**P2B, "device": "cpu"}), ("Case-2B pinn cuda 101^3", {**P2B, "device": "cuda"}),
                      ("Case-0 pinn_train cpu max", {**TRAIN, "device": "cpu"}), ("Case-0 pinn_train cuda max", {**TRAIN, "device": "cuda"})]:
        t0 = time.perf_counter(); r = c.post("/api/simulations/run", json=body); s, _ = terminal(c, r.json()["simulation_id"])
        print(f"{tag:30s} {s['status']:9s} wall={time.perf_counter()-t0:6.2f}s exec={s['execution_time_s']} err={(s['error'] or {}).get('code')}")
        if tag.startswith("Case-2B pinn cuda"): sid2b = s["simulation_id"]
    for solver in ("auto",):
        t0 = time.perf_counter(); cr = c.post(f"/api/simulations/{sid2b}/compare", json={"reference_solver": solver, "auto_downsample": True})
        print(f"compare Case-2B 101^3 {solver}: HTTP {cr.status_code} {time.perf_counter()-t0:.2f}s, response {len(cr.content)/1e6:.1f} MB")

print("\n== 2. cancellation latency (cancel while running) ==")
with TestClient(create_app(S)) as c:
    for tag, body in [("pinn_train cpu", {**TRAIN, "device": "cpu"}), ("Case-2B reference 101^3", R2B)]:
        sid = c.post("/api/simulations/run", json=body).json()["simulation_id"]
        while c.get(f"/api/simulations/{sid}/status").json()["status"] != "running": time.sleep(0.01)
        time.sleep(0.2); stage = c.get(f"/api/simulations/{sid}/status").json()["stage"]
        t0 = time.perf_counter(); cr = c.post(f"/api/simulations/{sid}/cancel").json()
        s, dt = terminal(c, sid)
        print(f"{tag:26s} stage@cancel={stage:18s} cancel-resp={cr['status']:9s} -> {s['status']} after {dt:.2f}s (stage {s['stage']})")

print("\n== 3. job_timeout_s overrun (timeout=1.0s) ==")
with TestClient(create_app(replace(S, job_timeout_s=1.0))) as c:
    for tag, body in [("pinn_train cpu", {**TRAIN, "device": "cpu"}), ("Case-2B reference 101^3", R2B)]:
        t0 = time.perf_counter(); sid = c.post("/api/simulations/run", json=body).json()["simulation_id"]; s, dt = terminal(c, sid)
        print(f"{tag:26s} -> {s['status']} stage={s['stage']} err={(s['error'] or {}).get('code')} wall={time.perf_counter()-t0:.2f}s (limit 1.0s)")
    t0 = time.perf_counter(); r = c.post("/api/simulations/run", json={**TRAIN, "device": "cpu", "wait_for_completion": True}).json()
    print(f"wait_for_completion past timeout: HTTP returned after {time.perf_counter()-t0:.2f}s with status={r['status']}")
    s, dt = terminal(c, r["simulation_id"]); print(f"   ...that job later ended as {s['status']} / {(s['error'] or {}).get('code')}: '{(s['error'] or {}).get('message')}'")

print("\n== 4. compare bypasses queue/limits ==")
with TestClient(create_app(replace(S, max_workers=1, max_queued_jobs=2))) as c:
    sid = c.post("/api/simulations/run", json={**P2B, "device": "cpu", "wait_for_completion": True}).json()["simulation_id"]
    busy = [c.post("/api/simulations/run", json={**TRAIN, "device": "cpu"}).json()["simulation_id"] for _ in range(2)]
    rej = c.post("/api/simulations/run", json=R2B); print("queue full -> new run:", rej.status_code, rej.json()["error"]["code"])
    th0 = proc.num_threads(); res = []; peak = [th0]
    def cmp():
        t0 = time.perf_counter(); r = c.post(f"/api/simulations/{sid}/compare", json={"reference_solver": "crank_nicolson", "auto_downsample": True}); res.append((r.status_code, time.perf_counter() - t0))
    def mon():
        while any(t.is_alive() for t in ts): peak.append(proc.num_threads()); time.sleep(0.05)
    ts = [threading.Thread(target=cmp) for _ in range(8)]; t0 = time.perf_counter(); [t.start() for t in ts]; m = threading.Thread(target=mon); m.start(); [t.join() for t in ts]; m.join()
    h = c.get("/api/health").json()
    print(f"8 concurrent compares while queue full: statuses={sorted(set(r[0] for r in res))} total {time.perf_counter()-t0:.1f}s, per-call {min(r[1] for r in res):.1f}-{max(r[1] for r in res):.1f}s; process threads {th0}->{max(peak)}; health active={h['active_jobs']} queued={h['queued_jobs']}")
    for b in busy: c.post(f"/api/simulations/{b}/cancel")

print("\n== 5. GPU lock head-of-line + cancel while waiting for lock ==")
with TestClient(create_app(S)) as c:
    tr = c.post("/api/simulations/run", json={**TRAIN, "device": "cuda"}).json()["simulation_id"]
    while c.get(f"/api/simulations/{tr}/status").json()["stage"] != "training_pinn": time.sleep(0.01)
    t0 = time.perf_counter(); p = c.post("/api/simulations/run", json={**P2B, "device": "cuda"}).json()["simulation_id"]
    time.sleep(1.0); st = c.get(f"/api/simulations/{p}/status").json()
    c.post(f"/api/simulations/{p}/cancel"); s, dt = terminal(c, p); s_tr, _ = terminal(c, tr)
    print(f"cuda inference behind cuda training: stage after 1s={st['stage']}; cancelled at 1s -> terminal {s['status']} after {dt:.2f}s more (training finished {s_tr['status']} exec={s_tr['execution_time_s']}s)")

print("\n== 6. shutdown with a running job ==")
c = TestClient(create_app(S)); c.__enter__()
sid = c.post("/api/simulations/run", json={**TRAIN, "device": "cpu"}).json()["simulation_id"]
while c.get(f"/api/simulations/{sid}/status").json()["status"] != "running": time.sleep(0.01)
t0 = time.perf_counter(); c.__exit__(None, None, None); print(f"lifespan shutdown blocked for {time.perf_counter()-t0:.2f}s (running job is not signalled)")

print("\n== 7. restart loses job state ==")
with TestClient(create_app(S)) as c:
    sid = c.post("/api/simulations/run", json={**P2B, "device": "cpu", "wait_for_completion": True}).json()["simulation_id"]
with TestClient(create_app(S)) as c:
    r = c.get(f"/api/simulations/{sid}/status"); print("after restart:", r.status_code, r.json().get("status"), (r.json().get("error") or {}).get("code"))

print("\n== 8. eviction of finished jobs (max_stored_jobs=3) ==")
with TestClient(create_app(replace(S, max_stored_jobs=3))) as c:
    ids = [c.post("/api/simulations/run", json={"case_id": "Case-0", "nx": 21, "nt": 21, "wait_for_completion": True}).json()["simulation_id"] for _ in range(5)]
    print("first job after 4 newer runs: results", c.get(f"/api/simulations/{ids[0]}/results").status_code, "status", c.get(f"/api/simulations/{ids[0]}/status").status_code, "| latest:", c.get(f"/api/simulations/{ids[-1]}/results").status_code)

print("\n== 9. duplicate submission ==")
with TestClient(create_app(S)) as c:
    a = c.post("/api/simulations/run", json={**P2B, "device": "cpu"}).json(); b = c.post("/api/simulations/run", json={**P2B, "device": "cpu"}).json()
    print("identical POSTs ->", a["simulation_id"] != b["simulation_id"] and "two distinct jobs" or "deduplicated")
print("\ntorch intra-op threads per job:", torch.get_num_threads(), "| logical CPUs:", psutil.cpu_count(), "| max_workers:", S.max_workers)
