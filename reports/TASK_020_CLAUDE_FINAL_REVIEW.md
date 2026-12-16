# TASK 020 — Round 2 Final Review

**Reviewer:** a fresh-context Claude subagent (Opus) **launched by the implementing Claude Code session**.
This is **not** an external Claude Code Pro review. I did not write any of the code under review.

- Date: 2026-12-17. Repository `F:\wce 2027 thermosim AI`, branch `master`, HEAD `62cead9`.
- Working tree at review time: `reports/task020_evidence/release/verify_release_zip.py` modified (not committed);
  `reports/TASK_020_GITHUB_REPOSITORY_AUDIT.md` untracked.
- Release ZIP reviewed: `deliverables/THERMOSIM_AI_FINAL_RELEASE.zip` (48,725,860 bytes, sha256 `325009cc…af99`, manifest commit `62cead9`).
- Method: I read the code, migrations, tests, screenshots and artifacts first and wrote down my own findings. Only after
  that did I read `TASK_020_CLAUDE_REVIEW_ROUND_1.md` and `TASK_020_FINDING_TO_FIX_MATRIX.md` to check the claimed fixes.

## What I ran myself

| Check | Result |
|---|---|
| `npx tsc --noEmit` (frontend) | rc 0 |
| `npm test -- --run` (frontend) | 12 files, 70 tests passed |
| `pytest tests/test_hybrid/test_auth_verification.py tests/test_hybrid/test_hybrid_cloud_control_plane.py tests/test_frontend_csp.py` | 13 passed |
| SHA-256 of the 5 canonical `model.pt` files | all 5 prefixes match `reverify.json` and the test evidence |
| CSP hash vs inline script (working tree, HEAD blob, `frontend/dist/index.html`) | all three give `6t4LpaeP…iDQ=`, the hash in `_headers`; LF line endings, so the Linux build hash will match |
| Release ZIP verifier, **working-tree** version, on the current ZIP | `failed: []` (747 entries, checksums, manifest, PDF hash, 15-slide deck all OK) |
| Release ZIP verifier, **HEAD (committed)** version, on the same ZIP | **fails**: `forbidden_files: infra/.env.cloud.example, infra/.env.worker.example` (see R2-01) |
| Secret scan of `git ls-files` (private keys, AWS/GitHub/Slack/Google keys, Supabase secret keys, JWTs, DSNs with passwords) | 0 hits (only the regex source in the verifier itself) |
| Own app run: local backend (runs dir redirected to my scratchpad) + Vite dev server, Playwright Edge at 1440 px and 390 px | Case-2B pretrained PINN, Case-1C reference, all 4 result tabs, reference comparison, CSV and JSON export (both downloaded), live benchmark (3 backends). 0 console errors, no horizontal overflow at 390 px or 1440 px |

Processes I started (backend launcher PID 27496 + child 32444; an earlier backend PID 3376 that I restarted;
frontend `cmd.exe` PID 10080 with its `node`/`esbuild` children) were all stopped by PID. Ports 8000 and 5173 were
confirmed down afterwards. No repository file was changed by my runs (`git status` is the same as at the start).

---

## 1. Does the UI feel like a polished professional scientific application?

**Yes, mostly.** The dark and light themes are consistent, typography and spacing are calm, units are shown
everywhere (W/(m·K), kg/m³, J/(kg·K), m, s, K), diffusivity is computed live (Case-2A: 50/(7850·460) = 1.385e-5 m²/s,
correct). The 8-axis validation panel tells the user *where* each verdict comes from ("This run", "Run + record",
"Historical canonical record"), and the preview-grid caveat ("Executed at preview grid 51x51x21; historical canonical
gates were audited at 101x101x101") is honest. The benchmark page now explains that a single 10,201-point cold run is
not comparable with the 84× headline figure, and colours a <1× speedup as a warning.

Weak spots: the status line in the README (line 7) and some labels are dense jargon; a reference-only run still gets a
tab called "PINN vs Reference" that compares the analytical solution with itself (0.0000 %), which looks odd (R2-05).

## 2. Are the primary workflows intuitive?

**Yes.** Overview → "Configure" on a case card → workspace pre-filled and locked → "Run Simulation" → the app switches
to Results automatically. Comparison is one button, export is two buttons and both downloads worked
(`thermosim_Case-1C_frame_0.csv`, `thermosim_Case-1C_<id>.json`). Small friction:
- The Results tab is greyed out before the first run with no tooltip saying why (R2-16).
- After a live benchmark the context strip shows "Selected case Case-2B · Active run … Case-1A" — the benchmark run
  silently becomes the "active run" (R2-07). The R1-UI-8 fix (the "Results not loaded · open this run from Session
  History" hint) is present and works.
- In hybrid mode a signed-in user with no THERMOSIM role is a viewer on the server but the navbar shows no role, so the
  first sign of it is a 403 on "Run" (R2-09).

## 3. Are visualizations scientifically clear and accurate?

**Mostly yes.** Axes carry units (x [m], y [m], T [K], |ΔT| [K], t [s], Energy [J], Imbalance [%]); 2D heatmaps keep
the physical aspect ratio (0.4 m × 0.3 m drawn ~4:3); primary and reference heatmaps share one 300–400 K colour scale;
hover shows x, y and T with units; perceptual colour maps (Inferno, Viridis for error). Case-2B at t = 0 correctly shows
the IC (the 350 K left wall is a step at t > 0) and the panel discloses the IC/wall smoothing (L∞ = 0.906 K) and the
3.11 % early-window energy discrepancy. Numbers I could check by hand are right (Case-2A diffusivity; Case-1C centre
probe ≈ 346 K at t = 600 s, approaching the 350 K steady state for Fo ≈ 0.27).

Clarity issues (none change a number):
- Case-1C "Temperature Evolution": the Dirichlet step at t = 0⁺ is drawn as a straight ramp from 300 K to 400 K over the
  first 30 s step, because points are joined by lines (R2-06).
- "Pointwise Absolute Error" axis runs from −1 to +1 when the error is zero; an absolute error cannot be negative (R2-05).
- Case-2A comparison shows energy imbalance "0.017 % / 0.138 %" (PINN / reference). The reference's larger value is a
  coarse-grid (21 time steps) quadrature effect; nothing on screen says so, which can confuse a judge (noted, Low, folded
  into R2-05).

## 4. Are there obvious design inconsistencies?

Minor only: benchmark table shows "0" without a unit for the baseline row and "0 K" for the next row (R2-17); the
context strip can show a selected case that differs from the active run (R2-07); on phones the domain schematic text is
much smaller than the rest of the UI (R2-03).

## 5. Are there broken or inert controls?

**None found.** I clicked every result tab, Play/step/reset, scale select, "Switch to 3D Surface" is present, "Run
Reference Comparison", both export buttons, "Run Live Benchmark", theme toggle, the navbar scroll arrows on mobile and
all six "Configure" buttons. No dead buttons, no `onClick={() => {}}`, no TODO/"coming soon" in `frontend/src`.
Disabled controls: only the Results tab before a run (works, but unexplained — R2-16).

## 6. Are mobile layouts usable?

**Usable, with two weak spots.** At 390 px there is no horizontal overflow (scrollWidth = 390), the nav scrolls with
arrows, forms stack in one column, the 8 validation tiles wrap into two columns, tables scroll.
- **Main heatmap is small on phones** (R2-02): measured Plotly plot area **185 × 139 px inside a 332 × 460 px chart**
  (≈17 % of the chart), while the colour bar uses the full height. Screenshot: my `m390_03_results_heatmap.png`; same in
  the implementer's `after/mobile_390_results_heatmap_touch.png`.
- **Domain schematic labels are ~7.5 px on phones** (R2-03): the SVG (`viewBox 0 0 490 216`) renders at 294 px wide
  (scale 0.6), so the 12.5–13 px labels become ~7.5–7.8 px. R1-UI-3 is therefore fixed on desktop only.
- Legend overlaps the "x [m]" axis title on the 1D "Primary vs Reference" chart at 390 px (R2-04).

## 7. Are there security or authorization defects?

**No Critical or High defect found.** Verified:
- **IDOR:** every user read/cancel path goes through `get_job_for_owner(simulation_id, owner_sub)` / `request_cancel(…, owner_sub)`
  (`hybrid_repo.py:463-511`, `hybrid_service.py:423-443`); unknown or foreign IDs both return 404.
- **RBAC:** submit/cancel/compare require `runner|admin`, reads require any role (`hybrid_service.py:334,366,430,434,439,537,794,812`);
  admin worker routes call `require_role(user, ("admin",))` (`hybrid_api.py:268,287`). Unknown roles fall back to
  `THERMOSIM_OIDC_DEFAULT_ROLE=viewer` (`auth.py:45-57`); Supabase `user_metadata` (user-editable) is never read.
- **JWT:** asymmetric algorithms only, `exp/iss/aud/sub` required, `alg` checked before key lookup (`auth.py:94-130`).
- **Worker plane:** Ed25519 over method, path, timestamp, nonce and body SHA-256; ±30 s window; nonce consumed only
  after the signature verifies; user Bearer tokens are rejected on worker routes and worker headers on user routes
  (`auth.py:182-255`, `hybrid_api.py:61-86`). Worker leases are checked by `claimed_by_worker_id` + `attempt` + status.
- **Artifacts:** `np.load(..., allow_pickle=False)`, SHA-256 and byte-length checks, shape and finiteness checks, size
  cap, attempt-scoped keys under a hashed owner prefix (`artifacts.py:66-68,99-160`).
- **RLS migration:** `002_lock_down_data_api.sql` enables RLS on all 5 tables with no policies and revokes
  `anon`/`authenticated` from tables and both sequences; sequence names match the `BIGSERIAL` columns in `001`.
- **CSP:** `script-src 'self' 'sha256-…'`, no `unsafe-inline`/`unsafe-eval` for scripts, `object-src 'none'`,
  `frame-ancestors 'none'`; hash verified against the HEAD blob and the built `dist/index.html`.
- **Body size guard and CORS allow-list** (`app.py` middleware; `allow_headers` narrowed to 3 headers).
- **Secrets:** none in tracked files; only `.example` env files with placeholders.

Low-severity items: `connect-src 'self' https:` allows any HTTPS host (R2-08); admin re-registration of an existing
worker replaces its public key but keeps `status='active'`, and any PEM type is accepted at registration
(R2-10); a missing `resolution` block in a worker's `/complete` metadata raises `KeyError` → 500 and skips orphan
cleanup (R2-11). Known, documented residuals from Round 1 are still true: one Postgres connection behind a lock
(R1-ARCH-3, now bounded by 15 s statement timeout), per-process rate limiter and JWKS refetch (R1-SEC-5), tokens in
`sessionStorage` (mitigated by the CSP).

## 8. Are there scientific correctness risks?

**Low.** The five canonical checkpoints are unchanged (my own SHA-256 check matches), `reverify.json` shows 5/5 PASS with
fresh-vs-recorded Rel L2 differences ≤ 7.2e-9, gates are unchanged, and `git status experiments/` is clean. The hybrid
reference solver mirrors the local one (Case-2B `nt=101` solves at 201 and takes every second step; Case-1C analytical
window guard) (`hybrid_service.py:123-151`). The new shared `build_compare_limitations` gives the same caveats in local
and hybrid mode. Remaining risks are presentational (R2-05, R2-06), plus one trust assumption: the worker self-reports
`validation_status` / `scientifically_validated` and the API stores them as sent (only the status string is
allow-listed). That is acceptable because workers are admin-enrolled and signed, but it means a mis-configured worker
could label a run "validated".

## 9. Is the repository clean and maintainable?

**Acceptable for a hackathon, with clutter.** Strengths: clear module split (local `services.py` vs torch-free
`hybrid_*`), a dependency DAG check with 0 cycles, a torch-free CI job, strict TypeScript, 70 frontend tests.
Weaknesses:
- Size and clutter in the public repo: 757 tracked files, ~114 MB, of which ~57 MB are superseded candidate
  `fields.npz`/`model.pt`; 395 files under `reports/` including old logs (R2-13, overlaps R1-REPO-2).
- `PROGRESS.md` has ~110 `file:///F:/…` links (broken on GitHub); ~30 tracked files contain local paths with the Windows
  user name `C:\Users\Subodh\…` (R2-12).
- Dangling references: `TASK_020_FINAL_TEST_EVIDENCE.md` §7 cites `TASK_020_GITHUB_PUBLICATION.md` (does not exist);
  `PROGRESS.md` cites `reports/TASK_020_FINAL_ACCEPTANCE.md` (does not exist); `TASK_020_GITHUB_REPOSITORY_AUDIT.md` is
  untracked; README:112 mentions a `/jobs` route that does not exist (R2-14).
- The worker reaches into `SimulationManager` private fields `_jobs_lock` / `_jobs` (`worker/runner.py:185-186`) (R2-15).
- `hybrid_repo.py` (1,442 lines) keeps two full repository implementations (SQLite and Postgres) side by side; `services.py`
  is 2,450 lines. Not a defect, but the largest maintenance cost.

## 10. Is the release ZIP complete and free of unnecessary files?

**Complete, but its own shipped verifier fails on it until the pending fix is committed (R2-01).**
- Content = HEAD blobs minus 12 superseded candidate `.npz`/`.pt` files, plus `RELEASE_MANIFEST.json` and
  `CHECKSUMS.sha256`. Deterministic build, no symlinks, no unsafe paths, no duplicates, no secrets, no `.venv`,
  `node_modules`, `__pycache__`, `dist`, `runs`. Organizer PDF hash and the 15-slide deck check out.
- A judge has what is needed to run and verify: `src/`, `tests/`, `frontend/` sources with `package-lock.json`,
  `requirements.lock.txt`, the five canonical checkpoints and metrics, `reverify.py`, README.
  (`npm ci` and a Python venv are still needed; that is normal.)
- The builder refuses to run while a tracked file is modified — correct, and it means the pending verifier fix must be
  committed before the planned rebuild.
- Unnecessary but small (~3 MB): `experiments/benchmarks/outputs_legacy_mlp_backup/` (a duplicate of `outputs/archive_*`),
  `outputs_task004F8_staging/`, candidate PNG/JSON, `TASK_PROMPT.md`, `PROJECT_CONTEXT.md` (local paths) (R2-13).

---

## Findings

| ID | Severity | Description | Evidence (file:line / screenshot) | Recommended fix |
|---|---|---|---|---|
| R2-01 | Medium | The ZIP ships the **committed** `verify_release_zip.py`, whose `.env` rule flags `infra/.env.cloud.example` and `infra/.env.worker.example`. Run on its own ZIP it exits 1 (`forbidden_files`). The fix exists only in the uncommitted working tree. | `git show HEAD:reports/task020_evidence/release/verify_release_zip.py` line 22 vs working tree; my run of both versions | Commit the verifier fix, rebuild the ZIP from the new HEAD, then run the verifier **extracted from the new ZIP** on that ZIP and record the result. |
| R2-02 | Medium | Main 2D heatmap is tiny on phones: plot area 185×139 px in a 332×460 px chart; the colour bar takes the full height. | `VisualisationSuite.tsx` / `PlotlyChart.tsx` layout; my `m390_03_results_heatmap.png`; `after/mobile_390_results_heatmap_touch.png` | Below ~480 px: horizontal colour bar under the plot (`colorbar.orientation="h"`), smaller margins, chart height ≈ width × Ly/Lx + bar. |
| R2-03 | Low | Domain schematic labels render at ~7.5 px on a 390 px phone (SVG scale 0.6). R1-UI-3 is fixed on desktop only. | `DomainSchematic.tsx:121,178-218`; measured: svg width 294 px, text box 9 px | Use a narrower viewBox / larger font on small screens, or move side labels below the plate. |
| R2-04 | Low | At 390 px the legend overlaps the "x [m]" axis title on the 1D "Primary vs Reference" chart. | my `m390_12_pinn.png` | Raise bottom margin or put the legend at the top on narrow widths. |
| R2-05 | Low | Reference-only runs get a "PINN vs Reference" tab comparing analytical with itself (0.0000 %); the |Error| axis shows −1…+1; reference energy imbalance (0.138 %) larger than PINN (0.017 %) without explanation. | `ComparisonPanel.tsx`; my `desk_12_pinn.png`; `after/dark_results_compare_1440.png` | Rename the tab for reference runs (e.g. "Solver cross-check") or default to CN vs analytical; set `rangemode:"tozero"` on |Error| axes; add a one-line note on coarse-grid quadrature. |
| R2-06 | Low | Case-1C T(t): the Dirichlet step at t=0⁺ is drawn as a 30 s linear ramp. | my `desk_12_scientific.png` | Draw with `line.shape:"hv"` for the first interval or add markers and a "step at t=0⁺" note. |
| R2-07 | Low | After a live benchmark, the context strip shows "Selected case Case-2B · Active run … Case-1A"; benchmark runs replace the active run. | my `desk_20_bench_done.png`; `ContextStrip.tsx` | Do not promote benchmark sub-runs to the global active run, or label them "Benchmark run". |
| R2-08 | Low | CSP `connect-src 'self' https:` allows fetches to any HTTPS host. | `frontend/public/_headers:7` | Generate `_headers` at build time with the exact API and Supabase/OIDC origins. |
| R2-09 | Low | Navbar role can differ from the server role: the UI shows the first role-like claim even if invalid and shows nothing for a generic Supabase sign-in (server: viewer). User learns about "viewer" only from a 403. | `pkceAuth.ts:145-151`; `auth.py:45-57`; `Navbar.tsx:248` | Show "viewer (no run permission)" when no valid THERMOSIM role is present; disable Run with a tooltip. |
| R2-10 | Low | `register_worker` accepts any PEM type and, on conflict, replaces the public key of an already **active** worker without returning it to `pending`. | `hybrid_repo.py:239-241` (Postgres), `:951-953` (SQLite); `hybrid_api.py:262-277` | Validate Ed25519 at registration; on key change set `status='pending'` and audit the rotation. |
| R2-11 | Low | Worker `/complete` with metadata lacking `resolution` raises `KeyError` → HTTP 500, and the uploaded object is not cleaned up. | `hybrid_service.py:923-926` | Validate `metadata_json.resolution.{nt,nx}` and raise `BackendError(422, "artifact_schema_invalid")` (already in the cleanup list). |
| R2-12 | Low | `PROGRESS.md` (~110) and several `docs/` files use `file:///F:/…` links (broken on GitHub); ~30 tracked files contain `C:\Users\Subodh\…` paths. | `git grep -l "file:///"`, `git grep -l "Users[\\/]Subodh"` | Rewrite to repo-relative links; replace local paths with `<repo>` / `<user>` placeholders in reports where practical. |
| R2-13 | Low | Public repo carries ~57 MB of superseded candidate arrays and 395 report files; ZIP ships duplicate legacy/staging benchmark folders and `TASK_PROMPT.md`. | `experiments/pinn/outputs/candidates_*`, `experiments/benchmarks/outputs_legacy_mlp_backup/`, `outputs_task004F8_staging/` | Move superseded artifacts to a GitHub Release asset or drop them from the tip; extend the ZIP exclude rule to legacy/staging folders. |
| R2-14 | Low | Dangling doc references: `TASK_020_GITHUB_PUBLICATION.md` and `TASK_020_FINAL_ACCEPTANCE.md` do not exist; `TASK_020_GITHUB_REPOSITORY_AUDIT.md` is untracked; README:112 names a non-existent `/jobs` route. | `TASK_020_FINAL_TEST_EVIDENCE.md` §7; `PROGRESS.md`; `README.md:112` | Write and commit the referenced files (or remove the references) before the final ZIP rebuild; fix the README route list. |
| R2-15 | Low | Worker uses `SimulationManager` private fields `_jobs_lock` / `_jobs`. | `src/thermosim/worker/runner.py:185-186` | Add a small public `wait_for_job(local_id)` on `SimulationManager`. |
| R2-16 | Low | Results tab disabled before the first run with no explanation. | `Navbar.tsx:42,184` | Add `title="Run or open a simulation first"` / `aria-describedby`. |
| R2-17 | Low | Benchmark table: baseline row "0" without unit, other rows "0 K". | my `desk_20_bench_done.png`; `BenchmarkLab.tsx` | Format the baseline cell with the unit (or "—"). |

No Critical or High findings.

## Round 1 claims checked against the code

| R1 ID | Claimed | My check |
|---|---|---|
| R1-SEC-1 | Fixed | **Confirmed** (`002_lock_down_data_api.sql`; RLS on all 5 tables, revokes incl. sequences). |
| R1-SEC-2 | Fixed | **Confirmed** (`pkceAuth.ts:255-267,319-328`: Supabase mode does not send/require `state`, 10-min tx age, OIDC still requires `state`). |
| R1-SEC-3 | Fixed | **Confirmed** (`auth.py:45-57`, default `viewer`; `core.py:430-432` validates the env value). |
| R1-SEC-4 | Fixed | **Confirmed**; residual `connect-src https:` noted as R2-08. |
| R1-ARCH-1 | Fixed | **Confirmed** by reading `runner.py:160-200,290-300` (heartbeat runs until `finally`). |
| R1-ARCH-2 | Fixed | **Confirmed** (`app.py` `_reap_once` via `asyncio.to_thread`). |
| R1-ARCH-3 | Partially fixed | **Confirmed as stated** (timeouts added; single connection remains). |
| R1-SCI-1 | Fixed | **Confirmed** (one `build_compare_limitations` used by `services.py:2114` and `hybrid_service.py:773`). |
| R1-UI-1/2 | Fixed | **Confirmed** in my own benchmark run (explanation text; 0.68× shown in warning colour). |
| R1-UI-3 | Fixed | **Desktop only** — still ~7.5 px at 390 px (R2-03). |
| R1-UI-4 | Fixed | **Confirmed** (no mode-bar/title overlap in my 390 px shots). |
| R1-UI-8 | Fixed | **Confirmed** ("Results not loaded · open this run from Session History"); related R2-07 remains. |
| R1-REPO-1 | Fixed | **Confirmed for README**; the same problem remains in `PROGRESS.md` and `docs/` (R2-12). |
| R1-REPO-2 | Partially fixed | **Confirmed as stated** (R2-13). |

The matrix is honest about what is partial, open or deferred. The test-evidence file is consistent with what I could
check (tool versions in `requirements.lock.txt`/`pyproject.toml`, checkpoint hashes, CSP test, frontend counts 70/12,
honest record of the 1-failure run and the PostgreSQL 16 gap); its one inaccuracy is the dangling reference (R2-14).

## Verified as correct

- Owner isolation on every user route; role checks on every mutating route; admin-only worker enrolment.
- Ed25519 worker signing with replay protection; plane separation between user and worker credentials.
- Safe NPZ loading (no pickle), checksum/size/shape/finite checks, attempt-scoped object keys.
- RLS + revoke migration; strict script CSP whose hash matches the shipped HTML.
- Canonical checkpoints unchanged (SHA-256), reverify 5/5 PASS, gates unchanged.
- Frontend: tsc clean, 70/70 tests; no console errors, no overflow, no inert controls in my walk-through.
- Release ZIP integrity (checksums, manifest, no secrets/forbidden files) with the working-tree verifier.

## What I could not check

- Full pytest suite (not re-run by instruction; relied on `TASK_020_FINAL_TEST_EVIDENCE.md`).
- Live PostgreSQL / network-separated worker tests, real Supabase, Render, Cloudflare R2/Pages, Docker image build,
  GitHub Actions on a real remote.
- Hybrid-mode UI with a real OIDC sign-in (no identity provider available); I reviewed `pkceAuth.ts` by reading only.
- Screen-reader and keyboard-only accessibility beyond reading `aria-*` attributes.
- The PowerPoint deck content (only that it opens with 15 slides).

## Verdict

**PASS WITH CONDITIONS**

Conditions (must be done before the final ZIP is handed in):
1. **R2-01:** commit the `verify_release_zip.py` fix, rebuild the ZIP from the new HEAD with the same builder, and run
   the verifier taken *from inside the new ZIP* against it; it must report `failed: []`.
2. **R2-14:** create and commit the referenced documents (`TASK_020_FINAL_ACCEPTANCE.md`, `TASK_020_GITHUB_PUBLICATION.md`,
   and decide on the untracked `TASK_020_GITHUB_REPOSITORY_AUDIT.md`) or remove the references, before that rebuild.

Strongly recommended (not blocking): R2-02 (mobile heatmap size) and R2-03 (mobile schematic text), because a judge may
open the app on a phone.
