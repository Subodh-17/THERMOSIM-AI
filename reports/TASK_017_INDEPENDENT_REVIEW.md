# TASK 017 — Independent Fresh-Context Review & Resolution Ledger

**Target Task:** `TASK 017 — THERMOSIM AI Hybrid Cloud + Local GPU Architecture (Design Only)`  
**Baseline Commit:** `master @ 753b4b273f6a87893f6e9a40e360317cea4a8747`

---

## 1. External CLI Verification Disclosure

Independent verification (`Get-Command claude` / `claude --version`) confirmed the external Anthropic `claude` CLI is **unavailable** in this Windows environment:
- `Get-Command claude` resolves to `C:\Users\Subodh\AppData\Roaming\npm\claude.ps1` (`ExternalScript`).
- `claude --version` fails immediately with `CommandNotFoundException`:
  `The term 'C:\Users\Subodh\AppData\Roaming\npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe' is not recognized as the name of a cmdlet, function, script file, or operable program...`

Per project verification discipline, fresh-context independent challenge review was executed via read-only `self` subagents inspecting the repository, codebase, and TASK 017 deliverables directly without modifying workspace files.

---

## 2. Round-1 Fresh-Context Challenge Audit

- **Reviewer Subagent Conversation ID:** `198bc8cf-828e-4807-b2bb-eb0a100974d2`
- **Verdict:** `NEEDS_REVISION`
- **Confirmed Baseline Facts:** Zero tracked files modified (`git diff --stat` empty), `git remote -v` empty, zero changes to `src/`, `frontend/`, `tests/`, `experiments/`, `deliverables/`, or `reports/TASK_014_*.md`; verified `import torch` locations, `pyproject.toml:14`, `.venv/pyvenv.cfg`, and canonical `.pt` sizes (`1,077,536 B` total).

### Findings & Resolution Mapping

| ID | Severity | Finding Summary | Resolution Implemented Across TASK 017 Docs |
| :--- | :--- | :--- | :--- |
| **R1-H1** | `HIGH` | DB statuses `'claimed'` & `'uploading'` conflicted with `schemas.py:319,337` & `frontend/src/types/api.ts:9` (and silent `"failed"` coercion in `services.py:1231-1232`). | Added explicit API read-time projection rule (`claimed`/`uploading -> API "running"` preserving granular `stage`) in `HYBRID_ARCHITECTURE.md`, `JOB_PROTOCOL.md`, `DEPLOYMENT_PLAN.md`, and `FINAL_ACCEPTANCE.md`. |
| **R1-H2** | `HIGH` | Non-attempt-scoped S3 key allowed stalled Attempt 1 `120s` presigned PUT to overwrite Attempt 2; state diagram omitted `uploading -> queued/failed/cancelled`. | Scoped keys to `results/<owner_key>/<simulation_id>/attempt_<attempt>.npz`, updated state diagram cleanly in `JOB_PROTOCOL.md`, and documented late-cancel guard on `/complete`. |
| **R1-H3** | `HIGH` | Fast `<10s` GPU jobs rejected by `/upload-url` (`status IN ('running', 'uploading')`), `/heartbeat` could regress `uploading -> running`, and `/fail` lacked protocol specification. | Allowed `status IN ('claimed', 'running', 'uploading')` on `/upload-url`, added `CASE WHEN status = 'claimed' THEN 'running' ELSE status END` SQL guard on `/heartbeat`, and specified full `/fail` schema + validation state rules in `JOB_PROTOCOL.md`. |
| **R1-H4** | `HIGH` | Cloud API `/complete` `np.load(io.BytesIO(raw))` exposed `512 MB` pods to `<32 MB` zip-bomb OOM (`HYBRID_ARCHITECTURE` compressed `.npz` vs `store.py:307`), missing `head_object` cap, and `x-amz-checksum-sha256` Base64 requirement. | Mandated uncompressed `ZIP_STORED` `.npz` (`store.py:307`), `head_object` + streaming byte cap (`33,554,432` B) + `zipfile.infolist()` pre-decompression check, and documented Base64 checksum encoding (`SECURITY_THREAT_MODEL.md`, `JOB_PROTOCOL.md`, `HYBRID_ARCHITECTURE.md`). |
| **R1-H5** | `HIGH` | Cross-doc DDL contradictions (`users`/`job_events` vs 4 tables), `workers.status` (`'disabled'` vs `'pending'`), orphan `token hash`, and dual key authority (`WORKER_PUBLIC_KEYS_JSON` vs Postgres `workers`). | Standardized strictly on 4 Postgres tables (`workers`, `jobs`, `worker_nonces`, `audit_log`), standardized `workers.status IN ('pending', 'active', 'revoked')`, removed `token hash` and `WORKER_PUBLIC_KEYS_JSON`, and designated `workers` table as single key/revocation authority. |
| **R1-H6** | `HIGH` | Phase B `torch`-free plan ignored eager `thermosim.pinn/__init__.py` transitive imports (`energy_window_start` at `services.py:39,2095`, `resolve_step_lift_params` at `problem_resolver.py:13,348`, `core.py:27-35`) and in-process `job.done_event` on `wait_for_completion=True` (`api.py:84-90`). | Added explicit pure-NumPy helper relocation & `CheckpointCache` extraction to `DEPLOYMENT_PLAN.md` and `MIGRATION_AND_ROLLBACK.md` (Step A), and specified `wait_for_completion=True` behavior (`422` default or bounded DB poll) in `HYBRID_ARCHITECTURE.md` & `MIGRATION_AND_ROLLBACK.md`. |
| **R1-M1** | `MEDIUM` | Contradictory `(optional)` `X-Worker-Nonce` rule and single-pod in-memory rate/quota/nonce drift across `1–2` Cloud API replicas. | Added mandatory `worker_nonces` Postgres table + atomic `INSERT ... ON CONFLICT DO NOTHING`, reaper cleanup, edge rate limiting, and atomic Postgres queue quota check (`SECURITY_THREAT_MODEL.md`, `JOB_PROTOCOL.md`). |
| **R1-M2** | `MEDIUM` | `checkpoint_hashes` invalidation on `/heartbeat` was not filtered inside `/claim` SQL. | Added `checkpoints_valid BOOLEAN NOT NULL DEFAULT FALSE` to `workers` DDL and filtered `(execution_mode <> 'pinn_pretrained' OR w.checkpoints_valid = TRUE)` inside `/claim` (`JOB_PROTOCOL.md`). |
| **R1-M3** | `MEDIUM` | Unaddressed `BackendSettings.from_env` local `.pt` check (`core.py:366-369`), `ProblemResolver.checkpoint_cache` (`problem_resolver.py:322`), `app.py:81-104` remote bind guard, and non-nullable `SystemInfoResponse.torch_version` (`schemas.py:58`). | Specified `CapabilityProvider`, `hybrid_api` startup checks (bypassing local `.pt` files while requiring OIDC/JWKS config fail-closed), and nullable `torch_version: str | None` in `DEPLOYMENT_PLAN.md` & `MIGRATION_AND_ROLLBACK.md`. |
| **R1-M4** | `MEDIUM` | `512 MB` RAM pod budget tight for concurrent `Case-2B` `/compare` `splu` (`16.4 MB` + `65.4 MB` caches + `BoundedFieldCache` + dual LU solves). | Raised recommended Phase B Cloud API memory floor to `>= 1 GB` RAM (or `max_concurrent_compares=1` on `512 MB` tier) in `DEPLOYMENT_PLAN.md`. |
| **R1-L1** | `LOW` | Raw OIDC `<owner_sub>` characters (`|`, `:`, `/`) unsafe in S3 object keys. | Normalized to `owner_key = sha256(owner_sub).hexdigest()[:32]` (`HYBRID_ARCHITECTURE.md`, `SECURITY_THREAT_MODEL.md`, `JOB_PROTOCOL.md`). |
| **R1-L2** | `LOW` | Worker `/complete` payload included `is_canonical` even though Cloud `ProblemResolver` owns it at `/run`. | Removed `is_canonical` from `/complete` payload; DB `jobs.is_canonical` stays authoritative (`JOB_PROTOCOL.md`, `SECURITY_THREAT_MODEL.md`). |
| **R1-L3** | `LOW` | Cold-cache ~4s `Case-2B` `/compare` solve once per multi-replica Cloud pod. | Documented prewarm / optional Object Storage reference cache note in `DEPLOYMENT_PLAN.md`. |

---

## 3. Round-2 Fresh-Context Verification Audit

- **Verifier Subagent Conversation ID:** `07352710-436a-4ebe-8f84-aec5e1700f6f`
- **Verdict:** `PASS` (`0` CRITICAL, `0` HIGH, `0` MEDIUM findings; 1 `LOW` alignment fix `R2-L1` resolved immediately below)
- **Verified Outcomes:**
  - Confirmed `git diff --stat` empty (`master @ 753b4b2`), `0` modifications to tracked files, and untouched `deliverables/`, `experiments/`, `reports/TASK_014_*.md`.
  - Confirmed all 13 Round-1 findings (`R1-H1`..`R1-H6`, `R1-M1`..`R1-M4`, `R1-L1`..`R1-L3`) resolved consistently across all 7 TASK 017 deliverables (`0` stale references to `WORKER_PUBLIC_KEYS_JSON`, `'disabled'`, `job_events`, `token hash`, `users`, `compressed .npz`, or raw `owner_sub/<simulation_id>.npz`).
  - Re-verified external `claude --version` failure output cleanly matches Section 1.
- **Round-2 `LOW` Alignment Closure (`R2-L1`):** Tightened `TASK_017_SECURITY_THREAT_MODEL.md` `/complete` step 1 from `status IN ('running', 'uploading')` to `status = 'uploading'` so pre-upload `/complete` requests fail before issuing S3 `head_object`/stream reads, matching `TASK_017_JOB_PROTOCOL.md` state transitions.
