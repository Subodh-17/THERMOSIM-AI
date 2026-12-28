"""Repeat the real train_ddp_cpu (world_size=2, spawn) for N seconds and count how the workers end."""
import atexit
import collections
import os
import sys
import time
import warnings

warnings.filterwarnings("ignore")
import torch.distributed as dist
from thermosim.parallel import train_ddp_cpu
from thermosim.physics import get_canonical_case
from thermosim.pinn import PINNConfig


def snap(where):
    names = collections.Counter(open(f"/proc/self/task/{t}/comm").read().strip() for t in os.listdir("/proc/self/task"))
    print(f"SNAP {where}: gloo work threads = {names['pt_gloo_runloop']}, all = {sum(names.values())}", file=sys.stderr, flush=True)


if __name__ != "__main__":  # runs in every spawned worker
    if os.environ.get("SWITCH"):
        sys.setswitchinterval(float(os.environ["SWITCH"]))  # Python gives its lock away less often: the race becomes likelier
    if os.environ.get("SNAP"):
        _destroy = dist.destroy_process_group

        def destroy(*a):
            _destroy(*a)
            snap("after destroy_process_group")

        dist.destroy_process_group = destroy
        atexit.register(snap, "when Python starts to shut down")

if __name__ == "__main__":
    prob = get_canonical_case("Case-2B")
    cfg = PINNConfig.for_problem(prob, model_type="step_lifted", hidden_layers=(16, 16), n_interior=64, n_ic=16,
                                 n_bc_per_face=16, adam_steps=10, lbfgs_mode="never")
    seen, t0 = collections.Counter(), time.time()
    while time.time() - t0 < float(sys.argv[1]):
        try:
            train_ddp_cpu(prob, cfg, world_size=2, threads_per_worker=1, p_core_only=True)
            seen["ok"] += 1
        except Exception as e:
            seen[str(e)[:120]] += 1
    print("RESULT", dict(seen), flush=True)
