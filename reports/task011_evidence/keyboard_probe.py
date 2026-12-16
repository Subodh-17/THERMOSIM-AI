"""Keyboard-only probe: Tab order, visible focus, Enter activation, Run via keyboard. Usage: keyboard_probe.py <dist_dir> <out_json>"""
import json, os, subprocess, sys
from pathlib import Path
sys.path.insert(0, r"F:/wce 2027 thermosim AI")
from tests._e2e_support import ManagedProcess, REPO_ROOT, FRONTEND_DIR, free_port, wait_http_ok
from playwright.sync_api import sync_playwright

dist, out = Path(sys.argv[1]), Path(sys.argv[2])
work = out.parent / "_kbd"; work.mkdir(parents=True, exist_ok=True)
api, fe = free_port(), free_port()
env_be = os.environ.copy(); env_be.update(PYTHONPATH=str(REPO_ROOT / "src"), THERMOSIM_RUNS_DIR=str(work / "_runs"),
                                         THERMOSIM_CORS_ORIGINS=f"http://127.0.0.1:{fe}", PYTHONUNBUFFERED="1")
be = ManagedProcess("be", [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api)],
                    REPO_ROOT, env_be, work / "_be.log", creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
wait_http_ok(f"http://127.0.0.1:{api}/api/health", be, timeout=90)
env_fe = os.environ.copy(); env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api}"
fep = ManagedProcess("fe", ["node", str(FRONTEND_DIR / "node_modules" / "vite" / "bin" / "vite.js"), "preview", "--outDir", str(dist),
                            "--host", "127.0.0.1", "--port", str(fe), "--strictPort"], FRONTEND_DIR, env_fe, work / "_fe.log")
wait_http_ok(f"http://127.0.0.1:{fe}", fep, timeout=30)

FOCUS_JS = """() => { const e = document.activeElement; if (!e || e === document.body) return null;
  const cs = getComputedStyle(e); const r = e.getBoundingClientRect();
  return {tag: e.tagName, role: e.getAttribute('role'), name: (e.getAttribute('aria-label') || e.innerText || e.value || e.id || '').trim().slice(0, 50),
          outline: cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) >= 1, w: r.width, h: r.height}; }"""
res = {"checks": {}}
try:
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True, channel="msedge")
        for theme in ("dark", "light"):
            ctx = br.new_context(viewport={"width": 1440, "height": 900})
            ctx.add_init_script(f"localStorage.setItem('thermosim-theme', '{theme}')")
            page = ctx.new_page(); page.goto(f"http://127.0.0.1:{fe}", wait_until="networkidle"); page.wait_for_timeout(600)
            seq = []
            for _ in range(40):
                page.keyboard.press("Tab"); seq.append(page.evaluate(FOCUS_JS))
            focused = [s for s in seq if s]
            res[f"{theme}_tab_sequence_first40"] = focused
            res["checks"][f"{theme}_all_focus_visible"] = all(s["outline"] for s in focused)
            res["checks"][f"{theme}_no_zero_size_focus"] = all(s["w"] > 0 and s["h"] > 0 for s in focused)
            names = [s["name"] for s in focused]
            res["checks"][f"{theme}_nav_reachable"] = all(any(n.startswith(t) for n in names) for t in ("Overview", "Simulation Workspace", "Benchmarks"))
            # Shift+Tab returns to the previous element
            before = page.evaluate(FOCUS_JS); page.keyboard.press("Shift+Tab"); page.keyboard.press("Tab")
            res["checks"][f"{theme}_shift_tab_roundtrip"] = page.evaluate(FOCUS_JS) == before
            if theme == "dark":
                # Keyboard-only: open workspace via nav, then reach and press Run Simulation
                page.goto(f"http://127.0.0.1:{fe}", wait_until="networkidle"); page.wait_for_timeout(500)
                for _ in range(30):
                    page.keyboard.press("Tab")
                    if (page.evaluate(FOCUS_JS) or {}).get("name", "").startswith("Simulation Workspace"):
                        break
                page.keyboard.press("Enter"); page.wait_for_timeout(800)
                res["checks"]["enter_opens_workspace"] = page.get_by_role("button", name="Run Simulation").count() > 0
                reached = False
                for _ in range(60):
                    page.keyboard.press("Tab")
                    if (page.evaluate(FOCUS_JS) or {}).get("name", "") == "Run Simulation":
                        reached = True; break
                res["checks"]["run_button_reachable_by_tab"] = reached
                if reached:
                    page.keyboard.press("Enter")
                    page.wait_for_selector('[data-testid="context-strip"]:has-text("Active run")', timeout=20000)
                    res["checks"]["enter_starts_run_context_strip_updates"] = True
            ctx.close()
        br.close()
finally:
    for proc in (fep, be):
        try: proc.stop(timeout=5)
        except Exception as e: print("stop err", e)
res["all_pass"] = all(res["checks"].values())
out.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps(res["checks"], indent=1), "ALL PASS" if res["all_pass"] else "FAILURES")
