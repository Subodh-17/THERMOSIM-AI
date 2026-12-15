"""Validation write-back on /compare: in-memory job vs the same job reloaded from the store (restart and memory eviction)."""
import sys
from dataclasses import replace
from pathlib import Path
from fastapi.testclient import TestClient
import thermosim.backend.services as S
from thermosim.backend import BackendSettings, create_app
R = Path(sys.argv[1])
orig = S.build_validation_assessment
def forced_fail(*a, **k):   # simulate a compare that reveals failure against an authoritative reference
    assess, ok = orig(*a, **k)
    if "live_compare_rel_l2" in k:
        return assess.model_copy(update={"overall_status": "fail", "overall_label": "Not Validated (probe-forced compare failure)"}), False
    return assess, ok
RUN = {"case_id": "Case-1A", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "nt": 201, "wait_for_completion": True}
CMP = {"reference_solver": "analytical"}
def status(c, sid): s = c.get(f"/api/simulations/{sid}/status").json(); return s["validation_status"], s["scientifically_validated"]
S.build_validation_assessment = forced_fail
try:
    st = BackendSettings(runs_dir=R / "a")
    with TestClient(create_app(st)) as c:
        a = c.post("/api/simulations/run", json=RUN).json()["simulation_id"]
        print("A before compare:", status(c, a))
        r = c.post(f"/api/simulations/{a}/compare", json=CMP).json()
        print("A in-memory compare: compare.validation_assessment.overall_status=", r["validation_assessment"]["overall_status"], "job_validation_status=", r["job_validation_status"], "| /status ->", status(c, a))
        b = c.post("/api/simulations/run", json=RUN).json()["simulation_id"]
    with TestClient(create_app(st)) as c:
        r = c.post(f"/api/simulations/{b}/compare", json=CMP).json()
        print("B after restart compare: compare.validation_assessment.overall_status=", r["validation_assessment"]["overall_status"], "job_validation_status=", r["job_validation_status"], "| /status ->", status(c, b))
        print("A after restart /status ->", status(c, a))
    # Memory eviction without any restart: max_stored_jobs=3, results kept in store for 3 completed jobs
    with TestClient(create_app(replace(st, runs_dir=R / "b", max_stored_jobs=3))) as c:
        e = c.post("/api/simulations/run", json=RUN).json()["simulation_id"]
        for _ in range(2): c.post("/api/simulations/run", json={"case_id": "Case-0", "nx": 11, "nt": 11, "execution_mode": "reference", "reference_solver": "crank_nicolson", "wait_for_completion": True, "device": "cpu"})
        c.post("/api/simulations/cancel", json={})
        f = c.post("/api/simulations/run", json={**RUN, "wait_for_completion": False}).json()["simulation_id"]; c.post(f"/api/simulations/{f}/cancel")
        in_mem = e in c.app.state.manager._jobs
        r = c.post(f"/api/simulations/{e}/compare", json=CMP)
        print(f"E evicted from memory={not in_mem} (no restart): compare HTTP {r.status_code}", (r.json().get("job_validation_status") if r.status_code == 200 else r.json()), "| /status ->", status(c, e))
finally:
    S.build_validation_assessment = orig
