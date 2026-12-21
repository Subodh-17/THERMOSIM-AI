# TASK 026 — Staged Replacement & Project Test Verification Results

## 1. Direct Tests on Staged Replacement Checkout (`replacement_staging\THERMOSIM-AI\`)

- **Command:** `$env:PYTHONPATH = "...\replacement_staging\THERMOSIM-AI\src"; .\.venv\Scripts\python.exe -m pytest -q <8 core/backend/hybrid/CSP suites>`
- **Result:** **`35 passed in 18.32s`** (`0` failed, `0` skipped) covering `test_task022_backend_regressions.py` (`3`), `test_analytical_and_crank_nicolson.py` (`7`), `test_energy_conservation.py` (`3`), `test_mms_and_convergence.py` (`5`), `test_frontend_csp.py` (`1`), `test_hybrid_cloud_control_plane.py` (`9`), `test_auth_verification.py` (`3`), and `test_package8_api_cleanups.py` (`4`).
- **Source Content Parity:** All `839/839` tracked files inside `replacement_staging\THERMOSIM-AI` (`923d2af95d9878a3eedb7e4706ff1e32131041e5`) match [`F:\wce 2027 thermosim AI\`](file:///f:/wce%202027%20thermosim%20AI) with `NORMALIZED_CONTENT_DIFFS: []`.

---

## 2. Full Baseline Suite on Identical Active Sources (`F:\wce 2027 thermosim AI\`)

| Verification Suite | Result | Scope |
| :--- | :---: | :--- |
| Full Python Suite (`pytest -q`) | **`266 passed, 1 warning in 593.22s`** | All physics, solvers, PINNs, parallel CPU/CUDA, SQLite/hybrid APIs, live PostgreSQL 18.6, Playwright E2E, `axe-core` accessibility & mobile UX |
| TypeScript (`npx tsc --noEmit`) | **`0` errors** | Frontend strict type checking |
| Frontend Unit/UI (`npm test -- --run`) | **`12/12` files, `70/70` tests in `4.42s`** | Vitest suite (`mobileUxAndBenchmarkSync.test.tsx` in `1824 ms`) |
| Production Build (`npm run build`) | **Clean in `17.64 s`** | Vite production `dist/` bundle |
| Checkpoint Integrity (`Case-0..2B`) | **`5/5` exact `model.pt` SHA-256 match** | Verified `allow_tf32=False` CUDA evaluations + `Case-2A` `89.32×` compute speedup |
| Organizer PS3 PDF (`WCE_Hackathon_2027_PS3.pdf`) | **Verified intact** | `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF` |
| Secret Scan (`git grep`) & Git `fsck` | **`0` secrets / `fsck` exit `0`** | Verified inside `replacement_staging\THERMOSIM-AI` |
