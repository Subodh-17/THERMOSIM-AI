# Regression and Security Report

**Date:** 2026-12-26  
**Scope:** Independent verification of `fix/engineering-excellence` @ `9a0deb7` and `audit/antigravity-excellence`.  
**Notice:** Code review and automated test execution only — not a live penetration test.

---

## Security Findings & Checks

| Check | Result | Evidence |
|---|---|---|
| Live Vercel security headers (`https://thermosim-ai.vercel.app`) | **PASS** | HTTP `200 OK`; strict `Content-Security-Policy` (`default-src 'self'`, hashed inline theme script only, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`), `Strict-Transport-Security: max-age=31536000; includeSubDomains`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()` |
| CSP hash & rewrite verification | **PASS** | `tests/test_frontend_csp.py` **3/3 passed** inside torch-free suite |
| Torch-free Cloud API isolation | **PASS** | `sys.modules['torch'] = None` import + **73/78 passed** (`5 skipped`) |
| Presigned storage URL exposure | **PASS** | `git grep presigned src/thermosim/backend/` returns only `create_presigned_put`; browser never receives presigned GET URLs |
| Tracked-file secret scan | **PASS** | Regex scan for AWS keys, PEM private keys, `sk-` API keys, and JWTs found **0 real secrets** — only 2 synthetic fixtures in `tests/test_hybrid/test_worker_log_redaction.py:95,125` |
| `dimension=3` API boundary cap | **PASS** | FastAPI `TestClient` returned **HTTP `422`** (`request_validation_error`, `"Input should be 1 or 2"`) |
| Owner isolation & worker replay protection | **PASS** | Verified in `tests/test_hybrid/test_hybrid_cloud_control_plane.py`, `test_auth_verification.py`, `test_storage_quota_and_deletion.py`, and `test_server_solver.py` (incl. real local PostgreSQL) |
| Lockfile consistency (`test_dependencies_lock.py`) | **PASS** | **3/3 passed** (`cryptography==50.0.2`, `torch==2.14.0+cu130`, `pillow==13.0.0` match active `.venv`) |
| Dependency advisories | **NOTED (inherited)** | Claude noted a moderate OSV advisory on `Pillow==13.0.0` in an unused function; `npm audit` reported 0 known issues (neither re-queried against live external OSV/npm registries in this run) |

---

## Live Infrastructure & Regression Findings

| ID | Severity | Status | Finding | Evidence |
|---|---|---|---|---|
| **OPS-01** | **High / Critical (Live)** | **OPEN (External)** | Render Cloud API returns **HTTP 502 Bad Gateway** with `x-render-routing: no-deploy` on both `/api/health` and `/api/health/live` | `curl.exe -sS -i` at `2026-12-26T04:51:08Z` (`rndr-id: e3809d72-4908-457e`). Contradicts Claude's report that "the cloud API work[s]" |
| **SCI-01** | **Medium** | **FIXED** (`audit/antigravity-excellence`) | `Case-2B` comparison caveat and `README.md` reported `0.71 K` as the network's largest error without stating it excludes `t = 0` (`0.86 K` on `ny=21`, `0.91 K` on full `101×101`) or scoping `0.08 K` to `ny=21` (`0.10 K` on full `101×101`) | Verified via `experiments/pinn/case2b_reference_error.py` + `tests/test_recorded_numbers.py` |
| **CI-01** | **Low–Medium** | **FIXED** (`audit/antigravity-excellence`) | `.github/workflows/ci.yml` unnecessarily ignored `tests/test_environment_and_specs.py`, omitting 4 portable CPU tests | Verified with `pytest -m "not hardware" tests/test_environment_and_specs.py` (**4/4 passed**) |
| **DOC-01** | **Low** | **OPEN (Historical)** | Claude's `ENGINEERING_QUALITY_FINAL_REPORT.md` stops at `abf3b99` (omits `3334b3d`, `0ea750c`, `9a0deb7`), cites `253` reports (actual: `405` tracked / `316` `.md` / `438` on disk), and states `test_dependencies_lock` failed on `cryptography` | Preserved Claude's reports untouched; documented in `docs/antigravity-verification/` |
| **OPS-02** | **High (Architectural)** | **OPEN (Blocked)** | Even when Render recovers, live PINN runs depend on a single laptop GPU worker (`$0/month` constraint) | Inherited from Claude finding `T6` |
| **LEGAL-01** | **Medium** | **OPEN (Owner)** | No `LICENSE` file at repository root | Inherited from Claude finding `T8` |

---

## Regression Suite Checks

Zero regressions were observed across:
- Torch-free Cloud API + scientific core + CSP + local PG queue/quota (**73 passed, 5 skipped** in `37.46s`)
- `test_dependencies_lock.py`, `test_environment_and_specs.py`, `test_task022_backend_regressions.py` (**11 passed** in `7.66s`)
- `test_pinn/` (**25 passed, 1 warning** in `137.37s`)
- `test_parallel/` (**19 passed** in `41.96s`)
- Frontend `tsc` (`0`), Vitest (**109/109 passed**), Vite build (`0`)
- Post-fix `test_recorded_numbers.py`, `test_environment_and_specs.py -m "not hardware"`, `test_package2s_remediation.py`, `test_package2r_remediation.py` (**22 passed, 1 deselected** in `24.05s`)
