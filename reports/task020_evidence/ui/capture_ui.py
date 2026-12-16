"""Capture real THERMOSIM UI screenshots: real uvicorn + isolated vite build + Edge. Usage: capture_ui.py <out_dir> [label]"""
import json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, r"F:/wce 2027 thermosim AI")
from tests._e2e_support import ManagedProcess, REPO_ROOT, FRONTEND_DIR, build_frontend_isolated, free_port, wait_http_ok
from playwright.sync_api import sync_playwright

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
dist = OUT / "_dist"
build_frontend_isolated(dist, OUT / "_vite_build.log")
api, fe = free_port(), free_port()
env_be = os.environ.copy(); env_be.update(PYTHONPATH=str(REPO_ROOT / "src"), THERMOSIM_RUNS_DIR=str(OUT / "_runs"),
                                         THERMOSIM_CORS_ORIGINS=f"http://127.0.0.1:{fe}", PYTHONUNBUFFERED="1")
be = ManagedProcess("be", [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api)],
                    REPO_ROOT, env_be, OUT / "_be.log", creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
wait_http_ok(f"http://127.0.0.1:{api}/api/health", be, timeout=90)
env_fe = os.environ.copy(); env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api}"
fep = ManagedProcess("fe", ["node", str(FRONTEND_DIR / "node_modules" / "vite" / "bin" / "vite.js"), "preview", "--outDir", str(dist),
                            "--host", "127.0.0.1", "--port", str(fe), "--strictPort"], FRONTEND_DIR, env_fe, OUT / "_fe.log")
wait_http_ok(f"http://127.0.0.1:{fe}", fep, timeout=30)
URL = f"http://127.0.0.1:{fe}"
VIEWPORTS = {"1920x1080": (1920, 1080), "1440x900": (1440, 900), "1366x768": (1366, 768), "1024x768": (1024, 768), "768x1024": (768, 1024), "390x844": (390, 844), "360x800": (360, 800)}
report = {}
AXE = (FRONTEND_DIR / "node_modules" / "axe-core" / "axe.min.js").read_text(encoding="utf-8")
axe_report = {}

def shot(page, name):
    p = OUT / f"{name}.png"; page.screenshot(path=str(p), full_page=True)
    ov = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
    report[name] = ov
    page.evaluate(AXE)
    res = page.evaluate("""async () => { const r = await axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa']}});
        return r.violations.map(v => ({id: v.id, impact: v.impact, n: v.nodes.length, sample: v.nodes.slice(0,3).map(n => n.target.join(' ') + ' :: ' + (n.failureSummary||'').slice(0,160))})); }""")
    axe_report[name] = res
    titles = page.evaluate("() => Array.from(document.querySelectorAll('.g-xtitle, .g-ytitle, .cbtitle, .colorbar .cbtitle, .g-gtitle')).map(e => e.textContent)")
    if titles: report[name]["plot_titles"] = titles
    report[name]["header_h"] = page.evaluate("() => document.querySelector('header')?.getBoundingClientRect().height")
    return p

def nav(page, label):
    btn = page.get_by_role("button", name=label, exact=False).first
    if btn.count(): btn.click(); page.wait_for_timeout(600)

try:
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True, channel="msedge")
        for theme in ("dark", "light"):
            ctx = br.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            ctx.add_init_script(f"localStorage.setItem('thermosim-theme', '{theme}')")
            page = ctx.new_page()
            page.goto(URL, wait_until="networkidle"); page.wait_for_timeout(800)
            shot(page, f"{theme}_overview_1440")
            nav(page, "Simulation Workspace"); shot(page, f"{theme}_workspace_1440")
            # Run canonical Case-2A pretrained and open results
            try:
                page.locator("select").first.select_option("Case-2A")
            except Exception as e:
                print("select failed", e)
            page.wait_for_timeout(800); shot(page, f"{theme}_workspace_case2a_1440")
            run = page.get_by_role("button", name="Run Simulation")
            if run.count() and run.is_enabled():
                run.click(); page.wait_for_timeout(700); shot(page, f"{theme}_running_1440")
                page.wait_for_timeout(15000)
            shot(page, f"{theme}_results_1440")
            for key, label in (("charts", "Scientific Charts"), ("compare", "PINN vs Reference"), ("provenance", "Metadata & Export")):
                b = page.get_by_role("tab", name=label)
                if b.count():
                    b.first.click(); page.wait_for_timeout(1500)
                    if key == "compare":
                        rb = page.get_by_role("button", name="Run Reference Comparison")
                        if rb.count() and rb.first.is_enabled(): rb.first.click(); page.wait_for_timeout(8000)
                    shot(page, f"{theme}_results_{key}_1440")
            nav(page, "Benchmarks"); page.wait_for_timeout(1500); shot(page, f"{theme}_benchmarks_1440")
            nav(page, "Overview"); page.wait_for_timeout(800)
            for vp, (w, h) in VIEWPORTS.items():
                page.set_viewport_size({"width": w, "height": h}); page.wait_for_timeout(500)
                shot(page, f"{theme}_overview_{vp}")
            page.set_viewport_size({"width": 390, "height": 844}); nav(page, "Simulation Workspace"); shot(page, f"{theme}_workspace_390x844")
            ctx.close()
        br.close()
finally:
    (OUT / "_overflow.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "_axe.json").write_text(json.dumps(axe_report, indent=1, ensure_ascii=False), encoding="utf-8")
    for proc in (fep, be):
        try: proc.stop(timeout=5)
        except Exception as e: print("stop err", e)
print("overflow:", json.dumps({k: v["sw"] for k, v in report.items() if v["sw"] > v["cw"]}))
print("axe violations:", json.dumps({k: [(x["id"], x["impact"], x["n"]) for x in v] for k, v in axe_report.items() if v}, indent=1))
print("shots:", len(report))
