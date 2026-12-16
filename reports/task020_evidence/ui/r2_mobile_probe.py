"""TASK 020 Round 2 verification: measure phone items R2-02 (heatmap size), R2-03 (schematic text), R2-04 (legend vs
x-axis title), R2-16 (disabled Results tooltip), R2-17 (benchmark baseline unit), touch targets, overflow & desktop parity.
Usage: r2_mobile_probe.py <out_dir>  -> writes PNGs + r2_mobile_probe.json and prints JSON.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tests._e2e_support import ManagedProcess, REPO_ROOT, FRONTEND_DIR, build_frontend_isolated, free_port, wait_http_ok  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True, exist_ok=True)

BOXES = """el => {
  const r = s => { const n = el.querySelector(s); if (!n) return null; const b = n.getBoundingClientRect();
                   return {x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height)}; };
  const c = el.getBoundingClientRect();
  return {chart: {w: Math.round(c.width), h: Math.round(c.height), y: Math.round(c.y)}, plot: r('.nsewdrag'),
          colorbar: r('.colorbar'), legend: r('.legend'), xtitle: r('.g-xtitle'), title: r('.g-gtitle'), modebar: r('.modebar')};
}"""


def overlap(a, b):
    return bool(a and b and a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"])


def run_case(pg, nth):
    pg.get_by_role("button", name="Overview").first.click()
    time.sleep(0.8)
    pg.get_by_role("button", name="Configure").nth(nth).click()
    time.sleep(1.0)
    pg.get_by_role("button", name="Run Simulation").first.click()
    pg.get_by_role("tab", name="PINN vs Reference").first.wait_for(timeout=120000)
    time.sleep(2.2)


res: dict = {"errors": []}

with tempfile.TemporaryDirectory(prefix="thermosim_r2_probe_") as td:
    tmp = Path(td)
    dist = tmp / "_dist"
    build_frontend_isolated(dist, tmp / "_vite_build.log")
    api, fe = free_port(), free_port()
    env_be = os.environ.copy()
    env_be.update(
        PYTHONPATH=str(REPO_ROOT / "src"),
        THERMOSIM_RUNS_DIR=str(tmp / "_runs"),
        THERMOSIM_CORS_ORIGINS=f"http://127.0.0.1:{fe}",
        PYTHONUNBUFFERED="1",
    )
    be = ManagedProcess(
        "be",
        [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api)],
        REPO_ROOT,
        env_be,
        tmp / "_be.log",
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    wait_http_ok(f"http://127.0.0.1:{api}/api/health", be, timeout=90)
    env_fe = os.environ.copy()
    env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api}"
    fep = ManagedProcess(
        "fe",
        ["node", str(FRONTEND_DIR / "node_modules" / "vite" / "bin" / "vite.js"), "preview", "--outDir", str(dist),
         "--host", "127.0.0.1", "--port", str(fe), "--strictPort"],
        FRONTEND_DIR,
        env_fe,
        tmp / "_fe.log",
    )
    wait_http_ok(f"http://127.0.0.1:{fe}", fep, timeout=30)
    url = f"http://127.0.0.1:{fe}"

    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="msedge", headless=True)
            for label, vp, touch in (("m390", {"width": 390, "height": 844}, True), ("desk", {"width": 1440, "height": 900}, False)):
                ctx = b.new_context(viewport=vp, has_touch=touch, is_mobile=touch, color_scheme="dark")
                pg = ctx.new_page()
                pg.on("console", lambda m: m.type == "error" and res["errors"].append(f"{label}: {m.text}"))
                pg.goto(url, wait_until="networkidle")
                time.sleep(1.0)

                # R2-16: disabled Results tab tooltip before any run + primary nav touch targets
                res_btn = pg.get_by_role("button", name="Results & Visualisation").first
                res[f"{label}_disabled_results"] = {
                    "disabled": res_btn.is_disabled(),
                    "title": res_btn.get_attribute("title"),
                    "height_px": round(res_btn.bounding_box()["height"], 1) if res_btn.bounding_box() else None,
                }
                nav_heights = pg.evaluate("""() => [...document.querySelectorAll('nav button')].map(b => {
                    const r = b.getBoundingClientRect(); return {text: b.innerText.trim(), w: Math.round(r.width), h: Math.round(r.height)};
                })""")
                res[f"{label}_nav_targets"] = nav_heights

                # Case-2B workspace: schematic (R2-03)
                pg.get_by_role("button", name="Configure").nth(5).click()
                time.sleep(1.2)
                sch = pg.locator("text=Physical Domain & Boundary Schematic").first.locator("xpath=ancestor::div[contains(@class,'rounded-lg')][1]")
                sch.scroll_into_view_if_needed()
                sch.screenshot(path=str(OUT / f"{label}_schematic.png"))
                res[f"{label}_schematic"] = sch.evaluate("""el => {
                  const g = el.querySelector('svg g'); const dl = el.querySelector('dl');
                  const svgText = [...el.querySelectorAll('svg text')].filter(t => t.getBoundingClientRect().height > 0)
                                   .map(t => +(t.getBoundingClientRect().height).toFixed(1));
                  return {svg_labels_visible: g ? getComputedStyle(g).display !== 'none' : null,
                          svg_text_px_min: svgText.length ? Math.min(...svgText) : null,
                          list_visible: dl ? getComputedStyle(dl).display !== 'none' : false,
                          list_font_px: dl ? parseFloat(getComputedStyle(dl).fontSize) : null,
                          list_text: dl && getComputedStyle(dl).display !== 'none' ? dl.innerText.replace(/\\n/g, ' | ') : null};
                }""")

                # Run Case-2B: main heatmap (R2-02 + R1-UI-4)
                pg.get_by_role("button", name="Run Simulation").first.click()
                pg.get_by_role("tab", name="PINN vs Reference").first.wait_for(timeout=120000)
                time.sleep(2.2)
                hm = pg.get_by_test_id("primary-temperature-plot")
                hm.scroll_into_view_if_needed()
                time.sleep(0.8)
                hm.screenshot(path=str(OUT / f"{label}_heatmap.png"))
                bx = hm.evaluate(BOXES)
                bx["colorbar_below_plot"] = bool(bx["plot"] and bx["colorbar"] and bx["colorbar"]["y"] >= bx["plot"]["y"] + bx["plot"]["h"])
                bx["colorbar_overlaps_xtitle"] = overlap(bx["colorbar"], bx["xtitle"])
                bx["title_overlaps_plot"] = overlap(bx["title"], bx["plot"])
                bx["title_overlaps_modebar"] = overlap(bx["title"], bx["modebar"])
                res[f"{label}_heatmap"] = bx

                # Case-1A: PINN vs Reference 1D comparison chart legend (R2-04)
                run_case(pg, 1)
                pg.get_by_role("tab", name="PINN vs Reference").first.click()
                time.sleep(1.2)
                pg.get_by_role("button", name="Run Reference Comparison").first.click()
                time.sleep(10.0)
                charts = pg.locator(".js-plotly-plot")
                found = []
                for i in range(charts.count()):
                    c = charts.nth(i)
                    bxc = c.evaluate(BOXES)
                    if bxc["legend"]:
                        bxc["legend_overlaps_xtitle"] = overlap(bxc["legend"], bxc["xtitle"])
                        bxc["legend_overlaps_plot"] = overlap(bxc["legend"], bxc["plot"])
                        found.append(bxc)
                        if len(found) == 1:
                            c.scroll_into_view_if_needed()
                            time.sleep(0.5)
                            c.screenshot(path=str(OUT / f"{label}_compare_1d.png"))
                res[f"{label}_legend_charts"] = found

                # Benchmarks baseline cell unit check (R2-17) on desktop
                if label == "desk":
                    pg.get_by_role("button", name="Benchmarks").first.click()
                    time.sleep(0.8)
                    pg.get_by_role("button", name="Run Live Benchmark").first.click()
                    pg.locator("text=Measured Execution & Parity Table").wait_for(timeout=60000)
                    time.sleep(1.0)
                    res["desk_benchmark_baseline_row"] = pg.evaluate("""() => {
                        const row = document.querySelector('tbody tr');
                        return row ? [...row.querySelectorAll('td')].map(td => td.innerText.trim()) : null;
                    }""")
                    pg.locator("text=Measured Execution & Parity Table").locator("xpath=ancestor::div[contains(@class,'rounded-lg')][1]").screenshot(path=str(OUT / "desk_benchmark_table.png"))

                res[f"{label}_scroll_width"] = pg.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
                ctx.close()
            b.close()
    finally:
        fep.stop()
        be.stop()

(OUT / "r2_mobile_probe.json").write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
