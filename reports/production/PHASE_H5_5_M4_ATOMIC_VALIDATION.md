# Phase H5.5 — M4: Validate Before Persistence

**Date:** 2026-12-21 (IST / UTC)
**Status:** **CLOSED & VERIFIED** (Claude Code Round-2: **CLOSED**)
**Files Modified:** `src/thermosim/backend/hybrid_service.py`
**Test File:** `tests/test_hybrid/test_h55_hardening.py`

---

## 1. Root Cause & Round-1 Audit Catches

- **Original H5.4 M4:** `worker_complete_job` persisted `metadata_json`, `snapshot_json`, and `validation_status` without running full Pydantic validation or JSON size bounds, risking permanently unreadable `500` records on schema drift.
- **Claude Code Round-1 `L6`:** `metadata_json.resolution` is an untyped dict, so missing/bad `nt`/`nx`/`ny` could raise `KeyError`/`ValueError` (`500` instead of `422`).

---

## 2. Final Implemented Validation (`_validate_and_normalize_completion`)

Runs **strictly before** artifact read or `self.repo.complete_job(...)` (idempotent early-return for already-completed identical replays runs first):

1. `validation_status` must be in `_ALLOWED_VALIDATION_STATUSES` → else **`422 invalid_validation_status`**.
2. `json.dumps(..., allow_nan=False)` rejects non-finite (`NaN`/`Infinity`) values → **`422 invalid_completion_payload`**.
3. Enforces `_MAX_COMPLETION_JSON_BYTES = 1_048_576` (`1 MiB`) on both `metadata_json` and `snapshot_json` → **`422 completion_payload_too_large`** *(outer HTTP body cap also rejects oversized payloads with `413`)*.
4. Full Pydantic v2 validation:
   - `SimulationMetadataResponse.model_validate(raw_meta)` → **`422 invalid_completion_metadata`**.
   - Positive integer check on `resolution.nx`, `resolution.nt` (and optional `resolution.ny`) → **`422 invalid_completion_metadata`**.
   - `EnergyMetricsPayload`, `ExecutionTimingPayload`, and `PredictionProvenancePayload` → **`422 invalid_completion_snapshot`**.
5. Persists only the re-dumped canonical validated models inside the existing DB transaction; invalid payloads leave the job untouched in `uploading` with zero partial updates.

---

## 3. Verification (`test_m4_rejects_invalid_status_metadata_snapshot_and_oversized_payload_before_commit`)

- Invalid `validation_status` → `422 invalid_validation_status`
- Missing required `metadata_json` fields → `422 invalid_completion_metadata`
- Empty/malformed `snapshot_json` → `422 invalid_completion_snapshot`
- Oversized `snapshot_json` (`1.1 MB`) → `413` (HTTP cap) and direct service call `422 completion_payload_too_large`
- Job remains `uploading` with `metadata_json = None` after all rejected attempts; subsequent valid retry commits `200` and `/results?encoding=json` returns `200`.
