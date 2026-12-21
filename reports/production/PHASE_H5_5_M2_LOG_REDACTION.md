# Phase H5.5 — M2: Exception Traceback Redaction

**Date:** 2026-12-21 (IST / UTC)
**Status:** **CLOSED & VERIFIED** (Claude Code Round-2: **CLOSED**)
**Files Modified:** `src/thermosim/worker/__main__.py`
**Test File:** `tests/test_hybrid/test_worker_log_redaction.py`

---

## 1. Root Cause & Round-1 Audit Catches

- **Original H5.4 M2:** `_SensitiveLogFilter.filter()` redacted `record.exc_text`, which is still `None` when Python `logging.Filter` executes; the formatter builds `exc_text` from `record.exc_info` afterwards, so `log.exception()` or `log.error(..., exc_info=True)` could emit unredacted signed URLs or tokens.
- **Claude Code Round-1 `L8` catches:**
  1. If `record.getMessage()` raised, the filter returned early without redacting `record.msg` or `exc_info`.
  2. `_SENSITIVE_HEADER_RE` missed quoted header keys such as `'Authorization': 'Bearer ...'` (Python dict repr / JSON).

---

## 2. Final Implemented Fixes (`src/thermosim/worker/__main__.py`)

1. Updated `_SENSITIVE_HEADER_RE` to allow optional single/double quotes around header names (`Authorization`, `X-Worker-Signature`, `X-Worker-Nonce`, `x-amz-checksum-sha256`).
2. Inside `_SensitiveLogFilter.filter(record)`:
   - If `record.getMessage()` raises, redact `str(record.msg)` and clear `record.args` (never return early before traceback redaction).
   - Otherwise redact rendered message when it matches sensitive patterns.
   - If `record.exc_info` is present, format the full chain via `traceback.format_exception(*record.exc_info)`, run `redact_sensitive_text()`, store in `record.exc_text`, and clear `record.exc_info = None`.
   - Also redact any pre-populated `record.exc_text` and `record.stack_info`.
3. Kept `httpx` and `httpcore` at `WARNING`, while preserving `thermosim.worker` and `thermosim.backend` at `INFO`.

---

## 3. Verification Tests (All Passed)

- `test_worker_logging_suppresses_httpx_presigned_put_and_keeps_app_logs` — **PASS**
- `test_redact_sensitive_text_handles_headers_queries_and_private_keys` (incl. quoted `'Authorization': 'Bearer ...'`, query params, `X-Worker-Signature`, PEM private keys) — **PASS**
- `test_filter_redacts_exception_tracebacks_chains_and_nested_errors` (`log.exception()` with chained `RuntimeError` from `ValueError` + fake signed URL, credential, JWT, PEM key) — **PASS**
- `test_filter_redacts_exc_info_true_on_error_log` (`logger.error(..., exc_info=True)`) — **PASS**
