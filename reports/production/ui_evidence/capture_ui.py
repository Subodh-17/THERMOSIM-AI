"""Capture UI evidence for one frontend source tree: screenshots, overflow, console errors, axe-core WCAG scan.

Usage: capture_ui.py <frontend_dir> <out_dir> [--shots]
Builds <frontend_dir> into a temp dist, serves it with `vite preview` against a fresh local backend
(temp runs dir), drives Edge through Overview, Case-2B workspace, results, PINN-vs-Reference and
Benchmarks at desktop/laptop/tablet/mobile sizes, and writes metrics.json (+ JPEGs with --shots).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tests._e2e_support import ManagedProcess, REPO_ROOT, free_port, node_executable, wait_http_ok  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

FE = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
SHOTS = "--shots" in sys.argv
OUT.mkdir(parents=True, exist_ok=True)
AXE = (ROOT / "frontend" / "node_modules" / "axe-core" / "axe.min.js").read_text(encoding="utf-8")
VIEWPORTS = {
    "desktop": ({"width": 1440, "height": 900}, False, "dark"),
    "desktop_light": ({"width": 1440, "height": 900}, False, "light"),
    "laptop": ({"width": 1280, "height": 800}, False, "dark"),
    "laptop_1024": ({"width": 1024, "height": 768}, False, "dark"),  # nav overflow edge (B-01); auth states: tests/test_nav_overflow_e2e.py
    "tablet": ({"width": 768, "height": 1024}, True, "dark"),
    "mobile": ({"width": 390, "height": 844}, True, "dark"),
    "mobile_light": ({"width": 390, "height": 844}, True, "light"),
}
SHOT_VIEWPORTS = ("desktop", "mobile")


def probe(pg, label: str, screen: str, res: dict) -> None:
    time.sleep(0.6)
    m = pg.evaluate("() => ({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
    pg.add_script_tag(content=AXE) if not pg.evaluate("() => !!window.axe") else None
    axe = pg.evaluate(
        """async () => { const r = await axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa']}});
           return r.violations.map(v => ({id: v.id, impact: v.impact, nodes: v.nodes.length,
                                          targets: v.nodes.slice(0, 3).map(n => n.target.join(' '))})); }"""
    )
    res.setdefault(label, {})[screen] = {"horizontal_overflow_px": m["scrollWidth"] - m["innerWidth"], "axe_violations": axe}
    if SHOTS and label in SHOT_VIEWPORTS:
        pg.screenshot(path=str(OUT / f"{label}_{screen}.jpg"), full_page=True, type="jpeg", quality=72)


def main() -> None:
    res: dict = {"frontend_dir": FE.name if FE.resolve() != (REPO_ROOT / "frontend").resolve() else "frontend", "console_errors": []}
    with tempfile.TemporaryDirectory(prefix="thermosim_ui_capture_") as td:
        tmp = Path(td)
        dist = tmp / "dist"
        env_build = {k: v for k, v in os.environ.items() if not k.startswith("VITE_")}
        # Process env beats .env files in Vite: blank every VITE_* a local .env* sets, so before/after builds match.
        for envf in FE.glob(".env*"):
            for line in envf.read_text(encoding="utf-8").splitlines():
                if line.startswith("VITE_") and "=" in line:
                    env_build[line.split("=", 1)[0].strip()] = ""
        b = subprocess.run(
            [node_executable(), str(FE / "node_modules" / "vite" / "bin" / "vite.js"), "build", "--outDir", str(dist), "--emptyOutDir", "--logLevel", "warn"],
            cwd=FE, env=env_build, capture_output=True, text=True, timeout=600,
        )
        if b.returncode != 0:
            raise SystemExit(f"build failed: {b.stdout}\n{b.stderr}")
        api, fe = free_port(), free_port()
        env_be = os.environ.copy()
        env_be.update(PYTHONPATH=str(REPO_ROOT / "src"), THERMOSIM_RUNS_DIR=str(tmp / "runs"),
                      THERMOSIM_CORS_ORIGINS=f"http://127.0.0.1:{fe}", PYTHONUNBUFFERED="1")
        be = ManagedProcess("be", [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api)],
                            REPO_ROOT, env_be, tmp / "be.log", creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        fep = None
        try:
            wait_http_ok(f"http://127.0.0.1:{api}/api/health", be, timeout=90)
            env_fe = os.environ.copy()
            env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api}"
            fep = ManagedProcess("fe", [node_executable(), str(FE / "node_modules" / "vite" / "bin" / "vite.js"), "preview", "--outDir", str(dist),
                                        "--host", "127.0.0.1", "--port", str(fe), "--strictPort"], FE, env_fe, tmp / "fe.log")
            wait_http_ok(f"http://127.0.0.1:{fe}", fep, timeout=30)
            url = f"http://127.0.0.1:{fe}"
            with sync_playwright() as p:
                br = p.chromium.launch(channel="msedge", headless=True)
                for label, (vp, touch, scheme) in VIEWPORTS.items():
                    ctx = br.new_context(viewport=vp, has_touch=touch, is_mobile=touch, color_scheme=scheme)
                    pg = ctx.new_page()
                    pg.on("console", lambda msg, lb=label: msg.type == "error" and res["console_errors"].append(f"{lb}: {msg.text}"))
                    pg.on("pageerror", lambda e, lb=label: res["console_errors"].append(f"{lb}: pageerror {e}"))
                    pg.goto(url, wait_until="networkidle")
                    probe(pg, label, "1_overview", res)
                    pg.get_by_role("button", name="Configure").nth(5).click()
                    probe(pg, label, "2_workspace_case2b", res)
                    pg.get_by_role("button", name="Run Simulation").first.click()
                    pg.get_by_role("tab", name="PINN vs Reference").first.wait_for(timeout=120000)
                    time.sleep(2.0)
                    pg.evaluate("() => window.scrollTo(0, 0)")
                    probe(pg, label, "3_results_heatmap", res)
                    pg.get_by_role("tab", name="PINN vs Reference").first.click()
                    time.sleep(0.8)
                    pg.get_by_role("button", name="Run Reference Comparison").first.click()
                    pg.get_by_text("Relative L2").first.wait_for(timeout=120000)
                    time.sleep(2.0)
                    probe(pg, label, "4_compare", res)
                    pg.get_by_role("button", name="Benchmarks").first.click()
                    time.sleep(1.0)
                    probe(pg, label, "5_benchmarks", res)
                    ctx.close()
                br.close()
        finally:
            if fep is not None:
                fep.stop()
            be.stop()
    (OUT / "metrics.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    summary = {lb: {s: (v["horizontal_overflow_px"], sum(x["nodes"] for x in v["axe_violations"])) for s, v in sc.items()}
               for lb, sc in res.items() if lb in VIEWPORTS}
    print(json.dumps({"overflow_px_and_axe_nodes": summary, "console_errors": len(res["console_errors"])}, indent=1))


if __name__ == "__main__":
    main()
