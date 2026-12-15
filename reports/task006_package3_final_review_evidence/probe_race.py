"""Lifecycle invariants under random cancel timing + concurrent pollers, with persistence on; then store edge cases."""
import hashlib, json, random, sqlite3, sys, threading, time
from pathlib import Path
from fastapi.testclient import TestClient
from thermosim.backend import BackendSettings, create_app
from thermosim.backend.store import JobStore
R = Path(sys.argv[1]); random.seed(7)
st = BackendSettings(runs_dir=R / "race", max_workers=2, max_queued_jobs=16, max_stored_jobs=40)
bodies = [{"case_id": "Case-1A", "execution_mode": "pinn_pretrained", "device": d, "nx": 101, "nt": 201} for d in ("cpu", "cuda")] + \
         [{"case_id": "Case-2B", "execution_mode": "reference", "nx": 51, "ny": 51, "nt": 51}, {"case_id": "Case-0", "execution_mode": "reference", "nx": 51, "nt": 51}]
ids = []; stop = threading.Event(); errs = []
with TestClient(create_app(st)) as c:
    def poller():
        while not stop.is_set():
            for s in list(ids)[-8:]:
                r = c.get(f"/api/simulations/{s}/status")
                if r.status_code != 200: errs.append(r.status_code)
    ps = [threading.Thread(target=poller) for _ in range(4)]; [p.start() for p in ps]
    for i in range(120):
        r = c.post("/api/simulations/run", json=random.choice(bodies))
        if r.status_code == 429: time.sleep(0.2); continue
        sid = r.json()["simulation_id"]; ids.append(sid)
        if random.random() < 0.6:
            time.sleep(random.uniform(0, 0.6)); c.post(f"/api/simulations/{sid}/cancel")
    for s in ids:
        while c.get(f"/api/simulations/{s}/status").json()["status"] in ("queued", "running"): time.sleep(0.05)
    stop.set(); [p.join() for p in ps]
    m = c.app.state.manager
    mem = {s: m._jobs[s].status for s in ids if s in m._jobs}
con = sqlite3.connect(R / "race" / "index.db"); con.row_factory = sqlite3.Row
rows = {r["simulation_id"]: dict(r) for r in con.execute("select * from jobs")}
bad = []
for s in ids:
    row = rows.get(s)
    if row is None: bad.append((s, "row missing")); continue
    if s in mem and mem[s] != row["status"]: bad.append((s, f"mem {mem[s]} != db {row['status']}"))
    f = R / "race" / "results" / f"{s}.npz"
    if row["status"] == "completed" and not row["results_expired"]:
        if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != row["result_sha256"]: bad.append((s, "completed without valid file"))
    elif f.exists(): bad.append((s, f"file present for {row['status']}/expired={row['results_expired']}"))
from collections import Counter
print("jobs:", len(ids), "statuses:", dict(Counter(r["status"] for r in rows.values())), "| poll non-200:", len(errs), "| invariant violations:", bad[:5], len(bad))
stray = [p.name for p in (R / "race" / "results").iterdir() if p.stem.split(".")[0] not in rows or p.suffix == ".tmp"]
print("stray files in results/:", stray)
# --- store edge cases ---
s1 = JobStore.open(R / "lk")
try: JobStore.open(R / "lk"); print("second open in same process: ALLOWED (bad)")
except RuntimeError as e: print("second open in same process: refused ->", str(e)[:60])
s1.close(); s2 = JobStore.open(R / "lk"); s2.close(); print("reopen after close: ok")
(R / "junk").mkdir(exist_ok=True); (R / "junk" / "index.db").write_bytes(b"not a sqlite db" * 100)
try: JobStore.open(R / "junk"); print("garbage index.db: opened (bad)")
except Exception as e: print("garbage index.db: startup fails ->", type(e).__name__, str(e)[:60])
try: JobStore.open(R / "junk"); print("  lock released after failed open? reopen attempt -> opened")
except RuntimeError as e: print("  lock leaked after failed open:", str(e)[:60])
except Exception as e: print("  lock released after failed open (same db error again):", type(e).__name__)
