# Phase H5.3.1 — Presigned URL Log Redaction Report

**Date:** 2026-12-21 (IST / UTC)
**Status:** **PASS** (Remediated, Regression-Tested & Patched Worker Running Live)
**Preserved Production Jobs:** `Case-0` (`d1db3b0146454726`), `Case-2B` (`a969fae22fda4e6a`) — both untouched.

---

## 1. Root Cause & Exposure Assessment

- **Root Cause:** `src/thermosim/worker/__main__.py` called `logging.basicConfig(level=logging.INFO, ...)` without restricting `httpx` / `httpcore` logger verbosity. By default, `httpx` emits `INFO` lines containing the full request URL, including presigned S3 query strings (`X-Amz-Signature`, `X-Amz-Credential`, `X-Amz-Date`, `X-Amz-Expires`, `X-Amz-SignedHeaders`).
- **Audit of `src/thermosim/worker/`:** Every application `log.*` statement in `__main__.py` and `runner.py` was audited and confirmed free of URLs, headers, tokens, or private keys. `client.py` already sanitizes `TransportError` and non-2xx responses.
- **Exposure Assessment (No Credential Rotation Required):**
  - Only **two** short-lived (`120 s` TTL) presigned `PUT` URLs were emitted in the local worker daemon log (`task-10745.log`, never committed or sent to cloud logs):
    - `d1db3b0146454726`: issued `05:38:42Z`, **expired `05:40:42Z`**
    - `a969fae22fda4e6a`: issued `05:40:39Z`, **expired `05:42:39Z`**
  - AWS SigV4 `X-Amz-Credential` carries the access key ID and signing scope only — **never** the S3 secret access key.
  - Both URLs were strictly scoped to single-object `PUT` with fixed `Content-Length` and `x-amz-checksum-sha256` on already-committed objects.
  - **Assessment:** Zero ongoing secret exposure; credential rotation is **not** required.

---

## 2. Minimal Defense-in-Depth Fix Applied

**File modified:** `src/thermosim/worker/__main__.py` (uncommitted; awaits user approval).

1. Added `redact_sensitive_text()` and `_SensitiveLogFilter` (runs private-key block redaction **first**, then query-param redaction for `X-Amz-*`, `access_token`, `refresh_token`, `id_token`, `token`, `sig`, `signature`, `code`, then header redaction for `Authorization`, `X-Worker-Signature`, `X-Worker-Nonce`, `x-amz-checksum-sha256`).
2. Added `configure_worker_logging(level=logging.INFO)`:
   - Keeps `thermosim.worker` and `thermosim.backend` at `INFO` so job lifecycle and error logs remain intact.
   - Sets `httpx` and `httpcore` loggers to `WARNING` to suppress URL `INFO` chatter.
   - Attaches `_SensitiveLogFilter` to root handlers and both `httpx` and `httpcore` loggers so even `WARNING`/`ERROR`/`DEBUG` records are scrubbed before output.
3. No changes to HTTP transport, Ed25519 signing, storage, scientific equations, or checkpoints.

---

## 3. Regression Test & Live Worker Verification

- **New regression test:** `tests/test_hybrid/test_worker_log_redaction.py`
  - `test_worker_logging_suppresses_httpx_presigned_put_and_keeps_app_logs`: runs a real local `HTTPServer` + `WorkerAPIClient.upload_presigned_npz()` with a fake `X-Amz-Signature` / `X-Amz-Credential` URL, verifies upload payload & SHA-256 match, verifies `thermosim.worker` `INFO`/`WARNING` logs remain present, and verifies `HTTP Request:`, `X-Amz-Signature`, `X-Amz-Credential`, and credential values are completely absent.
  - `test_redact_sensitive_text_handles_headers_queries_and_private_keys`: verifies redaction of query params, `Authorization: Bearer ...`, `X-Worker-Signature=...`, and PEM private key blocks.
  - *(Initial run caught a regex ordering bug where `_SENSITIVE_HEADER_RE` swallowed `-----BEGIN PRIVATE KEY-----` on the same line; fixed by applying `_PRIVATE_KEY_RE` first and tightening `_SENSITIVE_HEADER_RE` to token scope.)*
- **Test results:**
  - `py_compile` on modified/new files: **PASS**
  - Initial focused run (`task-10813`): **`34 passed, 1 failed`** (the single failure caught the regex ordering bug above; all `33/33` existing worker/auth/R2/quota/control-plane tests passed).
  - Re-run `tests/test_hybrid/test_worker_log_redaction.py`: **`2 passed in 2.15s`**.
  - Post-fix `tests/test_hybrid/test_hybrid_worker_e2e.py` (`task-10823`): **`2 passed in 30.51s`**.
- **Live Patched Worker Restart:**
  - Old daemon (`task-10745`) stopped cleanly.
  - Patched daemon (`task-10822`) started with exact same outbound-only flags.
  - Log output contains **`worker_started ...`** and **zero `HTTP Request:` lines**.
  - `GET /api/health/ready`: `status: "ready"`, `worker_status: "online"`, `active_workers: 1`.
  - Inbound TCP `LISTENING` ports: **`21` → `21`** (zero new ports).

---

## 4. Phase 4 Explicit Deletion Preparation

- Preserved both existing completed production jobs (`d1db3b0146454726` `Case-0`, `a969fae22fda4e6a` `Case-2B`; `job_count = 2`).
- Ready for user to create **exactly one** additional small `Case-0` smoke-test job via `https://thermosim-ai.vercel.app/` (because the authenticated browser JWT belongs to the user), confirm completion, and **wait for explicit verification before deleting that 3rd job**.
- Live cross-owner isolation (`HTTP 404`) will be marked **`NOT VERIFIED`** unless a second real GitHub identity is safely available.
