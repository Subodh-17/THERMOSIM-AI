# Phase H5.7 — Final Production Acceptance Report

**Date:** 2026-12-21 (IST / UTC)
**Repository:** `Subodh-17/THERMOSIM-AI` (`master`)
**Final Acceptance Verdict:** **`PASS WITH DOCUMENTED LIMITATIONS`**

*(All H5.6 release checks, post-release `Case-0` and `Case-2B` GPU executions, private S3 artifact read-back/SHA-256/NPZ integrity checks, worker log security scan, and storage quota accounting passed with zero discrepancies. Verdict includes explicitly documented free-tier, single-identity, and unverified live-observability limitations below.)*

---

## 1. Deployed Commits, CI & Cloud Services

| Component | Identifier / URL | Status |
| :--- | :--- | :---: |
| **Hardening Code Commit** | `09acfb9496d390ceb1af953bfc16c65683c34f64` (`fix(security): harden hybrid artifact and completion workflows`) | **LIVE** |
| **Docs & Pushed HEAD** | `f6bda9440b097d695e5c0915894045c738f7397f` (`docs(production): add H5.5 security hardening and review reports`) | **LIVE** |
| **GitHub Actions CI** | Run [`50753413020`](https://github.com/Subodh-17/THERMOSIM-AI/actions/runs/50753413020) (`cloud-api-torch-free` `30s`, `frontend-build-and-test` `39s`) | **`completed / success`** |
| **Render Free Backend** | `https://thermosim-cloud-api-4dkc.onrender.com` (Deployment `8720453645`, `srv-dckaeotbedkc73a25jfg`, `torch_version: null`) | **`success` / `ready` (`200`)** |
| **Vercel Hobby Frontend** | `https://thermosim-ai.vercel.app/` (`5gZe2TYZ2qQdPanoQnhGeH3p4sWc`) | **`success` / `200`** |
| **Supabase Free Project** | `lydjkfrldbqlfccjbjck` (`ap-south-1`, `PG 17.12`, org `plan: "free"`, `tier: "tier_free"`) | **`ACTIVE_HEALTHY`** |
| **Cloudflare R2** | Not activated | **`$0`** |

---

## 2. Live Worker & Readiness Status

- **`GET /api/health/ready`:** `200` (`status: "ready"`, `deployment_mode: "hybrid_api"`, `database: "ok"`, `artifact_store: "ok"`, `worker_status: "online"`, `active_workers: 1`)
- **`GET /api/system/info`:** `python_version: "3.11.18"`, **`torch_version: null`**, `cuda_available: true`, `cuda_device_name: "NVIDIA GeForce RTX 5070 Laptop GPU"`, `worker_status: "online"`
- **`public.workers`:** `rtx5070-laptop-01`, `status: "active"`, `cuda_available: true`, `vram_total_mb: 8150`, **`checkpoints_valid: true`** (`5/5` canonical checkpoints), `last_heartbeat_at: "2026-12-21 08:56:02.44516+00"`
- **Inbound TCP `LISTENING` ports:** `21` (unchanged from baseline; outbound-only HTTPS).

---

## 3. Complete Production Job & Artifact Integrity Matrix

Verified read-only via authorized SigV4 `R2ArtifactStore` (`head_object_length`, `read_object_bounded`) and `validate_and_load_npz_bytes` (zero modifications, zero presigned URLs exposed):

| `simulation_id` | Case (Grid) | Exec Time *(Inference/Eval)* | Owner Match | `HEAD` / Read / DB Bytes | SHA-256 Match | NPZ Contents (`float64`, Finite) |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `d1db3b0146454726` *(protected)* | `Case-0` (`101×21`) | `1.190387 s` | `true` | `18,680` / `18,680` / `18,680` | **`True`** (`2c9cb467...963752`) | `['T_field', 't', 'x']`, `(21, 101)`, `T∈[-0.000394242, 0.999956]` |
| `a969fae22fda4e6a` *(protected)* | `Case-2B` (`51×51×21`) | `1.228970 s` | `true` | `438,922` / `438,922` / `438,922` | **`True`** (`b8a43514...8ee1c7`) | `['T_field', 't', 'x', 'y']`, `(21, 51, 51)`, `T∈[299.795, 400.181]` |
| `85bdefab35094432` *(H5.7)* | `Case-2B` (`51×51×21`) | `2.112922 s` | `true` | `438,922` / `438,922` / `438,922` | **`True`** (`30b0aed3...8072dc`) | `['T_field', 't', 'x', 'y']`, `(21, 51, 51)`, `T∈[299.795, 400.181]` |
| **`731744a7261f46f8` *(H5.7 target)*** | **`Case-0` (`101×21`)** | **`0.568912 s`** | **`true`** | **`18,680` / `18,680` / `18,680`** | **`True`** (`9cb2cab0...f277247`) | **`['T_field', 't', 'x']`, `(21, 101)`, `T∈[-0.000393841, 0.999956]`** |

- **All 4 jobs:** `status = "completed"`, `stage = "completed"`, `claimed_by_worker_id = "rtx5070-laptop-01"`, `compute_device = "cuda"`, `allow_tf32 = "false"`, `execution_mode = "pinn_pretrained"`, `validation_status = "pass_with_limitations"`, `scientifically_validated = true`, `reserved_upload_bytes = 0`, `deletion_requested_at = null`, `results_expired = false`.
- **Target `731744a7261f46f8` anonymous access denial:** public Storage URL **`400`**, authenticated Storage URL **`400`**, raw S3 URL **`403`** (all **DENIED**).
- **Previously deleted `7a747a57293c470b`:** confirmed still **`HTTP 404 (artifact_not_found)`**.
- **Storage quota accounting:** `total_jobs = 4`, `bucket_objects = 4`, `committed_bytes = 915,204` == `bucket_bytes = 915,204` (**exact match**, `0.10%` of `850 MiB` soft cap), `reserved_bytes = 0`, `deleting_bytes = 0`, `db_size_bytes = 12,146,355` (`11.58 MiB`).
- **Audit trail (`public.audit_log`):** `17` intact chronological rows (`id=9..25`) covering every enqueue/claim/complete and the prior authorized deletion (`id=18..19`).

---

## 4. Worker Log Security Scan (`task-11163.log`)

- **Total lines:** `9` (startup + `85bdefab35094432` & `731744a7261f46f8` submit/start/complete/commit).
- **Automated pattern scan (`h57_scan_worker_log.py`):** **`TOTAL_FLAGGED_CHECKS = 0`**
  - `X-Amz-Signature`: **CLEAN**
  - `X-Amz-Credential`: **CLEAN**
  - `X-Amz-QueryParam`: **CLEAN**
  - `Authorization_Header`: **CLEAN**
  - `Bearer_Token`: **CLEAN**
  - `HTTP_URL`: **CLEAN**
  - `Private_Key`: **CLEAN**
  - `Worker_Signature` / `Nonce`: **CLEAN**
  - `Exception_or_Traceback` / `ERROR` / `WARNING` / `retry`: **CLEAN**

---

## 5. Scientific Validation Limitations & Operational Risks

1. **Preview vs. canonical grids:** Production smoke tests ran at preview grids (`101×21` for `Case-0`, `51×51×21` for `Case-2B`); historical canonical validation gates were audited at `101×201` / `101×101×101`. `validation_status = "pass_with_limitations"` accurately discloses this.
2. **Inference timing scope:** Recorded GPU timings (`0.57–2.11 s`) measure **pretrained inference/evaluation + packaging**, NOT training-speedup benchmarks.
3. **Small floating-point difference across `Case-0` runs:** `d1db3b0146454726` (`T_MIN = -0.000394242`) and `731744a7261f46f8` (`T_MIN = -0.000393841`) differ by `~4.0e-7`, producing distinct artifact SHA-256 digests; both match their DB-recorded hashes exactly and pass all finiteness/shape/schema checks.
4. **Scientific scope boundaries:** `Case-1C` remains Reference-Only; sample-parallel Gloo DDP is not spatial domain-decomposition PINN (`REQ-3.3-GH-01` remains unimplemented optional GOOD-TO-HAVE).
5. **Remaining unverified live checks:** Cross-owner `HTTP 404` isolation (1 GitHub account), live duplicate `DELETE` idempotency, Render HTTP access logs (no Render MCP/CLI), live worker revocation (`status='revoked'`), Docker live image rebuild (daemon stopped in H5.4), `pip-audit`, and real-time billing-cycle egress counters.
6. **Free-tier operational risks (`$0/month`, not guaranteed permanent):** Render Free cold starts, Supabase Free inactivity pause & no PITR backups, and local RTX 5070 laptop daemon availability (`ADR-026` local fallback `start_app.ps1` remains available).
7. **Deferred H5.4 low-severity items:** `L1–L4` (presigned PUT TTL vs lease, admin `"operator"` audit / key swap, manual retry on stuck deletion, verbose PyJWT `401` / non-hex SHA `500`).

---

## 6. Compliance Confirmation

- Zero new production jobs created during H5.7.
- Zero deletions, code changes, DB/storage mutations, commits, pushes, or deployments performed.
- All services remain `$0/month` Free tier.
