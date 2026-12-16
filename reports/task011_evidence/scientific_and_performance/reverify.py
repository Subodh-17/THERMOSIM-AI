"""TASK 011 Phase E: read-only re-evaluation of canonical checkpoints vs recorded metrics.json (no writes to experiments/)."""
import hashlib, json, sys, time
from pathlib import Path
sys.path.insert(0, r"F:/wce 2027 thermosim AI")
import numpy as np, torch
from thermosim.physics import get_canonical_case
from thermosim.pinn import PINNConfig, audit_pinn_energy_convergence, evaluate_pinn_against_reference, load_pinn_checkpoint
from thermosim.pinn.config import resolve_device

OUT = Path(r"F:/wce 2027 thermosim AI/experiments/pinn/outputs")
GATES = {"Case-0": (0.01, 0.01), "Case-1A": (0.02, 0.01), "Case-1B": (0.02, 0.005), "Case-2A": (0.02, 0.01), "Case-2B": (0.03, 0.015)}
rows = []
for case_id, (g_l2, g_e) in GATES.items():
    d = OUT / case_id
    t0 = time.perf_counter()
    sha = hashlib.sha256((d / "model.pt").read_bytes()).hexdigest()
    rec_sha = json.loads((d / "eval_manifest.json").read_text())["checkpoint_sha256"]
    m = json.loads((d / "metrics.json").read_text())
    man = json.loads((d / "manifest.json").read_text())
    prob = get_canonical_case(case_id)
    cfg_raw = PINNConfig(**man["pinn_config"])
    model, cfg, _ = load_pinn_checkpoint(d, problem=prob, device=resolve_device(cfg_raw.device))
    ev = evaluate_pinn_against_reference(model, prob, config=cfg, nt=101)
    conv = audit_pinn_energy_convergence(model, prob, nt_levels=(201, 401))
    l2 = float(ev.error_metrics.relative_l2_delta_t)
    rows.append({
        "case": case_id, "sha_match": sha == rec_sha, "sha256_prefix": sha[:12],
        "rel_l2_fresh": l2, "rel_l2_recorded": m["relative_l2_delta_t"], "rel_l2_abs_diff": abs(l2 - m["relative_l2_delta_t"]),
        "rmse_fresh": float(ev.error_metrics.rmse), "rmse_recorded": m["rmse"],
        "eps_e_gated_fresh": float(conv["gated_value"]), "eps_e_gated_recorded": (m["energy_convergence"] or {}).get("gated_value"),
        "converged": bool(conv["converged"]), "heldout_pde": float(ev.heldout_residuals["pde"]),
        "gate_rel_l2": g_l2, "gate_eps_e": g_e,
        "pass": bool(sha == rec_sha and l2 <= g_l2 and conv["converged"] and conv["gated_value"] <= g_e and ev.heldout_residuals["pde"] < 0.01),
        "seconds": round(time.perf_counter() - t0, 2),
    })
    print(json.dumps(rows[-1]), flush=True)
env = {"torch": torch.__version__, "cuda": torch.version.cuda, "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
       "allow_tf32": torch.backends.cuda.matmul.allow_tf32, "numpy": np.__version__}
Path(sys.argv[1]).write_text(json.dumps({"env": env, "rows": rows}, indent=1))
print("ALL PASS" if all(r["pass"] for r in rows) else "FAILURES")
