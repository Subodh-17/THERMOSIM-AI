# TASK 020 — Finding-to-Fix Matrix (Phase 5)

Source of findings: `reports/TASK_020_CLAUDE_REVIEW_ROUND_1.md` (a fresh-context Claude subagent launched by the
implementer — **not** an external Claude Code Pro review), plus one finding from the Phase 4 gates (DEP-1).
"Fail-first" means the new test was run against the old code and failed before the fix was applied.

| ID | Severity | Status | Fix (files) | Test / evidence |
|---|---|---|---|---|
| R1-SEC-1 | **Critical** | **FIXED** | `infra/migrations/002_lock_down_data_api.sql`: RLS enabled on all 5 tables (no policies), `anon`/`authenticated` revoked from tables and sequences; runbook: apply 001 then 002, connect as owner | `test_postgres_live.py::test_live_postgres_supabase_anon_and_authenticated_roles_are_locked_out` (fail-first: passes only with 002); control-plane test asserts every `CREATE TABLE` in every migration has RLS |
| R1-SEC-2 | **High** | **FIXED** | `frontend/src/auth/pkceAuth.ts`: Supabase mode no longer sends or requires `state`; the stored transaction must be < 10 min old; OIDC mode still requires and checks `state`; a forged returned state is rejected in both modes | `pkceAuth.test.tsx` (fail-first: 2 fail on old logic; 5/5 pass after) |
| R1-ARCH-1 | Medium | **FIXED** | `src/thermosim/worker/runner.py`: heartbeat thread keeps running (stage `uploading`) until upload and submit finish | `test_hybrid_worker_e2e.py::test_worker_keeps_renewing_lease_during_slow_artifact_upload` (fail-first) |
| R1-ARCH-2 | Medium | **FIXED** | `src/thermosim/backend/app.py`: reaper body moved to `_reap_once()`, run with `asyncio.to_thread` | Existing hybrid suite (reaper paths) passes; no dedicated timing test |
| R1-ARCH-3 | Medium | **PARTIALLY FIXED** | `hybrid_repo.py`: `connect_timeout=10`, `SET statement_timeout='15s'`, `SET lock_timeout='10s'` after connect (pooler-safe) | `test_live_postgres_repo_connection_has_bounded_timeouts`. **Remaining:** one connection behind a lock still serialises requests; a stall is now bounded to 15 s. Acceptable for the hackathon load (single worker, few users); a pool is the upgrade path. |
| R1-SEC-3 | Medium | **FIXED** | `auth.py`, `core.py`, `app.py`: users without `thermosim_role` get `THERMOSIM_OIDC_DEFAULT_ROLE` (default `viewer`); `authenticated` no longer maps to `runner`; frontend no longer infers `runner` | `test_auth_verification.py::test_signed_in_user_without_thermosim_role_defaults_to_viewer` (viewer GET 200, POST run 403) |
| R1-ARCH-4 | Medium | **OPEN — DOCUMENTED** | Runbook: removed the unsafe R2 "delete after 7 days" rule (it would delete live results); only abort-incomplete-multipart remains; reaper handles orphans | Hybrid result retention is a documented gap (`DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md`). Not needed until a deployment exists. |
| R1-SCI-1 | Medium | **FIXED** | `validation.py::build_compare_limitations` (torch-free) shared by `services.py` (local) and `hybrid_service.py` (hybrid); identical text | Worker E2E asserts custom-override caveats appear in hybrid `/compare`, canonical returns `[]`; local suite unchanged |
| R1-SEC-4 | Medium | **FIXED** | `frontend/public/_headers`: strict CSP (`script-src 'self'` + sha256 of the inline theme script, `object-src 'none'`, `frame-ancestors 'none'`) | `tests/test_frontend_csp.py` (hash matches `index.html`); real-browser probe 0 violations incl. Plotly 3D; negative control 1 violation. **Residual:** tokens stay in `sessionStorage` (mitigated by CSP, not eliminated). |
| R1-UI-1 | Medium | **FIXED** | `BenchmarkLab.tsx`: explains that a single cold run on 10,201 points is not the 1,000,000-point headline measurement (84.06×); no values changed | Visual QA screenshots; Vitest |
| R1-UI-2 | Low | **FIXED** | Speedup cell neutral; warning tone below 1×, pass tone otherwise, with tooltip | Visual QA |
| R1-UI-3 | Low | **FIXED** | `DomainSchematic.tsx`: larger plate/labels (12.5–13 px), two-line side labels | Visual QA 1440/390 |
| R1-UI-4 | Low | **FIXED** | `PlotlyChart.tsx`: narrow containers get title clearance below the mode bar | Mobile probe: mode bar bottom 372.7 < title top 381.8 |
| R1-UI-5 | Low | **FIXED** | Offline Overview shows "—" / "Not reported (backend unavailable)", hides guardrails; client error text explains 5xx without an API body | `components.test.tsx` offline assertions |
| R1-UI-6 | Low | **FIXED** | Overview cards show units (`m`, `s`) for SI cases | `components.test.tsx` ("1 m", "2000 s") |
| R1-UI-7 | Low | **FIXED** | Workspace has an `<h1>` | axe `page-has-heading-one` clean in all 34 screenshots |
| R1-UI-8 | Low | **FIXED** | `ContextStrip` shows "Results not loaded · open this run from Session History" when the run completed but results are not loaded | `contextStrip.test.tsx` |
| R1-ARCH-5 | Low | **FIXED** | `count_jobs()` on both repositories; `/api/health` reports real queued/active counts | `test_hybrid_health_reports_real_queue_counts` |
| R1-SEC-5 | Low | **DEFERRED** | — | JWKS refetch on unknown `kid` and per-process rate limits are documented limits; single API instance in the deployment plan. |
| R1-SEC-6 | Low | **FIXED** | `worker/crypto.py`: key file created with `O_CREAT` mode `0o600` (no permission race) | `test_worker_private_key_is_written_owner_only` (POSIX; on Windows the file inherits the user-profile ACL) |
| R1-INFRA-1 | Low | **FIXED** | Dockerfile HEALTHCHECK uses `$PORT`; `requirements-cloud.txt` exact pins | Cloud set resolves on Linux/py3.11 (31 packages, no torch); image build itself BLOCKED (Docker daemon) |
| R1-REPO-1 | Low | **FIXED** | README: 12 `file:///F:` links → repository-relative | Release ZIP verifier: 0 `file:///`, 0 broken relative links |
| R1-REPO-2 | Low | **PARTIALLY FIXED** | `.gitignore`: deliverables ZIPs, PPT kit folder, slide previews never published; release ZIP excludes superseded candidate arrays | Superseded candidate `fields.npz`/`model.pt` (61 MB) stay in Git: they are already in history, removing them from the tip would not shrink the repository, and history rewrite is forbidden. |
| R1-REPO-3 | Low | **PARTIALLY FIXED** | CI cloud job now also runs the torch-free scientific core (analytical/CN, energy, MMS) and the CSP test | Verified in a fresh torch-free venv: 28 passed. **Deferred:** ruff `F` cleanup (43 findings, mostly unused imports in tests) and a Postgres service job in CI (live PG tests use a local `initdb` cluster). |
| PERF-1 (Phase 4) | Low | **FIXED** | `app.py`: local startup pre-warm also calls `torch.cuda.is_available()` (first call = CUDA driver init, 72–80 ms) so the first `/api/health` does not stall | `test_u3_fifty_concurrent_waiters…` in isolation: health 95–113 ms before (same at baseline `753b4b2`), 4–23 ms after; see `TASK_020_FINAL_TEST_EVIDENCE.md` §2a |
| DEP-1 (Phase 4) | High (known CVEs in locked packages) | **FIXED** | cryptography 50.0.2, certifi, filelock, jinja2, pillow, pytest, setuptools upgraded in lock / pyproject / cloud pins | pip-audit: lock 0, cloud set 0 (was 105 and 7) |

Totals: Critical 1/1 fixed; High 2/2 fixed (incl. DEP-1); Medium (8): 6 fixed, 1 partially fixed, 1 open-documented (R1-ARCH-4);
Low (14 from Round 1): 11 fixed, 2 partially fixed, 1 deferred; plus PERF-1 (Low, Phase 4) fixed. No Critical or High finding is open.
