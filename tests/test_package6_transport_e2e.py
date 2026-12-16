"""Package 6 Playwright E2E: live binary transport, full-res float64 reload, comparison & WCAG check."""

from __future__ import annotations

import json
import os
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


def test_package6_binary_2d_transport_full_resolution_and_comparison_e2e() -> None:
    prune_runs("package6_transport", keep=KEEP_RUNS)
    run_dir = new_run_dir("package6_transport")
    shot_dir = run_dir / "screenshots"
    shot_dir.mkdir()
    assert_not_historical(shot_dir)
    dist_dir = run_dir / "dist"
    servers: list[ManagedProcess] = []
    manifest: dict = {"run_dir": str(run_dir), "responses": []}

    try:
        manifest["build"] = build_frontend_isolated(dist_dir, run_dir / "logs" / "vite_build.log")

        api_port = free_port()
        fe_port = free_port()

        env_be = os.environ.copy()
        env_be["THERMOSIM_RUNS_DIR"] = str(run_dir / "backend_runs")
        env_be["THERMOSIM_CORS_ORIGINS"] = f"http://127.0.0.1:{fe_port},http://localhost:{fe_port}"

        be = ManagedProcess(
            "backend-p6",
            [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(api_port)],
            REPO_ROOT,
            env_be,
            run_dir / "logs" / "backend_p6.log",
        )
        servers.append(be)

        env_fe = os.environ.copy()
        env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{api_port}"
        fe = ManagedProcess(
            "vite-preview-p6",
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
        observed: list[dict] = []

        with playwright.sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=BROWSER_CHANNEL or None)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            def _on_response(resp):
                if "/results" in resp.url or "/compare" in resp.url:
                    ct = resp.headers.get("content-type", "")
                    cl = resp.headers.get("content-length")
                    observed.append(
                        {
                            "url": resp.url,
                            "status": resp.status,
                            "content_type": ct,
                            "content_length": int(cl) if cl and cl.isdigit() else None,
                            "encoding_hdr": resp.headers.get("x-thermosim-encoding"),
                        }
                    )

            page.on("response", _on_response)

            page.goto(fe_url, wait_until="networkidle")
            page.get_by_text("Connected").wait_for(timeout=10000)

            # 1. Run 2D canonical Case-2B (101x101x101) -> auto-downsampled binary float32 preview
            page.get_by_role("button", name="Simulation Workspace", exact=True).click()
            page.locator("#case-select").select_option("Case-2B")
            page.get_by_role("button", name="Use Validated Grid", exact=False).click()
            page.get_by_role("button", name="Run Simulation").click()
            page.get_by_test_id("primary-temperature-plot").wait_for(timeout=60000)
            page.get_by_text("binary/float32").wait_for(timeout=5000)
            page.get_by_text("101x101x101 full evaluation").wait_for(timeout=5000)

            preview_res = [r for r in observed if "/results" in r["url"] and "auto_downsample=true" in r["url"]]
            assert preview_res and preview_res[0]["content_type"] == "application/octet-stream"
            assert preview_res[0]["encoding_hdr"] == "tsim-v1-float32"
            assert preview_res[0]["content_length"] is not None and preview_res[0]["content_length"] < 700_000

            # 2. Switch to Scientific Charts -> line cuts render from typed arrays without error
            page.get_by_role("tab", name="Scientific Charts").click()
            page.get_by_test_id("spatial-slice-chart").wait_for(timeout=10000)

            # 3. Run Comparison (include_fields=true) -> binary float32 (< 1.2 MB vs 5.1 MB JSON)
            page.get_by_role("tab", name="PINN vs Reference").click()
            page.get_by_role("button", name="Run Reference Comparison").click()
            page.get_by_text("Relative L2 (Delta T)").wait_for(timeout=45000)

            cmp_obs = [r for r in observed if "/compare" in r["url"]]
            assert cmp_obs and cmp_obs[0]["content_type"] == "application/octet-stream"
            assert cmp_obs[0]["encoding_hdr"] == "tsim-v1-float32"
            assert cmp_obs[0]["content_length"] is not None and cmp_obs[0]["content_length"] < 1_200_000

            # 4. On-demand Load Full Resolution -> upgrades to lossless float64 binary (101x101x101)
            page.get_by_role("button", name="Load Full Resolution").click()
            page.get_by_text("binary/float64").wait_for(timeout=25000)
            full_obs = [r for r in observed if "/results" in r["url"] and "dtype=float64" in r["url"]]
            assert full_obs and full_obs[0]["content_type"] == "application/octet-stream"
            assert full_obs[0]["encoding_hdr"] == "tsim-v1-float64"

            # Verify axe-core WCAG + no horizontal overflow
            page.add_script_tag(path=str(AXE_SCRIPT_PATH))
            axe_res = page.evaluate(
                "async () => await axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa'] } })"
            )
            blocking = [v for v in axe_res.get("violations", []) if v.get("impact") in ("critical", "serious")]
            assert not blocking, f"axe violations: {blocking}"
            assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 2

            assert not console_errors, f"Console errors: {console_errors}"
            assert not page_errors, f"Page errors: {page_errors}"
            page.screenshot(path=str(shot_dir / "results_2d_binary_fullres.png"), full_page=True)
            browser.close()

        manifest["responses"] = observed
        manifest["outcome"] = "passed"
    finally:
        for srv in reversed(servers):
            srv.stop()
        (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
