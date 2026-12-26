# THERMOSIM AI — Antigravity Independent Verification

**Date:** 2026-12-26 (UTC 04:49–05:05)  
**Worktree:** `E:\Projects_Archive\Historical_Workspaces\thermosim\excellence`  
**Audited Base Commit:** `c0e28b0` (`fix/phase-b-audit`)  
**Audited Claude HEAD:** `9a0deb7` (`fix/engineering-excellence`; PR #4 merged to `origin/master` as `4c2fb5f` per handoff note)  
**Antigravity Fix Branch:** `audit/antigravity-excellence` (branched locally off `9a0deb7`; Claude's `9a0deb7` left untouched; no push or merge)  
**Authoritative Requirements:** `docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md` (MUST-HAVE vs GOOD-TO-HAVE preserved)

---

## Executive Verdict

**Quality: 75.0 / 100** *(Claude self-score: 73.5 → 77.0)*  
**AI Slop: 38.0 / 100** *(lower is better; Claude self-score: 38.5 → 35.0)*  
**Verdict:** **PASS WITH OPERATIONAL BLOCKER & MINOR SCIENTIFIC/DOC CORRECTIONS.**

The core scientific engine, all five pretrained PINN checkpoints (`Case-0`, `1A`, `1B`, `2A`, `2B`), the torch-free Cloud API boundary, real PostgreSQL queue/quota tests, parallel CPU/GPU DDP/inference paths (`9a0deb7`), strict Vercel CSP, and frontend TypeScript/Vitest/Vite production build all pass independent execution. Claude's central `Case-2B` thesis is **scientifically confirmed**: the recorded `2.00 K` error at `t = 10 s` (and `3.58 K` at `t = 5 s`) belongs primarily to the coarse `101×101×201` Crank–Nicolson reference near the suddenly heated wall, not to the network.

However, independent verification uncovered **four concrete discrepancies** Claude missed or introduced:
1. **LIVE OUTAGE (Critical/High operational finding):** `https://thermosim-cloud-api-4dkc.onrender.com/api/health` and `/api/health/live` return **HTTP 502 Bad Gateway (`x-render-routing: no-deploy`)**, contradicting Claude's statement that "the cloud API work[s]" and "answered in 0.9 s". `https://thermosim-ai.vercel.app` serves **HTTP 200 OK** with strict CSP intact.
2. **`Case-2B` `t = 0` Initial-Condition Error Omitted (Fixed on `audit/antigravity-excellence`):** `experiments/pinn/case2b_reference_error.py` used `e[1:].max()` (excluding `t = 0`), yet `README.md` and `validation.py` called `0.71 K` "the network's largest error". At `t = 0`, the network's actual error at the Gaussian hotspot is **`0.86 K`** on `ny = 21` and **`0.91 K`** across the full `101×101` grid. Likewise, from `t ≥ 50 s` onward, `|CN101(ny=101) - CN401(ny=21)|` is `0.10 K` (versus `0.08 K` on `ny = 21`).
3. **Unnecessary CI Ignore (Fixed on `audit/antigravity-excellence`):** `.github/workflows/ci.yml` ignored all of `tests/test_environment_and_specs.py` even though 4 of its 5 tests are portable CPU tests and the sole GPU test is already marked `@pytest.mark.hardware`.
4. **Stale/Inaccurate Claude Report Claims (Documented, Claude's reports preserved untouched):**
   - `docs/engineering-quality/ENGINEERING_QUALITY_FINAL_REPORT.md` states *"checked at `abf3b99`"* and omits commits `3334b3d`, `0ea750c`, and `9a0deb7`.
   - Claude cited *"253 process files"* in `reports/`; actual counts are **405 tracked files (316 tracked `.md` files)** and **438 files on disk**.
   - Claude reported `test_dependencies_lock` failing on `cryptography`; in our read-only `.venv` (`cryptography==50.0.2`, matching `requirements.lock.txt`), all **3/3 tests pass**.

---

## Independent Verification Matrix

| Check | Exact Command / Probe | Exit / Status | Result & Timing |
|---|---|---|---|
| Branch / base cleanliness | `git status --short --branch`, `git log -n 12` | `0` | Clean worktree on `fix/engineering-excellence` @ `9a0deb7`, 5 commits above `c0e28b0` |
| GPU hardware check | `nvidia-smi` + PyTorch CUDA `float64` 512×512 matmul | `0` | RTX 5070 Laptop GPU (`8151 MiB`, `7687 MiB` free), driver `592.27`, `torch 2.14.0+cu130`, `cuda=True`, max `float64` CPU vs GPU diff `1.990e-13`, mem `37.75 MB` alloc / `54.53 MB` reserved |
| Torch-free Cloud API import | `sys.modules['torch'] = None` import check | `0` | `TORCH_FREE_CLOUD_IMPORT_OK` |
| Torch-free CI pytest suite | `sys.modules['torch'] = None` on 13 CI test files (incl. PG queue/quota + CSP + `test_recorded_numbers.py`) | `0` | **73 passed, 5 skipped** in `37.46s` (1 Windows symlink skip + 4 `test_release_zip_verifier.py` skips; both local PostgreSQL tests **PASSED**) |
| Lockfile, env specs, task022 | `pytest -v tests/test_dependencies_lock.py tests/test_environment_and_specs.py tests/test_task022_backend_regressions.py` | `0` | **11 passed** in `7.66s` |
| PINN suite (all 5 checkpoints + XPINN + step-lifted) | `pytest -v tests/test_pinn/` | `0` | **25 passed, 1 warning** in `137.37s` (cuBLAS primary context init warning) |
| Parallel suite (DDP Gloo + prediction + provenance) | `pytest -v tests/test_parallel/` | `0` | **19 passed** in `41.96s` |
| CI `networks-and-backend` collection | `pytest --collect-only -q -m "not hardware" ...` | `0` | **325/331 collected** (6 deselected); **+4** when `test_environment_and_specs.py` is un-ignored |
| Frontend typecheck (standalone) | `npx tsc --noEmit` | `0` | Clean in `8.59s` |
| Frontend unit tests (standalone) | `npm test -- --run` | `0` | **18/18 files, 109/109 passed** in `29.69s` (`38.69s` total) |
| Frontend production build (standalone) | `npm run build` | `0` | Built in `27.78s` (`33.51s` total); `index-irQR0Cdw.js` `365.52 kB` (`106.50 kB` gzip), `plotly-L5j05c04.js` `4,843.01 kB` (`1,468.70 kB` gzip) |
| Live Vercel probe | `curl.exe -sS -I https://thermosim-ai.vercel.app` | `0` | **HTTP 200 OK**, `X-Vercel-Cache: HIT`, strict CSP + HSTS + `X-Frame-Options: DENY` intact |
| Live Render API probe | `curl.exe -sS -i https://thermosim-cloud-api-4dkc.onrender.com/api/health` & `/api/health/live` | `0` | **HTTP 502 Bad Gateway** (`x-render-routing: no-deploy`, `cf-cache-status: DYNAMIC`) |
| Post-fix affected suites (on `audit/antigravity-excellence`) | `pytest -v -m "not hardware" tests/test_recorded_numbers.py tests/test_environment_and_specs.py tests/test_package2s_remediation.py tests/test_package2r_remediation.py` | `0` | **22 passed, 1 deselected** in `24.05s` |
| Post-fix torch-free check | `sys.modules['torch'] = None` on `tests/test_recorded_numbers.py` | `0` | **6 passed** in `3.25s` |

---

## Independent Scientific Verification (`Case-2B` & All 5 Checkpoints)

### 1. `Case-2B` Reference vs Network Error Decomposition

Case-2B (`2D` Carbon Steel plate, `Lx = 0.4 m`, `Ly = 0.3 m`, `t_max = 1000 s`, Gaussian hotspot IC `300 + 100 exp(-((x-0.2)²+(y-0.15)²)/0.005)`, left Dirichlet `350 K`, right Robin `h = 250`, insulated top/bottom, `T_base = 300 K`, `Delta_T_ref = 100 K`, `Fo_max = 0.086541`):

- **PINN `float64` CPU vs GPU max `|diff|`:** `2.274e-13 K`
- **PINN `float64` vs `float32` GPU max `|diff|`:** `9.589e-05 K`
- **Fine CN self-uncertainty (`401×21×1601` vs `201×21×801`, `t ≥ 5 s`):** `0.2216 K` at `t=5.0 s, x=0.0080 m, y=0.0000 m` (matches Claude's `0.22 K`).

| Comparison Grid | Field Compared | Time Window | Max Error | Location | Rel. L2 |
|---|---|---|---|---|---|
| Recorded CN `101×101×201` (`dt=5 s`) | PINN `float64` | all `t` | `3.5792 K` | `t=5.0 s, x=0.008 m, y=0.000 m` | `0.3187%` |
| Recorded CN `101×101×201` (`dt=10 s`, `metrics.json`) | PINN `float64` | all `t` | `2.0013 K` | `t=10.0 s` | `0.3052%` |
| 2× finer CN `201×201×401` (`dt=2.5 s`, full `y=101`) | CN `101×101×201` | all `t` | `1.4940 K` | `t=5.0 s, x=0.004 m, y=0.000 m` | `0.1032%` |
| 2× finer CN `201×201×401` (`dt=2.5 s`, full `y=101`) | PINN `float64` / `float32` | all `t` | `2.0937 K` / `2.0936 K` | `t=5.0 s, x=0.008 m, y=0.000 m` | `0.2781%` |
| 2× finer CN `201×201×401` (`dt=2.5 s`, full `y=101`) | PINN `float64` | `t ≥ 10 s` | `0.6079 K` | `t=10.0 s, x=0.008 m, y=0.000 m` | — |
| Fine CN `401×21×1601` (`dt=0.625 s`, `y=21`) | CN `101×21×201` | `t ≥ 5 s` | `3.1236 K` | `t=5.0 s, x=0.008 m, y=0.015 m` | `0.166%` |
| Fine CN `401×21×1601` (`dt=0.625 s`, `y=21`) | CN `101×101×201` (subsampled `y=21`) | `t ≥ 50 s` | `0.1002 K` | `t=80.0 s, x=0.212 m, y=0.150 m` | — |
| Fine CN `401×21×1601` (`dt=0.625 s`, `y=21`) | PINN `float64` | `t = 0 s` | **`0.8609 K`** | `t=0.0 s, x=0.176 m, y=0.180 m` | — |
| Exact IC (full `101×101`) | PINN `float64` | `t = 0 s` | **`0.9068 K`** | `t=0.0 s, x=0.212 m, y=0.234 m` | — |
| Fine CN `401×21×1601` (`dt=0.625 s`, `y=21`) | PINN `float64` | `t ≥ 5 s` | `0.7071 K` | `t=5.0 s, x=0.216 m, y=0.225 m` | `0.29%` |
| Fine CN `401×21×1601` (`dt=0.625 s`, `y=21`) | PINN `float64` | `t ≥ 10 s` | `0.6028 K` | `t=10.0 s, x=0.212 m, y=0.225 m` | — |
| Fine CN `401×21×1601` (`dt=0.625 s`, `y=21`) | PINN `float64` | `t ≥ 50 s` | `0.4531 K` | `t=150.0 s, x=0.000 m, y=0.000 m` | — |

**Key scientific insight:** `solver_comparison.json` showed `2.094 K` for `Case-2B` PINN against `201×201×401` only because **even `dt = 2.5 s` is under-resolved at `t = 5.0 s`** near the wall-step discontinuity! At `t = 5.0 s` against the `8×`-finer-in-time `401×21×1601` solution (`dt = 0.625 s`), `|PINN - CN401|` drops to `0.7071 K`, confirming Claude's core claim while exposing the omitted `t = 0` IC peak (`0.86 K` on `y=21`, `0.91 K` on full `101×101`).

### 2. All 5 Canonical Checkpoints — Held-Out PDE/IC/BC Residuals & CPU/GPU Parity (`float64`, `seed=12345`)

| Case | `pde_rms` (CPU) | `ic` MSE | `bc` MSE | `|pde_cpu - pde_gpu|` |
|---|---|---|---|---|
| `Case-0` | `1.133e-03` | `1.300e-08` | `4.472e-08` | `3.439e-19` |
| `Case-1A` | `1.542e-02` | `2.017e-04` | `7.337e-05` | `4.093e-18` |
| `Case-1B` | `2.869e-03` | `1.338e-07` | `2.708e-07` | `5.421e-20` |
| `Case-2A` | `1.746e-03` | `3.893e-08` | `1.820e-07` | `9.148e-20` |
| `Case-2B` | `1.338e-02` | `8.236e-06` | `1.184e-05` | `1.789e-18` |

### 3. PS3 Requirements Traceability Distinction

`docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md` accurately separates:
- **MUST-HAVE (`10/10 PASS`):** `REQ-3.1-01/02`, `REQ-3.2-01` (core CLI/engine), `REQ-3.3-MH-01..06`, `REQ-3.4-MH-01..04`, `REQ-3.5-01/02`, `REQ-3.6-01`.
- **GOOD-TO-HAVE (`10 PASS, 1 PARTIAL`):** `REQ-3.3-GH-01` (XPINN/cPINN domain decomposition) remains honestly marked `PARTIAL` (1D sequential prototype only, not exposed in cloud API/UI).

---

## Remaining Limitations

- Live Render Cloud API is currently returning **502 Bad Gateway (`x-render-routing: no-deploy`)** and must be redeployed or investigated in the Render dashboard.
- No `LICENSE` file exists at the repository root (owner decision).
- No physical experimental temperature measurements exist (validation is strictly analytical + refined Crank–Nicolson).
- `reports/` retains 405 tracked files (316 `.md`) because historical checksum/evidence tests reference them.
- `frontend/node_modules` inside this worktree resolves through a junction/symlink into `honest-core/frontend/node_modules` (noted read-only; untouched).
