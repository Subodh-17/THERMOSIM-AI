# TASK 006 — Package 2R: Independent Review Evidence

**Reviewer:** Claude, acting as an independent reviewer. I did not implement Package 2 or 2R.
**Date:** 2026-12-15 · **HEAD:** `17f40a498bea2a4e776cf219288caa1631394e9d` · **Branch:** `master`
**Scope reviewed:** the uncommitted working tree against `17f40a4`. That is 13 modified files (+1728/−255) plus new files `validation.py` (1009 lines), `test_package2_scientific_integrity.py`, `test_package2r_remediation.py`, `test_package2r_frontend.py` and the 2R reports.

**Write isolation.**
- The only files written in the workspace are this evidence file and `TASK_006_PACKAGE_2R_FRESH_INDEPENDENT_REVIEW.md`.
- Every destructive probe ran on **scratch copies** of the canonical checkpoint folders, under `C:\Users\Subodh\AppData\Local\Temp\claude\s\575115057217\scratchpad\review_2r\`.
- The canonical `experiments/pinn/outputs/` was read-only.
- The frontend build went to a scratch `--outDir`.
- The pytest run created its normal (git-ignored) folders under `test-artifacts/`.

## 1. Baseline and scope checks

| Check | Command | Result |
|---|---|---|
| HEAD | `git rev-parse HEAD` | `17f40a498bea2a4e776cf219288caa1631394e9d` |
| Protected science code unchanged | `git diff --stat 17f40a4 -- src/thermosim/{physics,pinn,reference,parallel} experiments` and `git status --porcelain` on the same paths | empty / empty |
| PDF SHA-256 | `sha256sum WCE_Hackathon_2027_PS3.pdf` | `7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf` (unchanged) |
| Git state | `git stash list`, branch | no stashes; `master`; no commits made |
| Six canonical cases (catalogue, real outputs, read-only) | `TestClient` `GET /api/simulations/cases[/{id}]` | see the table below |

| Case | scientifically_validated | Status | Caveats |
|---|---|---|---|
| Case-0 | true | pass | — |
| Case-1A | true | pass_with_limitations | IC proxy 8.47 K; ΔU 5.92% |
| Case-1B | true | pass | — (ΔU null preserved) |
| Case-1C | false | reference_only | — |
| Case-2A | true | pass | — |
| Case-2B | true | pass_with_limitations | ΔU 3.11% |

Case-2B runs also add the IC smoothing caveat (0.9 K at 101³), and Case-2B comparisons add the ADR-020 post-step note to `CompareResponse.limitations` (`services.py:1494`).

## 2. Review A — evidence integrity (`probe_a.py`, scratch copy of Case-0)

Each row is one mutation applied to a fresh copy of `metrics.json`, `eval_manifest.json`, `manifest.json` and `model.pt`. The table records the catalogue result (`GET /cases`) and the detail result (`GET /cases/Case-0`).

| Mutation | List: validated / status | Detail: overall | Verdict |
|---|---|---|---|
| none (baseline copy) | True / pass | pass | — |
| `metrics.json` missing / `[]` / corrupt / `{}` | False / insufficient_evidence | insufficient_evidence | fails closed ✔ |
| `eval_manifest.json` missing / malformed / `[]` / SHA key absent / SHA mismatch | False / insufficient_evidence | insufficient_evidence | ✔ |
| `model.pt` missing / +1 byte tampered; `manifest.json` = `[1]` | False / insufficient_evidence | insufficient_evidence | ✔ |
| `heldout_residuals.pde` = None, NaN, Inf, True, `"1e-6"`, `[1e-6]` | False / insufficient_evidence | PDE axis insufficient | ✔ |
| `energy_convergence.gated_value` = None, NaN, True, `"0.0001"` | False / insufficient_evidence | energy axis insufficient | ✔ |
| `energy_convergence.converged` absent / `"true"` (string); `energy_convergence` absent | False / insufficient_evidence | ✔ | ✔ |
| `relative_l2_delta_t` = None / NaN | False / insufficient_evidence | ✔ | ✔ |
| `relative_l2_delta_t` = 0.5 | False / fail | fail | ✔ |
| `heldout_residuals.bc` absent | False / insufficient_evidence | ✔ | ✔ |
| **`energy_convergence.nt_levels = [101]`** | **True / pass** | **pass** | ✘ **F-M3**: the claimed Nt=401 check is not enforced |
| **Warm cache → `heldout_residuals.pde = 1.0` (a gate failure) written, mtime restored with `os.utime`** | **True / pass** | **pass** | ✘ **F-M2**: stale evidence served |
| Same content, mtime bumped | False / fail | fail | (shows the cached result above was stale) |
| Case-1B baseline (ΔU legitimately null) | True / pass | pass | ✔ |
| Case-0 `delta_u_vs_ref_max_rel` = None or absent | True / pass | pass | cannot be told apart from Case-1B's legitimate null |
| **Case-2B `delta_u_vs_ref_max_rel` deleted** | True / pass_with_limitations | the 3.11% ΔU caveat **disappears**; `disclosed_limitations=[]`; energy axis `pass` | ✘ **F-M5** |
| **Case-1A `delta_u_vs_ref_max_rel` deleted** | True / pass_with_limitations | the 5.92% ΔU caveat **disappears** | ✘ **F-M5** |

Reproduce with:

```
PYTHONPATH=src python probe_a.py <scratch_dir>
```

Run the ΔU deletion probe the same way, inline.

## 3. Review B — lifecycle and concurrency (`probe_b2.py`, monkeypatched barriers)

| Race | How it was forced | Observed | Verdict |
|---|---|---|---|
| R1: completion vs cancellation | Worker blocked after computing the verdict, before the locked commit; cancel sent; then released | mid: `running`/False/`pending`; cancel response: `running`/False/`pending`; final `cancelled`/False/`fail` "Not Validated (Execution Cancelled)"; `/metadata` → 409 | ✔ the late-cancel guard inside `_jobs_lock` (`services.py:1002-1004`) works |
| R2: compare vs cancellation | `/compare` blocked mid-assessment; cancel sent on the completed job | cancel is a no-op (`completed`/`pass`); compare 200; final `completed`/True/`pass`; metadata consistent | ✔ |
| R3: two concurrent compares with opposite outcomes, both orders | Barriers; the first assessment call is forced to `fail` | final `fail`, validated False in both orders; the pass response of the later compare in "pass_first" order was correct when it was issued | ✔ monotonic, order-independent |
| R4: cancelling a queued job with both executor workers busy | 2 held jobs + 1 queued | `queued`/`pending` → `cancelled`/False/`fail`, stable | ✔ |
| Read-time derivation | `get_status` (`services.py:1158-1194`) | queued/running → pending; cancelled/failed → fail; completed → stored value | ✔ |

The Package 2R test `test_h2_lifecycle...` covers queued and running cancellation but not the commit-boundary race (R1); my probe covers it.

## 4. Review C/D — real canonical runs and comparisons (`probe_b1.py`, scratch outputs copy, CPU)

### 4a. Run → metadata → compare → metadata

| Run | Stored after run | Compare `auto` | Stored after compare |
|---|---|---|---|
| Case-0 PINN 101×201 | True / pass | analytical_exact 0.0476% → pass | pass |
| Case-0 PINN 101×201, compare `crank_nicolson` | — | coarse_on_grid_cn 0.0476%; **response** assessment `pass_with_limitations` (warning "Coarse On-Grid CN Parity") | pass (unchanged, as designed) |
| Case-0 PINN 21×21 | True / pwl (preview grid) | 0.0473% | pwl |
| Case-1A PINN 101×201 | True / pwl (2 caveats) | 0.1662% | pwl |
| Case-1B PINN 101×201 | True / pass | 0.0294% | pass |
| Case-1C reference 101×201 | False / reference_only | `not_applicable` "Reference Discretization Parity" | reference_only |
| Case-1C pinn_pretrained | rejected 422 `checkpoint_unavailable` | — | — |
| Case-2A PINN 31³ | True / pwl | 0.0958% | pwl |
| Case-2B PINN 31³ | True / pwl (3 caveats) | validated_benchmark_interpolated **0.3163%** | pwl |
| Case-2B PINN 51×51×21 | True / pwl | validated_benchmark_subgrid **0.3405%** | pwl |
| **Case-2B reference 21³** | False / reference_only, label "(Coarse Grid)", **1 caveat** | validated_benchmark_subgrid 1.3168%, `not_applicable` | reference_only, label **"Canonical Reference Solver"**, **0 caveats** ✘ **F-M1** |
| **Case-2B reference 9³** | False / reference_only "(Coarse Grid)", 1 caveat | validated_benchmark_interpolated 3.4948% | **0 caveats**, "Canonical Reference Solver" ✘ **F-M1** |

The PINN thresholds are no longer applied to reference runs. M-1 from the Package 2 review is fixed: the comparison is `not_applicable` and the label no longer says "did not complete". F-M1 is a new regression on the M-3 fix: the comparison passes **its own** reference kind into the run's assessment (`services.py:1568`), and the coarse-run caveat is keyed on that argument (`validation.py:266`, `:915`).

### 4b. Time-upsampled Case-2B reference (`probe_d.py`)

Case-2B PINN 21×21×401 (dt = 2.5 s); compare `auto`:
- **Result:** `validated_benchmark_upsampled`, rel L2 **1.0882%**.
- **Interpolation:** "RegularGridInterpolator(linear, upsampled finer than reference dt=5.0s)".
- **Comparison axis:** `pass_with_limitations`.

Independent check: the same points evaluated from a CN 101×101×**401** solve (exact in time, same spatial interpolation). All rel-L2 values below use the same metric: `compute_error_metrics`, Δ-T, t_base = mean T(t=0).

| Quantity | Value |
|---|---|
| max \|upsampled201 − CN401\| | **25.0 K** at t-index 1 (t = 2.5 s, the wall step) |
| rel L2 (upsampled201 vs CN401) — the reference's own error | **1.61%** |
| rel L2 (PINN vs CN401) | **0.42%** |
| rel L2 (PINN vs upsampled201) | 1.67% |

The "validated benchmark" error is about 4× the PINN's real error. The kind is in `AUTHORITATIVE_REFERENCE_KINDS` (`validation.py:77-85`), so its verdict is written back to the job (`services.py:1573-1605`), and a `fail` would be permanent. Grids with nt > 201 are only admitted at small spatial sizes (21×21×401 accepted; 31×31×401 and 41×41×401 rejected by the 250k custom cap). This is **F-M4**.

## 5. Review E — frontend in a real browser (`probe_e_race.py`)

Setup:
- Isolated uvicorn and Vite dev servers on free ports, run with the project's `ManagedProcess` (Job Objects).
- Microsoft Edge, headless.
- No leaked processes (`leaked_pids: []`).

Scenario:
1. Run A is Case-1B at nt = 201 (clean `pass`).
2. A's `POST /compare` is held with `page.route`.
3. Run B is Case-0 at the default 101×21 (`pass_with_limitations`).
4. A's compare response is then released.

| Moment | Results header badge | Sim ID shown |
|---|---|---|
| A loaded | "Canonical Validated — All Gates & Diagnostics Clean" | `0c3da7c3391f4b97` (A) |
| B loaded, A's compare held | "Canonical Gates Passed (With Disclosed Limitations)" ✔ | `4e693fd6d4a84edf` (B) |
| **A's compare released** | **"Canonical Validated — All Gates & Diagnostics Clean"** ✘ | `4e693fd6d4a84edf` (**B**) |

After the release, B's page shows:
- the note "…measured on this **101x201** run" (from A; B is 101×21);
- Model Validation "Canonical Validated";
- with nt = 21 (first attempt), "Authoritative Comparison Reference: Closed-form analytical (**Case-1B**)" and "Historical Canonical Artifact (**Case-1B**/metrics.json)" on the Case-0 run.

Recent Runs still shows B correctly as "Validated (Caveats)". This is **F-H1**.

Cause:
- `App.tsx:278` `setComparison(cmp)` runs with no check that `results.simulation_id === simId`.
- `VisualisationSuite.tsx:92` (CSV) and `:454` (header, axes, JSON export) use `comparison?.validation_assessment` without checking `comparison.simulation_id === results.simulation_id`.
- Neither 2R frontend test covers a compare response that arrives after the run has changed.

## 6. Review F — CSV/JSON provenance (`probe_f.py`, browser download → independent parse)

| Export | Rows (CSV / expected) | max \|CSV − API array\| | Header | JSON `results` == API |
|---|---|---|---|---|
| Case-2B 101³ (auto-downsampled), frame 3 | 2601 / 2601 | **0.0** | `downsampled=true, t_stride=2, spatial_stride=2, original_grid=101x101x101, exported_grid=51x51x51, original_shape=101x101x101, exported_shape=51x51x51, exported_frame_index=3, original_time_index=6, t=60 s, far_boundary_dropped_x=false, far_boundary_dropped_y=false`; last x = 0.4 = Lx | ✔ |
| Case-0 1D 101×21, frame 5 | 101 / 101 | **0.0** | `downsampled=false … original_shape=21x101 … t=0.25 dimensionless, far_boundary_dropped_x=false` | ✔ |

The CSV header's `validation_status`, `scientifically_validated` and the metadata agree in both runs. Each value was checked against `GET /results?t_stride=…&spatial_stride=…`, and the `t` label against `coordinates.t[frame]`.

The CSV and JSON exports inherit F-H1, because both take `comparison.validation_assessment` first. I confirmed that by reading the code; the export was not downloaded in the race state.

## 7. Review G — tests and build

Commands were run from the repo root. Logs and JUnit XML are in the scratch `review_2r/` folder (`pytest_full*.log`, `full*_junit.xml`).

| Run | Command | Wall time | Result |
|---|---|---|---|
| Full suite, attempt 1 (environment error) | `python -m pytest -q -p no:cacheprovider --durations=15 --junitxml=…` (no `PYTHONPATH`; my probes and the frontend build ran at the same time) | 10:46:26–10:50:00Z, 210.6 s | **4 failed / 94 passed** |
| **Full suite, attempt 2 (authoritative)** | `PYTHONPATH=src python -m pytest -q -p no:cacheprovider --durations=15 --junitxml=…`, with no other load | 10:51:17–10:55:10Z, **230.3 s** | **98 passed, 0 failed, 0 errors, 0 skipped** |

In attempt 1, every failure was the same environmental error: child processes printed `ModuleNotFoundError: No module named 'thermosim'`. The affected tests start uvicorn or the CLI benchmark as subprocesses:
- `test_uvicorn_live_server_startup_and_health`
- `test_frontend_e2e`
- `test_package2r_frontend`
- `test_parallel_training_and_benchmarks::…cli_happy_path`

pytest's `pythonpath=["src"]` setting applies to the test process only, and child processes don't inherit it. This predates 2R: those tests have always relied on `thermosim` being importable through `PYTHONPATH` or an install. It is **not** a Package 2R defect, but the test setup should pass `src` to child processes (Info).

Per-file results from attempt 2 (JUnit):

| Package 2/2R test file | Tests | Time | Failures |
|---|---|---|---|
| `test_package2_scientific_integrity.py` | 5 | 2.7 s | 0 |
| `test_package2r_remediation.py` | 6 | 9.9 s | 0 |
| `test_package2r_frontend.py` (Playwright, Edge) | 1 | 41.1 s | 0 |
| `test_frontend_e2e.py` (existing Playwright E2E) | 1 | 45.6 s | 0 |

The slowest tests in attempt 2 were the E2E (45.6 s), the 2R frontend test (41.1 s) and `test_live_pinn_training_case_0` (29.8 s). The total of 98 tests is 91 from Package 2 plus the 2R additions.

| Check | Command | Duration | Result |
|---|---|---|---|
| TypeScript | `npx tsc --noEmit` (frontend) | 31.2 s | rc 0 |
| Production build (scratch outDir) | `node node_modules/vite/bin/vite.js build --outDir <scratch>/dist_build --emptyOutDir` | 24.2 s (built in 23.56 s) | rc 0. The chunk-size > 500 kB warning was already present before 2R |

## 8. Probe scripts

All are in `C:\Users\Subodh\AppData\Local\Temp\claude\s\575115057217\scratchpad\review_2r\`:

| Script | Review area | What it does |
|---|---|---|
| `probe_a.py` | A | evidence mutation matrix |
| `probe_b1.py` | C/D | canonical run → compare state matrix (log: `probe_b1.log`) |
| `probe_b2.py` | B | race barriers |
| `probe_d.py` | D | time-upsampled reference vs CN nt = 401 |
| `probe_e_race.py` | E | browser compare race (results: `race_e2.json`, screenshot `race_e2/after_release.png`) |
| `probe_f.py` | F | browser CSV/JSON export parse (results: `probe_f.json`) |

Every script takes a scratch folder as its first argument and runs with `PYTHONPATH=src` from the repo root.
