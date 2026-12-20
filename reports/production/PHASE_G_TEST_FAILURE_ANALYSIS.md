# THERMOSIM AI — Phase G Test Failure Analysis

**Timestamp:** `2026-12-20T23:19+05:30`  
**Phase F Baseline:** Python `271 passed, 8 failed`; Frontend Vitest `69/70 passed` (`1 failed`).  
**Phase G Outcome:** All **9** failures diagnosed, fixed at root cause with zero skips or weakened assertions, and verified passing (`286/286` Python, `72/72` Vitest).

---

## 1. Root Cause Confirmation (Direct Bundle Evidence)

In Phase E.3, `frontend/.env.local` was created containing:
- `VITE_API_BASE_URL=http://127.0.0.1:8000`
- `VITE_SUPABASE_URL=https://lydjkfrldbqlfccjbjck.supabase.co`
- `VITE_SUPABASE_ANON_KEY=<publishable key>`
- `VITE_SUPABASE_OAUTH_PROVIDER=github`
- `VITE_OAUTH_REDIRECT_URI=http://127.0.0.1:5173/`

Both Vitest and `vite build` (invoked by `build_frontend_isolated()` in `tests/_e2e_support.py`) automatically load `frontend/.env.local`. Direct inspection of the leftover Phase F E2E bundles confirmed the exact baked-in strings:

```text
test-artifacts/package5_history/20261220T165906Z-000025efbf941f18/dist/assets/index-WTh1wPGu.js
  MATCHES= ['VITE_API_BASE_URL:"http://127.0.0.1:8000"',
            'VITE_OAUTH_REDIRECT_URI:"http://127.0.0.1:5173/"',
            'VITE_SUPABASE_URL:"https://lydjkfrldbqlfccjbjck.supabase.co"']
  HAS_127_8000= True
```

Identical leakage was confirmed in `test-artifacts/package6_transport/20261220T165941Z-000025f7e052b2ac` and `test-artifacts/task013_pkg_e/20261220T170200Z-000026184b981a50`. Every isolated E2E browser instance tried calling `http://127.0.0.1:8000` (the Phase E.4 `hybrid_api` daemon, which CORS-blocks ephemeral test origins) instead of relative `/api` on its own isolated local test backend port.

---

## 2. Individual Failure Table (All 8 Python E2E + 1 Vitest)

| # | Test | Phase F Failure | Actual Root Cause | Fix Applied | Phase G Result |
| :---: | :--- | :--- | :--- | :--- | :---: |
| 1 | `frontend/src/__tests__/pkceAuth.test.tsx:247` | Missing `auth-unconfigured-badge` | Vitest auto-loaded `frontend/.env.local`, marking Supabase auth configured | `envDir: "./src/__tests__"` in `frontend/vitest.config.ts` | **PASS (`5/5`)** |
| 2 | `tests/test_frontend_e2e.py::test_frontend_real_backend_e2e_and_visual_qa` | Timeout waiting for isolated backend UI | `build_frontend_isolated()` baked `.env.local` `VITE_API_BASE_URL` into E2E bundle | Strip `VITE_*` and pass explicit `""` in `build_frontend_isolated()` (`tests/_e2e_support.py`) | **PASS** *(isolated + full suite)* |
| 3 | `tests/test_package2r_frontend.py::test_package2r_frontend_badges_polling_race_and_csv_provenance` | Same `.env.local` API override leak | `build_frontend_isolated()` baked `.env.local` | Same fix in `tests/_e2e_support.py` | **PASS** |
| 4 | `tests/test_package2s_frontend.py::test_package2s_cross_run_compare_race_and_l1_l5_isolation` | Same `.env.local` API override leak | `build_frontend_isolated()` baked `.env.local` | Same fix in `tests/_e2e_support.py` | **PASS** |
| 5 | `tests/test_package3_frontend_polling.py::test_m3_frontend_truthful_polling_restart_20s_failure_reconnect_and_run_switch` | Same `.env.local` API override leak | `build_frontend_isolated()` baked `.env.local` | Same fix in `tests/_e2e_support.py` | **PASS** |
| 6 | `tests/test_package4_frontend_qa.py::test_package4_accessibility_themes_responsive_and_benchmark_lab` | Same `.env.local` API override leak | `build_frontend_isolated()` baked `.env.local` | Same fix in `tests/_e2e_support.py` | **PASS** |
| 7 | `tests/test_package5_history_e2e.py::test_package5_persistent_history_browser_reload_and_backend_restart` | Same `.env.local` API override leak (bundle inspected directly) | `build_frontend_isolated()` baked `.env.local` | Same fix in `tests/_e2e_support.py` | **PASS** |
| 8 | `tests/test_package6_transport_e2e.py::test_package6_binary_2d_transport_full_resolution_and_comparison_e2e` | Same `.env.local` API override leak (bundle inspected directly) | `build_frontend_isolated()` baked `.env.local` | Same fix in `tests/_e2e_support.py` | **PASS** |
| 9 | `tests/test_task013_mobile_ux_e2e.py::test_task013_mobile_nav_affordances_themes_and_benchmark_context_sync` | Same `.env.local` API override leak (bundle inspected directly) | `build_frontend_isolated()` baked `.env.local` | Same fix in `tests/_e2e_support.py` | **PASS** |

---

## 3. Environment Isolation Verification
- Developer `frontend/.env.local` was **never deleted or renamed**, and both local dev daemons (`127.0.0.1:8000` and `127.0.0.1:5173`) remained running during the full `286/286` pytest run and `72/72` Vitest run.
- Verified on Windows that Python `subprocess` preserves empty-string env vars (`NODE_SEES=""`), unlike PowerShell `$env:VAR=""` which deletes the variable.
- Production `npm run build` behavior is completely preserved (on Vercel, `frontend/.env.local` does not exist; only Vercel dashboard public `VITE_*` variables are loaded).
- Note on local `npm run build`: running `npm run build` locally on a developer machine with `frontend/.env.local` present intentionally bakes `VITE_API_BASE_URL="http://127.0.0.1:8000"` into `frontend/dist/`. Zero secrets appeared in the bundle (`postgres_uri`, `service_role`, `sb_secret_`, private keys, R2/GitHub secrets, AWS keys: all `0` hits).
- **Additional catch in Phase G:** Running `tests/test_hybrid/test_network_separated_pg_e2e.py` uncovered the exact same `.env.local` leak in its custom `build_env` (lines 550–561 did not clear `VITE_SUPABASE_*`, causing Playwright's sign-in button to leave the local mock OIDC server). Fixed by stripping inherited `VITE_*` and passing explicit `""` for `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_SUPABASE_OAUTH_PROVIDER`, and `VITE_OAUTH_SCOPES`. Re-run passed **`1 passed in 121.18s`** (with `reports/task019_evidence/pg_rtx5070_e2e.json` restored via `git restore`).
