"""M-3 real browser + real backend: truthful UI through graceful restart, long outage/crash, transient network loss and a genuine failure."""
import json, os, subprocess, sys, threading, time
from pathlib import Path
sys.path.insert(0, r"F:/wce 2027 thermosim AI")
from tests._e2e_support import ManagedProcess, REPO_ROOT, FRONTEND_DIR, build_frontend_isolated, free_port, wait_http_ok, wait_port_free
from playwright.sync_api import sync_playwright
W = Path(sys.argv[1]); W.mkdir(parents=True, exist_ok=True)
dist = W / "dist"
if not (dist / "index.html").exists(): build_frontend_isolated(dist, W / "vite_build.log")
api, fe = free_port(), free_port()
env_be = os.environ.copy(); env_be.update(PYTHONPATH=str(REPO_ROOT / "src"), THERMOSIM_RUNS_DIR=str(W / "runs"), THERMOSIM_JOB_TIMEOUT_S="25",
                                         THERMOSIM_CORS_ORIGINS=f"http://127.0.0.1:{fe}", PYTHONUNBUFFERED="1")
n = [0]
def start_be():
    n[0] += 1
    be = ManagedProcess(f"be{n[0]}", [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api)],
                        REPO_ROOT, env_be, W / f"be{n[0]}.log", creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    wait_http_ok(f"http://127.0.0.1:{api}/api/health", be, timeout=60); return be
be = start_be()
env_fe = os.environ.copy(); env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api}"
fep = ManagedProcess("fe", ["node", str(FRONTEND_DIR / "node_modules" / "vite" / "bin" / "vite.js"), "preview", "--outDir", str(dist), "--host", "127.0.0.1", "--port", str(fe), "--strictPort"],
                     FRONTEND_DIR, env_fe, W / "fe.log")
wait_http_ok(f"http://127.0.0.1:{fe}", fep, timeout=30)
TRAIN = lambda steps, nint: {"case_id": "Case-0", "execution_mode": "pinn_train", "device": "cpu", "nx": 101, "nt": 201,
                             "training_options": {"adam_steps": steps, "n_interior": nint, "hidden_layers": [64, 64, 64, 64]}}
payload = {"body": None}
def ui(page):
    def t(sel):
        loc = page.locator(sel)
        return " | ".join(x.strip() for x in loc.all_inner_texts()) if loc.count() else ""
    run_btn = page.get_by_role("button", name="Run Simulation")
    return {"red_terminal": t('[data-testid="workspace-terminal-status"]'), "polling_chip": t('[data-testid="workspace-polling-status"]'),
            "banner": t('[data-testid="polling-status-banner"]')[:110], "run_enabled": run_btn.count() > 0 and run_btn.is_enabled(),
            "check_btn": page.get_by_role("button", name="Check status").count(),
            "results_tab_active": page.get_by_role("button", name="Results").first.get_attribute("aria-current") if page.get_by_role("button", name="Results").count() else None}
def timeline(page, secs, label, until=None):
    t0 = time.perf_counter(); last = None; out = []
    while time.perf_counter() - t0 < secs:
        s = ui(page); key = json.dumps(s)
        if key != last: out.append((round(time.perf_counter() - t0, 1), s)); last = key
        if until and until(s): break
        page.wait_for_timeout(250)
    print(f"--- {label}"); [print(f"  t+{ts:5.1f}s {s}") for ts, s in out]; return out
with sync_playwright() as p:
    br = p.chromium.launch(headless=True, channel="msedge"); page = br.new_page(viewport={"width": 1440, "height": 900})
    page.goto(f"http://127.0.0.1:{fe}", wait_until="networkidle")
    page.locator("article", has=page.get_by_role("heading", name="Case-0", exact=True)).get_by_role("button", name="Configure").click()
    page.get_by_text("Case-0:").wait_for(timeout=5000)
    def rewrite(route):
        route.continue_(post_data=json.dumps(payload["body"]), headers={**route.request.headers, "content-type": "application/json"})
    page.route("**/api/simulations/run", rewrite)
    def run(body):
        payload["body"] = body; page.get_by_role("button", name="Run Simulation").click()
        page.locator('text=/Running \\(/').first.wait_for(timeout=15000)
    # C. transient network loss: status requests aborted for 6 s; job finishes during the outage
    block = {"on": True, "n": 0}
    def h(r):
        if block["on"]: block["n"] += 1; r.abort()
        else: r.continue_()
    page.route("**/api/simulations/*/status", h)
    run(TRAIN(400, 1024)); t0 = time.perf_counter()
    threading.Timer(6, lambda: block.update(on=False)).start()
    seen = []; last = None
    while time.perf_counter() - t0 < 30:
        s = ui(s_page := page); s["buttons"] = [b for b in page.get_by_role("button").all_inner_texts() if b.strip()][:14]
        k = json.dumps(s)
        if k != last: seen.append((round(time.perf_counter() - t0, 1), s)); last = k
        page.wait_for_timeout(250)
    print("aborted status requests:", block["n"])
    for ts, s in seen: print(f"  t+{ts:5.1f}s {s}")
    page.screenshot(path=str(W / "c_end.png"))
    br.close()
for proc in (be, fep):
    try: proc.stop(timeout=5)
    except Exception as e: print("stop err", e)
