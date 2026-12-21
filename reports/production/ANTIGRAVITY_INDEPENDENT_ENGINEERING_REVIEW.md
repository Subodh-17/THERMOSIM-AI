# THERMOSIM AI — Independent Engineering Review (Antigravity)

**Reviewer:** Antigravity (independent read-only audit; separate from implementing agent Claude Code)
**Date:** 2026-12-21 (IST / UTC)
**Project Root:** `F:\wce 2027 thermosim AI\`
**Exact Git Range Reviewed:** `f6bda9440b097d695e5c0915894045c738f7397f..54e130d0b1b4588ee1a30c30ec7afbc4198ad2b2` (`HEAD = 54e130d`)
**Note on Review Package Drift:** `reports/production/INDEPENDENT_REVIEW_PACKAGE.md` pins `f6bda94..db30f39`; this review inspects the full actual range through `HEAD` (`54e130d`), which additionally includes `7c25d05`, `744b94e`, `2becd42`, `2d68bb2`, `4ec02af` (`B-01` nav fix), and `54e130d`.

---

## 1. Executive Verdict

**Final Verdict:** **`PASS WITH LIMITATIONS`**

No Critical or High defects were found within the reviewed scope. Core deletion safety, owner isolation, OIDC/JWT validation, Ed25519 worker signing, RLS lockdown, CSP origin pinning, recorded benchmark provenance, and the decision to keep XPINN/cPINN experimental all hold up under independent source inspection and read-only verification. **1 Medium**, **6 Low**, and **5 Informational** findings remain, alongside explicitly documented `BLOCKED`/unverified live checks (`pip-audit`, live authenticated GPU submit/upload/delete/fault-injected L3, live cross-owner `404`, screen-reader audit, Docker live rebuild, Render HTTP access logs).

---

## 2. Exact Git Baseline and HEAD Reviewed

- **Baseline:** `f6bda9440b097d695e5c0915894045c738f7397f` (`docs(production): add H5.5 security hardening and review reports`)
- **HEAD:** `54e130d0b1b4588ee1a30c30ec7afbc4198ad2b2` (`docs(release): record production verification of the B-01 nav fix (4ec02af)`)
- **Commits in `f6bda94..HEAD` (`12` commits):** `05bf2c6`, `9db35f9`, `f9f45d4`, `b4c723a`, `df0476c`, `db30f39`, `7c25d05`, `744b94e`, `2becd42`, `2d68bb2`, `4ec02af`, `54e130d`.
- **Working tree state:** Clean tracked tree; only untracked `.claude/`, `reports/task021_evidence/runs_live/`, `reports/task022_evidence/{bench_tmp,runs_live}/`.
- **Diff stat (`f6bda94..HEAD`):** `88 files changed, 11,189 insertions(+), 301 deletions(-)`.
- **Review-package patch hashes (verified independently via `Get-FileHash`):**
  - `final_range.patch`: `42970C3B1CFD2393C6B0B4E2C2F2DD11E0A473FDE8136AB7FFA93731868C20BF` (**EXACT** match to `MANIFEST.txt`)
  - `final_local_commit.patch`: `9FC0FEA1D56BA75C795151D0BF23B78F1263063D7EE7DBFAC4093B4E4FDBE609` (**EXACT** match to `MANIFEST.txt`)

---

## 3. Review Methodology and Files Inspected

Strictly read-only audit (zero edits to existing project files, zero commits/pushes/deploys/restarts/production mutations; only this report was written).

**Source, config, migration & script files inspected directly:**
- `src/thermosim/backend/`: `artifacts.py` (full, 523 lines), `auth.py` (full, 260 lines), `hybrid_api.py` (diff + routes), `hybrid_repo.py` (`begin_delete_job`, `finalize_delete_job`, `mark_uploading`, `release_upload_reservation`, `_storage_usage_cur`, `_storage_usage_unlocked`, `register_worker`, `set_worker_status`), `hybrid_service.py` (lines 515–620, 1010–1100), `schemas.py` (diff), `core.py` (`worker_lease_s`).
- `src/thermosim/worker/`: `client.py` (full, 206 lines), `runner.py` (diff).
- `src/thermosim/pinn/`: `domain_decomp.py` (diff + earlier full inspection), `experiments/pinn/run_xpinn_validation.py`.
- `infra/`: `migrations/001_hybrid_schema_v2.sql`, `002_lock_down_data_api.sql`, `003_storage_quota_and_deletion.sql`, `DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md` (diff).
- `frontend/`: `public/_headers`, `vercel.json`, `src/App.tsx` (diff), `src/components/Navbar.tsx` (lines 1–250), `ContextStrip.tsx`, `OverviewDashboard.tsx`, `SimulationWorkspace.tsx`, `BenchmarkLab.tsx`, `ComparisonPanel.tsx`, `DomainSchematic.tsx`, `ValidationAssessmentPanel.tsx`, `RecordedBenchmarks.tsx` (full, 179 lines), `src/types/api.ts`, `src/utils/historyState.ts`, `experiments/benchmarks/export_recorded_benchmarks.py` (full, 95 lines).
- **Tests inspected:** `tests/test_hybrid/test_l3_deletion_recovery.py` (full), `test_low_findings.py` (full), `test_hybrid_worker_e2e.py` (diff), `tests/test_frontend_csp.py` (full), `tests/test_recorded_benchmarks_export.py` (full), `tests/test_pinn/test_domain_decomposition_xpinn.py` (full), `frontend/src/__tests__/workerHealthRefresh.test.tsx` (full).
- **Evidence & reports inspected:** `INDEPENDENT_REVIEW_PACKAGE.md`, `CLAUDE_FINAL_ENGINEERING_AUDIT.md`, `FINAL_PRODUCTION_RELEASE_REPORT.md`, `reports/production/final_campaign_evidence/reverify_checkpoints.json`, `reports/production/ui_evidence/after/metrics.json`, `reports/production/ui_evidence/capture_ui.py`, `experiments/benchmarks/outputs/benchmark_results.json`.

**Read-only commands executed independently:**
- `git rev-parse`, `git log`, `git status`, `git diff`, `gh run list`, `gh api repos/.../deployments`
- `pytest -p no:cacheprovider --collect-only -q` (full + hybrid)
- `pytest -p no:cacheprovider` targeted verification (`20 passed, 1 warning in 73.51s`)
- `npx tsc --noEmit` (`0`), `npm test -- --run` (`14/14` files, `78/78` passed in `16.86s`), `npm audit --omit=dev` (`0 vulnerabilities`), `pip show pip-audit` (not installed)
- Tracked-file secret scan (`956` files), SHA-256 checks (`PDF`, `pg_rtx5070_e2e.json`, `5/5` canonical `model.pt` vs `eval_manifest.json`, `final_range.patch`, `final_local_commit.patch`, LF-normalized benchmark JSONs)
- Live read-only HTTPS probes (`GET /api/health/live`, `/api/health/ready`, `/api/health`, `HEAD https://thermosim-ai.vercel.app/`)

---

## 4. Scientific and Mathematical Findings

**Verified facts:**
- `domain_decomp.py` now explicitly guards against `n_subdomains < 2`, non-1D specs, non-Dirichlet BCs, **`problem.source_fn is not None`** (`F-01` verified in `05bf2c6`), and out-of-bounds `x_grid` / `t_grid` coordinates (`predict_grid`).
- Conductive flux interface continuity is normalized by `k_ref = max(max(self.k_sub), 1e-12)`, avoiding `k²` loss scaling blow-up on future multi-material slabs.
- **Does XPINN genuinely satisfy spatial domain decomposition and parallel training?** **No — only spatial decomposition (1D homogeneous Dirichlet, coupled single-GPU training loop).** Each subdomain owns an independent `HeatPINN` and local coordinate map $\xi_m$, distinct from sample-parallel Gloo DDP (`parallel/training.py`). It does **not** train subdomains in parallel across processes/GPUs, which properly supports keeping `REQ-3.3-GH-01` as **`PARTIAL`**.
- **Is keeping XPINN experimental supported by evidence?** **Yes.** Under the warmed-up alternating-order 3-seed RTX 5070 comparison (`Case-0`, `101×101`, `float64`, `800` Adam + `100` L-BFGS), single-domain `HeatPINN` outperforms 2-subdomain XPINN (`rel_l2` `0.220%±0.081%` vs `0.472%±0.051%`, training `10.46 s` vs `28.97 s`, E2E inference `1.25 ms` vs `1.99 ms`).
- **Canonical checkpoints:** Independently verified **`5/5` SHA-256 exact match** against `eval_manifest.json` (`Case-0`..`Case-2B`, `Case-2B` = `67861bf81e55...`). `reverify_checkpoints.json` (at `reports/production/final_campaign_evidence/reverify_checkpoints.json`) records `allow_tf32: false`, `pass: true` for `5/5` cases, max `|Δ rel_l2| = 7.16e-9`.
- **Volumetric heat sources / step discontinuities / `Case-1C`:** `Case-1C` remains explicitly Reference-Only; `domain_decomp.py` rejects `source_fn`.

*(Note: Full `src/thermosim/reference/` and `src/thermosim/pinn/{losses,model}.py` were not re-audited line-by-line in this diff-focused review because they did not change in `f6bda94..HEAD`; verified indirectly via `reverify_checkpoints.json` and prior gates.)*

---

## 5. Backend and Distributed Architecture Findings

**Verified facts:**
- **Deletion lifecycle & quota safety (`hybrid_repo.py:625-703, 1598-1663`, `hybrid_service.py:570-606`):**
  - `begin_delete_job` acquires `pg_advisory_xact_lock(hashtext('thermosim_storage_quota'))` + `FOR UPDATE`, rejects non-owners with `404` and active jobs with `409`, sets `deletion_requested_at = COALESCE(deletion_requested_at, now)`, and writes `deletion_requested` **only when `newly_marked` is true** (no duplicate `deletion_requested` rows on retry).
  - External `artifact_store.delete_object()` runs **outside** the DB lock; `404` is treated as idempotent success in `R2ArtifactStore.delete_object` (`artifacts.py:516`). Failed storage deletes leave `deletion_requested_at` populated and keep quota counted.
  - `finalize_delete_job` re-acquires the advisory lock + `FOR UPDATE`. If the row is already gone and `audit_log` contains `simulation_deleted` for `(simulation_id, owner_sub)`, it returns `already_deleted=True, freed_bytes=0` — **cannot double-free quota or double-audit**.
  - `freed` bytes formula matches `_storage_usage_cur` and `_storage_usage_unlocked` identically across completed, failed, and cancelled states on both PostgreSQL and SQLite.
- **Worker auth & key rotation (`auth.py:164-255`, `hybrid_repo.py:257-263, 1255-1261`):**
  - Cross-plane Bearer headers on worker endpoints rejected with `403`. Nonce replay cache, `±30s` skew window, Ed25519-only PEM validation (`schemas.py:59-71`), and revoked-worker stickiness (`CASE WHEN workers.status = 'revoked' THEN 'revoked' ...`) are all verified in code and tests.
- **Transient 502s during Render deploys:** Observed in worker log (`worker_poll_rejected code=api_error status=502`) during prior deploys and automatically recovered on subsequent polls. (Note: `task-11163` from an earlier turn exited at `17:50 IST` with code `-1`, and a restarted worker is currently live and reporting `worker_status: "online"` at `18:35 IST`.)
- **Verified L3 semantics answer (`INDEPENDENT_REVIEW_PACKAGE.md` Q2):** Returning `502 deletion_retry_required` (rather than `202` with a background reaper) is appropriate for a single-instance `$0/month` free-tier API — it keeps failure explicit, fail-closed, and free of unrequested background storage mutations.
- **Defects found:** See **`IR-MED-01`** (presigned PUT TTL `30s` vs client `60s` timeout / 3× same-URL retry), **`IR-LOW-01`** (local store parent-only resolve symlink escape), **`IR-LOW-02`** (S3 `401/403` wrapped as `retry_safe=True`), **`IR-LOW-03`** (`audit_log` missing `(action, target_id, actor_id)` index), **`IR-INFO-02`** (PEM whitespace reset).

---

## 6. Security Findings

**Verified facts:**
- **JWT / OIDC (`auth.py:60-142`):** Strictly restricted to `("RS256", "ES256", "EdDSA")` (no `HS256`, no `alg=none`); requires `exp`, `iss`, `aud`, `sub`; generic `"Token verification failed."` on decode errors (`L4`); `user_metadata` ignored in `_extract_role`, defaults to `"viewer"`.
- **Supabase RLS & grants (`002_lock_down_data_api.sql`):** RLS enabled on all 5 tables with zero policies and `REVOKE ALL` on tables and sequences from `anon` and `authenticated`.
- **CSP (`_headers`, `vercel.json`, live Vercel `HEAD`):** Both files and live `https://thermosim-ai.vercel.app/` header match identically: `connect-src 'self' https://thermosim-cloud-api-4dkc.onrender.com https://lydjkfrldbqlfccjbjck.supabase.co`, inline script pinned by SHA-256, no `unsafe-inline`/`unsafe-eval` in `script-src`, `object-src 'none'`, `frame-ancestors 'none'`.
- **Secret scan (independently executed over `956` tracked files):** **`0` real secrets** (`3` expected hits: `PHASE_H5_3_1_LOG_REDACTION_REPORT.md` pattern doc + `2` synthetic test fixtures in `test_worker_log_redaction.py`).
- **Dependency audits:** `npm audit --omit=dev` independently returned **`found 0 vulnerabilities`**. **`pip-audit` is NOT installed** (`WARNING: Package(s) not found: pip-audit`) — **not run, NOT claimed passed**.
- **Privacy nit (already disclosed):** Older pushed evidence logs contain local Windows account path strings; no history rewrite requested or performed.
- **Minor findings:** See **`IR-LOW-01`**, **`IR-INFO-01`** (`Unsupported JWT algorithm '{alg}'` reflects untrusted header string in `401` JSON).

---

## 7. Frontend and UX Findings

**Verified facts:**
- `RecordedBenchmarks.tsx` cleanly separates *Inference*, *Training (sample-parallel Gloo DDP)*, and *Spatial domain decomposition (experimental, single process on one GPU, not used in production)*. LF-normalized source SHA-256 prefixes match actual files verbatim (`386e982454d8...` and `d00f6b898fca...`).
- `ComparisonPanel.tsx` uses `constrain: "domain"` on both axes to preserve 1:1 physical aspect without padding axes outside `[0, 0.4]`.
- `OverviewDashboard.tsx` displays `Retry delete` (`role`/aria-label + warning border/color) behind the existing two-step inline confirmation for `deletion_pending` runs.
- `ContextStrip.tsx` displays clear `role="status"` worker offline/stale notes only in `hybrid_api` mode.
- `ui_evidence/after/metrics.json` confirms `0` console errors, `0 px` horizontal overflow, and `0` axe-core violations across 6 viewport/theme combinations × 5 screens (`1440`, `1280`, `768`, `390`).
- **Defects/limitations found:** See **`IR-LOW-04`** (`Navbar.tsx` `44 px` scroll-arrow hysteresis + missing `1024–1070 px` automated capture in `capture_ui.py`), **`IR-LOW-05`** (`App.tsx` idle `30s` health refresh swallows repeated failures silently + overlaps active polling), **`IR-INFO-03`** (`snapIc` rounding edge case), **`IR-INFO-04`** (`ValidationAssessmentPanel` evidence scope hidden on touch devices until expanded). No screen-reader audit performed.

---

## 8. Test-Quality and Evidence Findings

| Check | Reported Claim | Independent Verification Status |
| :--- | :--- | :--- |
| Full Python suite (excl. `test_network_separated_pg_e2e.py`) | `315 passed` | **Collection verified: `315` items** (`pytest -p no:cacheprovider --collect-only`). Full 11-minute runtime execution was **not** re-run in this read-only audit; reported pass is **reported, not re-executed**. |
| Hybrid suite (`tests/test_hybrid/`, excl. `pg_e2e`) | `61 passed` | **Collection verified: `61` items**. Targeted critical subset **re-executed: `20 passed` in `73.51s`** (incl. all `6` L3 SQLite+PostgreSQL tests, `5` L1/L2/L4/F-14 tests, `3` CSP, `2` export, `4` XPINN). |
| Vitest | `14` files, `78/78` | **Re-executed independently: `14/14` files, `78/78` passed (`16.86s`)**. |
| TypeScript (`tsc --noEmit`) | clean | **Re-executed independently: exit `0`**. |
| Production build (`vite build`) | OK | **Not re-run** (would overwrite `frontend/dist/`; reported OK, live Vercel bundle serving). |
| `5/5` canonical checkpoints | Valid, SHA match | **Re-verified independently: `5/5` `True` vs `eval_manifest.json`**; `reverify_checkpoints.json` checked (`max |Δ rel_l2| = 7.16e-9`). |
| `npm audit --omit=dev` | `0` vulnerabilities | **Re-executed independently: `found 0 vulnerabilities`**. |
| `pip-audit` | Not run | **Confirmed NOT installed (`BLOCKED`)**. |
| Secret scan | clean | **Re-executed independently over `956` tracked files: `0` real secrets**. |

**Test-quality gaps identified:**
- `test_worker_retries_failed_upload_with_a_fresh_presigned_url` (`test_hybrid_worker_e2e.py:281-333`) stubs `upload_put_fn`, so it does **not** exercise `WorkerAPIClient.upload_presigned_npz`'s `timeout=60s` / 3× same-URL retry loop (`IR-MED-01`).
- `test_recorded_benchmarks_keep_ddp_and_domain_decomposition_apart` (`test_recorded_benchmarks_export.py:26-32`) only asserts `"DDP" in r["notes"]`, not UI copy (`IR-LOW-06`).
- `test_l3_deletion_recovery.py` does not explicitly simulate `finalize_delete_job` failing *after* S3 `delete_object` succeeds (though code path is idempotent via `404`).

---

## 9. Production-Readiness Findings

Clearly separated verification levels:
- **Local verification:** `315` Python items collected, `20/20` critical subset passed live, `78/78` Vitest passed, `tsc` `0`, `5/5` checkpoints exact, `npm audit` `0`, `956`-file secret scan clean.
- **CI verification (independently confirmed via `gh run list`):** All `8` recent CI runs (`f6bda94` through `54e130d`, latest `50804873835`) **`completed / success`**.
- **Deployment status (independently confirmed via `gh api`):** Render deployment `8727062634` (`master - thermosim-cloud-api-4dkc`) matches `54e130d0b1b4588ee1a30c30ec7afbc4198ad2b2` (`2026-12-21T12:53:00Z`).
- **Live unauthenticated endpoint verification (independently probed at `18:35 IST`):**
  - `GET /api/health/live` → `200 {"status":"ok"}`
  - `GET /api/health/ready` → `200 {"status":"ready","deployment_mode":"hybrid_api","database":"ok","artifact_store":"ok","worker_status":"online","active_workers":1}`
  - `GET /api/health` → `200` (`active_jobs: 0`, `queued_jobs: 0`, `worker_cuda_available: true`)
  - `HEAD https://thermosim-ai.vercel.app/` → `200` with exact pinned CSP (`connect-src 'self' https://thermosim-cloud-api-4dkc.onrender.com https://lydjkfrldbqlfccjbjck.supabase.co`).
- **Authenticated production E2E (NOT re-executed in this campaign or audit):** Signed-in GPU job submission, artifact upload, fresh-URL upload retry, and real failed-then-retried L3 deletion were **not** exercised in production (last authenticated GPU smoke/integrity verification was H5.7).
- **Cost & free tier:** `$0/month` preserved (no R2, no paid add-ons). Render Free cold starts, transient deploy `502`s, Supabase Free inactivity pause/no-PITR, and laptop worker availability remain operational risks.

---

## 10. Performance-Claim Verification

- **`experiments/benchmarks/outputs/benchmark_results.json`:** Independently verified **`20` rows**, ALL `dtype = float32`, ALL `len(warm_samples_s) == 5` (`ZERO_MISMATCH: 0`), `CASE_IDS = ['Case-1A', 'Case-2B']`, LF SHA-256 `386e982454d8021e5f98773a33a5385a7acf4f47cd873c521dc8a48f281d1c86`.
- **`Case-2A` (`89.32×`) check:** Verified **NOT** present in `benchmark_results.json` or `recordedBenchmarks.ts` / `RecordedBenchmarks.tsx` — it is not presented as a training speedup or universal result.
- **Timing boundaries:** `RecordedBenchmarks.tsx` accurately distinguishes compute vs end-to-end, inference vs training, short fixed-budget DDP parity vs canonical checkpoint accuracy, and sample-parallel Gloo DDP vs single-process experimental XPINN/cPINN.

---

## 11. Prioritised Findings Register

| ID | Sev | Location | Evidence / Reproduction | Actual Impact | Recommended Remediation | Status |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| **`IR-MED-01`** | **Medium** | `src/thermosim/worker/client.py:132-156`, `hybrid_service.py:1064`, `core.py:310`, `tests/test_hybrid/test_hybrid_worker_e2e.py:281-333` | `worker_lease_s=30.0` caps presigned PUT TTL at `30s` (not renewed when background heartbeat renews the lease), while `upload_presigned_npz` sets `httpx` `timeout=60.0` and retries `3×` on the **same** URL for `5xx`/`TransportError`. Fresh-URL retry test stubs `upload_put_fn`, bypassing `upload_presigned_npz`. | On slow uplinks (`< ~1 MB/s`) with large `.npz` files (up to `32 MiB`), PUTs can expire mid-upload and fail repeatedly; on `5xx`, the client wastes up to `180s` retrying an expired URL before requesting a fresh one. | Cap `upload_presigned_npz` timeout `<= expires_in_s` (or move URL renewal inside the retry loop on `403`/`5xx`/transport error) and add a test against the real `httpx` retry path (mocking `httpx.Client.put`). | **Independently verified** |
| **`IR-LOW-01`** | **Low** | `src/thermosim/backend/artifacts.py:198-210` | `_safe_path()` resolves only `lexical.parent`; the final path component is appended un-resolved. | If a symlink exists as the final component inside the local artifact dir, it can escape `root_dir`. Production uses S3 (`R2ArtifactStore`), not local FS, and keys are server-generated. | Reject symlinks explicitly (`target.is_symlink()`) after constructing `parent / lexical.name` (preserves Windows delete-pending fix). | **Independently verified** |
| **`IR-LOW-02`** | **Low** | `src/thermosim/backend/hybrid_service.py:591-597` | Catches all `BackendError` from `delete_object` (incl. `502 artifact_store_auth_error` from S3 `401/403`) and returns `deletion_retry_required` with `details.retry_safe=True` and `"retry the deletion"`. | Data integrity/quota remain safe, but retrying cannot resolve rotated/bad S3 credentials and misleads users into repeated retries. | Set `retry_safe=False` / operator-action message when `exc.code == "artifact_store_auth_error"`. | **Independently verified** |
| **`IR-LOW-03`** | **Low** | `infra/migrations/001_hybrid_schema_v2.sql:94-104`, `hybrid_repo.py:632-638, 673-679` | `audit_log` has no index on `(action, target_id, actor_id)`. | Repeat `DELETE` idempotency checks perform sequential scans over `audit_log` (negligible now; degrades at large audit sizes). | Add `idx_audit_log_action_target_actor` in a future migration. | **Independently verified** |
| **`IR-LOW-04`** | **Low** | `frontend/src/components/Navbar.tsx:147-209`, `reports/production/ui_evidence/capture_ui.py:29-36` | Scroll arrows (`w-11`, `44 px`) render inside the same flex row as `<nav>`, shrinking `clientWidth` when toggled on; `capture_ui.py` lacks a `1024–1070 px` signed-out viewport. | Hysteresis keeps arrows visible slightly past the original overflow breakpoint until widened further or reloaded; `B-01` class regressions aren't caught by `capture_ui.py`. | Overlay arrows or switch to two-row nav below `xl`, and add a `1024×768` signed-out entry to `capture_ui.py`. | **Independently verified** |
| **`IR-LOW-05`** | **Low** | `frontend/src/App.tsx:213-223` | Idle `30s` `/api/health` refresh uses `.catch(() => undefined)` and continues running alongside active-job polling refreshes. | Repeated backend outages leave stale `"online"` worker status indefinitely while idle; minor duplicate health request every `30s` during polling. | Track consecutive idle health failures (mark status unknown/stale after e.g. `3` misses) and pause idle timer while polling. | **Independently verified** |
| **`IR-LOW-06`** | **Low** | `tests/test_recorded_benchmarks_export.py:26-32` | `test_recorded_benchmarks_keep_ddp_and_domain_decomposition_apart` only asserts `"DDP" in r["notes"]`. | Does not catch accidental copy drift in `RecordedBenchmarks.tsx` that blurs DDP vs spatial decomposition. | Add a Vitest assertion on `RecordedBenchmarks` rendered copy (e.g., `"sample parallelism"` & `"experimental"`). | **Independently verified** |
| **`IR-INFO-01`** | **Info** | `src/thermosim/backend/auth.py:96` | `Unsupported JWT algorithm '{alg}'.` echoes untrusted header `alg` in `401` JSON. | Very low risk (non-HTML JSON); minor inconsistency with L4 genericized error text. | Return `"Unsupported JWT algorithm."`. | **Independently verified** |
| **`IR-INFO-02`** | **Info** | `src/thermosim/backend/hybrid_repo.py:257-263, 1255-1261` | `workers.public_key_pem <> EXCLUDED.public_key_pem` is whitespace/CRLF-sensitive. | Re-registering the same key with a trailing newline resets `active` → `pending` (fail-closed, inconvenient). | Strip/normalize PEM newlines before storage/compare. | **Independently verified** |
| **`IR-INFO-03`** | **Info** | `frontend/src/components/SimulationWorkspace.tsx:157-163` | `snapIc` rounds `min`/`range` to `10^(round(log10(range))-4)`. | Could silently round fine-precision baselines on high-range specs (e.g. `300.1234` with range `1000` → `300.1`). | Limit snapping to canonical presets or `Math.abs(v - snapped) < 1e-3 * step` tolerance. | **Independently verified** |
| **`IR-INFO-04`** | **Info** | `frontend/src/components/ValidationAssessmentPanel.tsx:72` | `evidenceScopeLabel` hidden behind `expanded` + hover tooltip. | Saves `85 px` on mobile, but touch users without hover must expand cards to see evidence scope. | Acceptable UX trade-off; note in accessibility docs if desired. | **Independently verified** |
| **`IR-INFO-05`** | **Info** | `reports/production/INDEPENDENT_REVIEW_PACKAGE.md:5`, `reverify_checkpoints.json` path | Review package references `f6bda94..db30f39` (predates `4ec02af`/`54e130d`); `reverify_checkpoints.json` lives under `final_campaign_evidence/`. | Minor navigation confusion for reviewers; older pushed logs also hold local Windows account paths (already disclosed). | Update package pointer only if preparing a later release archive. | **Independently verified** |

**Findings Count by Severity:** `0 Critical` · `0 High` · `1 Medium` · `6 Low` · `5 Informational`

---

## 12. Missing Evidence and Blocked Checks

- **`pip-audit`:** **`BLOCKED`** (not installed in `.venv`).
- **Full 315-test pytest re-execution:** **`BLOCKED / NOT RE-RUN`** (read-only audit; `315` items collected, `20` critical targeted tests executed cleanly; full runtime relies on prior reported run).
- **Production `vite build`:** **Not re-run** (avoids overwriting `frontend/dist/`).
- **Authenticated production E2E (GPU submit, S3 upload, fresh-URL retry, live failed-then-retried L3 delete):** **`BLOCKED`** (requires OAuth session and production mutation).
- **Live cross-owner `HTTP 404`:** **`BLOCKED`** (single GitHub account).
- **Render HTTP access logs:** **`BLOCKED`** (no Render MCP/CLI credentials).
- **Docker live rebuild & screen-reader WCAG audit:** **Not performed**.
- **`tests/test_hybrid/test_network_separated_pg_e2e.py`:** Excluded to protect immutable `reports/task019_evidence/pg_rtx5070_e2e.json`.

---

## 13. Final Acceptance Recommendation

**Accept `54e130d` as `PASS WITH LIMITATIONS`** for the current `$0/month` hackathon/demo production release: no Critical or High defect was found, all MUST-HAVE scientific/security/isolation properties hold, and live production endpoints + CI are healthy.

**Before any high-volume or slow-uplink multi-user rollout**, prioritize fixing **`IR-MED-01`** (upload client timeout/fresh-URL retry alignment) and **`IR-LOW-02`** / **`IR-LOW-03`** (`artifact_store_auth_error` retry wording and `audit_log` index), and run `pip-audit` in a clean environment.

**Stopped cleanly after producing this report — no code or production changes were made.**
