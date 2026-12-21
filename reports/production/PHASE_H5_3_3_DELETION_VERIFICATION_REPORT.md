# Phase H5.3.3 — Production Deletion Verification Report

**Date:** 2026-12-21 (IST / UTC)
**Executive Verdict:** **PASS** *(with explicitly disclosed unverified items noted in Section 6)*
**Target Simulation:** `7a747a57293c470b` (`Case-0`, created `2026-12-21 05:53:04.294097+00`)
**Protected Simulations:** `d1db3b0146454726` (`Case-0`), `a969fae22fda4e6a` (`Case-2B`)
**Deployed Fix Commit:** `0bf2354` (`fix(cloud): allow DELETE in CORS preflight; redact secrets in worker logs`); current HEAD `5ad66d2`
**Environment:** `https://thermosim-ai.vercel.app/` → `https://thermosim-cloud-api-4dkc.onrender.com` → Supabase `lydjkfrldbqlfccjbjck`

---

## 1. Live CORS Preflight Verification (Fix Confirmation)

Probed `OPTIONS https://thermosim-cloud-api-4dkc.onrender.com/api/simulations/7a747a57293c470b` with `Origin: https://thermosim-ai.vercel.app`:

| `Access-Control-Request-Method` | HTTP Status | `Access-Control-Allow-Origin` | `Access-Control-Allow-Methods` |
| :--- | :--- | :--- | :--- |
| `POST` | **`200`** (`OK`) | `https://thermosim-ai.vercel.app` | `GET, POST, DELETE, OPTIONS` |
| `DELETE` | **`200`** (`OK`) | `https://thermosim-ai.vercel.app` | `GET, POST, DELETE, OPTIONS` |

*(Previously `DELETE` returned `HTTP 400 Disallowed CORS method`; see `PHASE_H5_3_2_DELETION_FAILURE_DIAGNOSIS.md`.)*

---

## 2. Before-and-After Database, Storage & Quota State

| Metric | Before Deletion (`05:54Z`) | After Deletion (`06:18:33Z`) | Expected | Match |
| :--- | :--- | :--- | :--- | :--- |
| `public.jobs` total rows | `3` | **`2`** | `2` | **YES** |
| `7a747a57293c470b` DB row | `completed` (`18,680` B) | **Absent** | Absent | **YES** |
| `committed_bytes` (`public.jobs`) | `476,282` | **`457,602`** | `457,602` (`-18,680`) | **YES** |
| `reserved_bytes` (`public.jobs`) | `0` | **`0`** | `0` | **YES** |
| `deleting_bytes` (`public.jobs`) | `0` | **`0`** | `0` | **YES** |
| `storage.objects` count (`thermosim-artifacts-private`) | `3` | **`2`** | `2` | **YES** |
| `storage.objects` total bytes | `476,282` | **`457,602`** | `457,602` | **YES** |
| `public.audit_log` total rows | `9` (`id=9..17`) | **`11`** (`id=9..19`) | `11` (all preserved + 2 delete events) | **YES** |

- **No direct SQL or S3 deletion was performed** — deletion ran through the live owner-authorized API endpoint.

---

## 3. Private Storage Absence Verification

Target key: `results/0d25ab7993591990647ccca69ca19e96/7a747a57293c470b/attempt_1.npz`

| Check | Result |
| :--- | :--- |
| Signed SigV4 `HEAD` (`R2ArtifactStore.head_object_length`) | **`HTTP 404 (artifact_not_found)` — CONFIRMED ABSENT** |
| `storage.objects` row | **Absent** (only `d1db3b0146454726` and `a969fae22fda4e6a` remain) |
| Anonymous public Storage URL | `HTTP 400` (Denied/Absent) |
| Anonymous raw S3 URL | `HTTP 403` (Denied/Absent) |

---

## 4. Audit Trail Verification (`public.audit_log`, Sanitized — Zero PII)

All `9` prior rows (`id=9..17`) remain intact. Complete lifecycle for `7a747a57293c470b`:

| `id` | `occurred_at` (UTC) | `actor_type` | `action` | `outcome` | Details |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `15` | `2026-12-21 05:53:04.508615+00` | `user` | `job_enqueued` | `queued` | — |
| `16` | `2026-12-21 05:53:05.756620+00` | `worker` | `job_claimed` | `claimed` | — |
| `17` | `2026-12-21 05:53:11.623956+00` | `worker` | `job_completed` | `completed` | `result_bytes = 18680` |
| `18` | `2026-12-21 06:18:32.300115+00` | `user` | **`deletion_requested`** | `pending` | `result_bytes = 18680` |
| `19` | `2026-12-21 06:18:32.893773+00` | `user` | **`simulation_deleted`** | `deleted` | `artifact_deleted = true`, `freed_bytes = 18680` |

---

## 5. Protected-Job & Artifact Integrity Checks

| Job | Status | `deletion_requested_at` | `HEAD` / Read / DB Bytes | Live S3 SHA-256 Match |
| :--- | :--- | :--- | :--- | :--- |
| `d1db3b0146454726` (`Case-0`) | `completed` | `null` | `18,680` / `18,680` / `18,680` | **`True`** (`2c9cb467...963752`) |
| `a969fae22fda4e6a` (`Case-2B`) | `completed` | `null` | `438,922` / `438,922` / `438,922` | **`True`** (`b8a43514...8ee1c7`) |

- Live `GET /api/health/ready`: `status: "ready"`, `database: "ok"`, `artifact_store: "ok"`, `worker_status: "online"`, `active_workers: 1`.
- Patched worker log (`task-10822.log`): `5` lines total; **zero** presigned URLs, `X-Amz-*` signatures/credentials, `Authorization` headers, or private keys.

---

## 6. Explicitly Unverified / Out-of-Scope Items

1. **Direct browser DevTools HTTP response body / UI refresh state:** `NOT VERIFIED` directly from this session (no browser extension attached to the user's tab); server-side completion is confirmed by `audit_log` rows `18–19`, DB deletion, and S3 `404`.
2. **Live duplicate `DELETE` idempotency test:** `NOT VERIFIED` live (per rule not to repeatedly submit `DELETE` requests); covered locally by `test_owner_scoped_deletion_idempotency_and_partial_retry`.
3. **Live cross-owner `404` isolation:** `NOT VERIFIED` live (no second real GitHub account available); covered locally by `test_storage_quota_and_deletion.py` and `test_hybrid_cloud_control_plane.py`.
4. **Render HTTP access logs:** `NOT VERIFIED` (no Render MCP/CLI in this session).

---

## 7. Compliance Confirmation

- No tokens, credentials, presigned URLs, private keys, or PII exposed.
- No commits, pushes, deploys, or additional deletions performed in this task.
- All services remain `$0/month` Free tier.
