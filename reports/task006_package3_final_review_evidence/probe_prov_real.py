"""Real data (no monkeypatch): does /compare ever change the stored job validation in memory? If so, reload divergence is reachable."""
from fastapi.testclient import TestClient
from thermosim.backend import BackendSettings, create_app
combos = []
for case in ("Case-0", "Case-1A", "Case-1B", "Case-1C"):
    for mode in ("pinn_pretrained", "reference"):
        for (nx, nt) in ((11, 11), (101, 201), (201, 401)):
            for solver in ("analytical", "crank_nicolson", "auto"):
                combos.append(({"case_id": case, "execution_mode": mode, "device": "cpu", "nx": nx, "nt": nt, "wait_for_completion": True}, solver))
for case in ("Case-2A", "Case-2B"):
    for mode in ("pinn_pretrained", "reference"):
        for (n, nt) in ((21, 21), (101, 101), (101, 201), (101, 401)):
            for solver in ("crank_nicolson", "auto", "analytical"):
                combos.append(({"case_id": case, "execution_mode": mode, "device": "cpu", "nx": n, "ny": n, "nt": nt, "wait_for_completion": True}, solver))
changed = 0; n = 0
with TestClient(create_app(BackendSettings(max_stored_jobs=64))) as c:
    for body, solver in combos:
        r = c.post("/api/simulations/run", json=body)
        if r.status_code != 202 or r.json()["status"] != "completed": continue
        sid = r.json()["simulation_id"]; before = c.get(f"/api/simulations/{sid}/status").json()["validation_status"]
        cr = c.post(f"/api/simulations/{sid}/compare", json={"reference_solver": solver})
        if cr.status_code != 200: continue
        n += 1; after = c.get(f"/api/simulations/{sid}/status").json()["validation_status"]
        if after != before:
            changed += 1; print(f"CHANGED {body['case_id']} {body['execution_mode']} nx={body['nx']} nt={body['nt']} {solver}: {before} -> {after} (compare says {cr.json()['validation_assessment']['overall_status']})")
print(f"{n} real compares; {changed} changed the job's stored validation in memory")
