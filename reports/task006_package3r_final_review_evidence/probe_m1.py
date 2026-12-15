"""M-1: monotonic compare write-back for in-memory, restarted, memory-evicted and concurrently compared jobs."""
import sys, threading
from dataclasses import replace
from pathlib import Path
from fastapi.testclient import TestClient
import thermosim.backend.services as S
from thermosim.backend import BackendSettings, create_app
from thermosim.backend.store import JobStore
R = Path(sys.argv[1]); orig = S.build_validation_assessment
mode = {"v": None}; tl = threading.local()
conc = {"on": False, "lk": threading.Lock(), "seq": ["pass", "pass", "fail", "pass", "pass", "pass"], "bar": threading.Barrier(6)}
def forced(*a, **k):
    assess, ok = orig(*a, **k)
    want = mode["v"]
    if "live_compare_rel_l2" in k and conc["on"]:
        with conc["lk"]: want = conc["seq"].pop(0)
        conc["bar"].wait(timeout=20)
    if "live_compare_rel_l2" in k and want:
        return assess.model_copy(update={"overall_status": want, "overall_label": f"probe-forced {want}"}), want in ("pass", "pass_with_limitations")
    return assess, ok
S.build_validation_assessment = forced
RUN = {"case_id": "Case-1A", "execution_mode": "pinn_pretrained", "device": "cpu", "nx": 101, "nt": 201, "wait_for_completion": True}
CMP = {"reference_solver": "analytical"}
def st(c, s): j = c.get(f"/api/simulations/{s}/status").json(); return (j["validation_status"], j["scientifically_validated"])
def meta(c, s): j = c.get(f"/api/simulations/{s}/metadata").json(); return (j["validation_assessment"]["overall_status"], j["scientifically_validated"])
def cmp(c, s, want):
    mode["v"] = want; r = c.post(f"/api/simulations/{s}/compare", json=CMP).json(); mode["v"] = None
    if "error" in r: return r["error"]
    return (r["validation_assessment"]["overall_status"], r["job_validation_status"], r["job_scientifically_validated"])
cfg = BackendSettings(runs_dir=R / "a", max_concurrent_compares=8)
with TestClient(create_app(cfg)) as c:
    a = c.post("/api/simulations/run", json=RUN).json()["simulation_id"]
    print("1 in-memory   : before", st(c, a), "| compare(fail) ->", cmp(c, a, "fail"), "| /status", st(c, a), "| /metadata", meta(c, a))
    print("              : then compare(pass) ->", cmp(c, a, "pass"), "| /status", st(c, a))
    b = c.post("/api/simulations/run", json=RUN).json()["simulation_id"]
    d = c.post("/api/simulations/run", json=RUN).json()["simulation_id"]
    u = c.post("/api/simulations/run", json=RUN).json()["simulation_id"]
with TestClient(create_app(cfg)) as c:
    print("2 restarted   : before", st(c, b), "| compare(fail) ->", cmp(c, b, "fail"), "| /status", st(c, b), "| /metadata", meta(c, b))
    print("              : then compare(pass) ->", cmp(c, b, "pass"), "| /status", st(c, b))
    print("  upgrade try : before", st(c, u), "| compare(pass) ->", cmp(c, u, "pass"), "| /status", st(c, u), "(pass_with_limitations must not become pass)")
    print("  A persisted : /status", st(c, a))
    # concurrent compares on a reloaded job: one fail, several pass, random interleave
    res = []
    def worker(w):
        r = c.post(f"/api/simulations/{d}/compare", json=CMP).json(); res.append((r["validation_assessment"]["overall_status"], r["job_validation_status"]))
    ts = [threading.Thread(target=worker, args=(w,)) for w in ["pass", "pass", "fail", "pass", "pass", "pass"]]
    conc["on"] = True; [t.start() for t in ts]; [t.join() for t in ts]; conc["on"] = False
    print("3 concurrent  : responses", res, "| final /status", st(c, d), "/metadata", meta(c, d))
with TestClient(create_app(replace(cfg, runs_dir=R / "b", max_stored_jobs=3, max_workers=1))) as c:
    e = c.post("/api/simulations/run", json=RUN).json()["simulation_id"]
    TR = {"case_id": "Case-0", "execution_mode": "pinn_train", "device": "cpu", "nx": 11, "nt": 11, "training_options": {"adam_steps": 2000}}
    for _ in range(4):
        x = c.post("/api/simulations/run", json=TR).json()["simulation_id"]; c.post(f"/api/simulations/{x}/cancel")
        while c.get(f"/api/simulations/{x}/status").json()["status"] not in ("cancelled", "failed", "completed"): pass
    print("4 mem-evicted : in memory?", e in c.app.state.manager._jobs, "| compare(fail) ->", cmp(c, e, "fail"), "| /status", st(c, e))
s = JobStore.open(R / "a")
s.update_validation(a, validation_status="pass", validation_label="x", scientifically_validated=True, metadata_json=s.get(a)["metadata_json"])
print("5 DB guard    : direct update_validation(pass) on failed row ->", s.get(a)["validation_status"]); s.close()
S.build_validation_assessment = orig
