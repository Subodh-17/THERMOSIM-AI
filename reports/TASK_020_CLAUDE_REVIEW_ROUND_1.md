# TASK 020 — Claude Review Round 1

Reviewer: fresh-context Claude subagent launched by the implementing Claude Code session (not an external Claude Code Pro instance).

Date: 2026-12-16. Repository state reviewed: branch `master`, HEAD `753b4b2` plus the uncommitted TASK 017–019 working tree. The only file this review created inside the project is this report. All scratch scripts, builds, logs and screenshots are under `C:\Users\Subodh\AppData\Local\Temp\claude\s\575115057217\scratchpad\t020\round1\` (shortened below to `<scratch>`).

---

## 1. Scope and method

What I actually ran (all from the project root unless noted, using `.venv\Scripts\python.exe`):

| Purpose | Command / tool | Result |
|---|---|---|
| PDF integrity | `sha256sum WCE_Hackathon_2027_PS3.pdf` | `7011a8e7…7a35cf`, matches |
| PDF content | `pypdf` text extraction (2 pages) | The PDF prescribes no equations, materials or cases. Scientific review is therefore about internal consistency. |
| Moved-code equivalence | `git show HEAD:src/thermosim/pinn/{model,evaluate}.py` vs `physics/step_specs.py`, AST compare (`<scratch>/astcmp.py`) | `StepLiftParams`, `resolve_step_lift_params`, `validation_axes`, `energy_window_start`: all **IDENTICAL** |
| Checkpoint re-verification | `reports/task011_evidence/scientific_and_performance/reverify.py <scratch>/reverify.json` | **ALL PASS** 5/5; SHA match for every case; fresh vs recorded rel-L2 diff ≤ 7.2e-9 |
| Torch-free cloud boundary | `<scratch>/imports.py` (torch, matplotlib, hypothesis, playwright set to `None` in `sys.modules`) and `<scratch>/ci_sim.py` (pytest with torch blocked) on `tests/test_hybrid/test_hybrid_cloud_control_plane.py tests/test_hybrid/test_auth_verification.py` | Imports OK; **9 passed** |
| Worker E2E | `pytest tests/test_hybrid/test_hybrid_worker_e2e.py` | 1 passed |
| Frontend static checks | `npx tsc --noEmit`, `npx vitest run` (in `frontend/`) | tsc exit 0; vitest **68/68** passed (12 files) |
| Dependency audit | `npm audit --omit=dev` | 0 vulnerabilities |
| Lockfile consistency | node script comparing `package.json` and `package-lock.json` root | consistent (so `npm ci` in CI should not fail on a mismatch) |
| Lint (informational) | `ruff check --select F --isolated src/thermosim` | 17 F-findings (see R1-REPO-3) |
| Supabase Auth behaviour | read-only `gh api repos/supabase/auth/contents/...` (`external.go`, `verify.go`, `custom_oauth_admin.go`, at supabase/auth commit `18b398b544`) | see R1-SEC-2 |
| Secret scan | `grep -rIlE` for private keys, AWS/GitHub/OpenAI tokens, JWTs, DSNs with passwords; `find` for `*.pem`, `*.key`, `.env*` (excluding node_modules/.venv/.git) | Only placeholder templates; no credentials found |
| Repo payload | `git ls-files` size sum; untracked-not-ignored sizes | 108.3 MB tracked (643 files); 34.7 MB untracked not ignored |
| **Real browser** | Built `frontend` with `node node_modules/vite/bin/vite.js build --outDir <scratch>/dist --emptyOutDir`. Started the local backend (`python -m thermosim.backend --port 18731`, `THERMOSIM_RUNS_DIR=<scratch>/runs`) and `vite preview --outDir <scratch>/dist --port 18732` from `<scratch>/launch.py`. Drove them with Python Playwright, Edge (`msedge`) headless (`<scratch>/ui_audit.py`, `<scratch>/ui_audit2.py`, `<scratch>/ui_err.py`). Injected axe-core 4.14 from `frontend/node_modules`. | 30 screenshots in `<scratch>/shots/`; raw data in `<scratch>/ui_audit.json` and `<scratch>/ui_audit2.json` |

What the browser session covered:
- Viewports 1440×900 and 390×844 (mobile, touch, DPR 2), dark and light themes.
- Real canonical runs on the pretrained PINN: Case-2A on desktop (4.35 s from click to results), then Case-2B on mobile (4.39 s).
- Results tabs opened: Heatmap & Animation, Scientific Charts, PINN vs Reference (with a live reference comparison), and Metadata & Export.
- One live benchmark run: Case-1A on 3 backends.
- Overview history; keyboard Tab focus probe of 12 stops; Plotly layout introspection of axis titles, colorbars and legends.
- Backend-down state: I killed my backend and reloaded the page.

Process hygiene: I stopped only the processes I started, using `taskkill /T` on the launcher PIDs (backend python 41248, child 32308; vite node 34108, child esbuild 37784). I did not touch PID 41084 or any other process.

---

## 2. Findings table (severity-sorted)

| ID | Sev | Title | Location |
|---|---|---|---|
| R1-SEC-1 | **Critical** | Supabase schema has no RLS and no revokes. With the public anon key, anyone can read and write `jobs`, `workers` and `audit_log` through PostgREST, which includes enrolling a rogue "active" worker. | `infra/migrations/001_hybrid_schema_v2.sql` (whole file); `infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md:21` |
| R1-SEC-2 | **High** | Supabase PKCE sign-in can never succeed. Supabase never returns the client `state`, so every callback fails the CSRF check. | `frontend/src/auth/pkceAuth.ts:265,313-315` |
| R1-ARCH-1 | Medium | The worker stops heartbeating before the artifact upload, and the 30 s lease is not renewed during the PUT. A slow uplink therefore leads to requeue, a 409, a rerun, and finally `worker_lost`. | `src/thermosim/worker/runner.py:194,258`; `client.py:134`; `hybrid_repo.py:499-528,649-720` |
| R1-ARCH-2 | Medium | The hybrid reaper runs blocking Postgres calls and R2 HTTP DELETEs directly on the asyncio event loop. | `src/thermosim/backend/app.py:171-185` |
| R1-ARCH-3 | Medium | The Postgres repository uses one connection behind a global lock, with no connect or statement timeouts. One stalled query freezes every endpoint, including `/health/ready`. | `src/thermosim/backend/hybrid_repo.py:146-188` |
| R1-SEC-3 | Medium | Every authenticated identity defaults to `runner`. With Supabase GitHub OAuth, any GitHub user can use the RTX 5070 and the R2 quota. | `src/thermosim/backend/auth.py:55-58,72` |
| R1-ARCH-4 | Medium | Hybrid mode has no result or job retention: `results_expired` is never set. The runbook's R2 "delete orphaned keys = 7 days" rule would silently break completed results. | `hybrid_service.py:448-449`; `hybrid_repo.py` (no writer); runbook `:22` |
| R1-SCI-1 | Medium | Hybrid `/compare` drops every scientific limitation and the coarse-vs-validated block that local mode reports for the same comparison. | `src/thermosim/backend/hybrid_service.py:764,772` vs `services.py:2113-2133` |
| R1-SEC-4 | Medium | No Content-Security-Policy, while the access and refresh tokens sit in JS-readable `sessionStorage`. | `frontend/public/_headers`; `frontend/src/auth/pkceAuth.ts:37,171-182` |
| R1-UI-1 | Medium | The live Benchmark Lab default shows the GPU 0.63× slower and threads 1.10× (one cold sample, 10,201 points), contradicting the README's headline 84×. | `frontend/src/components/BenchmarkLab.tsx:76`; README:17 |
| R1-UI-2 | Low | The speedup value is always coloured "pass" green, even when below 1×. | `frontend/src/components/BenchmarkLab.tsx:588` |
| R1-UI-3 | Low | Domain schematic labels render at 7.5–8.7 px effective size. | `frontend/src/components/DomainSchematic.tsx:168-183` (SVG scaled down) |
| R1-UI-4 | Low | On mobile, the Plotly modebar overlaps the plot title. | screenshot `m_dark_03_results_case2b.png` |
| R1-UI-5 | Low | Backend-offline state: "Detecting…/Querying hardware" spins forever, hard-coded guardrails look live, and the error reads "HTTP 500". | `frontend/src/components/OverviewDashboard.tsx:50-52,171-182` |
| R1-UI-6 | Low | Overview case cards show Domain and Duration without units. | `frontend/src/components/OverviewDashboard.tsx:328,336` |
| R1-UI-7 | Low | Workspace view has no `<h1>` (axe `page-has-heading-one`, every theme and viewport). | Simulation Workspace view |
| R1-UI-8 | Low | The context strip shows a completed "Active run" while the Results tab stays disabled (after a benchmark or a reload). | `d_dark_07_benchmark_result.png` |
| R1-ARCH-5 | Low | Hybrid `/api/health` hard-codes `active_jobs=0`, `queued_jobs=0`, and the Overview shows them as live telemetry. | `src/thermosim/backend/hybrid_service.py:232-233` |
| R1-SEC-5 | Low | Every unknown JWT `kid` triggers a synchronous JWKS refetch. The rate limiter is per-process memory and only covers submit and compare. | `auth.py:105-109`; `hybrid_service.py:180-197` |
| R1-SEC-6 | Low | The worker private key is written world-default, then `chmod`ed (a race). On Windows the `chmod` does nothing. | `src/thermosim/worker/crypto.py:43-52` |
| R1-INFRA-1 | Low | The Docker HEALTHCHECK hard-codes port 8000 while CMD binds `${PORT}`. The cloud image installs unpinned version ranges. | `infra/Dockerfile.api:41-45`; `infra/requirements-cloud.txt` |
| R1-REPO-1 | Low | README has 12 `file:///F:/...` links that are broken on GitHub. | `README.md` (e.g. line 126) |
| R1-REPO-2 | Low | Public-repo payload: 108 MB tracked, about 56 MB of it superseded candidate `fields.npz`/`model.pt`. The deliverables zip duplicates its own folder (14.2 + 14.0 MB). | `experiments/pinn/outputs/candidates_*`; `deliverables/` |
| R1-REPO-3 | Low | Lint and dead-code debt, no lint step in CI, and CI runs neither the CPU scientific tests nor any Postgres test. | see details |

**Counts:** Critical 1 · High 1 · Medium 8 · Low 14 (24 total).

---

## 3. Finding details

### R1-SEC-1 (Critical): Supabase tables are exposed through the Data API with no RLS

- **Where:** `infra/migrations/001_hybrid_schema_v2.sql` creates `workers`, `jobs`, `worker_nonces`, `audit_log` and `schema_migrations` in the default (`public`) schema. The file contains no `ENABLE ROW LEVEL SECURITY`, `REVOKE` or `GRANT` (`grep -n -i "row level\|enable row\|revoke\|grant"` finds nothing). The runbook (`infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md:21`) says to apply it in the Supabase SQL editor. `frontend/.env.example` ships `VITE_SUPABASE_ANON_KEY` into the public bundle, which is correct for an anon key.
- **Failure case:** Supabase grants the `anon` and `authenticated` roles privileges on `public` tables, and PostgREST serves them at `https://<ref>.supabase.co/rest/v1/<table>`. With RLS off, anyone holding the anon key (it is in the JS bundle) can:
  - `GET /rest/v1/jobs` to read every user's `request_json`, `metadata_json` and `owner_sub`;
  - `POST /rest/v1/workers` with their own Ed25519 key and `status=active`, which defeats the whole worker trust model in `auth.py:219-232`;
  - then claim jobs and `complete` them with forged `scientifically_validated=true` results;
  - or `PATCH /rest/v1/jobs` and `DELETE /rest/v1/audit_log` to tamper with the "append-only" audit trail.
- **Why it matters:** This bypasses every control the Cloud API implements: OIDC, owner isolation, Ed25519 worker auth, and the audit log.
- **Correction:**
  - Create the tables in a dedicated non-exposed schema (e.g. `thermosim`), or run `ALTER TABLE … ENABLE ROW LEVEL SECURITY` on every table with no policies.
  - Run `REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;` and do the same for sequences.
  - Have the API connect as a dedicated role that owns the tables or bypasses RLS.
  - Add this to the runbook and to a migration test.
- **Acceptance test:** After migration on a Supabase project, `curl -H "apikey: <anon>" https://<ref>.supabase.co/rest/v1/workers` returns 401/404 or an empty-denied response, and a POST returns 401/403. A unit test asserts that the migration SQL contains `ENABLE ROW LEVEL SECURITY` for every `CREATE TABLE` (or that the tables are not in `public`).

### R1-SEC-2 (High): Supabase PKCE login always fails the state check

- **Where:** `frontend/src/auth/pkceAuth.ts`:
  - `:265` puts a client `state` on the Supabase `/auth/v1/authorize` URL;
  - `:313-315` rejects the callback unless `?state=` round-trips.
- **Failure case (from GoTrue source):**
  - `internal/api/custom_oauth_admin.go:765-775`: `reservedOAuthParams` includes `"state"`.
  - `internal/api/external.go:74-82` deletes reserved client params from the authorize query, and `:125-136` uses its own flow-state UUID as the provider `state`.
  - After the provider callback, the PKCE redirect is built by `prepPKCERedirectURL` (`internal/api/verify.go:542-550`), which only does `q.Set("code", code)`.
  - So the SPA receives `?code=…` with no `state`. `returnedState` is `null`, `tx.state !== null`, and the user always sees "OAuth state mismatch detected (CSRF check failed)".
- **Why the tests miss it:** The unit test `frontend/src/__tests__/pkceAuth.test.tsx:70` feeds `?code=…&state=<state>` back, which models behaviour Supabase does not have. The live provider gate is marked BLOCKED in `reports/TASK_019_AUTHENTICATION_VERIFICATION.md:38`, so this never ran against a real provider.
- **Why it matters:** In the recommended deployment ("Option A", `frontend/.env.example`), nobody can sign in, so the whole hybrid compute and history plane is unusable.
- **Correction:**
  - In `supabase` mode, carry the anti-CSRF state inside `redirect_to` (e.g. `redirect_to=<origin>/?tsim_state=<state>`, which GoTrue preserves because `prepPKCERedirectURL` keeps existing query params), and validate that parameter instead.
  - Alternatively, rely on the PKCE verifier binding: the code is useless without the `sessionStorage` verifier. Then skip the `state` comparison for Supabase mode, but keep it for generic OIDC.
  - Fix the test fixture to match real GoTrue behaviour.
- **Acceptance test:** A vitest feeds `?code=abc` (no `state`) to a `supabase`-mode manager whose pending transaction was created by `createAuthorizeRedirectUrl()`, and expects a successful token exchange. A live Supabase smoke login succeeds.

### R1-ARCH-1 (Medium): Lease not renewed during the artifact upload

- **Where:**
  - `runner.py:194`: `stop_hb.set()` and the heartbeat thread is joined before `serialize_npz…`, `request_upload_url` and `upload_presigned_npz` (`:258`).
  - `mark_uploading` (`hybrid_repo.py:518-526`) grants a single `worker_lease_s` of 30 s (`core.py:303`).
  - The upload client allows 60 s per attempt × 3 (`client.py:134`).
- **Failure case:** A canonical 2D artifact is about 8.2 MB (101×101×101 float64), or about 16.4 MB at nt=201.
  - On uplinks below about 2.2–4.4 Mbit/s, the PUT outlives the lease. The reaper (10 s cadence) then requeues the job and appends its `result_object_key` to the orphans list, which it deletes from R2 (`app.py:179-181`).
  - `/complete` then fails `get_job_for_worker` (`claimed_by_worker_id` is now NULL), returning 409 `lease_lost`. The worker swallows 409s (`runner.py:273`).
  - The job reruns; the second attempt hits the same problem and ends `failed / worker_lost`. The user sees "workstation offline" although the worker was healthy.
- **Correction:** Keep the heartbeat thread alive (stage `uploading`) until `/complete` returns, or have `upload-url` extend the lease to at least `expires_in_s` (120 s) plus a margin.
- **Acceptance test:** A worker E2E test with an `upload_put_fn` that sleeps for longer than `worker_lease_s` (with a short lease, e.g. 2 s, and reaper interval 0.5 s) completes with `status=completed`, `attempt=1`.

### R1-ARCH-2 (Medium): Reaper blocks the event loop

- **Where:** `app.py:178-181`. The `async` `_reaper_loop` calls `repo.reap_expired()` (sync psycopg, under the repository lock) and `art_store.delete_object()` (sync `httpx.delete`, 30 s timeout, `artifacts.py:378-380`) directly on the event loop.
- **Failure case:** With one slow or unreachable R2 DELETE, every request on that worker process stalls for up to 30 s per orphan key, including `/api/health/live`, which Render uses for health checks. This can cause restarts.
- **Correction:** `await loop.run_in_executor(runtime.control_executor, …)` for both calls.
- **Acceptance test:** With a fake store whose `delete_object` sleeps 2 s, `/api/health/live` returns in under 200 ms while the reaper is cleaning up.

### R1-ARCH-3 (Medium): Single DB connection, no timeouts

- **Where:** `hybrid_repo.py:146-188`. One `psycopg.connect` is held under `threading.Lock`, with no `connect_timeout`, `options='-c statement_timeout=…'` or TCP keepalives.
- **Failure case:** If the Supabase pooler or the network stalls mid-query, `_tx` holds the lock indefinitely. All three executors then queue behind it, and `/api/health/ready` (`hybrid_service.py:242`, `ping()`) blocks too, so the instance cannot even report not-ready. Throughput is also limited to one DB round-trip at a time across all users.
- **Correction:** Use `psycopg_pool.ConnectionPool` (min 1, max about 4–5 for the Supabase free tier) with `connect_timeout=5`, `statement_timeout`, and `idle_in_transaction_session_timeout`. Give `ping()` its own short timeout.
- **Acceptance test:** With a Postgres `pg_sleep(60)` holding a lock, `/api/health/ready` answers 503 within 6 s.

### R1-SEC-3 (Medium): Default role `runner` for any identity

- **Where:** `auth.py:55-57` maps Supabase `role=authenticated` to `runner`, and `:72` sets `default_role="runner"`. The frontend default provider is GitHub (`pkceAuth.ts:54`).
- **Failure case:** If the project's Supabase sign-ups are open (the default), any GitHub account gets `runner`. It can submit 60 jobs per minute (4 concurrently, `core.py` `max_user_active_jobs=4`) to the owner's laptop GPU, and each completed job stores up to 32 MiB in R2 forever (see R1-ARCH-4).
- **Correction:** Set `default_role="viewer"`; grant `runner` only via `app_metadata.thermosim_role`, set by an admin. Alternatively, add an allowlist env var for `sub`/`email`. Document "disable public sign-ups" in the runbook.
- **Acceptance test:** A token without `app_metadata.thermosim_role` gets 403 on `POST /api/simulations/run`.

### R1-ARCH-4 (Medium): No retention in hybrid mode

- **Where:** `hybrid_service.py:448-449` reads `results_expired`, but `grep -rn "results_expired" src` shows no writer in `hybrid_repo.py`; only the local `store.py:510` writes it. There is no deletion path for completed objects or for job rows. The runbook (`:22`) proposes the R2 lifecycle rule "delete orphaned keys = 7 days".
- **Failure case:**
  - R2 and the `jobs` table grow without bound (about 8–16 MB per canonical 2D result; the free R2 tier is 10 GB, i.e. about 600–1,200 runs).
  - If an operator adds the runbook's lifecycle rule (R2 lifecycle cannot tell "orphan" from "committed"), completed jobs stay `completed` in Postgres. `/results` and `/compare` then return 404 `artifact_not_found` instead of the 410 `results_expired` that the frontend handles (`App.tsx:357`).
- **Correction:** Add a retention sweep in `reap_expired` (keep the newest N per owner, or expire after X days): delete the object, then set `results_expired=TRUE`. Rewrite the runbook rule to cover only incomplete multipart uploads.
- **Acceptance test:** A repo test: create N+1 completed jobs for one owner, run the reaper, and the oldest returns 410 with its object deleted.

### R1-SCI-1 (Medium): Hybrid comparison loses its caveats

- **Where:** `hybrid_service.py:764` sets `coarse_reference_comparison=None` and `:772` sets `limitations=[]`. Local mode builds up to 7 limitation strings (`services.py:2113-2133`) and the coarse-vs-validated block.
- **Failure case:** In local mode, a custom configuration compared against an on-grid coarse CN reference says, for example:
  - "Custom configuration: … canonical acceptance gates do not apply";
  - "Coarse/on-grid Crank-Nicolson reference … is NOT the validated canonical benchmark".

  The same request in hybrid (public cloud) mode returns no limitations at all. The hybrid Case-2B path also never uses the validated 101×101×201 mapping or high-Nt logic (`services.py:1860-1960`); it only solves on-grid CN. The public deployment therefore reports less scientific context than the local demo.
- **Correction:** Extract the limitation and reference-mapping logic from `services.py` into a torch-free helper used by both planes. `ProblemResolver` already shows how to do this extraction.
- **Acceptance test:** For the same completed custom job, the `limitations` lists from local and hybrid `/compare` are equal (parametrised over canonical/custom and analytical/CN).

### R1-SEC-4 (Medium): No CSP, tokens in sessionStorage

- **Where:** `frontend/public/_headers` sets HSTS, nosniff, `X-Frame-Options`, Referrer-Policy and Permissions-Policy, but no `Content-Security-Policy`. `pkceAuth.ts:37,211` persists `accessToken` and `refreshToken` in `sessionStorage`.
- **Failure case:** Any script injection (a dependency compromise, or a future `dangerouslySetInnerHTML`) can exfiltrate the refresh token to any origin. Nothing restricts `connect-src`.
- **Correction:** Add `Content-Security-Policy: default-src 'self'; script-src 'self'; connect-src 'self' https://<api> https://<ref>.supabase.co; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'`. Test Plotly under it; add `'unsafe-eval'` only if proven necessary. Consider keeping the refresh token in memory only.
- **Acceptance test:** A deployed page shows the CSP header, and the Plotly results view renders with no CSP console violations.

### R1-UI-1 (Medium): The live benchmark demo contradicts the headline claim

- **Evidence:** `<scratch>/shots/d_dark_07_benchmark_result.png` and `ui_audit2.json`. The default Case-1A, Standard (10,201 points) run gave:

  | Backend | Inference compute | Speedup |
  |---|---|---|
  | seq_cpu | 0.2108 s | 1.00× |
  | thread_cpu | 0.1923 s | 1.10× |
  | cuda_gpu | 0.3327 s | **0.63×** |

  Each backend is measured once, cold. The densest UI option is 40,401 points. The README advertises `84.06×` (backed by `experiments/benchmarks/outputs/prediction_benchmarks.csv` row 13: Case-2B, 1,000,000 points, 5 warm samples). The CLI's seq_cpu baseline for Case-1A does 200,000 points in 0.177 s median, so at 10k points the UI measures per-request overhead, not parallel compute.
- **Why it matters:** "Performance Benchmarking" is a PS3 MUST-HAVE deliverable. A judge clicking the default sees the GPU losing.
- **Correction:**
  - Default to the largest supported grid, run warm-up plus a median of k samples (as the CLI does), and add a 1M-point option.
  - Alternatively, show the recorded CLI evidence (with its CI95 and utilisation columns) next to the live run, labelled.
  - Explicitly explain that small grids are overhead-bound.
- **Acceptance test:** The default benchmark on the reference workstation shows cuda_gpu speedup > 1, and the page shows sample count and CI.

### R1-UI-2 (Low): The speedup cell is always green

`BenchmarkLab.tsx:588` applies `var(--pass-fg)` regardless of value, and the speedup bar for 0.63× is the same green (`d_dark_07_benchmark_result.png`). Colour it by `< 1` / `≥ 1`. Acceptance test: a render test with `speedup_vs_seq=0.63` asserts a non-pass colour.

### R1-UI-3 (Low): Unreadable schematic labels

Measured effective font sizes at 1440 px in the Workspace (`ui_audit2.json` → `small_text`):

| Label | Effective size |
|---|---|
| "LEFT", "RIGHT" | 7.9 px |
| "T = 350 K", "h=250 W/(m²·K), T∞=300 K", "TOP: q'' = 0 (Adiabatic)" | 7.5 px |
| "Lx=0.4 × Ly=0.3 m" | 8.7 px |

The cause is that SVG `fontSize="9.5"–"11"` (`DomainSchematic.tsx:168-183`) is scaled down with the viewBox. These are the boundary conditions, the key physics of the case. Fix by using a minimum 11–12 px rendered size (scale text inversely, or use HTML labels). Acceptance test: the same probe reports no label under 11 px.

### R1-UI-4 (Low): Mobile modebar collides with the title

At 390 px the Plotly modebar icons are drawn over "2D Temperature Heatmap (t = 0.00 s)" (`m_dark_03_results_case2b.png`). The plot area is about 260×195 px inside a 390 px viewport while the colorbar takes about 30%. Fix: on narrow screens, `displayModeBar: 'hover'` or `false`, move the title above via a margin, and place the colorbar horizontally (`orientation:'h'`). Acceptance test: a mobile screenshot shows no overlap between `.modebar` and `.gtitle` bounding boxes.

### R1-UI-5 (Low): Misleading offline state

With the backend killed (`d_dark_08_backend_down.png`):
- "Compute Acceleration: Detecting… / Querying hardware" never resolves (`OverviewDashboard.tsx:171-182`).
- "API Resource Guardrails 250,000 pts max · 2D canonical 1,030,301 · timeout 120s · train ≤ 2,000" is rendered from hard-coded fallbacks (`:50-52`) as if they were live.
- The banner says "Request failed with HTTP 500". The preview proxy returns 500, and the client only maps `fetch` throws to `network_unreachable`.

Fix: render "Unavailable" when the connection error is set, hide the guardrail numbers, and treat 502/503/504 (and a proxy 500 with an empty body) as "backend unreachable". Acceptance test: in an offline-state E2E run, no "Detecting…" text remains after the connection error appears.

### R1-UI-6 (Low): Missing units on the Overview cards

The cards show `Lx=0.2` and `1000` with no units (`OverviewDashboard.tsx:328,336`; `d_dark_01_overview.png`), although every other surface is unit-explicit. Render `Lx = 0.2 m` and `t_max = 1000 s` (dimensionless for Case-0). Acceptance test: a component test asserts "m" and "s" in the card text for SI cases.

### R1-UI-7 (Low): No `<h1>` on the Workspace

axe reports `page-has-heading-one` (moderate) on the Workspace in dark and light, desktop and mobile (`ui_audit.json` → `axe.workspace_*`). Add a visually-hidden or real `<h1>`. Acceptance test: axe on the Workspace reports 0 violations.

### R1-UI-8 (Low): Context strip disagrees with tab state

After a benchmark run, the strip reads "Active run 7e841740… · Case-1A · status completed · Validated, with limitations" while "Results & Visualisation" is disabled (`d_dark_07_benchmark_result.png`). After a reload, the Results tab is also disabled although history contains completed runs; the Playwright click on the disabled button timed out (`ui_audit.json` errors). Either load the results when a run becomes "active", or do not promote benchmark runs to the active run. Acceptance test: whenever the strip shows a completed active run, the Results tab is enabled.

### R1-ARCH-5 (Low): Fake queue telemetry in hybrid health

`hybrid_service.py:232-233` returns `active_jobs=0, queued_jobs=0` unconditionally. The Overview shows "active 0 / queued 0" as live. Fix: count from `jobs` (or return `null`), and render "n/a". Acceptance test: with one queued job, `/api/health` reports `queued_jobs=1`.

### R1-SEC-5 (Low): JWKS refetch amplification; rate limiter is per process

PyJWKClient refreshes the JWKS on every unknown `kid` (`auth.py:105-109`), so random-`kid` tokens make the API issue one outbound fetch per request (unauthenticated, before rate limiting). The rate limiter is in-process (`hybrid_service.py:180-197`), not shared across replicas, and does not cover list/status/results. Fix: a negative-`kid` cache with a minimum refresh interval, plus per-IP limits at the edge. Acceptance test: 100 requests with random `kid` produce at most 1 JWKS fetch per interval.

### R1-SEC-6 (Low): Private key permissions

`crypto.py:43-52` writes the PEM with default permissions, then calls `os.chmod(0o600)`. On Windows this only toggles the read-only flag, and the README/runbook claim "`0o600` ACL". Fix: `os.open(path, O_WRONLY|O_CREAT|O_EXCL, 0o600)` on POSIX, and an `icacls` hint or a DPAPI-protected file on Windows. Acceptance test: on POSIX, `stat` shows 600 with no window where it is wider.

### R1-INFRA-1 (Low): Container details

- The HEALTHCHECK polls `127.0.0.1:8000` (`Dockerfile.api:41-42`) while CMD binds `${PORT:-8000}`. Render injects `PORT` (default 10000), so `docker inspect` health would report unhealthy.
- `requirements-cloud.txt` uses open ranges (`fastapi>=0.141,<1`, …), so image builds are not reproducible, unlike the project's own `requirements.lock.txt`. Pin with hashes.
- Acceptance test: `docker run -e PORT=10000` reaches healthy; `pip install --require-hashes` succeeds.

### R1-REPO-1 (Low): README links

`grep -c "file:///" README.md` gives 12. These local-disk links are dead on GitHub, and the README also hard-codes `F:\wce 2027 thermosim AI\`. Use relative links.

### R1-REPO-2 (Low): What to publish

- **Tracked:** 108.3 MB in 643 files. Superseded candidates are about 56 MB of it: `experiments/pinn/outputs/candidates_task004F5/F6/F8/*/fields.npz` at about 11.3 MB each × 5, plus their `model.pt`/`png`, plus `experiments/benchmarks/outputs_legacy_mlp_backup/`.
- **Untracked and not ignored:**
  - `deliverables/THERMOSIM_AI_PPT_PREPARATION_KIT.zip` (14.21 MB) duplicates `deliverables/THERMOSIM_AI_PPT_PREPARATION_KIT/` (13.95 MB);
  - `slide_previews` 2.84 MB;
  - `presentation_assets` 1.52 MB;
  - the `.pptx` 1.52 MB.
- **Ignored (good):** `test-artifacts/` (394 MB), `graphify-out/` (21 MB), `runs/`.
- **Recommendation:**
  - Publish source, the canonical `Case-*` outputs, `infra/`, `docs/`, the final `.pptx`, and a curated reports index.
  - Move candidates and legacy backups to a GitHub Release asset or LFS.
  - Do not commit the zip.
  - Consider whether 60+ `reports/TASK_0xx_*` process files belong in a public repo; a `docs/` summary may be enough.
- **Acceptance test:** A fresh clone is under 60 MB; `git ls-files | grep candidates_` is empty or LFS pointers.

### R1-REPO-3 (Low): Lint, dead code, CI coverage

- `ruff --select F` findings:
  - unused imports: `artifacts.py:12` `Any`, `hybrid_repo.py:12` `uuid`, `services.py:13,39-41,75`, `pinn/model.py:5` `dataclass` (left over from the step_specs move), `worker/runner.py:10` `time`, `parallel/training.py:15`, `pinn/trainer.py:20`;
  - F821 at `validation.py:161` (`Literal` is never imported; harmless only because of `from __future__ import annotations`);
  - F841 at `validation.py:875` and `evaluate.py:488`.
- Dead code (grep usage = 0): `auth.constant_time_equal_sha256`, `AuthenticatedUser.owner_key`, and `BackendSettings.allow_unconfigured_hybrid_for_tests` (only set by `tests/test_hybrid/hybrid_helpers.py:146`, never read by `src`).
- `tests/test_hybrid/__pycache__/` holds stale `conftest`/`test_hybrid_foundation` bytecode for files that no longer exist.
- CI (`.github/workflows/ci.yml`) would very likely pass on `ubuntu-latest`: I reproduced the cloud job locally with torch blocked (9 passed) and the frontend steps (tsc, vitest, lockfile consistency). However, CI runs no lint, none of the CPU-runnable physics/reference/energy tests (the core scientific claims), and no Postgres test. It only exercises the SQLite test double (`SQLiteHybridRepository`, about 640 lines that duplicate the Postgres semantics, e.g. no `SKIP LOCKED`).
- Recommendation: add `ruff check`, a CPU-torch job running `tests/test_analytical_and_crank_nicolson.py tests/test_energy_conservation.py tests/test_mms_and_convergence.py`, and a `services: postgres` job for `test_postgres_live.py`.

---

## 4. Verified correct

- **PDF:** SHA-256 unchanged.
- **Moved code:** the move to `physics/step_specs.py` is behaviour-preserving (AST-identical). `pinn.model`/`pinn.evaluate` re-export the names, and the backward-compatible `_validation_axes`/`_energy_window_start` aliases still resolve.
- **Checkpoint re-verification (all 5 cases):** checkpoint SHA matches `eval_manifest.json`; fresh metrics reproduce the recorded ones (max |Δ rel-L2| 7.2e-9); all gates pass (`<scratch>/reverify.log`).

  | Case | rel-L2 | Gated ε_E |
  |---|---|---|
  | Case-0 | 4.68e-4 | 1.68e-4 |
  | Case-1A | 2.00e-3 | 7.19e-3 |
  | Case-1B | 2.94e-4 | 1.75e-5 |
  | Case-2A | 8.52e-4 | 4.00e-4 |
  | Case-2B | 3.05e-3 | 4.19e-3 |

- **Physical parameters:** carbon steel (k=50, ρ=7850, c_p=460) and copper (401/8960/385) are textbook values. Bi = hL/k = 2.0 is correct for Case-1A (500·0.2/50) and Case-2B (250·0.4/50). README marks domain-decomposition PINN as future work and Case-1C as Reference-Only. The 84.06× claim is backed by recorded CSV evidence (row 13).
- **Live scientific behaviour (browser):** the Case-2A pretrained run reports Frame Max 399.97 K at t=0 (IC peak 400 K) and ε_E max 0.017%. A live analytical comparison gave rel-L2(ΔT) 0.0891% and L∞ 0.234 K, consistent with the historical 101³ record (0.0852%, 0.234 K). The Case-2B validation panel correctly discloses the IC smoothing L∞ 0.906 K and the 3.11% early-window ΔU discrepancy.
- **Torch-free cloud plane:** hybrid modules import with torch, matplotlib, hypothesis and playwright blocked. `Dockerfile.api` copies only torch-free sources plus JSON manifests, runs non-root (uid 10001), and `.dockerignore` excludes `*.pt`/`*.npz`.
- **Hybrid controls that hold up:**
  - owner isolation is enforced in SQL (`WHERE owner_sub = %s`) for status, metadata, results, compare and cancel;
  - object keys are hashed per owner and scoped per attempt;
  - JWT verification is asymmetric-only (`RS256`/`ES256`/`EdDSA`), requires `exp/iss/aud/sub`, and rejects worker headers on user routes and Bearer on worker routes;
  - Ed25519 signatures cover method, path, timestamp, nonce and body hash, with a ±30 s window, and the nonce is consumed only after signature verification;
  - claims use `FOR UPDATE OF j SKIP LOCKED`, enqueue uses an advisory lock, and there is a unique `(owner_sub, idempotency_key)` index;
  - `/complete` is idempotent;
  - `.npz` validation rejects pickle, compressed entries (zip-bomb), extra members, wrong shape, non-finite values, and size or SHA mismatches;
  - the body size guard streams the request;
  - hybrid fails closed without DB, OIDC or R2 config.
- **PKCE:** S256 challenge, 48-byte verifier, transaction scrubbed from the URL, single-flight refresh, 401 retry-once. The generic OIDC mode logic is sound; only Supabase mode is broken (R1-SEC-2).
- **Secrets and dependencies:** no credentials in the working tree (templates use `<PASSWORD>`-style placeholders); `.gitignore` covers `.env*`, `*.pem`, `*.key` and `runs/`; `npm audit --omit=dev` reports 0.
- **Frontend quality gates:** tsc clean; vitest 68/68; lockfile in sync.
- **Browser:**
  - no console errors or page errors in any flow;
  - axe found no serious or critical violations on any screen (Overview, Workspace, Results ×4 tabs, Benchmarks; both themes; desktop and mobile). The only violation was R1-UI-7;
  - no horizontal overflow at 390 px on Overview, Workspace or Benchmarks;
  - visible 2 px solid focus outline on every one of 12 tab stops, in logical order;
  - every Plotly figure has unit-bearing axis titles (`x [m]`, `t [s]`, `Temperature [K]`, `Energy [J]`) and every heatmap has a colorbar title (`T [K]`, `|ΔT| [K]`);
  - heatmap aspect ratio honours the 0.4×0.3 m geometry;
  - light and dark themes are both legible.

---

## 5. Not checked

- No live Supabase, R2 or Render, so no real JWKS rotation, presigned PUT with `x-amz-checksum-sha256` against R2, Supabase pooler behaviour, or deployed `_headers`. R1-SEC-1 and R1-SEC-2 are inferred from the migration and the Supabase/GoTrue source, not observed on a live project.
- No Docker image build (I did not attempt `docker build`) and no GitHub Actions run (there is no remote). The CI verdict is from a local reproduction.
- `tests/test_hybrid/test_postgres_live.py` and `test_network_separated_pg_e2e.py`, which need a local Postgres. The full pytest suite was left to the implementer's background run.
- UI flows not exercised: `pinn_train` in the UI, cancellation, 3D surface interaction depth, CSV/JSON export contents, Case-1C reference run, history pagination, hybrid-mode UI with a real auth session, and screen-reader announcements.
- Whether GoTrue accepts the upper-case `code_challenge_method=S256` (moot until R1-SEC-2 is fixed). Whether Plotly v3 needs `'unsafe-eval'` under a CSP.
- Deep numerical audit of the Crank–Nicolson/Rannacher code and the analytical series beyond the re-verification script and existing tests.

---

## 6. Overall assessment

The scientific core holds up: the canonical checkpoints reproduce their recorded metrics to about 1e-8, the step_specs refactor changes no behaviour, plots carry units, and the live local demo runs end to end in about 4 s with no console errors and no serious accessibility violations.

The new hybrid cloud plane has careful in-process security work (asymmetric JWT only, owner-scoped SQL, Ed25519 plus nonce worker auth, hardened `.npz` parsing), but it is not deployable as documented. The migration would expose every table and the worker registry through Supabase's public Data API (Critical), and the recommended Supabase sign-in path cannot succeed because Supabase never echoes `state` (High). Several Medium issues remain:
- operational robustness: upload outliving the lease, reaper on the event loop, a single untimed DB connection;
- abuse resistance: everyone is a runner, no retention;
- scientific transparency in cloud `/compare`: dropped limitations.

On the product side, the UI is tidy and consistent, but it reads more like a developer console than a scientific instrument. Copy is full of API identifiers (`model_load_elapsed_s`, `/api/simulations/run`, `CheckpointCache`), every surface is the same badge-and-card grid, and the PS3 benchmarking story is undercut by a default live benchmark in which the GPU loses.

Fix R1-SEC-1, R1-SEC-2 and the Medium items before any public deployment. The local demo is fit for judging today once R1-UI-1 is addressed.

**Design notes (opinion, no failure case):**
- A professional engineering product would lead with the physical problem: geometry, BCs and the material with units, drawn large.
- It would keep provenance hashes and API field names in a collapsible "provenance" drawer.
- It would default canonical runs to the validated grid rather than the 51×51×21 preview that yields "with limitations".
- It would pick a non-t=0 default frame for comparisons, where the error is physically meaningful.
- It would use one restrained accent colour, keeping semantic green/amber only for verdicts.
