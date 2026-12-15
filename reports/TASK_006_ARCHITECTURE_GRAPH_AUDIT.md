# TASK 006 — Architecture Graph Audit (Phase 0)

**Author:** Claude (lead architect / independent quality gate)
**Date:** 2026-12-15
**Baseline:** branch `master`, HEAD `ce98ffb`, plus a large uncommitted working tree (gap register G-01)
**Method:** Graphify 0.9.129 AST extraction, followed by reading the source files the graph pointed to.

---

## 1. How the graph was built

| Item | Value |
|---|---|
| Tool | Graphify 0.9.129 (`uv tool` install, Python 3.13 tool env) |
| Corpus | 59 code files (`.py`, `.ts`, `.tsx`) under `src/`, `tests/`, `frontend/src/`, `experiments/` |
| Extraction | Deterministic AST only. Markdown reports were excluded on purpose: they are historical claims, which this audit checks independently rather than ingests |
| LLM tokens spent on the graph | 0 |
| Result | 871 nodes, 2,342 edges, 43 communities, **no import cycles** |
| Health check | 378 dangling-endpoint edges (calls into stdlib / third-party symbols that are not in the corpus) and 249 same-endpoint edges merged by the undirected build. Neither indicates corruption, but edge counts are approximate |
| Output | `graphify-out/graph.json`, `graphify-out/graph.html`, `graphify-out/GRAPH_REPORT.md` (`graphify-out/` is git-ignored) |

Files with no extracted symbols: `frontend/src/main.tsx` and `frontend/src/vite-env.d.ts` (expected).

## 2. Most-connected nodes ("god nodes")

| Rank | Node | Edges | Assessment |
|---|---|---|---|
| 1 | `ProblemSpec` (`physics/problem.py`) | 71 | Correct centre of the domain: every layer depends on the physical problem description |
| 2 | `SimulationManager` (`backend/services.py`) | 59 | **Too much responsibility** (see A-01) |
| 3 | `PINNConfig` | 40 | Expected |
| 4 | `evaluate_pinn_against_reference()` | 29 | Expected (validation hub) |
| 5 | `enforce_tf32_off()` | 28 | Precision guard called from every entry point: good |
| 6–10 | `BoundaryCondition`, `train_seq_cpu`, `train_pinn`, `sample_collocation_batch`, `train_ddp_cpu` | 23–26 | Expected |

## 3. Layering found in the code

```
frontend/src (React 19 + Plotly)          one App.tsx state owner, 4 large components
      │  fetch, JSON (no websocket/SSE), 120–180 ms polling
      ▼
backend/api.py (FastAPI router, /api/*)   thin; async handlers, some offloaded with asyncio.to_thread
      ▼
backend/services.py  SimulationManager    validation + problem building + job lifecycle + inference
      │                                    + reference solve + energy audit + comparison + serialisation
      ├── backend/core.py   BackendRuntime: ThreadPoolExecutor(2), gpu_lock, CheckpointCache
      ├── pinn/*            model, trainer, evaluate (private helpers imported directly)
      ├── parallel/*        predict_seq_cpu / predict_thread_cpu / predict_cuda_gpu
      ├── reference/*       analytical, Crank–Nicolson
      └── physics/*         ProblemSpec, cases, conservation, metrics
```

The scientific core (`physics`, `reference`, `pinn`, `parallel`) is clean:
- It does not import the backend.
- The reference solvers are pure functions.
- The graph shows no cycles.

The weaknesses are in the application layer.

## 4. Execution paths traced

### 4.1 Frontend → backend → result (canonical PINN inference)
`SimulationWorkspace.handleSubmit` → `App.handleSubmitSimulation` → `apiClient.runSimulation` (POST `/api/simulations/run`)

On the backend, `api.start_simulation` → `SimulationManager.submit_simulation` → `_resolve_problem_and_validate`, then `executor.submit(_execute_job)`:
- `_execute_job` calls `CheckpointCache.get` → `load_pinn_checkpoint` (`torch.load(weights_only=True)`), then `_predict_on_grid`.
- That calls either `_predict_T_grid` (auto) or `predict_*` (explicit backend, under `gpu_lock` for CUDA).
- Then `_eval_boundary_normal_derivs`, then `audit_energy_conservation` (full interval plus post-step window).
- Results are stored **in the job object in process memory**.

Back on the frontend, `App.pollJobStatus` polls every 180 ms, then calls `getSimulationResults` and renders `VisualisationSuite`.

### 4.2 Reference comparison
`VisualisationSuite` → `App.handleRunComparison` → POST `/compare` (`include_fields: true` is always sent). The backend runs `asyncio.to_thread(compare_with_reference)`, which:
- calls `_solve_reference_grid` to do a **fresh reference solve on the job's own grid**;
- computes `compute_error_metrics` and two energy audits;
- returns the full reference and absolute-error fields as JSON lists.

### 4.3 Cancellation and timeout propagation
| Stage | Cancel observed? | Timeout observed? |
|---|---|---|
| Queued (future not started) | Yes: `future.cancel()` | n/a |
| Between stages (`_check_abort`) | Yes | Yes |
| `train_pinn` inner loop | Yes, via `cancel_check=job.cancel_event.is_set` | **No.** The timeout is not passed in, so it is enforced only after training ends |
| Checkpoint load, inference, reference solve, energy audit | **No.** Each runs to completion | **No** |
| `/compare` (runs outside the executor) | **No cancel API at all** | **No** |
| Process shutdown (`BackendRuntime.shutdown`) | Running jobs are **not** signalled. `executor.shutdown(wait=True)` blocks until they finish | — |

### 4.4 State management
| State | Where it lives | Lifetime |
|---|---|---|
| Jobs, results, metadata | `SimulationManager._jobs` dict (in memory, capped at 64 stored jobs) | Lost on backend restart |
| Checkpoint models | `CheckpointCache` (in memory, per device) | Process lifetime, never evicted |
| Canonical metrics | `_canonical_metrics_cache` (never invalidated) | Process lifetime: a re-evaluated `metrics.json` is not seen until restart |
| Run history | React state `recentRuns` (last 15) | Lost on page reload |
| UI navigation | React state `activeTab` | No URL routing, so no deep links and reload resets the UI |

### 4.5 Configuration and environment dependencies
- `BackendSettings` is a frozen dataclass with hard-coded defaults. Only `THERMOSIM_CORS_ORIGINS` is read from the environment.
- Resource caps, worker count, timeout and the output directory **cannot be configured** without editing code.
- Frontend: `VITE_API_BASE_URL` sets the client base URL and `VITE_API_PROXY_TARGET` sets the dev/preview proxy.
- The backend default `outputs_dir` is derived from `__file__` (`parents[3]`). That only works with an editable install from the repo; a wheel install would point at the wrong directory.

## 5. Coupling problems found

| ID | Severity | Finding | Evidence | Remediation |
|---|---|---|---|---|
| A-01 | Medium | `SimulationManager` (1,034-line `services.py`, 59 graph edges) owns at least seven responsibilities: request→domain translation, validation, job lifecycle, inference dispatch, reference solving, energy audit, comparison and response serialisation | `services.py:169–1034` | Split out a job store, a problem builder and a comparison service. Keep the scientific calls unchanged |
| A-02 | Medium | The backend imports **private** helpers from `pinn.evaluate` (`_energy_window_start`, `_eval_boundary_normal_derivs`, `_predict_T_grid`, `_validation_axes`). The backend and the validation suite are coupled through underscore names with no stability contract | `services.py:41–46` | Make them public in `thermosim.pinn` (they already are de facto), with tests |
| A-03 | Low | `api.start_simulation` reaches into `manager._get_job` | `api.py:59` | Add a public `wait_for(sim_id, timeout)` on the manager |
| A-04 | Medium | `/compare` is a second, unbounded execution path. It bypasses the executor, queue limit, GPU-free accounting, cancel and timeout (see the backend findings in the gap register) | `api.py:101–108`, `services.py:950` | Run comparisons as jobs, or through the same bounded executor, and cache reference fields per job |
| A-05 | Low | The analytical-case list `("Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A")` is duplicated three times in `services.py`, separately from the physics registry | `services.py:494, 823, 965` | Derive it from `reference.evaluate_analytical` capability |
| A-06 | Medium | Frontend: `SimulationWorkspace.tsx` (1,028 lines) and `VisualisationSuite.tsx` (1,027 lines) are monolithic components. All form state, validation and request building sit in one component. There is no shared design-system layer: colours like `#0f1726`, `#080d17` and `#0b1220` are hard-coded inline across files | `frontend/src/components/*` | Phase 2 design system: tokens, primitives, feature-folder split |
| A-07 | Low | Tests import private names (`_partition_ranges`, `_run_cli_subprocess`), and one test module imports another (`tests.test_mms_and_convergence`) | `tests/test_parallel/*`, `tests/test_energy_conservation.py:20` | Acceptable for white-box tests. Move shared problem builders into a `tests/_helpers.py` |

## 6. Test coverage seen through the graph

| Area | Covered by real tests | Gap |
|---|---|---|
| Physics, reference solvers, MMS, conservation | Yes (unit, convergence order) | No property-based tests (`hypothesis` is installed but not declared and not used) |
| PINN model, losses, autograd, StepLifted loader | Yes. Mismatched state-dict tests exist | No **corrupted/truncated `model.pt`** test. No manifest-hash-mismatch test |
| Parallel prediction and training | Yes (parity, partitions, affinity) | — |
| Backend API | Yes (TestClient plus one live uvicorn boot) | Cancel is tested only with **mocked** execution (`test_resource_limits_concurrency_mocked_execution_and_cancel`). No test of cancelling a *running* solve, timeout enforcement, compare concurrency, restart behaviour, or shutdown with running jobs |
| Frontend | One Playwright E2E test (real backend, Edge) | **No component, unit or accessibility tests, and no lint configuration.** The E2E test writes into the historical evidence directory `reports/qa_screenshots_task005C/` (gap register G-05) |

## 7. Conclusion

The scientific packages are well layered and acyclic, and their tests are strong. The architectural risk is concentrated in three places:
1. A single in-memory `SimulationManager` that is not cancellable mid-stage.
2. A second, unbounded execution path through `/compare`.
3. A monolithic frontend with no design-system layer and no frontend unit tests.

None of these needs a rewrite of the scientific core.
