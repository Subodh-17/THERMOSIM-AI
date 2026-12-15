# TASK 005C — Scientific & Data Integrity Report

**Date:** 2026-12-15  
**Scope:** End-to-end physics, energy conservation, unit consistency, null semantics, and array parity across React -> FastAPI -> `thermosim`.

---

## 1. Canonical Case Validation & Scientific Gate Results (Live API)

All 5 canonical PINN cases were executed through `POST /api/simulations/run`, `GET /api/simulations/{id}/results`, and `POST /api/simulations/{id}/compare` without relaxing any thresholds (`test_workflow_a_and_c_all_canonical_pinn_cases_and_scientific_parity`):

| Case ID | Model Type | Units | Max Energy Imbalance `eps_E` | Gate `eps_E` | Rel L2 `Delta T` | Gate Rel L2 | Reference Method | Final `Delta U` Rel Diff |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `Case-0` | `mlp` (`HeatPINN`) | Dimensionless | `0.000118` (`0.0118%`) | `<= 0.010` | `0.000445` (`0.0445%`) | `<= 0.010` | Closed-form analytical (`Case-0`) | `1.539e-05` (`0.0015%`) |
| `Case-1A` | `mlp` (`HeatPINN`) | SI (`m, s, K, W, kg, J`) | `0.009347` (`0.935%`, post-step) | `<= 0.010` | `0.004212` (`0.421%`) | `<= 0.020` | Closed-form analytical (`Case-1A`) | `0.001256` (`0.126%`) |
| `Case-1B` | `mlp` (`HeatPINN`) | SI (`m, s, K, W, kg, J`) | `1.518e-05` (`0.0015%`) | `<= 0.005` | `0.000307` (`0.0307%`) | `<= 0.020` | Closed-form analytical (`Case-1B`) | **`null`** (adiabatic guard) |
| `Case-2A` | `mlp` (`HeatPINN`) | SI (`m, s, K, W, kg, J`) | `0.000173` (`0.0173%`) | `<= 0.010` | `0.000891` (`0.0891%`) | `<= 0.020` | Closed-form analytical (`Case-2A`) | `9.476e-05` (`0.0095%`) |
| `Case-2B` | `step_lifted` (`StepLiftedHeatPINN`) | SI (`m, s, K, W, kg, J`) | `0.007601` (`0.760%`, post-step) | `<= 0.015` | `0.013423` (`1.342%`) | `<= 0.030` | 2D Sparse Crank-Nicolson (`splu`) | `0.002141` (`0.214%`) |

`Case-2B` verified canonical provenance:
- Checkpoint SHA-256: `67861bf81e55c8f69f6c2508d81eae6c2d40b36b0fe7b156ff33412c7a042cc5`
- `model_type`: `step_lifted`, `allow_tf32`: `false`

---

## 2. Scientific Edge Cases & Integrity Guarantees Verified

1. **Adiabatic Net-Zero Energy Change Null Semantics (`Case-1B`):**
   - Because `Case-1B` has insulated boundaries (`Delta U_ref ≈ 0`), `delta_u_rel_diff_at_final` is explicitly serialized as `null` (`None` in Python) rather than `0.0` or `inf`, accompanied by limitation note:
     `"delta_u_rel_diff_at_final is null because net stored-energy change of the reference is ~0 (adiabatic redistribution)."`
2. **Post-Step Energy Window (ADR-020):**
   - For step-discontinuous boundary cases (`Case-1A`, `Case-2B`), energy conservation audits and comparisons use the post-step window (`t > 0`) to exclude the $t^{-1/2}$ startup singularity quadrature artifact, while full-interval metrics remain explicitly reported.
3. **Reference-Only Safety (`Case-1C`):**
   - `Case-1C` enforces `checkpoint_available = false` and `scientifically_validated = false`, rejects `pinn_pretrained` with HTTP `422` (`checkpoint_unavailable`), and rejects invalid analytical evaluation inside the sub-0.5s window (`analytical_step_window_violation`).
4. **Canonical vs Custom Validation Guardrails:**
   - Custom overrides reject `pinn_pretrained` with HTTP `422` (`canonical_mismatch`) and tag custom `reference` / `pinn_train` outputs with `is_canonical = false`, `scientifically_validated = false`, and an explicit disclaimer rendered in the UI (`Unvalidated Custom / On-Demand`).
5. **Array Shape, Finite Values & Statistics Consistency:**
   - Verified 1D shapes `(nt, nx)` and 2D shapes `(nt, nx, ny)`, exact spatial bounds `[0, Lx]` / `[0, Ly]`, all finite temperature/energy/flux values, and exact parity between array `min/max` and serialized `field_statistics`.
6. **Zero Physics Logic in Frontend:**
   - `frontend/` computes zero PDE residuals, analytical series, or FDM solves; all physics, quadrature, and comparison arrays originate strictly from FastAPI endpoints.
