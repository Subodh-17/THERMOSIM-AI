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
        ctx = br.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_init_script("""document.addEventListener('securitypolicyviolation', e => {
            (window.__csp = window.__csp || []).push({dir: e.violatedDirective, uri: e.blockedURI, sample: e.sample, src: e.sourceFile, line: e.lineNumber});
        });""")
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.route(re.compile(r"^http://127\.0\.0\.1:\d+/(\?.*)?$"), with_csp)
        page.goto(URL, wait_until="networkidle")
        assert page.evaluate("() => document.documentElement.dataset.theme") in ("dark", "light"), "theme init script blocked"
        step(page, "overview")
        page.get_by_role("button", name="Simulation Workspace").first.click(); step(page, "workspace")
        page.locator("select").first.select_option("Case-2A"); step(page, "case2a")
        page.get_by_role("button", name="Run Simulation").click()
        page.get_by_role("tab", name="Heatmap & Animation").wait_for(timeout=60000); page.wait_for_timeout(2500); step(page, "results_heatmap")
        page.get_by_role("button", name="Switch to 3D Surface").click(); page.wait_for_timeout(3000); step(page, "results_3d_surface")
        page.get_by_role("tab", name="Scientific Charts").click(); page.wait_for_timeout(1500); step(page, "charts")
        page.get_by_role("tab", name="PINN vs Reference").click(); page.wait_for_timeout(800)
        page.get_by_role("button", name="Run Reference Comparison").first.click(); page.wait_for_timeout(9000); step(page, "compare")
        page.get_by_role("tab", name="Metadata & Export").click(); step(page, "provenance")
        page.get_by_role("button", name="Benchmarks").first.click(); page.wait_for_timeout(1500); step(page, "benchmarks")
        result = page.evaluate("() => window.__csp || []")
        violations.extend(result)
        gl = page.evaluate("() => document.querySelectorAll('canvas').length")
        print("canvases on last page:", gl)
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
