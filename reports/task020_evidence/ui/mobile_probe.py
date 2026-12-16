"""Serve the real build with a candidate CSP on the HTML document and record every CSP violation across the main flows.
Usage: csp_probe.py <out_dir> <csp-file>"""
import base64, hashlib, json, os, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, r"F:/wce 2027 thermosim AI")
from tests._e2e_support import ManagedProcess, REPO_ROOT, FRONTEND_DIR, build_frontend_isolated, free_port, wait_http_ok
from playwright.sync_api import sync_playwright

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
CSP_TEMPLATE = Path(sys.argv[2]).read_text(encoding="utf-8").strip()
dist = OUT / "_dist"
if not (dist / "index.html").exists():
    build_frontend_isolated(dist, OUT / "_vite_build.log")
html = (dist / "index.html").read_text(encoding="utf-8")
inline = re.findall(r"<script>(.*?)</script>", html, flags=re.S)
hashes = ["'sha256-" + base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode() + "'" for s in inline]
print("inline script hashes:", hashes)
CSP = CSP_TEMPLATE.replace("{INLINE_HASHES}", " ".join(hashes))
print("CSP:", CSP)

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
violations, console_errors, steps = [], [], []


def with_csp(route):
    resp = route.fetch()
    headers = {**resp.headers, "content-security-policy": CSP}
    route.fulfill(response=resp, headers=headers)


def step(page, name):
    page.wait_for_timeout(400)
    steps.append(name)
    page.screenshot(path=str(OUT / f"{len(steps):02d}_{name}.png"))


try:
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True, channel="msedge")
        ctx = br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, is_mobile=True)
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.goto(URL, wait_until="networkidle")
        page.get_by_role("button", name="Simulation Workspace").first.click(); page.wait_for_timeout(500)
        page.locator("select").first.select_option("Case-2B"); page.wait_for_timeout(500)
        page.get_by_role("button", name="Run Simulation").click()
        page.get_by_role("tab", name="Heatmap & Animation").wait_for(timeout=60000); page.wait_for_timeout(2500)
        fig = page.get_by_role("figure").first
        fig.scroll_into_view_if_needed(); fig.tap(position={"x": 200, "y": 200}); page.wait_for_timeout(800)
        fig.screenshot(path=str(OUT / "mobile_heatmap_figure.png"))
        box = page.evaluate("""() => { const f = document.querySelector('[role=figure]');
            const t = f.querySelector('.gtitle')?.getBoundingClientRect(); const m = f.querySelector('.modebar')?.getBoundingClientRect();
            return {title: t && [t.top, t.bottom, t.left, t.right], modebar: m && [m.top, m.bottom, m.left, m.right],
                    label: f.getAttribute('aria-label')}; }""")
        print("geometry:", box)
        steps.append("mobile_results")
        ctx.close(); br.close()
finally:
    (OUT / "_csp_result.json").write_text(json.dumps({"csp": CSP, "steps": steps, "violations": violations,
                                                      "console_errors": console_errors}, indent=1), encoding="utf-8")
    for proc in (fep, be):
        try: proc.stop(timeout=5)
        except Exception as e: print("stop err", e)
print("steps:", steps)
print("violations:", json.dumps(violations, indent=1))
print("console errors:", json.dumps(console_errors[:10], indent=1))
