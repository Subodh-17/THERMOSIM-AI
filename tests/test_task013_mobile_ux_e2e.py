"""TASK 013 Package E (F-UX-01) Playwright E2E: 390px mobile nav affordance, keyboard nav, dark/light themes, & BenchmarkLab -> ContextStrip sync."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys

import pytest

from _e2e_support import (
    FRONTEND_DIR,
    REPO_ROOT,
    ManagedProcess,
    assert_not_historical,
    build_frontend_isolated,
    free_port,
    new_run_dir,
    node_executable,
    prune_runs,
    vite_entry,
    wait_http_ok,
)

playwright = pytest.importorskip("playwright.sync_api")

BROWSER_CHANNEL = os.environ.get("THERMOSIM_E2E_BROWSER_CHANNEL", "msedge")
KEEP_RUNS = int(os.environ.get("THERMOSIM_E2E_KEEP_RUNS", "10"))
AXE_SCRIPT_PATH = FRONTEND_DIR / "node_modules" / "axe-core" / "axe.min.js"


def _run_axe_audit(page, label: str, reports: dict) -> None:
    assert AXE_SCRIPT_PATH.exists(), f"Missing local axe-core at {AXE_SCRIPT_PATH}"
    page.add_script_tag(path=str(AXE_SCRIPT_PATH))
    res = page.evaluate(
        """async () => {
            return await axe.run(document, {
                runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa'] }
            });
        }"""
    )
    blocking = [v for v in res.get("violations", []) if v.get("impact") in ("critical", "serious")]
    reports[label] = {
        "violation_count": len(res.get("violations", [])),
        "blocking_count": len(blocking),
    }
    assert not blocking, f"axe-core {label} had blocking WCAG violations: {blocking}"


def test_task013_mobile_nav_affordances_themes_and_benchmark_context_sync() -> None:
    prune_runs("task013_pkg_e", keep=KEEP_RUNS)
    run_dir = new_run_dir("task013_pkg_e")
    shot_dir = run_dir / "screenshots"
    shot_dir.mkdir()
    assert_not_historical(shot_dir)
    dist_dir = run_dir / "dist"
    backend_runs = run_dir / "backend_runs"
    servers: list[ManagedProcess] = []
    manifest: dict = {"run_dir": str(run_dir), "axe": {}, "probes": {}}

    try:
        manifest["build"] = build_frontend_isolated(dist_dir, run_dir / "logs" / "vite_build.log")

        api_port = free_port()
        fe_port = free_port()

        env_be = os.environ.copy()
        env_be["THERMOSIM_RUNS_DIR"] = str(backend_runs)
        env_be["THERMOSIM_CORS_ORIGINS"] = f"http://127.0.0.1:{fe_port},http://localhost:{fe_port}"

        be = ManagedProcess(
            "backend-pkg-e",
            [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api_port)],
            REPO_ROOT,
            env_be,
            run_dir / "logs" / "backend.log",
        )
        servers.append(be)

        env_fe = os.environ.copy()
        env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api_port}"
        fe = ManagedProcess(
            "vite-preview-pkg-e",
            [
                node_executable(),
                str(vite_entry()),
                "preview",
                "--outDir",
                str(dist_dir),
                "--host",
                "127.0.0.1",
                "--port",
                str(fe_port),
                "--strictPort",
            ],
            FRONTEND_DIR,
            env_fe,
            run_dir / "logs" / "vite_preview.log",
        )
        servers.append(fe)

        wait_http_ok(f"http://127.0.0.1:{api_port}/api/health", be)
        fe_url = f"http://127.0.0.1:{fe_port}"
        wait_http_ok(fe_url, fe)

        console_errors: list[str] = []
        page_errors: list[str] = []

        with playwright.sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=BROWSER_CHANNEL or None)
            context = browser.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark")
            page = context.new_page()
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # 1. Mobile 390x844 Dark: check overflow affordances & touch heights
            page.goto(fe_url, wait_until="networkidle")
            page.get_by_text("API v0.2.0").wait_for(timeout=10000)
            assert page.evaluate("document.documentElement.dataset.theme") == "dark"

            overflow_390 = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            assert overflow_390 <= 0, f"Horizontal overflow on 390px overview: {overflow_390}px"

            # All four tabs can fit at 390px, so the scroll affordance is checked at 320px.
            page.set_viewport_size({"width": 320, "height": 844})
            right_btn = page.get_by_testId("nav-scroll-right") if hasattr(page, "get_by_testId") else page.get_by_test_id("nav-scroll-right")
            right_btn.wait_for(timeout=5000)
            assert right_btn.is_visible()

            nav_metrics = page.evaluate(
                """() => {
                    const nav = document.querySelector('nav[aria-label="Main navigation"]');
                    const btns = Array.from(nav.querySelectorAll('button'));
                    const themeBtn = document.querySelector('[data-testid="theme-toggle-button"]');
                    return {
                        clientWidth: nav.clientWidth,
                        scrollWidth: nav.scrollWidth,
                        navBtnHeights: btns.map(b => Math.round(b.getBoundingClientRect().height)),
                        themeBtnHeight: Math.round(themeBtn.getBoundingClientRect().height),
                        themeBtnWidth: Math.round(themeBtn.getBoundingClientRect().width),
                    };
                }"""
            )
            assert nav_metrics["scrollWidth"] > nav_metrics["clientWidth"]
            assert all(h >= 44 for h in nav_metrics["navBtnHeights"])
            assert nav_metrics["themeBtnHeight"] >= 44
            assert nav_metrics["themeBtnWidth"] >= 44
            manifest["probes"]["mobile_320_dark"] = nav_metrics

            _run_axe_audit(page, "mobile_320_dark", manifest["axe"])
            page.screenshot(path=str(shot_dir / "mobile_320_dark_overview.png"))

            # Click right scroll affordance -> reveals Benchmarks and nav-scroll-left
            right_btn.click()
            page.wait_for_timeout(300)
            page.get_by_test_id("nav-scroll-left").wait_for(timeout=3000)
            scrolled_left = page.evaluate("document.querySelector('nav[aria-label=\"Main navigation\"]').scrollLeft")
            assert scrolled_left > 0

            # 2. Switch to Light theme on 390x844 & navigate to Benchmarks via keyboard ArrowRight
            page.get_by_test_id("theme-toggle-button").click()
            assert page.evaluate("document.documentElement.dataset.theme") == "light"
            page.get_by_test_id("nav-scroll-left").click()
            page.wait_for_timeout(300)
            page.set_viewport_size({"width": 390, "height": 844})
            page.get_by_role("button", name="Overview", exact=True).focus()
            page.keyboard.press("ArrowRight")
            page.keyboard.press("ArrowRight")
            page.keyboard.press("Enter")
            page.get_by_role("button", name="Run benchmark").wait_for(timeout=10000)
            page.wait_for_timeout(300)

            bench_box = page.get_by_role("button", name="Benchmarks", exact=True).bounding_box()
            assert bench_box is not None
            assert bench_box["x"] >= 0 and (bench_box["x"] + bench_box["width"]) <= 390.5
            _run_axe_audit(page, "mobile_390_light_benchmarks", manifest["axe"])
            page.screenshot(path=str(shot_dir / "mobile_390_light_benchmarks.png"))

            # 3. Run live BenchmarkLab suite -> ContextStrip updates live & syncs into Recent Runs
            page.get_by_role("button", name="Run benchmark").click()
            page.get_by_text("Completed live comparison across").wait_for(timeout=60000)

            strip_text = page.get_by_test_id("context-strip").inner_text()
            assert "Active run" in strip_text
            assert "Case-1A" in strip_text
            assert "Pretrained PINN" in strip_text
            assert "completed" in strip_text
            assert "No active run" not in strip_text
            manifest["probes"]["context_strip_after_bench"] = strip_text
            page.screenshot(path=str(shot_dir / "mobile_390_light_bench_synced.png"))

            # 4. Tablet 768x1024 Dark + Desktop 1280x800 Dark (affordance hides when nav fits)
            page.get_by_test_id("theme-toggle-button").click()
            assert page.evaluate("document.documentElement.dataset.theme") == "dark"
            page.set_viewport_size({"width": 768, "height": 1024})
            page.wait_for_timeout(200)
            assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0
            page.screenshot(path=str(shot_dir / "tablet_768_dark_benchmarks.png"))

            page.set_viewport_size({"width": 1280, "height": 800})
            page.wait_for_timeout(200)
            assert page.locator('[data-testid="nav-scroll-right"]').count() == 0
            assert page.locator('[data-testid="nav-scroll-left"]').count() == 0
            _run_axe_audit(page, "desktop_1280_dark_benchmarks", manifest["axe"])
            page.screenshot(path=str(shot_dir / "desktop_1280_dark_benchmarks.png"))

            # Switch to Overview -> benchmark runs appear cleanly in Recent Runs without manual reload
            page.get_by_role("button", name="Overview", exact=True).click()
            page.get_by_text("seq_cpu").wait_for(timeout=5000)
            page.get_by_text("thread_cpu").wait_for(timeout=5000)
            assert page.locator('[aria-label^="Inspect "]').count() >= 2

            assert not console_errors, f"Console errors: {console_errors}"
            assert not page_errors, f"Page errors: {page_errors}"
            browser.close()

        manifest["outcome"] = "passed"
    finally:
        for srv in reversed(servers):
            srv.stop()
        (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        mirror_dir = os.environ.get("THERMOSIM_PKG_E_EVIDENCE_DIR")
        if mirror_dir:
            dst = Path(mirror_dir)
            dst.mkdir(parents=True, exist_ok=True)
            for png in shot_dir.glob("*.png"):
                shutil.copy2(png, dst / png.name)
            shutil.copy2(run_dir / "manifest.json", dst / "pkg_e_browser_manifest.json")
