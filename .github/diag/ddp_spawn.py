"""Repeat train_ddp_cpu (world_size=2) for N seconds and count how the workers end."""
import collections
import sys
import time
import warnings

warnings.filterwarnings("ignore")
from thermosim.parallel import train_ddp_cpu
from thermosim.physics import get_canonical_case
from thermosim.pinn import PINNConfig

if __name__ == "__main__":
    seconds = float(sys.argv[1])
    prob = get_canonical_case("Case-2B")
    cfg = PINNConfig.for_problem(prob, model_type="step_lifted", hidden_layers=(16, 16), n_interior=64, n_ic=16,
                                 n_bc_per_face=16, adam_steps=10, lbfgs_mode="never")
    seen, t0 = collections.Counter(), time.time()
    while time.time() - t0 < seconds:
        try:
            train_ddp_cpu(prob, cfg, world_size=2, threads_per_worker=1, p_core_only=True)
            seen["ok"] += 1
        except Exception as e:
            seen[str(e)[:120]] += 1
    print("RESULT", dict(seen), flush=True)
