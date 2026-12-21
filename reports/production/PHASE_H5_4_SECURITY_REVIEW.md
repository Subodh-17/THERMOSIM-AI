# Phase H5.4 — Security Review & Independent Claude Code Audit

**Date:** 2026-12-21 (IST / UTC)
**HEAD Reviewed:** `5ad66d2cfcaee7b529cf5610d15cf04db10de831`
**Reviewer:** Independent read-only **Claude Code CLI `2.1.346`** (`claude -p --permission-mode plan`, `task-10960`, exit `0`; zero files edited, zero commits, zero cloud mutations) + automated secret scan & live read-only probes.
**Claude Overall Verdict:** **`Approve with required follow-ups`** (**`0 CRITICAL`, `0 HIGH`, `4 MEDIUM`, `4 LOW`, `4 INFO`**)

---

## 1. Automated Secret Scan & Dependency Audit

- **Git-tracked secret scan (`git ls-files`, `690` text files):**
  - Scanned for PEM private key blocks, JWTs, `sb_secret_`, GitHub tokens, AWS keys, `X-Amz-Signature=` values, and Postgres password URIs.
  - Raw matches: `3` (`infra/.env.cloud.example:17`, `reports/production/ENVIRONMENT_VARIABLE_MATRIX.md:15`, `tests/test_release_zip_verifier.py:46`) — **all `3` verified `<PASSWORD>` placeholders**.
  - **Real secret hits:** **`0`**.
- **Frontend `npm audit --omit=dev`:** **`found 0 vulnerabilities`**.
- **Backend `pip-audit`:** **`NOT VERIFIED`** (`pip-audit` not installed in `.venv`; `cryptography==50.0.2` pinned in `infra/requirements-cloud.txt`).

---

## 2. Independent Claude Code Findings (Read-Only, Verbatim Summary)

Raw log: `C:\Users\Subodh\.gemini\antigravity\brain\eabaf5d7-8b54-4ffe-a490-939e4b4f88c5\scratch\claude_h54_review.txt`

### MEDIUM (`4`)

| ID | Finding | Location | Real-World Impact | Recommended Minimal Fix & Test |
| :--- | :--- | :--- | :--- | :--- |
| **M1** | Stored results can escape the `850 MiB` storage cap after a failed `/complete` (`502` / `500`) | `hybrid_repo.py:389-394`, `901-911`; `hybrid_service.py:1004-1018`; `runner.py:275-286` | Up to `32 MiB` per transient error stays in S3 uncounted under a `failed` row until the user deletes the failed job; valid upload is discarded instead of retrying `/complete`. | Clear `result_object_key` in `fail_job` and return it for deletion (matching `reap_expired`); retry `/complete` on `5xx` in worker. Test: `head_object_length` raises `502` → `failed`, key cleared, object deleted. |
| **M2** | Worker log redaction misses exception tracebacks (`record.exc_text` is empty when `Filter.filter` runs; formatter populates it afterwards) | `src/thermosim/worker/__main__.py:53-54` | Current worker logs exception type names only, so nothing leaks today; **however**, any `log.exception()` call containing a signed URL would print the signature unredacted (confirmed by Claude via local script). | If `record.exc_info` is set in `_SensitiveLogFilter.filter`, format it, redact it, assign `record.exc_text`, and clear `record.exc_info`. Test: `log.exception` case in `test_worker_log_redaction.py`. |
| **M3** | Cloud API persists worker's `scientifically_validated` / `validation_status` without server-side cross-check | `hybrid_service.py:993-995` → `hybrid_repo.py:852-864` | A buggy or stale worker could mark a custom or `Case-1C` reference-only job as `scientifically_validated=True` in `/status` and history. | In `worker_complete_job`, force `scientifically_validated=False` unless `is_canonical`, `execution_mode == "pinn_pretrained"`, and `validation_status in ("pass", "pass_with_limitations")`. Test: custom run with `True` → `/status` returns `False`. |
| **M4** | `metadata_json`, `snapshot_json`, and `validation_status` are committed before full schema validation | `hybrid_service.py:971-983`; `schemas.py:104-108` | Schema drift between local worker and Cloud API can persist an unreadable completed job causing repeated `500` errors on reads. | Validate `SimulationMetadataResponse`, payload models, and allowed `validation_status` enum values before committing. Test: `/complete` with `snapshot_json={}` returns `422` and does not commit. |

### LOW (`4`)

| ID | Finding | Location | Recommended Fix |
| :--- | :--- | :--- | :--- |
| **L1** | Presigned PUT TTL (`120s`) exceeds lease (`30s`); late upload after `lease_lost` leaves an untracked object | `hybrid_repo.py:940-966`; `hybrid_service.py:927, 950-951` | Cap presigned PUT TTL ≤ lease duration or add periodic bucket orphan sweep. |
| **L2** | Worker status audit logs `"operator"` instead of admin `user.sub`; re-registering swaps `public_key_pem` while keeping `status='active'` | `hybrid_repo.py:256-258, 275`; `hybrid_api.py:297-298` | Pass `user.sub` to audit entry; reset worker to `pending` on key change. |
| **L3** | Failed S3 delete leaves row stuck in `deletion_in_progress` (`409`) until user retries manually | `hybrid_service.py:457-461` | Have reaper retry deletions where `deletion_requested_at` exceeds threshold age. |
| **L4** | `401` echoes PyJWT error detail; non-hex 64-char `result_sha256` raises `ValueError` (`500` instead of `422`) | `auth.py:132`; `schemas.py:87,101`; `artifacts.py:92` | Return generic `401` message; add `pattern=r"^[0-9a-fA-F]{64}$"` on SHA-256 fields. |

### INFO (`4`)
- CORS fix (`app.py:340-347`) verified correct (`DELETE` + `Idempotency-Key` allowed, `allow_credentials=False`, untrusted origins rejected `400`).
- Owner checks (`404`), advisory-before-row lock order, active-job delete refusal (`409`), atomic audit write on delete, Ed25519 nonce-after-signature replay protection, signed content-length/SHA-256 PUTs, and `.npz` anti-zip-bomb/pickle/NaN guards all verified clean.
- Minor doc/comment drift: dead `simulation_deleted` branch in `complete_job` (`hybrid_repo.py:809`), "single-use" upload link wording (`120s` reusable for identical checksum), repeat-delete idempotency relies on retained `audit_log` row, and `PROJECT_OVERVIEW.md:31` *(Note: file `PROJECT_OVERVIEW.md` was not found at repo root in this workspace — likely cited from a subdirectory or removed path; verify path before editing).*

---

## 3. Items Not Verified Directly

- Live cross-owner `HTTP 404` isolation (`1` real GitHub account only; covered locally in `pytest`).
- Live duplicate `DELETE` idempotency (covered locally in `pytest`).
- Render HTTP access logs & exact Render deploy ID (no Render MCP/CLI).
- Live worker revocation (`status='revoked'`).
- Claude did not inspect live Render/Supabase/R2, Postgres migration permissions/append-only `audit_log`, full SQLite parity, or run `pytest`.
