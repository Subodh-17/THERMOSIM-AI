# TASK 004F.8 Implementation Report — `StepLiftedHeatPINN` (`C3`) Production Integration

**Date:** 2026-12-15  
**Base Commit:** `ce98ffb` (uncommitted working tree per Task 004F.8 non-commit rule)  
**Outcome:** **Integrated cleanly into `src/thermosim/` and conditionally promoted to canonical `Case-2B` per ADR-025**

---

## 1. Architectural Integration Overview

In Task 004F.6, candidate `C3` (`StepLiftedHeatPINN`) resolved the step-Dirichlet corner singularity on `Case-2B` via linear analytical half-space similarity superposition:

$$\theta(\tilde{\mathbf{x}}, \tilde{t}) = H(\tilde{t})\,\Delta\theta_{\text{step}}\,\operatorname{erfc}\!\left(\frac{\tilde{d}}{2\sqrt{\operatorname{Fo}_{\max}\tilde{t}_{\text{safe}}}}\right) + \theta_{\text{res}}(\tilde{\mathbf{x}}, \tilde{t})$$

where $\tilde{t}_{\text{safe}} = \operatorname{where}(\tilde{t} > 0,\, \tilde{t},\, 1)$, preventing $0/0$ autograd NaNs while keeping $\theta_{\text{res}}$ $C^\infty$-smooth (`HeatPINN`). In Task 004F.7, `C3` remained staged as a candidate because production factory/loader paths instantiated `HeatPINN` directly. Task 004F.8 eliminates that gap across the entire repository.

---

## 2. Production Code Changes

| File | Summary of Changes | Link |
|---|---|---|
| Core config | Added `model_type: Literal["mlp", "step_lifted"] = "mlp"` to `PINNConfig`, preserving full backward compatibility with all existing manifests. | [config.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/config.py) |
| Core model, factory, & loader | Added `StepLiftParams`, `resolve_step_lift_params(problem)`, `StepLiftedHeatPINN` (self-contained registered buffers `fo_max`, `delta_theta_step`, `step_coord_tilde`, `dist_sign`, `step_axis`, plus `_cached_step_axis` refreshed in `_load_from_state_dict` to avoid per-forward GPU-CPU sync), `PINNModel`, `build_pinn_model`, `clone_pinn_model` (casting `.to(dtype)` before `load_state_dict`), and `load_pinn_checkpoint` (validating all 5 buffers and rejecting key/type mismatches). | [model.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/model.py) |
| Package exports | Exported `PINNModel`, `StepLiftParams`, `StepLiftedHeatPINN`, `build_pinn_model`, `clone_pinn_model`, `load_pinn_checkpoint`, and `resolve_step_lift_params`. | [__init__.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/__init__.py) |
| Training & evaluation typing | Switched `train_pinn` instantiation to `build_pinn_model(problem.dimension, cfg, problem=problem)`, recorded `step_lift_params` in `manifest.json`, and updated type signatures to `PINNModel`. | [trainer.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/trainer.py), [losses.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/losses.py), [evaluate.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/evaluate.py) |
| Parallel prediction | Updated `predict_seq_cpu`, `predict_thread_cpu`, `predict_cuda_gpu` to use `clone_pinn_model`, and `MPPredictionPool` / `_mp_worker_init` to propagate `step_params` and preserve `int64` `step_axis` dtype (`torch.is_floating_point` guard). | [prediction.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/parallel/prediction.py) |
| Parallel training | Updated `train_seq_cpu`, `_ddp_cpu_worker`, `train_ddp_cpu`, and `_train_cuda_gpu_pinned` to instantiate models via `build_pinn_model` and propagate `step_params` across spawned DDP ranks. | [training.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/parallel/training.py) |
| Benchmark CLI, runner, & schema | Wired `load_pinn_checkpoint` and `build_pinn_model` in `_cli.py` and `benchmark.py`; added `model_type` to `BenchmarkRecord` JSON/CSV persistence (`results.py`). | [_cli.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/parallel/_cli.py), [benchmark.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/parallel/benchmark.py), [results.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/parallel/results.py) |
| Validation & verification scripts | Updated `--reeval-only` checkpoint loading in `run_validation_suite.py`; added reproducible extended physics/801-step CN verification script `verify_case2b_c3_physics.py`; updated canonical `Case-2B` config and benchmark overrides. | [run_validation_suite.py](file:///F:/wce%202027%20thermosim%20AI/experiments/pinn/run_validation_suite.py), [verify_case2b_c3_physics.py](file:///F:/wce%202027%20thermosim%20AI/experiments/pinn/verify_case2b_c3_physics.py), [configs.json](file:///F:/wce%202027%20thermosim%20AI/experiments/pinn/configs.json), [benchmark_configs.json](file:///F:/wce%202027%20thermosim%20AI/experiments/benchmarks/benchmark_configs.json) |
| Integration & regression tests | Added 8 regression tests in `test_step_lifted_integration.py` and wired `load_pinn_checkpoint` into `test_pinn_scientific_validation.py`. | [test_step_lifted_integration.py](file:///F:/wce%202027%20thermosim%20AI/tests/test_pinn/test_step_lifted_integration.py), [test_pinn_scientific_validation.py](file:///F:/wce%202027%20thermosim%20AI/tests/test_pinn/test_pinn_scientific_validation.py) |

---

## 3. Preserved Historical Artifacts

Zero historical baselines or Task 004F.5–004F.7 candidate artifacts were overwritten:
- `WCE_Hackathon_2027_PS3.pdf`: `69,179` B, SHA-256 `7011a8e7fc28b11e...` (untouched)
- `experiments/pinn/outputs/candidates_task004F5/Case-2B_p1_previous_canonical/model.pt`: `384763f4b6cb95e6` (`p=1.0` prior canonical backup)
- `experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/model.pt`: `61c57249ff90c0d9` (`p=1.5` experimental backup)
- `experiments/pinn/outputs/candidates_task004F6/{C1,C2,C3}_*`: `4da4ce57c6979909`, `2c7463804a029449`, `ed7744d998c679db`
- `experiments/benchmarks/outputs_legacy_mlp_backup/`: full pre-promotion benchmark outputs preserved cleanly.
