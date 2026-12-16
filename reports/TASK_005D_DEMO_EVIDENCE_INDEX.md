# TASK 005D — Demonstration Claims & Evidence Index

Every spoken or displayed claim in the live demonstration maps directly to reproducible repository evidence:

| Demo Claim | Exact Supporting Artifact / Experiment | Automated Verification |
|---|---|---|
| **Original PS3 requirements compliance (`10/10` MUST-HAVE PASS)** | [WCE_Hackathon_2027_PS3.pdf](../WCE_Hackathon_2027_PS3.pdf), [TASK_005D_PS3_REQUIREMENTS_AUDIT.md](TASK_005D_PS3_REQUIREMENTS_AUDIT.md) | `79 passed` pytest suite |
| **No external dataset used; PDEBench excluded for physics mismatch** | [REFERENCES_REVIEW.md](../research/REFERENCES_REVIEW.md), [DECISIONS.md](../DECISIONS.md) (`ADR-012`) | Analytical + CN self-convergence tests (`tests/test_analytical_and_crank_nicolson.py`, `tests/test_mms_and_convergence.py`) |
| **`Case-2B` `StepLiftedHeatPINN` (`67861bf81e55...`) accuracy (`0.3052%` Rel L2, `0.4188%` eps_E, `2.172e-4` PDE)** | [verify_case2b_c3_physics.py](../experiments/pinn/verify_case2b_c3_physics.py), [TASK_005D_SCIENTIFIC_VALIDATION_REPORT.md](TASK_005D_SCIENTIFIC_VALIDATION_REPORT.md) | `test_canonical_checkpoints_scientific_and_conservation_gates`, `test_step_lifted_integration.py` |
| **All 5 PINN canonical cases (`Case-0..2B`) + `Case-1C` ref-only verified live** | [TASK_005D_SCIENTIFIC_VALIDATION_REPORT.md](TASK_005D_SCIENTIFIC_VALIDATION_REPORT.md) | `tests/test_fullstack_integration.py` |
| **`Case-1B` adiabatic null `Delta U_rel` guard (`null` vs `0.0`)** | [TASK_005C_SCIENTIFIC_DATA_INTEGRITY_REPORT.md](TASK_005C_SCIENTIFIC_DATA_INTEGRITY_REPORT.md) | `test_custom_reference_and_case1b_inapplicable_delta_u_null_not_zero`, `test_fullstack_integration.py` |
| **Parallel Prediction (`84.06x` CUDA, `7.38x` threads, `5.52x` MP, `<= 1.01e-6` parity)** | [prediction_benchmarks.csv](../experiments/benchmarks/outputs/prediction_benchmarks.csv), [TASK_005D_PARALLEL_COMPUTING_AUDIT.md](TASK_005D_PARALLEL_COMPUTING_AUDIT.md) | `tests/test_parallel/test_parallel_prediction.py` + live 54,621-pt parity spot check |
| **Parallel Training (`19.61x` CUDA, `5.18x` DDP w8, `3.43x` DDP w4, CV `0.91%`, `<= 1.07e-6` parity)** | [training_benchmarks.csv](../experiments/benchmarks/outputs/training_benchmarks.csv), [TASK_005D_PARALLEL_COMPUTING_AUDIT.md](TASK_005D_PARALLEL_COMPUTING_AUDIT.md) | `tests/test_parallel/test_parallel_training_and_benchmarks.py` |
| **Custom Copper unvalidated badge, live cancellation, & offline recovery** | [TASK_005D_UI_UX_FINAL_AUDIT.md](TASK_005D_UI_UX_FINAL_AUDIT.md), `reports/qa_screenshots_task005C/{07..11}_*.png` | `tests/test_frontend_e2e.py`, live security + demo script check |
| **Concurrency (`HTTP 429`), pre-alloc limits (`HTTP 422`), & zero thread leaks** | [TASK_005D_RELIABILITY_SECURITY_AUDIT.md](TASK_005D_RELIABILITY_SECURITY_AUDIT.md) | `test_concurrency_gpu_serialization_limits_and_thread_cleanup` |
