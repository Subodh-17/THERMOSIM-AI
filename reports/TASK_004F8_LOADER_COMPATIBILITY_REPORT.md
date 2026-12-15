# TASK 004F.8 Loader & Backward Compatibility Report

**Scope:** Unified factory (`build_pinn_model`, `clone_pinn_model`), checkpoint loader (`load_pinn_checkpoint`), `StepLiftedHeatPINN` buffer self-containment, and strict schema/key mismatch rejection across `src/`, `experiments/`, and `tests/`.

---

## 1. Checkpoint & Schema Compatibility Matrix

| Artifact / Scenario | Expected Behavior | Verified Mechanism | Status |
|---|---|---|---|
| Canonical `Case-0`, `Case-1A`, `Case-1B`, `Case-2A` (`HeatPINN`, `model_type` omitted) | Loads as `HeatPINN` (`cfg.model_type == "mlp"`), respecting `final_model_dtype` (`float64` when L-BFGS ran) | `load_pinn_checkpoint` casts model `.to(dtype=target_dtype)` **before** `load_state_dict(..., strict=True)` | **PASS** |
| Legacy `Case-2B` backups (`p=1.0` `384763f4` & `p=1.5` `61c57249`) | Loads cleanly as `HeatPINN` (`mlp`) | Verified directly against `candidates_task004F5/Case-2B_p1_previous_canonical` & `Case-2B_p15` | **PASS** |
| Legacy bufferless Task 004F.6 `C3` (`ed7744d998c679db`, missing `model_type` & buffers) | Infers `step_lifted` strictly from absent `model_type` + `"C3_"` `candidate_name` + `residual_net.*` keys; validates exact `residual_net` keys against `problem` | Verified cleanly in `test_backward_compatibility_legacy_heatpinn_and_bufferless_c3` | **PASS** |
| Newly trained production `Case-2B` (`67861bf81e55c8f6`) | Self-contained `model.pt` containing `residual_net.*` + 5 physical buffers (`fo_max`, `delta_theta_step`, `step_coord_tilde`, `dist_sign`, `step_axis` (`int64`)); `strict=True` load validates all 5 buffers against `ProblemSpec` | Verified in `test_step_lifted_save_load_strict_roundtrip`, `run_validation_suite.py --reeval-only`, `verify_case2b_c3_physics.py`, and parallel `_cli.py` | **PASS** |
| Forged/corrupted manifests (`model_type="mlp"` + `residual_net.*`, even with `"candidate_name": "C3_..."`, or `model_type="step_lifted"` + plain keys) | Raises explicit `ValueError` (never strips keys or overrides explicit `model_type`) | Verified in `test_loader_rejects_mismatched_state_dict_and_model_type` | **PASS** |
| Non-step cases (`Case-0`, `Case-2A`), multi-Dirichlet (`Case-1C`), invalid `dist_sign`/`fo_max`/`model_type` | Raises explicit `ValueError` | Verified in `test_step_lifted_rejects_non_step_or_missing_params` & `test_resolve_step_lift_params_all_faces_and_1d` | **PASS** |

---

## 2. Critical Bug Caught & Fixed During Task 004F.8 Integration

1. **PyTorch `load_state_dict` Silent Downcast on `float64` Checkpoints:** Initially, `clone_pinn_model` and `load_pinn_checkpoint` instantiated default `float32` models and called `load_state_dict` before `.to(dtype)`, causing PyTorch to silently downcast `float64` L-BFGS weights to `float32` and fail `float64` inference (`RuntimeError: mat1 and mat2 must have the same dtype`). Fixed by calling `.to(dtype=target_dtype)` **prior** to `load_state_dict` and guarding integer `step_axis` (`torch.int64`) with `torch.is_floating_point(v)` across `model.py`, `prediction.py`, and `benchmark.py`. Verified by `test_step_lifted_save_load_strict_roundtrip` (`float64` L-BFGS roundtrip check, max diff `<= 1e-12`) and `test_step_lifted_cpu_cuda_fp32_fp64_and_autograd_parity`.
2. **Per-Forward GPU-CPU Sync (`self.step_axis.item()`):** Eliminated `.item()` inside `StepLiftedHeatPINN.forward()` by caching `self._cached_step_axis` and refreshing it inside `_load_from_state_dict` (audit `[M-1]`).
3. **All-5 Buffer Validation:** `load_pinn_checkpoint` validates `fo_max`, `delta_theta_step`, `step_axis`, `step_coord_tilde`, and `dist_sign` against `resolve_step_lift_params(problem)` (audit `[L-3]`).
