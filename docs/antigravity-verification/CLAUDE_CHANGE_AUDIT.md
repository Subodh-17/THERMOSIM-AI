# Claude Change Audit (`c0e28b0..9a0deb7`)

**Reviewed Commits (5 total, 25 files changed, +460 / −30):**
1. `a017305` — `fix: measure the Case-2B reference error, test networks and PostgreSQL queue in CI`
2. `abf3b99` — `refactor: remove unused imports`
3. `3334b3d` — `docs: add the engineering quality reports`
4. `0ea750c` — `docs: state the solver and network speeds as measured`
5. `9a0deb7` — `fix(parallel): send trained weights by value so Linux cannot lose them when a worker exits`

---

## File-by-File Classification

| File | Commit | Classification | Antigravity Verdict |
|---|---|---|---|
| `.github/workflows/ci.yml` | `a017305` | **CI Expansion** | **Partial / Improved:** Added `networks-and-backend` job with Postgres 17 + `torch==2.14.0` CPU wheels + `325/331` tests, zero weakened assertions. **Missed gap:** unnecessarily passed `--ignore=tests/test_environment_and_specs.py`, dropping 4 portable CPU tests. Fixed on `audit/antigravity-excellence`. |
| `experiments/pinn/case2b_reference_error.py` | `a017305` | **Scientific Analysis** | **Valid Core / Minor Omission:** Correctly exposes `3.12 K` CN error at `t=5 s` and `1.68 K` at `t=10 s` vs `0.71 K` PINN (`t≥5 s`), plus `0.22 K` fine-grid uncertainty and `0.1605 K` `y`-check. **Omission:** `e[1:].max()` hides the `t=0` IC error (`0.86 K` on `ny=21`, `0.91 K` on full `101×101`). Fixed on `audit/antigravity-excellence`. |
| `experiments/pinn/case2b_reference_error.json` | `a017305` | **Scientific Evidence** | Reproducible to exact rounded precision; extended with `max_t0_K` and `max_all_t_K` on `audit/antigravity-excellence`. |
| `src/thermosim/backend/validation.py` | `a017305` | **Scientific Disclosure** | Verified that **only `Case-2B`** emits `ref_quality_kind.startswith("validated_benchmark")` (`services.py:1065,1970,1974,1989`, `hybrid_service.py:254`). Updated on `audit/antigravity-excellence` to disclose `t≥5 s` scope and `t=0` IC error (`0.86 K` / `0.91 K`). |
| `tests/test_recorded_numbers.py` | `a017305` | **Regression Test** | Runs torch-free cleanly and genuinely re-solves `Case-2B` CN against the recorded JSON. Extended on `audit/antigravity-excellence` to assert `max_t0_K`, `max_all_t_K`, and `t=0` disclosure. |
| `tests/test_task022_backend_regressions.py` | `a017305` | **Test Marker** | **Verified justified:** `test_reference_solver_reports_cpu_compute_device_and_rejects_cuda_gpu_backend` passes `"device": "cuda"`, which triggers `422 cuda_unavailable` in `problem_resolver.py:320` on CPU-only CI runners. Marking `@pytest.mark.hardware` is appropriate. |
| `src/thermosim/parallel/training.py` | `abf3b99`, `9a0deb7` | **Bug Fix (Linux IPC) + Import Cleanup** | **Verified sound:** Replaces shared-memory tensor return in `_ddp_cpu_worker` with `{k: v.detach().cpu().numpy() ...}` and reloads with `{k: torch.from_numpy(v) ...}`. Independently tested on `StepLiftedHeatPINN`: `201,728` pickle bytes, `0` read-only arrays, `0` warnings, `all params requires_grad=True`, `_cached_step_axis` updated, and `test_parallel` passed `19/19`. Removed unused `import numpy as np`. |
| `src/thermosim/backend/artifacts.py` | `abf3b99` | **Import Cleanup** | Removed unused `Any`. Imports cleanly. |
| `src/thermosim/backend/hybrid_repo.py` | `abf3b99` | **Import Cleanup** | Removed unused `uuid`. Imports cleanly. |
| `src/thermosim/backend/services.py` | `abf3b99` | **Import Cleanup** | Removed unused `math`, `is_validated_resolution`. Imports cleanly. |
| `src/thermosim/pinn/model.py` | `abf3b99` | **Import Cleanup** | Removed unused `dataclass`. Imports cleanly. |
| `src/thermosim/pinn/trainer.py` | `abf3b99` | **Import Cleanup** | Removed unused `CollocationBatch`. Imports cleanly. |
| `README.md` | `a017305` | **Docs / Honesty** | Verified: hackathon origin added, self-awarded `PASS` labels removed, migration count fixed (`four migrations`). `Case-2B` wording tightened on `audit/antigravity-excellence` for `t=0` and `ny=101` accuracy. |
| `docs/GETTING_STARTED.md` | `a017305` | **Docs Accuracy** | Verified: correctly separates run limits (`401` steps, `250,000` grid values) from training limits (`2,000` steps, `4,096` points). |
| `docs/PROJECT_ARCHITECTURE.md` | `a017305` | **Docs Accuracy** | Verified: `git grep presigned src/thermosim/backend/` confirms only `create_presigned_put` exists; the API reads storage and serves results directly to the browser. |
| `reports/README.md` | `a017305` | **Docs Honesty** | Good warning label about historical AI-written reports. |
| `frontend/src/components/OverviewDashboard.tsx` | `a017305` | **UI Simplification** | Removed raw `TF32: OFF` badge. `tsc`, Vitest (`109/109`), and Vite build pass. |
| `frontend/src/components/ProvenancePanel.tsx` | `a017305` | **UI Readability** | Replaced `allow_tf32=false` with readable `"full precision"` / `"reduced precision (TF32)"` text. *(Minor nit: `float32` vs `float64` could be distinguished, not a bug.)* |
| `docs/engineering-quality/*.md` (7 files) | `3334b3d`, `0ea750c` | **Audit Reports** | **Stale / Partially Inaccurate:** Still claims *"checked at `abf3b99`"* (misses `3334b3d`, `0ea750c`, `9a0deb7`); states *"253 process files"* vs **405 tracked / 316 `.md` / 438 on disk**; reports `test_dependencies_lock` failing on `cryptography` (now passes `3/3`); states Render Cloud API *"work[s]"* (currently HTTP 502 `no-deploy`). Preserved untouched as historical Claude artifacts. |

---

## Deep Dive on Critical Areas

### 1. Parallel Weight Transfer by Value (`9a0deb7`)
- **Serialization:** `v.detach().cpu().numpy()` forces pickle to serialize raw array bytes inline inside `mp.Queue` instead of passing a PyTorch `/dev/shm` shared-memory handle that can be unlinked on Linux once rank 0 exits.
- **Dtype & Grad Safety:** `float32` weights/biases, `float64` step-lift buffers, and `int64` `step_axis` all round-trip cleanly. `load_state_dict(..., strict=True)` copies into `model`'s existing parameters, preserving `requires_grad=True` on every parameter and refreshing `StepLiftedHeatPINN._cached_step_axis`.
- **Memory & Warnings:** Total serialized `StepLiftedHeatPINN` payload is only `201,728` bytes (~`197 KiB`). Zero PyTorch warnings and zero non-writable NumPy array flags observed during round-trip.
- **Verdict:** No bugs or leaks found. No modification needed. *(Note: `torch` CUDA tensors never reach this path because `_ddp_cpu_worker` is strictly CPU Gloo, and `detach().cpu()` handles it defensively anyway.)*

### 2. CI Expansion (`a017305`)
- `torch==2.14.0` matches the locked major/minor/patch version in `requirements.lock.txt` (`torch==2.14.0+cu130`).
- `THERMOSIM_TEST_POSTGRES_DSN` wires real `postgres:17` into the queue/quota tests. Both local PG tests ran and **passed** in our torch-free run.
- `--ignore=tests/test_parallel` and `--ignore-glob="*e2e*"` / `--ignore-glob="*_frontend*"` are justified for headless CPU CI; `--ignore=tests/test_dependencies_lock.py` is justified because the lockfile pins CUDA 13.0 wheels.
- `--ignore=tests/test_environment_and_specs.py` was **unnecessary** and was removed on `audit/antigravity-excellence` (+4 portable CPU tests).
- Caveat: the `networks-and-backend` job still needs a confirmed green run on GitHub Actions.
