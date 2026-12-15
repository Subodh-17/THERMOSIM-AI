"""Package 1 verification: E2E normal / failure / hard-interrupt cleanup, leak scan, bystander check."""
import json, os, subprocess, sys, time, hashlib
from pathlib import Path
import psutil

REPO = Path(r"F:\wce 2027 thermosim AI")
PY = str(REPO / ".venv" / "Scripts" / "python.exe")
E2E = "tests/test_frontend_e2e.py"
ART = REPO / "test-artifacts" / "e2e"
MARKERS = ("test-artifacts", "thermosim.backend.app")
me = psutil.Process()
SELF = {me.pid, *(p.pid for p in me.parents())}


def ours(p):
    try:
        cl = " ".join(p.cmdline())
    except (psutil.Error, OSError):
        return False
    return p.pid not in SELF and "p1_verify" not in cl and any(m in cl for m in MARKERS)


def leak_scan():
    time.sleep(2.0)
    return [(p.pid, p.name(), " ".join(p.cmdline())[:140]) for p in psutil.process_iter() if ours(p)]


def bystanders():
    out = {}
    for p in psutil.process_iter(["name", "create_time"]):
        n = (p.info["name"] or "").lower()
        if n in ("node.exe", "python.exe", "msedge.exe") and p.pid not in SELF:
            out[p.pid] = (n, p.info["create_time"])
    return out


def bystanders_alive(before):
    dead = []
    for pid, (n, ct) in before.items():
        try:
            if psutil.Process(pid).create_time() != ct:
                dead.append((pid, n))
        except psutil.NoSuchProcess:
            dead.append((pid, n))
    return dead


def hist_ok():
    m = json.loads((REPO / "tests/fixtures/historical_evidence_sha256.json").read_text("utf-8"))["sha256"]
    return [f for f, h in m.items() if hashlib.sha256((REPO / f).read_bytes()).hexdigest() != h]


def newest_run():
    runs = sorted(p for p in ART.iterdir() if p.is_dir()) if ART.exists() else []
    return runs[-1] if runs else None


def run_pytest(env_extra=None, log=None):
    env = os.environ.copy(); env.update(env_extra or {})
    t0 = time.perf_counter()
    r = subprocess.run([PY, "-m", "pytest", E2E, "-q", "-p", "no:cacheprovider", "-s"], cwd=REPO, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    Path(log).write_text(r.stdout + r.stderr, encoding="utf-8")
    tail = [l for l in r.stdout.splitlines() if "passed" in l or "failed" in l or "[E2E]" in l]
    return r.returncode, round(time.perf_counter() - t0, 1), tail


def manifest(run):
    f = run / "run_manifest.json" if run else None
    return json.loads(f.read_text("utf-8")) if f and f.exists() else None


out_dir = Path(__file__).parent / "p1_logs"; out_dir.mkdir(exist_ok=True)
scenario = sys.argv[1]
before = bystanders()
pre_leaks = leak_scan()
res = {"scenario": scenario, "pre_existing_matching": pre_leaks, "bystanders_tracked": len(before)}

if scenario.startswith("normal"):
    rc, dt, tail = run_pytest(log=out_dir / f"{scenario}.log")
    run = newest_run(); m = manifest(run)
    res.update(rc=rc, seconds=dt, tail=tail, run_dir=str(run), outcome=m and m["outcome"],
               processes=m and [(p["name"], p["pid"], p.get("descendant_pids"), p["returncode"], p["leaked_pids"], p["job_object"]) for p in m["processes"]],
               screenshots=run and sorted(x.name for x in (run / "screenshots").iterdir()),
               dist_removed=run and not (run / "dist").exists())
elif scenario == "failure":
    rc, dt, tail = run_pytest({"THERMOSIM_E2E_BROWSER_CHANNEL": "no-such-browser-channel"}, out_dir / "failure.log")
    run = newest_run(); m = manifest(run)
    res.update(rc=rc, seconds=dt, tail=tail, run_dir=str(run), outcome=m and m["outcome"],
               processes=m and [(p["name"], p["pid"], p["returncode"], p["leaked_pids"]) for p in m["processes"]])
elif scenario == "interrupt":
    prev = newest_run()
    logf = open(out_dir / "interrupt.log", "w", encoding="utf-8")
    pt = subprocess.Popen([PY, "-m", "pytest", E2E, "-q", "-p", "no:cacheprovider", "-s"], cwd=REPO, stdout=logf, stderr=subprocess.STDOUT)
    deadline = time.monotonic() + 240; servers = []
    while time.monotonic() < deadline:
        run = newest_run()
        if run and run != prev and (run / "logs" / "vite_preview.log").exists():
            servers = [p for p in psutil.process_iter() if ours(p) and "preview" in " ".join(p.cmdline())]
            srv_be = [p for p in psutil.process_iter() if ours(p) and "uvicorn" in " ".join(p.cmdline())]
            if servers and srv_be and any(c.status == "LISTEN" for c in servers[0].net_connections()):
                servers += srv_be
                break
        time.sleep(0.5)
    time.sleep(3)  # let the browser start driving pages
    live = [(p.pid, p.name(), " ".join(p.cmdline())[:100]) for p in psutil.process_iter() if ours(p)]
    pytest_tree = [pt.pid] + [c.pid for c in psutil.Process(pt.pid).children(recursive=True)]
    psutil.Process(pt.pid).kill()  # TerminateProcess on pytest's launcher: no finally/atexit runs in pytest
    pt.wait(30); logf.close()
    res.update(run_dir=str(newest_run()), servers_live_before_kill=live, pytest_tree_at_kill=pytest_tree,
               manifest_written=manifest(newest_run()) is not None)

res["leaks_after"] = leak_scan()
res["bystanders_killed"] = bystanders_alive(before)
res["historical_changed"] = hist_ok()
print(json.dumps(res, indent=2, default=str))
