# TASK 020 — Final Test Evidence (Phase 4)

Date: 2026-12-16. Machine: Windows 11, Python 3.11.0 `.venv`, torch 2.14.0+cu130, NVIDIA GeForce RTX 5070 Laptop GPU,
Node 22.18, Microsoft Edge (Playwright `msedge`), local PostgreSQL **18.6**.
All commands run from the repository root unless noted. "rc" is the process exit code.

## 1. Gate summary

| # | Gate | Command | rc | Result | Duration |
|---|---|---|---|---|---|
| 1 | Full pytest (after all TASK 020 code edits, before dependency upgrade) | `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --durations=25` | 0 | **259 passed**, 0 failed, 0 skipped | 641.49 s |
| 2a | Full pytest after dependency upgrade (pytest 9.2.0), machine loaded by my parallel work | same | 1 | 258 passed, **1 failed** (load-sensitive 100 ms latency test; root-caused and fixed, §2a) | 1817.85 s |
| 2 | **Full pytest FINAL** (after the last code edit and final dependency set) | `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --durations=10` | **0** | **259 passed** | 600.87 s |
| 3 | Dependency lock + hybrid subset after upgrade | `pytest tests/test_dependencies_lock.py tests/test_hybrid -k "not network_separated"` | 0 | 22 passed, 1 deselected (network test runs in the full suite) | 30.50 s |
| 4 | TypeScript | `cd frontend; npx tsc --noEmit` | 0 | 0 errors | 5 s |
| 5 | Vitest | `cd frontend; npm test -- --run` | 0 | 12 files, **70 tests passed** | 6 s |
| 6 | Production build | `cd frontend; npm run build` | 0 | `index` 355.85 kB (103.53 kB gzip) | 17.5 s build (21 s wall) |
| 7 | npm audit (prod) | `npm audit --omit=dev` | 0 | 0 vulnerabilities | — |
| 8 | npm audit (all) | `npm audit` | 0 | 0 vulnerabilities | — |
| 9 | pip-audit, `requirements.lock.txt` (73 pins, torch/torchvision excluded: not on PyPI) | `uvx pip-audit==2.10.1 --no-deps --disable-pip -r <lock pins>` | 0 | **No known vulnerabilities** (was 105 advisories in 7 packages before the upgrade) | — |
| 10 | pip-audit, cloud image set (31 resolved Linux/py3.11 packages from `infra/requirements-cloud.txt`) | same, on the resolved set | 0 | **No known vulnerabilities** (was 7 advisories, all cryptography 46.0.7) | — |
| 11 | Canonical checkpoint re-verification | `.venv\Scripts\python.exe reports\task011_evidence\scientific_and_performance\reverify.py reports\task020_evidence\reverify.json` | 0 | **5/5 PASS**, all checkpoint SHA-256 match | 32 s |
| 12 | Internal dependency DAG | `.venv\Scripts\python.exe reports\task020_evidence\dependency_dag.py .` | 0 | 48 modules, 121 module-level edges, **0 cycles**, torch absent from cloud control-plane closure | <1 s |
| 13 | Strict-CSP real-browser probe | `reports/task020_evidence/ui/csp_probe.py` (Edge, 9 steps incl. 3D surface) | 0 | 0 CSP violations, 0 console errors; negative control without the hash: 1 `script-src-elem` violation (probe is able to fail) | — |
| 14 | UI capture, 7 viewports × pages (34 screenshots) | `reports/task020_evidence/ui/capture_ui.py` | 0 | horizontal overflow `{}`, axe-core violations `{}` (WCAG 2.x A/AA rule set) | — |
| 15 | Mobile touch probe (390 px) | `reports/task020_evidence/ui/mobile_probe.py` | 0 | Plotly mode bar bottom 372.7 px < title top 381.8 px (no overlap); chart `aria-label` present | — |
| 16 | Docker image build | `docker version` | — | **BLOCKED BY EXTERNAL PREREQUISITE**: Docker Desktop daemon not running (`npipe:////./pipe/dockerDesktopLinuxEngine` not found). Image not built. | — |
| 17 | Secret scan of the 752 files proposed for publication | regex scan (private keys, AWS/GitHub/Slack/Google keys, Supabase secret keys, JWTs, DSN passwords, generic key/secret/token assignments, the user e-mail) | 0 | 0 credentials. Only hit: `<PASSWORD>` placeholder in `infra/.env.cloud.example` | — |

Full-suite composition (both runs): physics, reference solvers, PINN, parallel, backend API, reliability/persistence,
Playwright browser E2E (Edge), frontend QA E2E, hybrid control plane, **PostgreSQL live** (`test_postgres_live.py`, 5 tests),
**network-separated PostgreSQL + worker E2E** (`test_network_separated_pg_e2e.py`), **worker E2E**
(`test_hybrid_worker_e2e.py`), **auth / IDOR** (`test_auth_verification.py`, owner isolation in the control-plane tests).
No test was skipped or deselected in the full runs.

## 2. Final full regression (after the last code and dependency edit)

### 2a. First attempt after the dependency upgrade (pytest 9.2.0): 1 failed, 258 passed — recorded, not hidden

`rc=1`, 1817.85 s (3× slower than run 1). Failed test:
`tests/test_backend/test_reliability_wait.py::test_u3_fifty_concurrent_waiters_keep_health_responsive_and_thread_pool_free`
— `/api/health took 116.4ms under 50 concurrent waiters` (limit 100 ms, one latency sample).

Diagnosis (threshold **not** changed):
1. During that run I ran CPU-heavy work in parallel (two scientific-subset runs in a fresh venv, `uv` installs, ruff). That explains the 3× wall time.
2. In isolation the test then still failed 2 of 3 times (107–116 ms). Bisect on the seven upgraded packages: old pins passed 3/3; old pins + pytest 9.2.0 failed 2/3.
3. Alternating pytest 9.0.2 / 9.0.3 batches: 9.0.2 4/4 and 4/4 passed, 9.0.3 4/4 passed then 0/4; a final pair run while the machine was in its slow state (CPU at 58–75 % of maximum frequency, other applications active) gave **9.0.2: 1/3 and 9.0.3: 0/3**. So the failure follows machine state, not the pytest version: it is a pre-existing load-sensitive single-sample latency assertion. The ~15 s call time of failing runs is cleanup after the assertion fires (50 blocked jobs time out), not the cause.
4. Baseline check: the same latency probe (the test body printing the value instead of asserting) run against a
   clean worktree of the pre-campaign baseline `753b4b2` gave 90.9–112.6 ms, the same as the current tree (94.8–107.6 ms).
   **Not a regression from TASK 017–020.**
5. Root cause: timing inside `SimulationManager.health()` showed 73–88 ms of the ~100 ms in one call,
   `torch.cuda.is_available()`. In a fresh process the first call initialises the CUDA driver (72–80 ms); later calls cost
   ~0 ms. `/api/health` was the first caller, so in isolation the test paid the CUDA init inside the measured request. In
   the full suite earlier tests pay it, which is why run 1 passed.
6. Fix (`src/thermosim/backend/app.py`, one line): the existing local-mode startup pre-warm block (whose stated purpose is
   that first requests never pay cold DLL cost) now also calls `torch.cuda.is_available()`. Probe after the fix: 19–23 ms
   (4–5 ms when the machine is in its fast state). Real-world effect: the first health request after start no longer
   stalls ~75 ms.
7. Remaining environment sensitivity: during intermittent slow periods of this laptop (other applications active) the
   single-sample measurement still reached 140–160 ms under pytest, then passed 6/6 minutes later. This is recorded as a
   load-sensitive test; the threshold was not changed.
8. Decision: pin pytest to **9.0.3** (the minimum version that fixes the 2 advisories, smaller change than 9.2.0), keep
   the 100 ms threshold, and rerun the full suite with no concurrent work from me.

### 2b. Final full regression

Run after the **last code edit** (CUDA pre-warm in `app.py`) and the final dependency set (pytest 9.0.3):

- Command: `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --durations=10`
- Start 2026-12-17 00:21:37 +0530, end 00:31:42 +0530, **rc 0**
- **259 passed**, 0 failed, 0 skipped, 0 deselected in **600.87 s** (`platform win32 -- Python 3.11.0, pytest-9.0.3`)
- No other work from me ran during this run.

### 2c. TASK 020-Continuation Final Post-Edit Regression (`R2-01`–`R2-17` & Verifier Tests)

After completing Round-2 mobile/desktop UI fixes (`PlotlyChart.tsx`, `DomainSchematic.tsx`, `Navbar.tsx`, `BenchmarkLab.tsx`), Markdown link/README cleanups, and standalone archive verifier hardening + tests (`verify_release_zip.py`, `tests/test_release_zip_verifier.py`):

- **Full `pytest` (no concurrent load):** `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --durations=10` → **rc 0**, **263 passed**, 0 failed, 0 skipped, 0 deselected in **584.26 s**.
- **Frontend `tsc`, `Vitest`, `vite build`:** `npx tsc --noEmit` rc `0`; `npm test -- --run` → **12 files / 70 tests passed in 3.63 s**; `npm run build` → `17.64 s` (`index` `356.59 kB` / `103.76 kB` gzip).
- **Canonical Checkpoint Re-Verification (`reverify.py`):** **5 / 5 ALL PASS** (`reports/task020_evidence/reverify.json`).
- **Round-2 Mobile & Desktop Browser Probe (`reports/task020_evidence/ui/r2_mobile_probe.py`):** `0` console errors, `scrollWidth == innerWidth` (`390` / `1440`), `254 × 191 px` mobile heatmap plot with `T [K]` cleanly below horizontal colorbar (`colorbar_overlaps_xtitle=false`, `title_overlaps_plot=false`, `title_overlaps_modebar=false`), legible `12 px` phone schematic spec list, zero 1D legend overlap, `"Run a simulation, or open one from Session History, first"` disabled Results tooltip, and `"0 K (baseline)"` benchmark baseline unit.
- **Dependency DAG, Secret Scan & Markdown Link Check:** `48` modules / `0` cycles / `0` torch in cloud closure; `0` secrets across `778` proposed files; `0` broken repository Markdown links.

## 3. Scientific regression (reverify.py, RTX 5070, `allow_tf32=False`)

| Case | Checkpoint SHA-256 match | Rel. L2 (fresh) | Abs. diff vs recorded | Gated ε_E (fresh) | Converged | Gates |
|---|---|---|---|---|---|---|
| Case-0 | yes (`ad97c249596f`) | 4.679961e-04 | 7.2e-09 | 1.678e-04 | yes | PASS |
| Case-1A | yes (`19023c61bb93`) | 1.998481e-03 | 0.0 | 7.192e-03 | yes | PASS |
| Case-1B | yes (`281d1f6f46f0`) | 2.937095e-04 | 1.4e-09 | 1.751e-05 | yes | PASS |
| Case-2A | yes (`4f3faa2575fb`) | 8.521188e-04 | 5.2e-09 | 4.000e-04 | yes | PASS |
| Case-2B | yes (`67861bf81e55`) | 3.052387e-03 | 0.0 | 4.188e-03 | yes | PASS |

Gates unchanged (Case-0 1%/1%, 1A 2%/1%, 1B 2%/0.5%, 2A 2%/1%, 2B 3%/1.5%). No checkpoint was retrained or regenerated;
`git status experiments/` is clean after the run. Raw output: `reports/task020_evidence/reverify.json`.

## 4. Dependency remediation (security)

pip-audit found known advisories in seven locked packages. All were upgraded in `.venv`, `requirements.lock.txt`,
and where relevant `pyproject.toml` / `infra/requirements-cloud.txt`; `pip check` reports no broken requirements.

| Package | Before | After | Note |
|---|---|---|---|
| cryptography | 46.0.7 | 50.0.2 | `pyproject.toml` range `>=46.0,<47` → `>=50.0.2,<51`; also pinned in the cloud image. 51.x not used: `msal` (dev tool in this venv) requires `<51`. pyOpenSSL upgraded to 26.5.1 (the old one pinned `cryptography<47`) so `pip check` stays clean. |
| certifi | 2026.7.22 | 2026.11.20 | |
| filelock | 3.32.3 | 4.6.1 | torch only requires `filelock` (no bound) |
| jinja2 | 3.1.3 | 3.1.6 | |
| pillow | 12.3.0 | 13.0.0 | matplotlib `>=9`, torchvision `>=5.3`, python-pptx satisfied |
| pytest | 9.0.2 | 9.0.3 | Minimum fixed version. 9.2.0 was tried first and dropped (see §2a); pytest-asyncio `<10` satisfied |
| setuptools | 78.1.0 | 84.2.1 | torch `>=77.0.3` satisfied |

The whole-`.venv` audit (351 packages) also lists advisories in unrelated developer tools installed in the same
environment (not in the lock, not shipped, not in the cloud image); those are out of scope and not claimed fixed.

## 5. Dependency DAG

`reports/task020_evidence/dependency_dag.py` parses every module under `src/thermosim` with `ast`. Module-level imports
form the graph; imports inside functions (lazy) and `if TYPE_CHECKING:` blocks are excluded because they never run at
import time. Result: 48 modules, 121 module-level edges, 19 lazy edges, **0 cycles**. Top-level torch importers are only
`thermosim.pinn.*` and `thermosim.parallel.*`. The closure of the cloud control-plane entry modules (`hybrid_api`,
`hybrid_service`, `hybrid_repo`, `auth`, `artifacts`) has 20 modules and **no torch importer**. This matches the runtime
check in CI (`sys.modules['torch'] = None` while running the control-plane tests).

## 6. PostgreSQL version gap (honest statement)

All live PostgreSQL tests ran against a **local PostgreSQL 18.6** cluster. The deployment target is Supabase
(PostgreSQL 15/16 family). **PostgreSQL 16 was not available on this machine and was not tested.** The SQL used
(`FOR UPDATE ... SKIP LOCKED`, `COUNT(*) FILTER`, `ENABLE ROW LEVEL SECURITY`, `DO $$` blocks, `REVOKE`) exists in
PostgreSQL 9.5+ and nothing PostgreSQL-17/18-specific is used, but that is reasoning, not a test result.
The Supabase-role lock-down test simulates the `anon`/`authenticated` roles and Supabase-style default grants; it is not a
test against a real Supabase project.

## 7. What was not tested

- Docker image build (daemon stopped) — BLOCKED BY EXTERNAL PREREQUISITE.
- Any live cloud service (Supabase, Render, Cloudflare R2/Pages): not provisioned, no credentials — BLOCKED BY EXTERNAL PREREQUISITE.
- PostgreSQL 16 — not installed (see §6).
- GitHub Actions CI is verified only after publication (see `TASK_020_GITHUB_PUBLICATION.md`).
- Accessibility: automated axe-core scan plus the manual checks recorded in `TASK_020_VISUAL_QA.md`. This is **not** a
  claim of full WCAG 2.2 AA conformance; no screen-reader user testing was done.
