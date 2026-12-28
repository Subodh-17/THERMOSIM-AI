"""Start many real _ddp_cpu_worker pairs from one preloaded process; every child ends with a full interpreter shutdown."""
import collections
import multiprocessing as mp
import os
import signal
import sys
import tempfile
import time
import warnings
from dataclasses import asdict

warnings.filterwarnings("ignore")
import torch
import torch._dynamo
import torch.distributed.fsdp
import torch.nn.parallel
from thermosim.parallel import training as tr
from thermosim.physics import get_canonical_case
from thermosim.pinn import PINNConfig, resolve_step_lift_params

seconds, pairs = float(sys.argv[1]), int(sys.argv[2])
prob = get_canonical_case("Case-2B")
cfg = PINNConfig.for_problem(prob, model_type="step_lifted", hidden_layers=(16, 16), n_interior=64, n_ic=16,
                             n_bc_per_face=16, adam_steps=10, lbfgs_mode="never")
cfg = tr._adam_cfg_for_benchmark(prob, cfg)
sc = prob.compute_scaling()
batch = tr.sample_collocation_batch(prob, cfg.n_interior, cfg.n_ic, cfg.n_bc_per_face, seed=cfg.seed, scaling=sc,
                                    t_power=cfg.t_sample_power).to(torch.device("cpu"), torch.float32)
sp = asdict(resolve_step_lift_params(prob))
seen, live, t0, n = collections.Counter(), {}, time.time(), 0
td = tempfile.mkdtemp(prefix="ddpfast_")
os.environ["PYTHONFAULTHANDLER"] = "1"
while time.time() - t0 < seconds or live:
    while len(live) < 2 * pairs and time.time() - t0 < seconds:
        n += 1
        for r in range(2):
            pid = os.fork()
            if pid == 0:
                signal.alarm(60)
                q = mp.get_context("fork").Queue()
                q.cancel_join_thread()
                tr._ddp_cpu_worker(r, 2, f"{td}/init{n}", prob.dimension, sc.Fo_max, cfg, batch, 1, None, q, sp)
                sys.exit(0)
            live[pid] = n
    pid, st = os.wait()
    live.pop(pid)
    seen[os.waitstatus_to_exitcode(st)] += 1
print("RESULT processes by exit code", dict(seen), flush=True)
