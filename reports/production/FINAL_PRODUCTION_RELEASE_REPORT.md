# Final Production Release Report — THERMOSIM AI

- **Date:** 2026-12-21
- **Status:** **Deployed and verified in production on 2026-12-21.** Pushed `f6bda94..b4c723a` and then `df0476c..744b94e`, each time with the user's explicit approval ("Push and verify"). CI, Render and Vercel are green on `4ec02af`; see §6, §8, §9 and §10.

## 1. Work completed

| Phase | Outcome |
|---|---|
| A. Audit and baseline | Issue register in `CLAUDE_FINAL_ENGINEERING_AUDIT.md`. Baseline: `f6bda94` plus uncommitted XPINN/cPINN work and docs from earlier sessions. |
| B. Science | XPINN/cPINN maths re-derived and found consistent. One defect fixed: volumetric source silently ignored (F-01). XPINN stays experimental (ADR-034). Canonical checkpoints re-verified 5/5. |
| C. UI/UX | Benchmarks evidence section; worker offline/stale state; preset, schematic, comparison-axis and validation-card fixes. Before/after evidence with axe (`FINAL_UI_UX_QUALITY_REPORT.md`). |
| D. Frontend engineering | Hybrid polling 180 ms → 1 s, plus health refresh; generated, drift-tested benchmark data; tsc clean; Vitest 74/74; build OK. |
| E. Backend | L1 (with worker fresh-URL retry), L2, R2-10, L4 and R2-08 fixed with regression tests. Test-store Windows `resolve()` race fixed. L3 accepted. M1–M4 were already fixed in `09acfb9`. |
| F. Testing | See §3. |
| G. Review | Diff reviewed adversarially. Three important findings (R-01…R-03) and two security findings (R-04, R-05) were all fixed. No CRITICAL or HIGH findings open. |
| H. Release | Four logically separated commits (§2), pushed and verified (§6). Pre-push hardening in §7 is local only. |

## 2. Commits (pushed to `origin/master`)

1. `05bf2c6` feat(pinn): experimental 1D XPINN/cPINN prototype, 3-seed validation and the source-term guard.
2. `9db35f9` fix(backend): L1/L2/L4/R2-10 hardening, worker fresh-URL upload retry, local artifact-store Windows path fix, and tests.
3. `f9f45d4` feat(frontend): recorded benchmark evidence, worker-status UX, UI fixes, CSP `connect-src` restriction, UI evidence capture.
4. `b4c723a` docs(release): ADR-035, README, traceability, runbook, progress, and the campaign and earlier-phase reports.

## 3. Test results (local, Windows 11, RTX 5070 Laptop GPU, Python 3.11, torch 2.14.0+cu130)

| Suite | Result |
|---|---|
| Full pytest (excluding `test_network_separated_pg_e2e.py`, which rewrites protected evidence) | **307 passed**, 0 failed, 650.6 s |
| First full run, before two fixes | 304 passed, 2 failed. (a) A real mobile axe `scrollable-region-focusable` defect in the new tables, now fixed. (b) A Windows `Path.resolve()` race in the test-only artifact store, reproduced in isolation and fixed with a deterministic test. |
| Re-run after the review fixes (`tests/test_hybrid`, CSP, exporter) | 59 passed |
| Vitest | 13 files, **74 passed** |
| `tsc --noEmit` | clean |
| `npm run build` | OK (existing chunk-size warning) |
| Mobile and keyboard E2E (`test_task013_mobile_ux_e2e.py`) | passed |
| UI capture, 6 viewport/theme combos × 5 screens | 0 axe A/AA nodes, 0 px overflow, 0 console errors |
| Checkpoint re-verification | 5/5 SHA match, \|Δ rel-L2\| ≤ 7.2e-9, all gates pass |
| Protected evidence | Specification PDF `7011a8e7…` and `pg_rtx5070_e2e.json` `2526cd6e…` unchanged |

## 4. Deployment impact (what a push would do)

- **Render (cloud API).** Auto-deploys the backend changes. They are torch-free, need no new dependency, and have no schema migration. The `workers.status` CASE only fires on re-registration. The live worker `rtx5070-laptop-01` keeps its key, so it stays `active`.
- **Upload TTL.** The presigned PUT TTL becomes 30 s. The running local worker daemon uses the old upload code until it is restarted: its first PUT starts immediately, so normal uploads are unaffected, but a retry after a slow failed first attempt could hit an expired URL until the worker is restarted on the new code.
- **Vercel (frontend).** The CSP `connect-src` is limited to the Render API and Supabase. These are the only two external origins in the current production bundle (checked in `index-CBI3VHXo.js`).
- **Cost.** $0/month is unchanged: no new services and no R2.

## 5. Remaining limitations

These are listed in `CLAUDE_FINAL_ENGINEERING_AUDIT.md` §2 under "Remaining". Main ones:

- L3 is now resolved locally in `db30f39` (§7), which is **not pushed**; production still has the older behaviour, where a retry works but is not signposted.
- Some older pushed evidence logs contain local Windows paths that include the account name. This is a privacy nit; the name is already public as the commit author. Not rewritten, because history rewriting is forbidden.
- XPINN/cPINN is a 1D experimental prototype only (REQ-3.3-GH-01 `PARTIAL`).
- WCAG conformance is checked automatically only; there was no screen-reader audit.
- Screenshots are from local mode.
- This audit and review were done by the implementing agent, not an independent reviewer.

This report does not claim zero bugs.

## 6. Production verification (2026-12-21, after deploy)

| Check | Result |
|---|---|
| GitHub Actions CI | Run `50792428198` on `b4c723a`: **success** (`frontend-build-and-test`, `cloud-api-torch-free`) |
| Render | Deploy `dep-dckgvoom7kps73apni00` (GitHub deployment `8725443218`), commit `b4c723a`, status **live** (11:39:15 → 11:40:05 UTC) |
| Vercel | Commit status `Vercel: success`, deployment `x1t5VHwQYuGeH9JmiD44uNUK1Gq3`. Serves `index-3p2V-iKI.js`; the *Recorded Benchmark Evidence* section is present in `BenchmarkLab-1v7wkKr2.js` |
| Frontend | `GET https://thermosim-ai.vercel.app/` → 200 |
| CSP header (live) | `connect-src 'self' https://thermosim-cloud-api-4dkc.onrender.com https://lydjkfrldbqlfccjbjck.supabase.co` |
| `/api/health/live` | 200 |
| `/api/health/ready` | 200: `ready`, `hybrid_api`, database `ok`, artifact store `ok`, `worker_status: online`, `active_workers: 1` |
| `/api/health` | 200: `worker_cuda_available: true`, 0 active / 0 queued jobs |
| Public catalog | `GET /api/simulations/cases` → 200 |
| Auth enforcement | `GET /api/simulations` without a token → 401; a forged RS256 token → 401 `invalid_token` |
| CORS | `DELETE` preflight from `thermosim-ai.vercel.app` → 200; from an untrusted origin → 400 |
| Real browser, production page | Every API call (cases, health, system info, case detail) succeeds under the new CSP; **0 CSP violations**. The only console error is the expected signed-out 401 on `/api/simulations` (read-only catalog mode). No worker note shown, which is correct while the worker is online. The page shows source hashes `386e982454d8…` / `d00f6b898fca…`, matching the committed blobs. |
| Cost | No services, plans or add-ons created; Cloudflare R2 not activated; **$0/month** unchanged |

**Not exercised in production:** a signed-in GPU job submission, artifact upload and deletion. These need the owner's OAuth session and would create production data. They are covered by the local hybrid suite (59 passed) and by the H5.7 acceptance.

**Operator note:** restart the local worker daemon (`rtx5070-laptop-01`) on the new code so that a failed upload retries with a fresh presigned URL (R-01). Until then the old worker reuses its first URL, which now expires after 30 s.

## 7. Final pre-push hardening (2026-12-21; pushed afterwards, see §8)

**Local HEAD:** `db30f39` (code) plus the docs commit that adds this section. `origin/master` stays at `df0476c`.

| Item | Result |
|---|---|
| **L3 deletion recovery** | Resolved in `db30f39`. A storage failure during DELETE returns `502 deletion_retry_required` with `details={deletion_pending: true, retry_safe: true, cause}`. History items carry `deletion_pending`, and the UI shows **Retry delete** behind the existing two-step confirm. The retry reuses the idempotent owner-scoped DELETE: cross-owner → 404, the row and quota stay counted until the object is gone, a missing object counts as success, and the audit has one `deletion_requested` and one `simulation_deleted`. No reaper, new endpoint or migration. No production data was touched. |
| L3 regression tests | `test_l3_deletion_recovery.py`, 3 tests × {SQLite, disposable local PostgreSQL}. Success after failure, repeated failure, duplicate request (`already_deleted`), object already gone, an unrelated owner's artifact and quota untouched, 4 concurrent retries (one deletion, bytes freed once). Stable over 3 repeated runs. Vitest +2. |
| Found while testing L3 (F-14) | Under concurrent retries the local test artifact store returned a false 400: Windows resolves a file being deleted to `C:\$Extend\$Deleted\…`. Fixed by resolving only the parent directory. The production S3 store is unaffected. |
| App-level worker-health test | `workerHealthRefresh.test.tsx`, 2 tests. Initial online; offline note appears; back online, the note disappears (no stale status); a failed refresh shows no invented status; no duplicate timers; `clearInterval` on unmount; no 30 s timer and a single `/health` call in local mode. Mutation-checked. |
| Full pytest | **315 passed**, 0 failed, 0 skipped (648.7 s) |
| Hybrid suite | 61 passed |
| Vitest / tsc / build | 78/78 · clean · OK |
| Checkpoints | 5/5 SHA-256 match; outputs unchanged in git; CUDA available on the RTX 5070 Laptop GPU |
| Protected evidence | Specification PDF and `pg_rtx5070_e2e.json` unchanged |
| Security | Secret scan clean on the pushed range and on the local changes; `npm audit --omit=dev` 0 vulnerabilities; `pip-audit` not run (not installed) |
| Git review | 5 pushed + 1 local code commit, each one concern. No `.env*`, keys, `runs/`, `.claude/` (untracked; `launch.json` untouched) or protected files. Review patches exclude author email. |
| Independent review package | `INDEPENDENT_REVIEW_PACKAGE.md` and `review_package/` (range patch, commit patch, SHA-256 manifest). Prepared by the implementer, for Antigravity; not itself independent. |
| **RTX 5070 worker restart** | Done with the owner's approval, after confirming 0 active and 0 queued jobs. Stopped the old-code daemon (started 13:13, before the 16:58 retry change; PIDs 33884/3840/7528). Restarted it with the same command in the app's Terminal panel at 17:50:23. Startup log: `worker_started worker_id=rtx5070-laptop-01 cuda=True gpu=NVIDIA GeForce RTX 5070 Laptop GPU checkpoints=5`. Production `/api/health/ready`: `worker_status: online`, `active_workers: 1`; `/api/health`: `worker_cuda_available: true`. Code: `src/thermosim/worker` is unchanged since `9db35f9` (contains `artifact_upload_retry_fresh_url`) and the process started after it. The fresh-URL retry is verified by `test_worker_retries_failed_upload_with_a_fresh_presigned_url` (passed), not in production, because that would need a production job. Logs: only the startup line; `httpx`/`httpcore` are held at WARNING with the redaction filter, so no URLs, signatures, tokens or keys appear. No production job was submitted and no production data was changed. |

**Verdict: PUSH READY.** Every item of the pre-push brief has passed. The local commits have not been through CI yet; CI runs on push, and production must be re-verified after Render and Vercel deploy.

## 8. Production verification of the pre-push hardening (2026-12-21, after deploy)

Pushed `df0476c..744b94e` (`db30f39`, `7c25d05`, `744b94e`) on the user's "Push and verify". No force push.

| Check | Result |
|---|---|
| GitHub Actions CI | Run `50799831692` on `744b94e`: **success** (`cloud-api-torch-free`, `frontend-build-and-test`) |
| Render | Deploy `dep-dckhkfou01pc73fbll60`, commit `744b94e`, **live** (12:23:27 → 12:24:18 UTC) |
| Vercel | Commit status `Vercel: success`, deployment `AGHpARzawaJyiTiXPLswMwSEMigE`; serves `index-CRUpezxg.js` |
| L3 live | OpenAPI `SimulationHistoryItem.deletion_pending` (boolean, default false) present; the bundle contains `Retry delete`, `Retry deleting` and `deletion_retry_required`. Not exercised with a real failed delete: that would need production data and a storage fault. |
| Health | `/api/health/live` 200; `/api/health/ready` `ready`, database `ok`, artifact store `ok`, `worker_status: online`, `active_workers: 1`; `/api/health` `worker_cuda_available: true`, 0 active / 0 queued |
| Auth | `GET /api/simulations` and `DELETE /api/simulations/{id}` without a token → 401 |
| CORS | `DELETE` preflight from the production origin → 200; from an untrusted origin → 400 |
| CSP | Live `connect-src 'self' https://thermosim-cloud-api-4dkc.onrender.com https://lydjkfrldbqlfccjbjck.supabase.co`. The bundle names only these origins plus its own. |
| Real browser, production page | Header `API v0.2.0`. Cases, case detail, health and system info all 200; the only console error is the expected signed-out 401 on history. 0 CSP violations. No worker note (worker online). |
| RTX 5070 worker | Still running on the restarted new code (since 17:50 local); log shows only the startup line, with no URLs or secrets |
| Cost | No services, plans or add-ons created; R2 not activated; **$0/month** |

**Not exercised in production:** a signed-in GPU job, upload, a real failed-then-retried deletion. They would create production data; they are covered by local tests.

## 9. Final push, CI and production verification brief (2026-12-21)

The brief expected local `744b94e` ahead of `origin/master` `df0476c`. That push had already been made on the previous "Push and verify", so nothing new was pushed for code. This section records the brief's checks against the live HEAD **`2becd42`**.

| Area | Verdict | Evidence |
|---|---|---|
| Push | **PASS** | Branch `master`, local = `origin/master` = `2becd42`. `db30f39`, `7c25d05`, `744b94e`, `2becd42` reachable remotely. GitHub activity shows plain `push` events (`df0476c→744b94e→2becd42`), no force push. Working tree: only the known untracked `.claude/` and `runs_live`/`bench_tmp` dirs. Secret scan of `df0476c..2becd42` clean. Specification PDF `7011a8e7…` and `pg_rtx5070_e2e.json` `2526cd6e…` unchanged; checkpoints 5/5. |
| CI | **PASS** | Run `50800170388` (the only workflow on `2becd42`): `frontend-build-and-test` success, `cloud-api-torch-free` success. `744b94e`: run `50799831692`, both success. |
| Render | **PASS** | `dep-dckhldff3r2c739pbjs0`, commit `2becd42`, live. `https://thermosim-cloud-api-4dkc.onrender.com`: `/api/health/live` 200; `/api/health/ready` database `ok`, artifact store `ok`, `worker_status: online`, `active_workers: 1`; `worker_cuda_available: true`; `/api/system/info` `torch_version: null` (torch-free). |
| Vercel | **PASS** | Production alias `thermosim-ai.vercel.app` → `dpl_ovZ6oeatidkHsxHw8Adokeoo7sxH` (commit `2becd42`, READY, target production). Serves `index-CRUpezxg.js` with the L3 strings. Headers: CSP, HSTS (1 year, subdomains), `X-Frame-Options: DENY`, `nosniff`, `strict-origin-when-cross-origin`, restrictive `Permissions-Policy`. |
| Production security | **PASS** | No token → 401 on `GET /api/simulations`, `DELETE /api/simulations/{id}`, `POST /api/admin/workers/register`. Forged RS256 token → 401 `invalid_token`; `alg=none` token → 401; unsigned worker claim → 401. CORS: trusted-origin `DELETE` preflight 200; untrusted 400 and no `Access-Control-Allow-Origin` on simple requests. CSP `connect-src` = `'self'` + the Render API + Supabase only. Render app logs (12:20 UTC onwards) record only method, path and status: a regex search for bearer tokens, JWTs, `X-Amz-Signature`/`Credential`, private keys, `sb_secret_`, `service_role` and `password=` found nothing. |
| Browser QA | **PASS, with one pre-existing LOW finding** | Real browser on `https://thermosim-ai.vercel.app`. Overview, Simulation Workspace and Benchmarks in dark and light at 1024 px and 375 px (mobile): 0 px page overflow, 0 elements past the viewport edge on mobile, 0 CSP violations, no failed API calls except the **expected signed-out 401** on `/api/simulations` (read-only catalog mode, not a defect). Recorded Benchmark Evidence renders both source hashes and labels DDP as sample-parallel and XPINN as experimental. Results is correctly disabled until a run exists. Worker note absent while the worker is online (correct, not stale). |
| L3 control | Not shown live | The **Retry delete** control only appears on a signed-in owner's run whose storage deletion failed. Producing that would need production data and an injected storage fault, which the brief forbids. Verified instead by the live OpenAPI field `deletion_pending`, the live bundle strings, and the local tests (§7). |
| Worker | **PASS** | Same process since 17:50 local (not restarted again). `online`, CUDA true, RTX 5070, 5 checkpoints at startup and 5/5 SHA match now. One `worker_poll_rejected status=502` at 12:26:10 UTC, the moment Render swapped to `dep-dckhldff3r2c739pbjs0`; it recovered on the next poll. Its log has no URLs, tokens or keys. |
| Cost | **PASS** | No services, plans, add-ons or billing changes; Cloudflare R2 not activated; $0/month. |

**Browser finding B-01 (LOW, pre-existing, not fixed here).** From 1024 px up to roughly 1070 px wide, signed out, the header nav is 45 px wider than its slot. The last tab, *Benchmarks*, is about 40 % hidden behind the Sign-in/theme controls, and the nav's scroll arrows are hidden from the `lg` breakpoint (1024 px) up. The tab still works by keyboard (focus scrolls it into view), by trackpad scroll and from the Overview's *Performance Benchmarks* button. At 1280 px and at mobile/tablet widths the nav fits or shows arrows. `Navbar.tsx` was last changed in `923d2af` (before this campaign). Suggested fix: keep the arrows (or move the nav to its own row) until the `xl` breakpoint.

**B-01 update:** fixed in `4ec02af`, pushed and deployed (see below). The nav scroll arrows are no longer hidden from `lg` up. They still render only while the tabs overflow, so nothing changes where the nav fits. Checked in a real browser (dev server, 1024 px, with a Sign-in-sized element added to the header): the right arrow appears, two clicks or keyboard focus bring *Benchmarks* fully into view, page overflow stays 0. At 1280 px there are no arrows; on mobile the arrows are unchanged (44 px). Vitest 78/78, tsc clean, build OK, `test_task013_mobile_ux_e2e.py` passed. Minor known behaviour, also present on mobile: once an arrow shows, its own 44 px can keep the nav scrollable until the window widens or the page reloads.

**Observation:** for under a second after each page load the header reads *Backend Offline* and the compute card *Unavailable*, until the first `/api/health` response arrives. Pre-existing loading-state wording, not a stale status.

**Not exercised in production:** a signed-in GPU job, an artifact upload, and a real failed-then-retried deletion (these would create or delete production data).

**Final production verdict: PASS.** `2becd42` is live on Render and Vercel, CI is green, and security, browser and worker checks pass. Open items: B-01 and the limitations in §5.

## 10. B-01 nav fix: push and production verification (2026-12-21)

| Check | Result |
|---|---|
| Push | `2d68bb2..4ec02af`, normal push, no force |
| CI | Run `50804376843`: `frontend-build-and-test` success, `cloud-api-torch-free` success |
| Vercel | Production alias `thermosim-ai.vercel.app` → `dpl_GpnDzdcWFBKqWsLNLKtHiQu8H4RM` (commit `4ec02af`, READY); serves `index-DOdhATfQ.js` |
| Render | `dep-dcki0uss728c73cvgtng`, commit `4ec02af`, live (frontend-only change; API redeployed by auto-deploy) |
| Live fix at 1024 px, signed out (real Sign-in button) | Nav overflow 91 px → right arrow shown; 2 clicks bring *Benchmarks* fully into view; clicking it opens the page with Recorded Benchmark Evidence; page overflow 0; 0 CSP violations; only failed request is the expected signed-out 401 |
| Live at 1280 px, signed out | No arrows, nothing hidden, page overflow 0 |
| Health | `/api/health/ready` ready, database and artifact store `ok`, worker `online`, CUDA true, 0 active / 0 queued; CSP `connect-src` unchanged |
| Worker | Same process since 17:50 local. One `worker_poll_rejected status=502` at each Render instance swap (12:26:10, 12:37:53, 12:51:00 UTC, matching each deploy's finish time), each recovered on the next poll; no secrets in the log |
| Cost | $0/month; nothing created or upgraded |
