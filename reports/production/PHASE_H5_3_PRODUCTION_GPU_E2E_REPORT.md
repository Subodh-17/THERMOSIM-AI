# Phase H5.3 — Production GPU End-to-End Smoke Test Report

**Date:** 2026-12-21 (IST / UTC)
**Status:** **PASS** (with 1 disclosed worker-logging hardening item & Render access logs `NOT VERIFIED`)
**Frontend:** `https://thermosim-ai.vercel.app/` (`dpl_8rnzK9usCSUPqnvocYpEbxLcUWoP`)
**Backend:** `https://thermosim-cloud-api-4dkc.onrender.com` (`srv-dckaeotbedkc73a25jfg`, `torch_version: null`)
**Worker:** `rtx5070-laptop-01` (`NVIDIA GeForce RTX 5070 Laptop GPU`, `8,150 MB` VRAM, `torch 2.14.0+cu130`, outbound HTTPS only)
**Storage:** Supabase private bucket `thermosim-artifacts-private` (`public: false`, `ap-south-1`, Free tier)

---

## 1. Completed Production Jobs (`public.jobs`, Zero Deletions Performed)

| Field | Smoke Test 1 (`Case-0`) | Smoke Test 2 (`Case-2B`) |
| :--- | :--- | :--- |
| `simulation_id` | `d1db3b0146454726` | `a969fae22fda4e6a` |
| `execution_mode` | `pinn_pretrained` | `pinn_pretrained` |
| Grid (preview) | `101 × 21` (1D) | `51 × 51 × 21` (2D) |
| `requested_device` / `metadata_json.compute_device` | `auto` / **`cuda`** | `auto` / **`cuda`** |
| `allow_tf32` / `final_model_dtype` | `false` / `torch.float64` | `false` / `torch.float64` |
| `belongs_to_sole_user` (`auth.users` count = 1) | **`true`** | **`true`** |
| `claimed_by_worker_id` | **`rtx5070-laptop-01`** | **`rtx5070-laptop-01`** |
| `status` / `stage` / `attempt` | `completed` / `completed` / `1` | `completed` / `completed` / `1` |
| Worker GPU execution time (`execution_time_s`) | `1.190387 s` *(inference/eval only)* | `1.228970 s` *(inference/eval only)* |
| Created → Completed (UTC) | `05:38:34.136Z` → `05:38:44.263Z` | `05:40:31.610Z` → `05:40:41.640Z` |
| `validation_status` / `scientifically_validated` | `pass_with_limitations` / `true` | `pass_with_limitations` / `true` |
| `checkpoint_source` | `canonical:Case-0` | `canonical:Case-2B` |
| `checkpoint_sha256` | `ad97c249596f86f7b6d21a8d6207e9ded4d49084ee203426d71a4482792fc442` | `67861bf81e55c8f69f6c2508d81eae6c2d40b36b0fe7b156ff33412c7a042cc5` |
| `result_bytes` / `reserved_upload_bytes` | `18,680` / `0` | `438,922` / `0` |
| `result_sha256` (DB recorded) | `2c9cb467703f13515c95bd7951ef803e4314feb9fa30d4996891260584963752` | `b8a43514cb9e8dbad63199c49d0d66853a8cf35d3741440d13380109e98ee1c7` |

*(Timings above are pretrained inference/evaluation + packaging workloads at preview resolution, NOT training-speedup benchmarks. Disclosed scientific preview caveats match the backend's `validation_assessment`.)*

---

## 2. Artifact Persistence, Read-Back SHA-256 & Anonymous Denial

Verified via `thermosim.backend.artifacts.R2ArtifactStore` (zero-boto3 SigV4) against live Supabase Storage S3:

| Case | Object Key (Private Bucket) | `HEAD` / Read / DB Bytes | Live Read-Back SHA-256 Match | Anonymous Public URL | Anonymous Auth URL | Anonymous S3 URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `Case-0` | `results/0d25ab7993591990647ccca69ca19e96/d1db3b0146454726/attempt_1.npz` | `18,680` / `18,680` / `18,680` (**MATCH**) | **`True`** | `400` (Denied) | `400` (Denied) | `403` (Denied) |
| `Case-2B` | `results/0d25ab7993591990647ccca69ca19e96/a969fae22fda4e6a/attempt_1.npz` | `438,922` / `438,922` / `438,922` (**MATCH**) | **`True`** | `400` (Denied) | `400` (Denied) | `403` (Denied) |

- Worker presigned PUT requests used `x-amz-checksum-sha256` (`X-Amz-Expires=120`) and both succeeded with `HTTP/1.1 200 OK`.
- Neither completed simulation nor its artifact was deleted.

---

## 3. Audit Trail & Storage Quota Accounting

- **`public.audit_log`** (`6` entries, exact lifecycle, zero PII recorded here):
  - `id=9`: `user` / `job_enqueued` / `d1db3b0146454726` / `queued` (`05:38:34.356Z`)
  - `id=10`: `worker` / `job_claimed` / `d1db3b0146454726` / `claimed` (`05:38:36.318Z`)
  - `id=11`: `worker` / `job_completed` / `d1db3b0146454726` / `completed` (`05:38:44.389Z`)
  - `id=12`: `user` / `job_enqueued` / `a969fae22fda4e6a` / `queued` (`05:40:31.640Z`)
  - `id=13`: `worker` / `job_claimed` / `a969fae22fda4e6a` / `claimed` (`05:40:35.385Z`)
  - `id=14`: `worker` / `job_completed` / `a969fae22fda4e6a` / `completed` (`05:40:41.671Z`)
- **Storage quota accounting (`public.jobs` vs `storage.objects`):**
  - `committed_bytes`: **`457,602`** (`18,680 + 438,922`) — **exact match** to `storage.objects` total (`457,602` bytes across `2` objects).
  - `reserved_bytes`: `0`
  - `deleting_bytes`: `0`
  - Soft cap (`THERMOSIM_MAX_STORAGE_BYTES`): `891,289,600` bytes (`850 MiB`) → **`0.05%` used**.
- **Database health:** `worker_count = 1`, `job_count = 2`, `audit_count = 6`, `db_size_bytes = 12,138,163` (`11.58 MiB`), zero unrelated data modified.

---

## 4. Disclosed Limitations & Hardening Finding

1. **Worker `httpx` INFO log emits short-lived presigned PUT URL — REMEDIATED in Phase H5.3.1:**
   - Local worker stdout (`httpx` logger at `INFO`) printed the `120s`-TTL presigned Supabase S3 PUT URL including `X-Amz-Signature` and `X-Amz-Credential` (access key ID only — never secret key).
   - Both URLs expired (`05:40:42Z` and `05:42:39Z`); no credential rotation required.
   - No values were copied into any report, Git commit, or cloud log.
   - **Remediated** via `configure_worker_logging()` + `_SensitiveLogFilter` in `src/thermosim/worker/__main__.py` (`httpx` and `httpcore` set to `WARNING`, defense-in-depth redaction filter attached). See `PHASE_H5_3_1_LOG_REDACTION_REPORT.md`.
2. **Render HTTP access logs: `NOT VERIFIED`** (no Render MCP/CLI available in this session). Backend execution is corroborated independently by Supabase PostgreSQL, Supabase Storage S3, and the local worker log.
