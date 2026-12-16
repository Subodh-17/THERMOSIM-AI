# TASK 006 — Remaining Engineering Scope & Prioritized Roadmap (Post-Package 6)

**Date:** 2026-12-16  
**Baseline Commit:** `a06c1f7c840f3e47cbd77a88ad0a52f227043a6a` (`master`)  
**Sources Audited:** `reports/TASK_006_GAP_AND_RISK_REGISTER.md`, `PROGRESS.md`, `tests/test_frontend_e2e.py`, `requirements.lock.txt`, and `pyproject.toml`.

---

## 1. Current Gap Inventory (Truthful Post-Commit Reconciliation)

Forensic inspection of the repository alongside `TASK_006_GAP_AND_RISK_REGISTER.md` shows several gaps had already been committed in Packages 1, 4, 5, and 6 (`cd6a676`, `3ae3b70`, `3483dd8`, `a06c1f7`) but carried stale register labels (`G-04`, `G-05`, `G-06`, `G-11..G-17`, `G-20`, `G-27`, `G-31`, `L-2`, `L-3`).

Reconciled true open status across all findings:
- **Critical:** **0**
- **High:** **1 open** (**`G-07`** — Backend/E2E/dev dependencies omitted from `requirements.lock.txt` and `hypothesis` omitted from `pyproject.toml`; note `G-05` & `G-06` were already closed & committed in Package 1 `cd6a676` via `_e2e_support.py` and verified by `test_test_infrastructure.py`).
- **Medium:** **0 open** (`G-08`–`G-22` all resolved and committed across `cd6a676`, `83331e2`, `3ae3b70`, `3483dd8`, `a06c1f7`).
- **Low (Actionable):** **4 open** (**`G-25`**, **`G-26`**, **`G-28`**, **`G-30`**).
- **Low / Informational (Explicitly Deferred or Environment Constraints):** **4 recorded** (**`G-23`** protected checkpoints predate field, **`L-1`** protected experiment manifests, **`L-4`** optional extra `nt=1201` assertion, **`L-P4-03`** Windows `claude.exe` CLI unavailability).

---

## 2. Domain-by-Domain Engineering Assessment

| Domain | Current Readiness | Remaining Gaps / Risks |
|---|---|---|
| **Scientific Validation (`physics`, `pinn`, `reference`)** | **Complete & Verified** | None required (`G-03`, `G-18`, `G-19`, `G-24` closed; 5 canonical PINN gates + CN/analytical parity pass in `pytest`). Protected manifests `G-23`/`L-1` intentionally immutable; custom smooth Dirichlet `t=0` energy window heuristic (`G-30`, Low) is the sole minor custom-problem accuracy improvement remaining. |
| **Parallel Computing (`parallel`)** | **Complete & Verified** | `seq_cpu`, `thread_cpu`, `mp_cpu`, `cuda_gpu`, `ddp_cpu`, `BenchmarkLab`, and telemetry parity verified (`0.0 K` `float64` binary parity in Package 6). Optional `pinn.evaluate` private-helper cleanup (`G-25`, Low). |
| **Backend Reliability, Persistence & Transport (`backend`)** | **Complete & Verified** | `G-02`, `G-08`, `G-09`, `G-10`, `G-11`, `G-17`, `G-21`, `G-22`, `G-29` closed. Minor cleanliness & safety hardening left: `G-25` (public `manager.wait_for` / helper exports), `G-26` (single `ANALYTICAL_CASES` constant), and `G-28` (non-loopback bind guard). |
| **Frontend Workspace & UX (`frontend`)** | **Complete & Verified** | Semantic Dark/Light themes, WCAG 2.1 AA (`0` axe violations), lazy chunks (`96.74 kB` gzip entry), persistent paginated history + reload recovery, and `TSIM` binary transport (`-78%` payload) all committed (`3ae3b70`, `3483dd8`, `a06c1f7`). |
| **Reproducibility & Deployment Readiness** | **1 High Gap Open (`G-07`)** | **`G-07` [HIGH]:** `requirements.lock.txt` omits FastAPI, Uvicorn, Starlette, httpx, Playwright, Hypothesis, and transitive backend pins; `pyproject.toml` omits `hypothesis` in `[project.optional-dependencies].dev`. **`G-28` [LOW]:** FastAPI app/CLI lacks an explicit guard warning or blocking non-loopback `--host` exposure without auth acknowledgment. |

---

## 3. Prioritized Next Packages (Dependency-Ordered Proposal)

### Recommended Immediate Next Package — **Package 7: Reproducible Environment Lock & Deployment Boundary (`G-07` [HIGH] + `G-28` [LOW])**
- **Why First (Evidence & Dependency Order):** `G-07` is the **sole remaining High finding** blocking a 100% High-clean production-readiness verdict, and it has zero coupling to the scientific core or frontend. Grouping **`G-28`** alongside `G-07` aligns naturally with installation, `README.md` runbook, and runtime server launch boundaries without touching solver or PINN math.
- **Scope:**
  1. Pin exact tested `.venv` web, E2E, and dev packages (`fastapi==...`, `uvicorn==...`, `starlette==...`, `httpx==...`, `playwright==...`, `hypothesis==6.168.3`, and transitive dependencies) in `requirements.lock.txt`, and declare `hypothesis` in `pyproject.toml` `[project.optional-dependencies].dev`.
  2. Add a dry-run/sync verification test confirming `requirements.lock.txt` covers every imported production/backend/test runtime package and matches `.venv` versions.
  3. **`G-28`**: Add an explicit server-startup host safety check / helper (`THERMOSIM_ALLOW_REMOTE=1` or documented boundary) refusing accidental unauthenticated `0.0.0.0` binding unless explicitly opted in, plus clear deployment boundary documentation in `README.md`.
- **Risk & Effort Estimate:** **Low risk**, **~0.5–1 hour** (lockfile export, pyproject sync, host-guard unit test, regression suite).

---

### Follow-On Package — **Package 8: Clean API Boundaries & Custom Energy-Window Precision (`G-25`, `G-26`, `G-30`, `L-4` [ALL LOW])**
- **Why Second:** All four items are localized **Low** quality improvements with no security, installation, or production blockers. Must preserve strict parity with canonical tests (modifying `pinn.evaluate` exports requires careful inspection of re-exports without altering numerical behavior).
- **Scope:**
  1. **`G-25`:** Promote `_validation_axes`, `_predict_T_grid`, `_energy_window_start`, `_eval_boundary_normal_derivs` (or thin public wrappers) in `thermosim.pinn.evaluate` and expose `SimulationManager.wait_for(...)` so `services.py` and `api.py` stop calling private cross-module symbols.
  2. **`G-26`:** Centralize the canonical analytical case list (`("Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A")`) into a single shared constant.
  3. **`G-30`:** Improve custom-problem energy window detection in `services.py` by checking actual $t=0$ IC/BC discontinuity magnitude instead of treating every smooth custom Dirichlet BC as step-discontinuous.
  4. **`L-4`:** Optionally add the independent `nt=1201` Crank-Nicolson convergence test assertion if desired.
- **Risk & Effort Estimate:** **Low-Medium risk** (touches `pinn/evaluate.py` public surface & custom energy window logic), **~1–1.5 hours**.

---

## 4. Recommended Decision Before Next Implementation

1. Authorize **Package 7 (`G-07` + `G-28`)** to bring the repository to **0 Critical, 0 High, 0 Medium** open gaps.
2. Confirm whether **Package 8 (`G-25`, `G-26`, `G-30`, `L-4`)** should follow or be deferred/accepted as Low findings once `G-07` closes.
