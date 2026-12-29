# THERMOSIM AI — Phase G Full Regression Report

**Timestamp:** `2026-12-20T23:24+05:30`  
**Environment:** Windows 11, Python `3.11.0` (`.venv`), RTX 5070 Laptop GPU (`torch 2.14.0+cu130`, `8150 MB`), Docker `29.8.2`, Node/Vitest `5.1.2`, Vite `6.4.6`. Both local dev daemons (`127.0.0.1:8000` and `127.0.0.1:5173`) and `frontend/.env.local` remained active/intact throughout all test runs.

---

## 1. Test Execution Summary

| Suite / Check | Exact Command | Result | Duration |
| :--- | :--- | :---: | :---: |
| **Scientific Baselines & Torch-Free Import** | `.\.venv\Scripts\python.exe verify_scientific_baseline.py` | **PASS** (PDF + `5/5` checkpoint SHA-256 match; `TORCH_LOADED_BY_CLOUD_API=False`) | <5 s |
| **Storage Quota & Deletion (14 Cases)** | `.\.venv\Scripts\python.exe -m pytest tests/test_hybrid/test_storage_quota_and_deletion.py -v` | **`7 passed`** (`0` failed) | `26.19s` |
| **Full Python Regression Suite** | `.\.venv\Scripts\python.exe -m pytest --ignore=tests/test_hybrid/test_network_separated_pg_e2e.py` | **`286 passed, 1 warning`** (`0` failed) | `1390.20s` |
| **Network-Separated PG 18.6 + RTX 5070 E2E** | `.\.venv\Scripts\python.exe -m pytest tests/test_hybrid/test_network_separated_pg_e2e.py -v` *(followed by `git restore -- reports/task019_evidence/pg_rtx5070_e2e.json`)* | **`1 passed`** (`0` failed) | `121.18s` |
| **Combined Python Total** | All suites above | **`287 passed, 0 failed`** | — |
| **Frontend Typecheck + Vitest + Prod Build** | `Set-Location frontend; npx tsc --noEmit; npm test -- --run; npm run build` | **`tsc` 0 · `13/13` files, `72/72` tests · Build OK** | Vitest `15.40s`, Vite `51.98s` |
| **CSP Hash Verification** | `check_csp_hash.py` against `frontend/dist/index.html` & `frontend/vercel.json` | **PASS** (`'sha256-6t4LpaePd5fKyGuXXUSyV1w2ajIsuEVanvB2ds60iDQ='`) | <1 s |
| **Docker Rebuild & Invariants** | `docker build -f infra/Dockerfile.api -t thermosim-cloud-api:phase-g .` + `docker run --rm` | **PASS** (`UID=10001`, `TORCH_SPEC=None`, `PT_FILES=0`, `JSON_FILES=15`, `MAX_STORAGE_BYTES=891289600`, `HAS_DELETE_ROUTE=True`, fail-closed without env vars) | <30 s |
| **Live Supabase Read-Only Checks** | MCP `execute_sql` + `get_organization` | **PASS** (`schema_migrations=[2, 3]`, `workers/jobs/nonces/audits/bucket_objects = 0/0/0/0/0`, `plan="free"`, `tier="tier_free"`) | <2 s |

---

## 2. Scientific Integrity Verification (Unchanged Baselines)

- the project specification PDF: `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF` (**MATCH**)
- `Case-0/model.pt`: `ad97c249596f86f7b6d21a8d6207e9ded4d49084ee203426d71a4482792fc442` (**MATCH**)
- `Case-1A/model.pt`: `19023c61bb93d593069b3dee9c2e162460738e2ba935841967939d25257fc82f` (**MATCH**)
- `Case-1B/model.pt`: `281d1f6f46f0c331fbc325a020da30a68d121dd37ac31baf3447a96e76198173` (**MATCH**)
- `Case-2A/model.pt`: `4f3faa2575fb99dd8fdbd9d3469fcade625f1febb485ccc4f643baf4544373b3` (**MATCH**)
- `Case-2B/model.pt`: `67861bf81e55c8f69f6c2508d81eae6c2d40b36b0fe7b156ff33412c7a042cc5` (**MATCH**)
- `Case-1C`: remains reference-only (no checkpoint).
- Parallel clarification preserved: Gloo sample-parallel DDP is **not** spatial domain decomposition or XPINN/cPINN.

---

## 3. Security & Bundle Notes
- `frontend/dist` secret scan: `0` hits for PostgreSQL URIs, `service_role`, `sb_secret_`, private keys, R2/GitHub secrets, or AWS keys. Local `npm run build` intentionally auto-loaded developer `frontend/.env.local` (embedding `VITE_API_BASE_URL:"http://127.0.0.1:8000"` locally only; Vercel production builds never have `.env.local`).
- Single warning in pytest: `tests/test_release_zip_verifier.py` intentionally creates a duplicate zip entry to test duplicate rejection (`UserWarning: Duplicate name`).
