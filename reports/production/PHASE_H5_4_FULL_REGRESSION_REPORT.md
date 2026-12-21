# Phase H5.4 — Full Regression Report

**Date:** 2026-12-21 (IST / UTC)
**Branch / Published HEAD:** `master` @ `5ad66d2cfcaee7b529cf5610d15cf04db10de831`
**Fix Commit Live on Render:** `0bf23548590b485ccd29e9cdb797d5d741e8d70f`
**Verdict:** **`PASS WITH DOCUMENTED LIMITATIONS`** *(zero test failures across all executed suites; `test_network_separated_pg_e2e.py` excluded to protect committed evidence; Docker daemon unavailable in this session)*

---

## 1. Pre-Test Safe Baseline

- **Branch:** `master`
- **HEAD:** `5ad66d2cfcaee7b529cf5610d15cf04db10de831`
- **Pre-existing uncommitted files (preserved untouched):**
  - Modified: `PROGRESS.md`, `PROJECT_CONTEXT.md`, `reports/production/DEPLOYMENT_CHECKLIST.md`, `reports/production/DEPLOYMENT_STATUS.md`
  - Untracked: `reports/production/PHASE_H5_3_{3_DELETION_VERIFICATION,COST_AND_FREE_TIER,FINAL_VERIFICATION,SECURITY_AND_OWNERSHIP}_REPORT.md`, `reports/task021_evidence/runs_live/`, `reports/task022_evidence/bench_tmp/`, `reports/task022_evidence/runs_live/`
- **Protected file check:** `tests/test_hybrid/test_network_separated_pg_e2e.py:606` overwrites `reports/task019_evidence/pg_rtx5070_e2e.json` and was therefore **excluded** via `--ignore=tests/test_hybrid/test_network_separated_pg_e2e.py`.
- **No `git clean`, `reset`, `stash`, or destructive cleanup was performed.**

---

## 2. Full Backend & Full-Stack Python Regression (`pytest`)

- **Command:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest --ignore=tests/test_hybrid/test_network_separated_pg_e2e.py -ra --tb=short
  ```
- **Result:** **`289 passed, 0 failed, 0 skipped, 1 warning in 608.77s (0:10:08)`**
- **Exit code:** **`0`**
- **Warning (`1`):** Harmless intentional `UserWarning: Duplicate name: 'THERMOSIM_AI_FINAL_RELEASE/README.md'` inside `tests/test_release_zip_verifier.py::test_verifier_rejects_duplicates_unsafe_paths_forbidden_secrets_and_missing_required`.
- **Notable suites included and passing:**
  - Analytical & Crank–Nicolson parity (`Case-0`, `1A`, `1B`, `1C`, `2A`, `2B`)
  - Backend API routes, validation, scientific integration, binary transport, bind security, `test_task022_backend_regressions.py`
  - Hybrid cloud control plane, auth verification, R2/S3 storage, storage quota/deletion/CORS `DELETE`, worker log redaction, worker E2E
  - PINN autograd/losses, step-lifted integration, all `5/5` canonical checkpoint scientific & conservation gates (`Case-0`, `1A`, `1B`, `2A`, `2B`)
  - Parallel computing & benchmark tests
  - Release ZIP verifier & test-infrastructure tests (`test_retained_historical_qa_evidence_is_unchanged`)
  - Playwright E2E (`test_task013_mobile_ux_e2e.py` and frontend E2E tests)
- **Raw log path:** `C:\Users\Subodh\.gemini\antigravity\brain\eabaf5d7-8b54-4ffe-a490-939e4b4f88c5\scratch\h54_pytest_full.log`
- **Excluded (1 test file):** `tests/test_hybrid/test_network_separated_pg_e2e.py` (would overwrite `reports/task019_evidence/pg_rtx5070_e2e.json`). *(Last verified `1/1` passed in Phase G.)*

---

## 3. Frontend Regression

Run inside `frontend/` (`task-10947`):

| Check | Command | Exit Code | Result |
| :--- | :--- | :---: | :--- |
| TypeScript | `npx tsc --noEmit` | **`0`** | Clean |
| Unit / component suite | `npm test -- --run` | **`0`** | **`13/13` test files, `72/72` tests passed** in `47.11s` (`Vitest v5.1.2`) |
| Production build | `npm run build` | **`0`** | Built in `18.23s` (`index-nHr_cF6l.js` `358.51 kB` / `104.15 kB` gzip; `plotly` chunk `4,843.01 kB` / `1,468.70 kB` gzip) |
| Production dependency audit | `npm audit --omit=dev` | **`0`** | **`found 0 vulnerabilities`** |

---

## 4. Docker & Deployment Checks

- **Docker daemon:** **`NOT VERIFIED` live** — Docker Desktop daemon was not running (`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`).
- **Static audit of `infra/Dockerfile.api` & `infra/requirements-cloud.txt`:**
  - Base image `python:3.11-slim`, non-root user `thermosim` (`UID 10001`, `GID 10001`, `/usr/sbin/nologin`).
  - **Torch-free:** `infra/requirements-cloud.txt` pins `numpy`, `scipy`, `pydantic`, `psutil`, `fastapi`, `uvicorn[standard]`, `httpx`, `psycopg[binary]`, `PyJWT`, `cryptography==50.0.2` (zero `torch`, zero `.pt`/`.npz` copied).
  - **Dynamic `PORT`:** `CMD ["sh", "-c", "uvicorn thermosim.backend.app:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]`.
  - **Healthcheck:** probes `/api/health/live` on `${PORT:-8000}`.
- **Python `pip-audit`:** **`NOT VERIFIED`** (`pip-audit` is not installed in `.venv`).

---

## 5. Read-Only Production Smoke Checks

- Vercel `https://thermosim-ai.vercel.app/`: **`200`** (`len=1202`, `CSP=True`, `HSTS=True`)
- Render `/api/health/live`: **`200`** (`{"status":"ok"}`)
- Render `/api/health/ready`: **`200`** (`database="ok"`, `artifact_store="ok"`, `worker_status="online"`, `active_workers=1`)
- Render `/api/system/info`: **`200`** (`torch_version=null`, `cuda_available=true`, `NVIDIA GeForce RTX 5070 Laptop GPU`)
- `GET /api/simulations` (unauth / forged): **`401 unauthorized`** / **`401 invalid_token`**
- CORS preflight: trusted `POST` **`200`**, trusted `DELETE` **`200`** (`ACAM=GET, POST, DELETE, OPTIONS`, `ACAC=None`), untrusted `DELETE` **`400 Disallowed CORS origin`** (`ACAO=None`)
- Private S3 retained artifacts: `Case-0` (`d1db3b0146454726`) `HEAD=18680 READ=18680 LEN_OK=True SHA_OK=True`; `Case-2B` (`a969fae22fda4e6a`) `HEAD=438922 READ=438922 LEN_OK=True SHA_OK=True`; deleted `7a747a57293c470b` **`404 artifact_not_found`**
- Supabase DB counts: `jobs=2`, `workers=1`, `audits=11`, `objs=2`, `obj_bytes=457,602`

---

## 6. Post-Test Baseline Integrity

`git status --short` matched the pre-test baseline identically (`0` unintended modified or untracked files created by tests). All protected evidence and checkpoint SHA-256 hashes matched identically before and after `pytest` (see `PHASE_H5_4_SCIENTIFIC_INTEGRITY_REPORT.md`).
