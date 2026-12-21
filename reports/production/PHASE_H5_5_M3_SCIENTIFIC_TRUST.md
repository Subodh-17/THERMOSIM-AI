# Phase H5.5 — M3: Server-Side Scientific Validation Trust Boundary

**Date:** 2026-12-21 (IST / UTC)
**Status:** **CLOSED & VERIFIED** (Claude Code Round-2: **CLOSED**)
**Files Modified:** `src/thermosim/backend/hybrid_service.py`
**Test File:** `tests/test_hybrid/test_h55_hardening.py`

---

## 1. Root Cause & Round-1 Audit Catches

- **Original H5.4 M3:** Cloud `/complete` persisted worker-supplied `scientifically_validated`, `validation_status`, and `validation_label` without verifying them against the Cloud DB job record.
- **Claude Code Round-1 `M3` / `M4` catches:**
  - Checking only 64-hex syntax on `checkpoint_sha256` allowed forged/stale hashes; fixed to constant-time `hmac.compare_digest` against trusted `self._canonical_hashes[req_case_id]`.
  - Clamping `scientifically_validated = False` without also clamping `validation_status`, `validation_label`, and `validation_assessment` left misleading `"pass"` labels in the API/UI.

---

## 2. Final Implemented Policy (`_validate_and_normalize_completion`)

Using the Cloud DB's own `job_row` (`request_json`, `is_canonical`) and `self._canonical_hashes`:

1. **Identity consistency (`422 metadata_mismatch`):**
   - Canonical DB job: `meta.case_id` must equal `req_case_id`.
   - Non-canonical DB job: allows `req_case_id`, `custom-{req_case_id}`, or `custom-*`; **rejects** `meta.is_canonical = True` (forged canonical upgrade). Conservative `is_canonical = False` downgrades on canonical DB rows are allowed and force `scientifically_validated = False`.
   - `meta.execution_mode` must match `req_exec_mode` when set.
2. **Scientific trust clamping:**
   - `Case-1C` or `execution_mode == "reference"`: forces `scientifically_validated = False` and `validation_status = "reference_only"` (unless `"fail"`), stripping misleading `"Validated"` labels.
   - Non-canonical, non-`pinn_pretrained`, or non-canonical-checkpoint case: forces `scientifically_validated = False`; downgrades `pass` / `pass_with_limitations` to `"unvalidated"`, sets server label `"Unvalidated (Server-Side Policy)"`, and clears `validation_assessment = None`.
   - Canonical `pinn_pretrained`: permits `scientifically_validated = True` **only** when `meta.is_canonical`, `meta.scientifically_validated`, `validation_status in ("pass", "pass_with_limitations")`, and `checkpoint_sha256` matches `self._canonical_hashes[req_case_id]` via `hmac.compare_digest`. Otherwise forces `False`, `"unvalidated"`, `"Unvalidated (Checkpoint Verification Failed)"`, and `validation_assessment = None`.

*(Non-blocking Round-2 minor note: clamping on `insufficient_evidence` labels or `validation_assessment` for `reference`/`Case-1C` left as documented low-priority note; `scientifically_validated` is always `False`.)*

---

## 3. Verification (`test_m3_server_clamps_forged_validation_and_rejects_mismatched_identity`)

- Reference `Case-0` forged `True`/`"pass"` → clamped to `False` / `"reference_only"`.
- Custom overridden `pinn_train` forged `True`/`"pass"` → clamped to `False` / `"unvalidated"`.
- Forged `is_canonical=True` on custom job → **`422 metadata_mismatch`**.
- Canonical `Case-0` `pinn_pretrained` with fake 64-hex `checkpoint_sha256` → clamped to `False` / `"unvalidated"` / `"Checkpoint Verification Failed"` / `validation_assessment = None`.
- Canonical `Case-0` `pinn_pretrained` with real trusted hash from `self._canonical_hashes["Case-0"]` → **`200`**, `scientifically_validated = True`.
