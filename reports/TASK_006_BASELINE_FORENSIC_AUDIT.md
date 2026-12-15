# TASK 006 — Baseline Forensic Audit (Phase 0)

**Author:** Claude (lead architect / independent quality gate)
**Date:** 2026-12-15
**Scope:** Phase 0 of TASK 006: inspect the whole repository and independently verify the TASK 005D claims before any change is made.
**Changes made to project source in this phase:** none.
- Files created: the three Phase 0 reports and the graph audit.
- Tool output: `graphify-out/` (git-ignored).
- One historical evidence directory was overwritten by a test and then restored byte-for-byte (see B-07).

Companion reports:
- `TASK_006_ARCHITECTURE_GRAPH_AUDIT.md`
- `TASK_006_GAP_AND_RISK_REGISTER.md` (all findings, with the prioritised remediation plan)

---

## 1. Baseline state

| Item | Verified value | How it was checked |
|---|---|---|
| Branch / HEAD | `master` @ `ce98ffb` ("Complete Task 004F …") | `git log` |
| Working tree | **97 changed/untracked entries.** Everything from Task 004F.5 to Task 005D is uncommitted: the whole `frontend/`, `src/thermosim/backend/`, `tests/test_backend/`, the E2E/integration tests, ~60 reports, and the canonical checkpoints (89 MB in `experiments/pinn/outputs/`) | `git status --short` |
| Organiser PDF | `WCE_Hackathon_2027_PS3.pdf` SHA-256 `7011a8e7…b7a35cf`. **Matches** the value in the TASK 006 brief. Not modified | `sha256sum` |
| Python | 3.11.0 (`.venv`) | `python --version` |
| Node / npm | 22.18.0 / 10.9.3 | `node --version` |
| PyTorch / CUDA | 2.14.0+cu130, CUDA available, RTX 5070 Laptop GPU, TF32 off | `/api/system/info` on a live server |
| CPU | 24 physical / 32 logical (i9-14900HX hybrid) | same |
| Python lock file | `requirements.lock.txt` pins the scientific stack only. **FastAPI, uvicorn, httpx, starlette, playwright and hypothesis are not pinned.** `pyproject.toml` gives ranges in the `backend`/`e2e` extras, and `hypothesis` is installed but not declared | `grep` of the lock file vs `pip list` |
| Frontend lock | `frontend/package-lock.json` present. `npm audit --omit=dev`: **0 vulnerabilities** | `npm audit` |
| Frontend build | `tsc --noEmit && vite build` succeeds. **Single 5.17 MB JS chunk (1.56 MB gzip)**, almost all of it Plotly | `npm run build` |
| Tooling inspected | 13 Agent Skills in `~/.claude/skills` (no frontend or accessibility skill is installed); Graphify 0.9.129; Ponytail 5.4.0 (`ponytail`, `-audit`, `-review`, `-debt`, `-gain`, `-help`, `-task-to-pr`) | directory listing, `plugin.json` |

### Skills used in this phase
| Skill / tool | Invoked? | Purpose |
|---|---|---|
| `graphify` | Yes (Skill tool) | Repository graph: see the graph audit |
| Ponytail 5.4.0 | Active as the session mode ("full") | Applied as the review lens: smallest complete change, no speculative rewrites |
| `spec-driven-development`, `planning-and-task-breakdown`, `code-review-and-quality`, `security-and-hardening`, `test-driven-development`, `debugging-and-error-recovery`, `performance-optimization` | **Not invoked in Phase 0** | Selected for later phases (see the gap register, §4). This report does not claim they were used |

## 2. Repository inventory (read from source)

| Layer | Files | Lines | Notes |
|---|---|---|---|
| Physics (`src/thermosim/physics`) | `problem.py`, `cases.py`, `conservation.py`, `metrics.py` | — | 6 canonical cases (`Case-0`, `1A`, `1B`, `1C`, `2A`, `2B`) |
| Reference (`src/thermosim/reference`) | `analytical.py`, `crank_nicolson.py` | — | Closed form for 0/1A/1B/1C/2A; sparse CN with Rannacher start-up for 2B |
| PINN (`src/thermosim/pinn`) | model, losses, sampling, trainer, evaluate, config | — | `HeatPINN` (MLP) and `StepLiftedHeatPINN`. `load_pinn_checkpoint` uses `torch.load(weights_only=True)` |
| Parallel (`src/thermosim/parallel`) | prediction, training (DDP Gloo), benchmark, telemetry, `_cli`, `_telemetry_proc` | — | seq/thread/mp/CUDA prediction; seq/DDP/CUDA training |
| Backend (`src/thermosim/backend`) | `app.py` 81, `api.py` 108, `core.py` 155, `schemas.py` 365, `services.py` 1,034 | 1,759 | FastAPI, 10 routes, in-memory job store, `ThreadPoolExecutor(2)` |
| Frontend (`frontend/src`) | `App.tsx` 296, `SimulationWorkspace.tsx` 1,028, `VisualisationSuite.tsx` 1,027, `OverviewDashboard.tsx` 278, `Navbar.tsx` 111, `PlotlyChart.tsx` 61, `api/client.ts` 134, `types/api.ts` 322 | 3,328 | React 19, Tailwind 4, Plotly 3. Dark theme only |
| Tests | 14 Python test modules | — | 79 tests, including one Playwright E2E. **No frontend unit, component or accessibility tests** |

### API surface (verified in `api.py`)
| Method | Path | Execution |
|---|---|---|
| GET | `/api/health` | event loop |
| GET | `/api/system/info` | event loop |
| GET | `/api/simulations/cases`, `/api/simulations/cases/{case_id}` | event loop (hashes each `model.pt` per call; ~3 ms measured) |
| POST | `/api/simulations/run` | returns 202. The job runs on a 2-worker executor, or the request waits via `asyncio.to_thread` |
| GET | `/api/simulations/{id}/status`, `/metadata` | event loop |
| GET | `/api/simulations/{id}/results?t_stride&spatial_stride` | `asyncio.to_thread` |
| POST | `/api/simulations/{id}/cancel` | event loop |
| POST | `/api/simulations/{id}/compare` | `asyncio.to_thread`. **Outside the job executor** |

There is no endpoint to list jobs or history, and none for benchmarks or export. CSV/JSON export happens client-side from data already loaded.

## 3. Independent verification of TASK 005D claims

| # | TASK 005D claim | Independent result | Verdict |
|---|---|---|---|
| C-1 | Full suite `79 passed, 0 failed, 0 skipped` (140 s) | Full run: **78 passed, 1 failed** (181.6 s). The failure was the E2E test (`frontend/dist/index.html` missing): I ran `npm run build` at the same moment, and Vite empties `dist/` while building. **This was caused by the auditor, not the product.** The E2E test was then re-run alone: **1 passed** (21 s). Net result: 79/79 pass, 0 skipped | **Confirmed** (with the run-order caveat below) |
| C-2 | Case-2B uses the production `StepLiftedHeatPINN` | `manifest.json` `model_type: step_lifted`, 4×128. Checkpoint SHA `67861bf81e55…` matches `eval_manifest.json` and the UI banner | **Confirmed** |
| C-3 | All canonical PINN cases pass their gates | `metrics.json` (re-read): see §4. All gated metrics pass. Canonical-checkpoint tests pass | **Confirmed** |
| C-4 | Case-1C is reference-only | No checkpoint directory. The API lists only `pinn_train` and `reference` for it | **Confirmed** |
| C-5 | Live browser E2E, zero console errors, 3 viewports | E2E passed on re-run (Edge, headless). Console-error assertions are inside that test | **Confirmed (by test)**. Screenshots were reviewed for the UX baseline |
| C-6 | GPU serialisation, 429 queue limit, thread cleanup | Covered by `test_fullstack_integration`. The live probe saw a stable thread count (85) and **no RSS growth** over 30 repeated runs (1,531 → 1,539 MB) | **Confirmed** |
| C-7 | Cancellation works | Proven only for **queued** jobs (the unit test mocks execution). The training loop checks `cancel_check`. Inference, reference solve and energy audit are not interruptible (see the register) | **Partially confirmed** |
| C-8 | "READY FOR HACKATHON DEMO" | The brief explicitly rejects demo-readiness as the success criterion. Restart recovery, run history, a light theme, frontend tests and locked backend dependencies are all absent | **Not applicable to TASK 006** |

Run-order caveat: the TASK 005D runbook requires `npm run build` before `pytest`, and the E2E test hard-fails if `dist/` is absent. That is correct behaviour, but it means the suite is not self-contained (see the register).

## 4. Scientific baseline (re-read from canonical artifacts)

| Case | Model | Checkpoint SHA (12) | relL2 ΔT | L∞ (K) | Held-out PDE | Converged εE | ΔU vs ref | Init-weights hash |
|---|---|---|---|---|---|---|---|---|
| Case-0 | MLP 4×64 | `ad97c249596f` | 0.047% | 0.0005 (dimensionless) | 1.3e-6 | 0.017% | 0.08% | **missing** |
| Case-1A | MLP 4×64 | `19023c61bb93` | 0.200% | **8.47** | 2.3e-4 | 0.719% | **5.9%** | present |
| Case-1B | MLP 4×64 | `281d1f6f46f0` | 0.029% | 0.10 | 8.2e-6 | 0.002% | n/a (adiabatic) | **missing** |
| Case-1C | reference-only | — | — | — | — | — | — | — |
| Case-2A | MLP 4×128 | `4f3faa2575fb` | 0.085% | 0.23 | 3.1e-6 | 0.040% | 0.10% | **missing** |
| Case-2B | StepLifted 4×128 | `67861bf81e55` | 0.31% | 2.00 | 2.2e-4 | 0.42% | 3.1% | present |

Analysis of the saved `fields.npz` files:
- **Case-1A** L∞ is 8.47 K, and it occurs entirely at **t = 0** (initial-condition fit at the incompatible IC/Robin corner). For t ≥ 20 s it is 0.47 K.
- **Case-2B** L∞ of 2.0 K occurs at t = 10 s (start-up layer). For t ≥ 20 s it is 0.52 K.

Neither the IC error nor the stored-energy deviation is gated. Both are disclosed in `metrics.json` but **not shown in the UI** (see the register).

Live API comparison (canonical inference followed by `/compare`, real server):

| Case | relL2 (API) | Reference used by the API |
|---|---|---|
| Case-0 | 0.047% | closed form |
| Case-1A | 0.207% | closed form |
| Case-1B | 0.030% | closed form |
| Case-2A | 0.090% | closed form |
| Case-2B | **0.61%** (nt = 51) | 2D sparse CN **on the request's own 51×51×51 grid** |

The Case-2B in-app figure is twice the validated 0.31%. That is because the app compares against a fresh coarse-grid CN solve, not the validated reference. Nothing in the UI says the two numbers differ.

## 5. Live operational probe (real uvicorn process, real HTTP, port 8765)

| Check | Result |
|---|---|
| Startup → healthy | OK (< 10 s, including torch import) |
| Median latency | `/health` 1.3 ms, `/cases` 3.4 ms, `/cases/Case-2B` 2.5 ms |
| Canonical inference (all 5 PINN cases + Case-1C reference) | All completed in 0.2–0.4 s |
| Result payloads | 1D ≈ 0.2 MB, **2D ≈ 2.4 MB JSON**, compare with fields **≈ 5.1 MB** |
| Canonical 2D resolution | **Rejected.** Case-2B `nt=101` at the default 51×51 is 262,701 points, over the 250,000 cap (HTTP 422). The UI defaults 2D runs to nt = 21 |
| Cancel during a reference solve | Inconclusive. A 149×149×11 CN solve finished in < 1.5 s, before cancel arrived. Under the grid cap, reference solves are short |
| CPU training at the limit (2,000 Adam steps, StepLifted 4×128, 3,872 points) | Completed in 106.7 s, under the 120 s timeout. The timeout is **not checked inside the training loop** (code), so on a slower host this job would run to completion and only then be marked failed |
| 6 concurrent `/compare` calls | All ran concurrently (0.34–0.49 s each) while `/health` reported **0 active jobs**. Confirms `/compare` is outside job accounting |
| Memory over 30 repeated 2D runs | 1,531 → 1,519 → 1,529 → 1,539 MB RSS. **No growth.** Thread count stable at 85 |
| **Backend restart** | Previously completed simulation → **HTTP 404 `simulation_not_found`**. All jobs and results are lost |

## 6. Process findings from the audit itself

- **B-07.** `tests/test_frontend_e2e.py` writes its 11 screenshots into `reports/qa_screenshots_task005C/`, the TASK 005C historical evidence directory. Every test run overwrites that evidence.
  - Before running the suite I saved hashes of all 11 files.
  - After the run I restored them and verified all 11 SHA-256 hashes match.
  - The new screenshots are kept only in the session scratchpad.
- **B-08.** On Windows the E2E teardown kills `npm.cmd` but leaves the `vite preview` node process running. A preview server on port 58160, started by my re-run, survived the test. I terminated it.
- My own first probe made the same Windows mistake: killing the venv launcher left the uvicorn child running. I terminated it, fixed the probe, and the final probe left no listeners.

## 7. Baseline verdict

**NOT READY** (against the TASK 006 product-quality bar). Each layer of this verdict:
- **Scientific core: strong.** It is validated and reproducible from versioned artifacts, and nothing found in Phase 0 needs a scientific rewrite.
- **The application layer** has unresolved **High** findings:
  - restart loss of all jobs and results;
  - uncommitted evidence for six milestones;
  - an in-app comparison that silently differs from the validated reference;
  - no frontend unit/accessibility test layer;
  - backend dependencies not locked;
  - an E2E test that overwrites historical evidence.

The full list, severities and the remediation order are in `TASK_006_GAP_AND_RISK_REGISTER.md`.
