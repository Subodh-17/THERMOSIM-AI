# TASK 014 — Prioritized Multi-Track Roadmap (Phase 5)

**Baseline State:** `master @ 3b5bd13` (`235` pytest passing, `11/64` Vitest passing, `5/5` canonical `reverify.py` passing)  
**Policy:** Zero invented benchmarks, user telemetry, or unimplemented claims; tracks are ranked strictly by risk, severity, impact, complexity, verification cost, and dependencies.

---

## Track A — Reliability & Architecture

| Rank | Item ID / Work Package | Severity | User Impact | Scientific Risk | Security Risk | Complexity | Verification Cost | Dependencies | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| **A-1** | **Phase 2 (`ProblemResolver`) + fix `P3-L-2` (`/compare` reload problem reconstruction)** | **Medium** | Persisted runs remain comparable even after server hardware caps change. | Low (`ProblemSpec` only, preserves exact physics) | None | Low (~350 L) | Low (targeted backend + compare tests) | None | Lowest-risk extraction cleanly resolves deferred bug `P3-L-2` and shrinks `services.py` to `~2,486` lines. |
| **A-2** | **Phase 3 (`ResultsPresenter`) + optional hot-cache `.npz` verification toggle** | **Medium** | Eliminates repeated disk SHA-256 reads on hot `BoundedFieldCache` hits when trusted local cache is active. | None (strict SHA verification remains default unless opted out) | Low (must keep SHA verify mandatory when untrusted disk mutation matters) | Medium (~380 L) | Medium (memory/binary/event-loop suites) | `A-1` | Decouples snapshot serialization from `SimulationManager` while preserving `409`/`410` contracts. |
| **A-3** | **Phase 3.5 (`reference_runner.py`) + Phase 4 (`ReferenceComparator`)** | **Medium** | Cleaner boundary around `Case-2B` authoritative CN cache, shared reference grid solver, and monotonic validation write-back. | Medium (must keep high-Nt / wall-step parity untouched) | None | Medium (~65 L + ~640 L) | High (scientific/compare + binary suites) | `A-2` | Prevents Phase 4 <-> Phase 5 circular coupling while isolating `~655` lines and preserving `_validated_2b_ref_cache` / `_solve_reference_grid` test hooks. |
| **A-4** | **Phase 5 (`SimulationExecutor`)** | **Medium** | Separates PyTorch/PDE stage computation from `_transition_locked` / `.npz` cleanup. | Medium (cancel/GPU mutex/TF32 guard) | None | High (~550 L) | High (full `235`+ pytest + `reverify.py`) | `A-3` | Completes `services.py` decomposition (`~971` L facade) while honoring `_predict_on_grid` / `_gpu` test hooks. |
| **A-5** | **Deferred Lows (`P3-L-3` factory entrypoint, `L-4(2)` torch threads restore, `D-10` Idempotency-Key, `F-UX-01` `"Completed Session Runs Timing Log"` copy)** | **Low** | Prevents import-time env failures, repeated duplicate submits, and minor UI table heading confusion. | None | Low | Low | Low | None (UI copy independent) | Clean incremental hygiene items once core extractions land. |

---

## Track B — Production Deployment Security (Mandatory Before Any Non-Loopback / Multi-User Hosting)

| Rank | Control | Severity | User Impact | Scientific Risk | Security Risk | Complexity | Verification Cost | Dependencies | Minimum Release Gate Requirement |
|---|---|---|---|---|---|---|---|---|---|
| **B-1** | **Reverse Proxy TLS 1.3 + External OIDC/JWT Authentication (`P-OPS-01`)** | **Critical** (for remote) | Requires login/bearer token for remote use. | None | **High** (blocks unauthenticated GPU/CPU compute abuse) | Medium | Medium (live proxy + `401/403` integration smoke) | None | Reject unauthenticated `/api/*` requests (`401`/`403`); disable external access without TLS termination. |
| **B-2** | **RBAC & Per-Owner Resource Isolation (`SCHEMA_VERSION = 2` `owner_sub`)** | **High** | Prevents cross-user job reads, exports, and cancellations. | None | **High** (multi-tenant data leakage / DoS) | Medium | Medium (SQLite migration + ownership tests) | `B-1` | Migrate SQLite `jobs` table (`owner_sub`, role gates `view`/`run`/`admin`) cleanly with backward upgrade test. |
| **B-3** | **CORS Header Narrowing, Security Headers & Per-Identity Rate Limiting** | **High** | Prevents quota starvation by a single caller and tightens browser surface. | None | **High** | Low-Medium | Low-Medium | `B-1` | Replace `allow_headers=["*"]` with explicit allowlist; add proxy/app request rate limits & `max_body_bytes`. |
| **B-4** | **Clean Container Image, CI Workflow & Clean-Host `.venv` Verification (`P-ENV-01`)** | **High** | Proves reproducible Linux/CUDA installs without host `--system-site-packages` (`355` packages). | Low | **Medium** (`pip-audit` + lockfile verification) | Medium | Medium | None | Multi-stage `Dockerfile` + GitHub Actions running `pip-audit`, `npm audit`, `tsc`, Vitest, pytest, and `reverify.py`. |
| **B-5** | **Operational Metrics (`/metrics`), Actor Audit Logging & Automated WAL Backup Job** | **Medium** | Gives operators saturation alerts and automated off-host RPO backup drills. | None | Medium (audit trail) | Low-Medium | Low | `B-1` | Expose Prometheus queue/cache/error counters + automated `sqlite3.Connection.backup()` + `.npz` SHA-256 cron test. |

---

## Track C — Hackathon Presentation Readiness

### Current Assets Verified (`deliverables/THERMOSIM_AI_PPT_PREPARATION_KIT/`)
- **Complete & Verified Intact (`130/130` manifest files, ZIP SHA-256 `fdf5c1aaf9edc22b9b69c2d7bdd8e5294b6ab13c56df88de71929c37b2e5bf18`):**
  - 14-slide guide (`PPT_SLIDE_BY_SLIDE_GUIDE.md`), `SCIENTIFIC_METHODOLOGY.md`, `CANONICAL_CASES.md`, `ORGANIZER_REQUIREMENTS.md`, `JUDGE_QA.md`, `LIMITATIONS_AND_FUTURE_WORK.md`, Mermaid architecture diagrams (`D_architecture_diagrams/`), canonical charts/metrics (`E_canonical_cases/`), and strict fresh vs. historical provenance rules (`RESULTS_AND_BENCHMARKS.md`).
  - Honest disclosures already embedded cleanly: `Case-1C` Reference-Only, custom runs bounded & unvalidated, `Case-2B` post-step windowing (`t >= 20s` `0.419%`), `PS3-3.3-GH-01` domain-decomposition NOT implemented (DDP vs domain decomposition), and workstation-only unauthenticated security boundary.

### Identified PPT Kit Deltas (Honest Pre-Presentation Findings — Preserving `deliverables/` Untouched)

| Rank | Gap in Current PPT Kit (`deliverables/` Frozen at TASK 011) | Severity | Impact on Demo / Judging | Action & Cost |
|---|---|---|---|---|
| **C-1** | **Pre-TASK-013 UI Screenshots in Recommended Set (`G_screenshots/task011_20261216_after_redesign/`):** `dark_results_charts_1440.png` shows the pre-`F-UI-01` blank `Case-2A` Boundary Flux box and `dark_overview_390x844.png` shows the pre-`F-UX-01` clipped mobile nav tab (`UI_AND_FEATURES.md:18, 22`). | **Medium** | If pasted into slides, judges may spot a blank chart box that is already fixed in the live application! | When building slides from the kit, replace those two images on slides with [`reports/task013_evidence/pkg_a_charts/case2a_charts_dark.png`](file:///F:/wce%202027%20thermosim%20AI/reports/task013_evidence/pkg_a_charts/case2a_charts_dark.png) and [`reports/task013_evidence/pkg_e_mobile/mobile_390_dark_overview.png`](file:///F:/wce%202027%20thermosim%20AI/reports/task013_evidence/pkg_e_mobile/mobile_390_dark_overview.png). |
| **C-2** | **Gate Counts & Bundle Metrics reflect TASK 011 (`219` pytest, `9/53` Vitest, `334.64 kB` / `97.71 kB` gzip) in `PROJECT_OVERVIEW.md:27` and `RESULTS_AND_BENCHMARKS.md:64–67`.** | **Low** | Understates final verification coverage (`235` pytest, `11/64` Vitest, `338.97 kB` / `98.85 kB` gzip, plus bounded `32 MB` cache, threadpool isolation, and WAL backup test). | Optionally quote TASK 013 final gate metrics verbally/on-slide with `TASK_013_FINAL_ACCEPTANCE.md` attribution (keep `deliverables/` kit ZIP unchanged unless explicitly authorized to regenerate). |
| **C-3** | **Live Demo Flow Check (Workstation Rehearsal):** Rehearse the 3-minute live walkthrough before judging (`Overview` -> `Case-2A` Pretrained PINN -> `Scientific Charts` showing populated `ε_E(t)` -> `PINN vs Reference` `|ΔT|` -> `Benchmark Lab` -> `Mobile 390px` responsive check) so warm-up (`CheckpointCache` & first `torch.optim` import) stays fast during live judging. | **Low** | Eliminates cold-start pauses (~5–6 s) during live demo. | Run one warm `Case-1A`/`Case-2A` call pre-stage; zero code edits needed. |

---

## 4. Recommended Next Implementation Task

- **If prioritizing Hackathon Submission / Live Demo:** Execute **C-1 / C-3** (build slides using the TASK 013 fixed chart/mobile screenshots from `reports/task013_evidence/` alongside the verified `235`/`64` test counts, and rehearse warm demo startup) — zero code risk before judging.
- **For the next Engineering Sprint (Post-Hackathon / Pre-Production):** Start with **Track A-1 (Phase 2: Extract `ProblemResolver` & fix `P3-L-2`)** before touching remote security, OR **Track B-1..B-4** immediately if remote hosting is requested first (never expose `THERMOSIM_ALLOW_REMOTE=1` externally until **B-1 + B-2 + B-3** pass live `401/403` proxy tests).
