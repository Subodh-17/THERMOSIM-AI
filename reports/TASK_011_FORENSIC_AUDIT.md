# TASK 011 — Phase A: Forensic Repository Audit

**Date:** 2026-12-16
**Audited state:** `master` @ `b0694570cb754d2346298de41768694ac6379ba0` (parent `97b2db5`). The working tree was clean at the start.
**Mode:** read-only. No implementation file was changed during Phase A.

## 1. Repository state, verified rather than assumed

| Item | Expected (brief) | Observed | Verdict |
|---|---|---|---|
| Branch / HEAD | `master` @ `b069457` | `master` @ `b069457`. No other branches or worktrees, no stash, no remote configured | Match |
| Parent | `97b2db5` | `97b2db5` | Match |
| Working tree | clean | clean (`git status --short` empty) | Match |
| PDF SHA-256 | unchanged | `7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf` | Match |
| Python / torch / CUDA | 3.11 / 2.14.0+cu130 / 13.0 | `.venv`: 3.11.0, `torch 2.14.0+cu130`, CUDA 13.0, `cuda.is_available()=True`, FastAPI 0.141.1 | Match |
| Node / npm | 24.14.0 / 11.9.0 | **v22.18.0 / 10.9.3** | **Differs.** Recorded as A-INFO-1; every build and test below uses 22.18.0 |
| Backend tests | 216 pass (historical) | **Fresh: `216 passed in 1476.54 s`, rc 0** (`.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --durations=15`) | Reproduced |
| Frontend typecheck | 0 errors | **Fresh: `tsc --noEmit` rc 0** | Reproduced |
| Vitest | 33 tests | **Fresh: 7 files / 33 tests passed (11.3 s)** | Reproduced |

## 2. Tools used, and what each contributed

| Tool | Use | Contribution |
|---|---|---|
| **graphify** (local CLI, `graphify update .`, AST only, no LLM) | Rebuilt the stale 2026-12-15 graph (pre-Packages 4–8). Then `cycles`, `importers` and `outline` | 4,723 nodes and 8,646 edges. **No circular import dependencies.** God nodes: `SimulationManager` (108 edges), `ProblemSpec` (95), `BackendSettings` (71), `create_app` (56). The backend core is concentrated in `services.py` (2,827 lines), noted under A-L-6 |
| **ponytail-audit** skill | Repo-audit checklist (bug, risk, scale, missing test, speed, lean) applied to backend, frontend and the scientific modules | Structured the review below |
| **Playwright + Edge** (real uvicorn, isolated Vite build) | `capture_ui.py`: 30 full-page screenshots, 2 themes × 5 viewports, plus a canonical run, comparison and benchmarks | Visual evidence for A-M-1 to A-L-5. Overflow probe: **0 horizontal overflow** at all viewports |
| pytest / tsc / Vitest | Fresh baseline gates | §1 |
| Not available | `graphify` MCP server (needs OAuth), `design:*` Figma/Notion connectors (need auth) | Not needed; the local graphify CLI and the Playwright capture are the substitutes |

## 3. Findings register

Severity scale: Critical, High, Medium, Low, Info. "Now" means fixed in TASK 011.

| ID | Sev | Module / file | Evidence | Impact | Reproduction | Correction | Regression test | Change risk | Decision |
|---|---|---|---|---|---|---|---|---|---|
| **A-M-1** | **Medium** | `VisualisationSuite.tsx` (22), `ComparisonPanel.tsx` (9), `BenchmarkLab.tsx` (4): 35 axis and colorbar `title` strings | `plotly.js-dist-min` is **3.7.0**. Plotly v3 removed the string shorthand for `title`; only `{text: ...}` renders. Screenshots `before/*_results_*.png` show **no axis titles and no colorbar unit labels** on every heatmap, line chart and comparison plot, while the object-form chart titles do render | **Scientific readability:** units (x [m], T [K], \|ΔT\| [K], Energy [J/m]) are invisible on every plot, against specification visualisation and the brief §5.5 | Run any case, open Results: no `x [m]`/`y [m]` axis titles, no `T [K]` colorbar title | Convert every axis and colorbar `title: "..."` to `title: { text: "..." }` | Browser test asserting rendered `.g-xtitle`/`.g-ytitle`/`.cbtitle` text with units; a Vitest source guard | Very low: layout-only | **Now** |
| **A-L-1** | Low | `ValidationAssessmentPanel.tsx`, `OverviewDashboard.tsx`, `BenchmarkLab.tsx`, `ProvenancePanel.tsx` | UI shows raw backend identifiers: `HISTORICAL_CANONICAL`, `CURRENT_RUN`, `HYBRID`, `Modes: pinn_pretrained, pinn_train, reference`, model `mlp` | Lower comprehension for reviewers and new users; looks like a debug view | Open Overview or Results | A display-label map (data unchanged), with the raw value kept in `title`/provenance | Vitest on the label map | Low | **Now** |
| **A-L-2** | Low | `index.css`, `SimulationWorkspace.tsx` | Canonical (locked) inputs are `disabled` but styled exactly like editable inputs (`before/*_workspace_case2a_1440.png`) | Users cannot tell which parameters are locked | Select any canonical preset | Global `:disabled` input/select styling: muted surface, dashed border, `not-allowed` cursor | Playwright computed-style check | Very low | **Now** |
| **A-L-3** | Low | `Navbar.tsx` | At 390×844 the nav wraps to 3 rows (`before/dark_overview_390x844.png`), and the header is about 150 px tall at 1440 because there are two rows | Wasted vertical space; awkward mobile navigation | Narrow viewport | Single-row header with a horizontally scrollable tab strip on small screens | Responsive Playwright sweep (header height, no overflow) | Low | **Now** |
| **A-L-4** | Low | `App.tsx` | No persistent indicator of active case, run state or validation status outside the Workspace and Results tabs | Brief §5.4: the user should always know the active case, running state and validation state | Start a run, switch to Overview | Slim context strip under the header (case, mode, job status/stage, validation badge), derived only from existing state | Vitest render test | Low | **Now** |
| **A-L-5** | Low | `tokens.css`, `index.css`, components | Stock Tailwind slate/sky palette; monospace used for prose values (material names, units, labels); nested card grids; marketing-style hero ("Scientific Simulation Portal") | Generic "AI dashboard" impression (brief §5.2) | Visual | Design system v2 (TASK_011_UI_UX_DESIGN_AUDIT.md): instrument-grade graphite/steel palette, monospace for numbers only, flatter hierarchy, compact case catalogue | Visual QA + axe + existing E2E | Medium (many files): guarded by 216 tests, 7 browser suites and axe | **Now** |
| **A-L-6** | Low (lean) | `services.py` (2,827 lines) | Largest module; mixes job lifecycle, validation write-back and transport | Harder review; no defect observed | — | No refactor: changing it without a measured defect would break the "do not rewrite working systems" rule | — | High | **Defer** (documented) |
| **P3-L-4** (carried) | Low | `app.py` lifespan | `JobStore.open` runs before `BackendRuntime(cfg)` and `SimulationManager(...)`, outside `try`. If either constructor raises, the store lock leaks until process exit | Restart in the same process (tests, embedding) is refused with the "another instance" lock | Make `BackendRuntime` raise after the store opens | Close the store if construction fails | pytest: construction failure releases the lock | Very low | **Now** |
| **P3-L-5** (carried) | Low | `store.py` `JobStore.evict` | Unlinks `.npz` files *inside* the transaction, before commit. A crash between them leaves rows pointing at deleted files (surfaced as 409/410, not silent) | Inconsistent state after a crash mid-eviction | Kill the process between unlink and commit | Delete rows, commit, then unlink files | pytest: eviction commit happens before file removal | Very low | **Now** |
| P3-L-2 (carried) | Low | `services.py` `_load_completed_snapshot` | A compare on a reloaded job re-runs full request admission | A reloaded job can be refused compare for capacity reasons it never hit originally | Documented in the Package 3 register | — | — | Medium | **Defer** (as registered) |
| P3-L-3 (carried) | Low | `backend/__init__.py` | Importing the package runs `BackendSettings.from_env()` (L-P7-03 exit-code edge) | A bad env var breaks even `import thermosim.backend.store` | Registered | — | — | Medium (import-surface change) | **Defer** |
| G-23 / L-1 (carried) | Low | canonical `manifest.json`, `eval_manifest.json` | Legacy manifests lack `init_weights_sha256`; `metrics.json` is not hashed in `eval_manifest.json` | Provenance gap on trusted local files | Registered | Only by retraining (protected baselines) | — | **Protected** | **Defer / document** |
| R-12 (carried) | Med (accepted) | services | A native hang bounds lifespan but not process exit | Operator must kill the process | Registered | Process isolation | — | High | **Accepted** |
| D-10 (carried) | Low | API | No idempotency keys | Duplicate submits are bounded by the queue cap | Registered | — | — | — | **Deferred** |
| SPEC-3.3-GH-01 | — | — | Domain-decomposition Distributed PINN not implemented (ADR-007) | GOOD-TO-HAVE not demonstrated | — | Out of scope (would be new scientific work) | — | — | **Remains not demonstrated** |
| A-INFO-1 | Info | environment | Node 22.18.0 / npm 10.9.3 instead of 24.14.0 / 11.9.0 | Brief's environment statement is inaccurate; builds pass on 22.18 | `node -v` | Document | — | — | Record |

**Scientific modules** (`physics`, `pinn`, `reference`, `parallel`): no defects found in this pass. Phase E re-verifies them independently. **Security and API**: bind guard, CORS, error sanitisation and binary codec bounds checks were re-read, and the TSIM decoder validates magic, version, dtype, alignment, bounds and byte length on both sides. Phase D reports these in full.

## 4. Reconciliation with existing registers

Nothing was deleted. Every open item in `TASK_006_GAP_AND_RISK_REGISTER.md` and `TASK_006_PACKAGE_3_RISK_REGISTER.md` §2b is listed above with its current decision. Items fixed in TASK 011 are marked there with their TASK 011 commit once accepted.

## 5. Phase A conclusion

The baseline is real and reproducible (216/216, tsc, 33/33). There are no Critical or High findings. One Medium (A-M-1: missing units on every plot) and five UI Lows justify the Phase B/C work. Two carried backend Lows (P3-L-4, P3-L-5) are small, safe fixes for Phase D.
