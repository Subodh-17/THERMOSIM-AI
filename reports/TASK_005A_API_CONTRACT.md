# TASK 005A — Frontend Integration API Contract (`THERMOSIM AI`)

**Base URL (Local Dev):** `http://127.0.0.1:8000`  
**Interactive OpenAPI Docs:** `/docs` (Swagger UI), `/redoc`, `/openapi.json`  
**CORS Allowed Origins (Default):** `http://localhost:5173`, `http://127.0.0.1:5173`, `http://localhost:3000`, `http://127.0.0.1:3000` (overridable via comma-separated `THERMOSIM_CORS_ORIGINS`; `allow_credentials=false`, methods `GET, POST, OPTIONS`).  
**Startup Command:** `.venv\Scripts\python.exe -m uvicorn thermosim.backend.app:app --host 127.0.0.1 --port 8000`

---

## 1. Error Envelope Contract

Every error (`404`, `409`, `422`, `429`, `500`) uses one consistent JSON envelope:

```json
{
  "error": {
    "code": "custom_pretrained_mismatch",
    "message": "Canonical pretrained weights cannot be applied to modified physical inputs; use execution_mode='pinn_train' or 'reference'.",
    "details": null
  }
}
```

Key HTTP status codes:
- `422`: Schema validation (`request_validation_error`), even `nx/ny/nt`, invalid physical inputs (`k <= 0`, SI `T <= 0 K`), grid/budget limit exceeded (`resource_limit_exceeded`), missing pretrained checkpoint (`checkpoint_unavailable`), or analytical unavailability (`analytical_unavailable`).
- `404`: `case_not_found` or `simulation_not_found`.
- `409`: `simulation_not_ready` when fetching `/metadata`, `/results`, or `/compare` before `status == "completed"`.
- `429`: `too_many_jobs` when pending queue reaches `max_queued_jobs`.

---

## 2. Endpoint Reference

### `GET /api/health`
Returns live liveness and queue depth (`active_jobs`, `queued_jobs`, `cuda_available`, `app_version`).

### `GET /api/system/info`
Returns safe non-secret host compute metadata (`python_version`, `torch_version`, `cuda_available`, `cuda_device_name`, `cpu_physical_cores`, `cpu_logical_cores`, `supported_devices`, `supported_model_types` `["mlp", "step_lifted"]`, `supported_execution_modes`, `allow_tf32: false`, and `resource_limits`).

### `GET /api/simulations/cases` and `GET /api/simulations/cases/{case_id}`
Returns all 6 canonical presets (`Case-0`, `Case-1A`, `Case-1B`, `Case-1C`, `Case-2A`, `Case-2B`) with physical units, boundary conditions, initial condition probes, `checkpoint_available`, `model_type` (`"step_lifted"` on `Case-2B`, `"mlp"` on `Case-0..2A`, `null` on `Case-1C`), `checkpoint_sha256`, `canonical_metrics`, and `supported_execution_modes`.

---

### `POST /api/simulations/run` -> HTTP `202 Accepted`

**Canonical Step-Lifted PINN Request Example (`Case-2B`):**
```json
{
  "case_id": "Case-2B",
  "execution_mode": "pinn_pretrained",
  "device": "auto",
  "parallel_backend": "auto",
  "nx": 51,
  "ny": 51,
  "nt": 21,
  "wait_for_completion": false
}
```

**Custom Physical Setup Request Example (Reference or On-Demand PINN):**
```json
{
  "case_id": null,
  "dimension": 2,
  "geometry": { "Lx": 0.4, "Ly": 0.3 },
  "t_max": 500.0,
  "material": { "name": "Copper", "k": 401.0, "rho": 8960.0, "cp": 385.0 },
  "initial_temperature": {
    "kind": "gaussian_hotspot",
    "t0_k": 300.0,
    "amplitude_k": 100.0,
    "center_x_m": 0.2,
    "center_y_m": 0.15,
    "sigma_m": 0.05
  },
  "boundary_conditions": {
    "left": { "kind": "dirichlet", "value": 350.0 },
    "right": { "kind": "robin", "h": 250.0, "t_inf": 300.0 },
    "bottom": { "kind": "neumann", "value": 0.0 },
    "top": { "kind": "neumann", "value": 0.0 }
  },
  "execution_mode": "reference",
  "nx": 41,
  "ny": 41,
  "nt": 21,
  "wait_for_completion": false
}
```

**Response (`SimulationStatusResponse`):**
```json
{
  "simulation_id": "a1b2c3d4e5f60718",
  "status": "queued",
  "stage": "queued",
  "created_at_utc": "2026-12-15T04:45:00+00:00",
  "started_at_utc": null,
  "completed_at_utc": null,
  "execution_time_s": null,
  "error": null,
  "is_canonical": true,
  "scientifically_validated": true
}
```

---

### Simulation Lifecycle & Polling
`queued` -> `running` (`preparing` -> `loading_checkpoint`/`training_pinn`/`solving_reference` -> `running_inference` -> `auditing_energy`) -> `completed` | `failed` | `cancelled`.

- `GET /api/simulations/{simulation_id}/status` -> poll every `150–500 ms` until terminal state.
- `POST /api/simulations/{simulation_id}/cancel` -> signals worker abort / cancels queued job.
- `GET /api/simulations/{simulation_id}/metadata` -> lightweight provenance & units (`governing_equation`, `material`, `geometry`, `initial_conditions`, `boundary_conditions`, `time_interval`, `resolution`, `model_type`, `checkpoint_identity`, `compute_device`, `allow_tf32`, `reference_solver`, `scientifically_validated`, `validation_disclaimer`).

---

### `GET /api/simulations/{simulation_id}/results?t_stride=1&spatial_stride=1`

Returns coordinates, units, temperature field (`[nt][nx]` for 1D, `[nt][nx][ny]` for 2D), First-Law energy curves (`delta_U_J`, `Q_bdry_net_J`, `imbalance_ratio`, `E_scale_J`, `max_imbalance`, `window_note`, `boundary_flux_mismatch` or `null`), `execution_timing`, and `prediction_provenance` (`is_prediction`: `true` for PINN vs `false` for reference solver).

*Units:* `space` = `"m"` (or `"dimensionless"` for `Case-0`), `time` = `"s"` (`"dimensionless"`), `temperature` = `"K"` (`"dimensionless"`), energy = `"J"`, flux mismatch = `"W/m^2"` (1D) / `"W/m"` (2D, `null` when unavailable).

---

### `POST /api/simulations/{simulation_id}/compare`

Request body (optional): `{"reference_solver": "auto", "include_fields": false}` (`"auto" | "analytical" | "crank_nicolson"`).

Returns pointwise & temporal accuracy metrics (`relative_l2_delta_t`, `relative_l2_abs`, `mae`, `rmse`, `l_inf`, `rmse_vs_time`, `l_inf_vs_time`), `energy_comparison` (`primary_max_imbalance`, `reference_max_imbalance`, `delta_u_final_primary_J`, `delta_u_final_reference_J`, `delta_u_rel_diff_at_final` — `null` if reference $\Delta U \approx 0$), `reference_method`, `reference_config`, optional `reference_temperature_field` / `abs_error_field` (when `include_fields=true`), and explicit scientific `limitations`.
