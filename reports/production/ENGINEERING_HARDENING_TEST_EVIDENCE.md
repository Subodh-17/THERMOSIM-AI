# THERMOSIM AI — Engineering Hardening Test Evidence

**Date:** 2026-12-21 · **Machine:** Windows 11, Python 3.11.0 `.venv`, RTX 5070 Laptop GPU, torch 2.14.0+cu130, Node (Vite 7 / Vitest 5) · Companion to [`ENGINEERING_HARDENING_RELEASE_REPORT.md`](ENGINEERING_HARDENING_RELEASE_REPORT.md).

Verification levels are kept apart: **local** (§1–§5, this machine), **CI** (§6), **deployment** and **live production readiness** (§7). **Authenticated end-to-end** production verification was **not** performed (§8).

## 1. New and extended tests (local)

| Finding | Test | Result |
|---|---|---|
| IR-MED-01 | `tests/test_hybrid/test_worker_upload_retry.py` — real `httpx` PUT to a local `ThreadingHTTPServer`: success + exact bytes/SHA-256, slow upload within idle timeout, 500/502/503/429 retry with a fresh URL (each URL used once), expired-URL 403 retry, timeout retry, connection refused → exhaustion after 3 distinct URLs, 503 exhaustion, 401/403/400 permanent rejection (1 try, 502 `artifact_upload_rejected`, no URL in message), known-expired URL never sent, API error while requesting a URL not retried | 15 passed |
| IR-MED-01 | `test_hybrid_worker_e2e.py::test_worker_fails_the_job_when_storage_permanently_rejects_the_upload` (job ends `failed`, 1 URL) + existing fresh-URL and lease-renewal tests | 3 passed |
| IR-LOW-01 | `tests/test_hybrid/test_local_artifact_store_links.py` — normal file, missing target, symlink-to-file outside root, junction/symlink to directory (as last component and as parent), dangling link, concurrent write/read/delete | 5 passed, 1 skipped on Windows (file symlink needs Developer Mode; added to the Linux CI job) |
| IR-LOW-02 | `test_l3_deletion_recovery.py` — storage 401 and 403 through the real `R2ArtifactStore` error mapping (503 `deletion_blocked_storage_access`, `retry_safe: false`, quota kept, audited once, other owner 404, success after access fixed, repeat → `already_deleted`), outage 503 → retryable then 404 → completes; SQLite **and** disposable PostgreSQL | 12 passed (incl. 6 pre-existing L3) |
| IR-LOW-02 | `quotaAndDelete.test.tsx` — client surfaces the new code/status/message | passed |
| IR-LOW-03 | `tests/test_hybrid/test_migration_004_audit_index.py` — disposable PostgreSQL 18.6, all migrations applied twice, versions `[2,3,4,5]`, partial index definition, RLS on, 0 policies, `anon`/`authenticated` no SELECT, plan uses the index on 50,000 rows | 1 passed |
| IR-LOW-04 | `tests/test_nav_overflow_e2e.py` (Playwright, Edge) — signed out and signed in at 390/768/1024/1040/1056/1070/1280/1440: no page overflow, arrows match actual overflow, Benchmarks fully visible after clicking the arrow and selectable; 1024→1140→1024 px sweep: nav width and overflow identical in both directions | 1 passed |
| IR-LOW-05 | `workerHealthRefresh.test.tsx` — unknown after 3 consecutive failures (not after 2) and recovery; no overlapping check; late answer after unmount ignored; no idle check while a job is polled; plus the 2 pre-existing tests | 5 passed |
| IR-LOW-06 | `recordedBenchmarks.test.tsx` (4 tests) + tightened `tests/test_recorded_benchmarks_export.py` (2 tests) | 6 passed |

**Mutation checks** (fix reverted, new test run, fix restored): link check disabled → 2 link tests fail; old `Navbar.tsx` → sweep fails with a 44 px width difference at 1064–1104 px (signed out); old `App.tsx` → the 3 new polling tests fail.

## 2. Full regression (local)

| Suite | Result |
|---|---|
| Full pytest (`--ignore=tests/test_hybrid/test_network_separated_pg_e2e.py`), first run | 343 passed, 1 failed, 1 skipped (945.5 s). The failure was `test_postgres_live.py` asserting migration versions `[2,3,4]`; updated to `[2,3,4,5]` for migration 004 (5/5 passed) |
| Full pytest, re-run on the final tree | 343 passed, 1 failed, 1 skipped (1393.5 s, machine under load). The failure was `test_hybrid_worker_e2e.py::test_worker_keeps_renewing_lease_during_slow_artifact_upload`: its spy timestamps a heartbeat when the call starts, after the stage was read, so under load a beat read just before the upload can fall inside the measured upload window. It passed in the first full run and **5/5** in isolated re-runs afterwards; it is recorded here as a timing-sensitive test, not waived or changed |
| Vitest | 15 files, 86/86 passed |
| `tsc --noEmit` | clean |
| `npm run build` | OK (17.7 s) |
| SQLite + disposable PostgreSQL deletion tests | included above (L3 file, both backends) |

## 3. Dependency and security audits

| Check | Result |
|---|---|
| `npm audit --omit=dev` | 0 vulnerabilities |
| `pip-audit 2.10.1` in an isolated scratch virtualenv (project `.venv` untouched) — `infra/requirements-cloud.txt` (production Cloud API) | No known vulnerabilities |
| `pip-audit` — `requirements.lock.txt` (74 pins, `thermosim[all]`) | No known vulnerabilities (`torch +cu130` not on PyPI, not auditable) |
| `pip-audit` — whole local `.venv` (351 packages) | 16 packages / 52 advisories (aiohttp, authlib, dnspython, fastmcp, gitpython, joserfc, langgraph-sdk, oauthlib, opentelemetry-api, orjson, paramiko, pyasn1, pypdf2, soupsieve, tornado, werkzeug). None is in the project's dependency tree, its extras, the lock file or the cloud requirements (checked by walking installed metadata), so none ships or runs in production. Not upgraded. Full output: `hardening_evidence/pip_audit.txt` |
| Secret scan (966 tracked + new files; private keys, AWS key ids, JWTs, S3 signatures, Supabase secret keys, GitHub/API tokens, DB URLs with passwords) | 1 hit: the known synthetic JWT fixture in `tests/test_hybrid/test_worker_log_redaction.py`; 0 real secrets |

## 4. Scientific regression (local, RTX 5070, TF32 off)

Fresh re-evaluation of every committed canonical checkpoint with the project's own `evaluate_pinn_against_reference` and `audit_pinn_energy_convergence` (read-only; `hardening_evidence/reverify_checkpoints.json`). Relative L2 is of ΔT against the reference solution, per case:

| Case | SHA-256 | Matches manifest | Rel. L2 (ΔT) | \|Δ vs recorded\| | Gate | ε_E (gated, Nt 101/201/401) | Gate | Converged | Post-step ε_E | Energy window | Pass |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Case-0 | `ad97c249596f` | yes | 0.0468% | 7.2e-09 | 1% | 1.678e-04 | 0.01 | yes | – | full interval [0, 1] s | yes |
| Case-1A | `19023c61bb93` | yes | 0.1998% | 0 | 2% | 7.192e-03 | 0.01 | yes | – | full interval [0, 1000] s | yes |
| Case-1B | `281d1f6f46f0` | yes | 0.0294% | 1.4e-09 | 2% | 1.751e-05 | 0.005 | yes | – | full interval [0, 2000] s | yes |
| Case-2A | `4f3faa2575fb` | yes | 0.0852% | 5.2e-09 | 2% | 4.000e-04 | 0.01 | yes | – | full interval [0, 1000] s | yes |
| Case-2B | `67861bf81e55` | yes | 0.3052% | 0 | 3% | 4.188e-03 | 0.015 | yes | 3.98e-03 | post-step window t ≥ 20 s (documented caveat kept) | yes |

These are the production HeatPINN checkpoints only. XPINN/cPINN results stay separate and experimental (unchanged recorded comparison: single-domain 0.220% ± 0.081% vs XPINN 0.472% ± 0.051%). Energy-conservation, analytical, Crank–Nicolson and MMS tests are part of the full pytest run. Specification PDF SHA-256 `7011a8e7…a35cf` (both copies) and `reports/task019_evidence/pg_rtx5070_e2e.json` `2526cd6e…` unchanged. No checkpoint, benchmark value or scientific model was changed.

## 5. Not run locally

`tests/test_hybrid/test_network_separated_pg_e2e.py` (excluded to keep the immutable task-019 evidence unchanged); screen-reader audit; Docker rebuild.

## 6. CI verification

Release commit `ae69c44` (pushed `54e130d..ae69c44`, normal push). GitHub Actions run `50823896697`: `frontend-build-and-test` success (Vitest, tsc, build), `cloud-api-torch-free` success. On Linux CI `test_local_artifact_store_links.py` ran **6/6 passed**, including the file-symlink case skipped on Windows. A green CI run is not by itself production verification; see §7.

## 7. Deployment and live production readiness

| Check | Result |
|---|---|
| Render | `dep-dckjimvf3r2c739sf87g`, commit `ae69c44`, **live** (14:36:11 → 14:36:59 UTC) |
| Vercel | `dpl_CeTSZREy1BkjFiG3pQincrWom1zG`, commit `ae69c44`, READY, production; `thermosim-ai.vercel.app` serves `index-DOPbVlJe.js`, which contains the new worker-status text, the overlay arrow classes and `deletion_blocked_storage_access`; the Benchmarks chunk contains "sample-parallel (Gloo)" |
| `/api/health/live`, `/ready` | 200; `ready`, `hybrid_api`, database `ok`, artifact store `ok`, worker `online`, 1 active worker |
| `/api/health`, `/api/system/info` | v0.2.0, worker CUDA true, 0 active / 0 queued jobs; `torch_version` null (API torch-free) |
| Auth | `/api/simulations` without a token → 401 (expected) |
| Headers / CSP | `connect-src 'self' https://thermosim-cloud-api-4dkc.onrender.com https://lydjkfrldbqlfccjbjck.supabase.co`; HSTS, `X-Frame-Options: DENY`, `nosniff` present |
| Live nav, 1024×768 signed out (real Sign-in button) | nav 523 px, 47 px overflow → right arrow; 1 click brings Benchmarks fully into view (before this release: 91 px hidden behind a 44 px narrower nav); Benchmarks opens with Recorded Benchmark Evidence; page overflow 0; 0 CSP violations; only failed request the expected signed-out 401 |
| Retained production data (read-only SQL) | 4 completed jobs, 915,204 committed bytes (unchanged), 0 reserved, 0 deletion-pending |
| Migration state | At first verification `[2,3,4]` (004 not applied). **Applied with the owner's approval** (see §7a) |
| Worker | At first verification still the pre-release process. **Restarted with the owner's approval** (see §7a) |
| Cost | $0/month; nothing created, upgraded or enabled |

No production job, upload, deletion or fault injection was performed.

### 7a. Owner-approved follow-up (2026-12-21, after `68d7cc9` was live)

| Step | Result |
|---|---|
| Pre-check (read-only SQL) | `schema_migrations` `[2,3,4]`, `audit_log` 17 rows, 1 index, owned by `postgres`, RLS on |
| Apply `infra/migrations/004_audit_log_deletion_lookup_index.sql` (exact file statements, one transaction, Supabase project `lydjkfrldbqlfccjbjck`) | Succeeded |
| Post-check (read-only SQL) | `schema_migrations` `[2,3,4,5]`; `CREATE INDEX idx_audit_log_deleted_target_actor ON public.audit_log USING btree (target_id, actor_id) WHERE (action = 'simulation_deleted'::text)`; `audit_log` still 17 rows; RLS on, 0 policies, `anon`/`authenticated` no SELECT; 4 completed jobs, 915,204 committed bytes (unchanged) |
| Worker restart | Pre-check 0 active / 0 queued jobs. Ctrl-C → `worker_shutdown_signal_received`, `shutdown_completed running_futures=0` (20:11:58 local). Same command restarted (20:12:05): `worker_started … cuda=True gpu=NVIDIA GeForce RTX 5070 Laptop GPU checkpoints=5`; new processes run the committed `ae69c44` worker code (tree clean) |
| Production after restart | `/api/health/ready` ready, database and artifact store `ok`, worker `online`, CUDA true, 0 active / 0 queued |

## 8. Verdict

**PASS WITH LIMITATIONS.** All 7 findings are resolved, tested and in production: code `ae69c44` live on Render and Vercel, migration 004 applied to the production database, and the RTX 5070 worker restarted on the new upload client (§7a). Remaining limits are those in the release report §10; authenticated production E2E (signed-in GPU submit, real upload retry, real storage-credential failure) was not performed.
