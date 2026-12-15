"""Six canonical cases x {pinn_pretrained, reference} + compare: provenance and validation fingerprint (run on base and on 3R)."""
import hashlib, json, sys, warnings
warnings.filterwarnings("ignore")
from pathlib import Path
from fastapi.testclient import TestClient
from thermosim.backend import BackendSettings, create_app
import thermosim.backend as B
kw = {"outputs_dir": Path(r"F:/wce 2027 thermosim AI/experiments/pinn/outputs")}
if "runs_dir" in BackendSettings.__dataclass_fields__: kw["runs_dir"] = None
out = {}
with TestClient(create_app(BackendSettings(**kw))) as c:
    for cid in ["Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A", "Case-2B"]:
        for mode in ("pinn_pretrained", "reference"):
            body = {"case_id": cid, "execution_mode": mode, "wait_for_completion": True}
            r = c.post("/api/simulations/run", json=body)
            j = r.json()
            if r.status_code >= 400: out[f"{cid}/{mode}"] = j.get("error", {}).get("code"); continue
            sid = j["simulation_id"]
            res = c.get(f"/api/simulations/{sid}/results").json()
            T = json.dumps(res.get("temperature_field"), sort_keys=True)
            meta = c.get(f"/api/simulations/{sid}/metadata").json()
            cmpj = c.post(f"/api/simulations/{sid}/compare", json={}).json()
            va = cmpj.get("validation_assessment") or {}
            out[f"{cid}/{mode}"] = {
                "status": j["status"], "val": j.get("validation_status"), "sci": j.get("scientifically_validated"),
                "field_sha": hashlib.sha256(T.encode()).hexdigest()[:16],
                "ckpt": json.dumps(meta.get("checkpoint_identity"), sort_keys=True)[:90], "meta_val": (meta.get("validation_assessment") or {}).get("overall_status"), "ref_kind": meta.get("reference_quality_kind"),
                "cmp_metrics": json.dumps(cmpj.get("metrics"), sort_keys=True)[:160] if "metrics" in cmpj else cmpj.get("error"),
                "cmp_val": va.get("overall_status"), "job_val_after_cmp": cmpj.get("job_validation_status")}
for k, v in out.items(): print(k, json.dumps(v, sort_keys=True))
