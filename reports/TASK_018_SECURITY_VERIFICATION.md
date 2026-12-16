# TASK 018 — Phase 5 Security Verification & Threat Controls Evidence

**Modules Audited:** [auth.py](../src/thermosim/backend/auth.py), [artifacts.py](../src/thermosim/backend/artifacts.py), [hybrid_api.py](../src/thermosim/backend/hybrid_api.py), [hybrid_service.py](../src/thermosim/backend/hybrid_service.py), [core.py](../src/thermosim/backend/core.py), [app.py](../src/thermosim/backend/app.py), [worker/crypto.py](../src/thermosim/worker/crypto.py)

---

## 1. Security Control Verification Matrix

| Security Control | Implementation Site | Automated Test Evidence ([test_hybrid_cloud_control_plane.py](../tests/test_hybrid/test_hybrid_cloud_control_plane.py) & [test_hybrid_worker_e2e.py](../tests/test_hybrid/test_hybrid_worker_e2e.py)) |
| :--- | :--- | :--- |
| **Fail-Closed Startup (`hybrid_api`)** | `BackendSettings.from_env()` ([core.py](../src/thermosim/backend/core.py)), `_build_hybrid_dependencies` ([app.py](../src/thermosim/backend/app.py)) | `test_torch_free_cloud_api_startup_manifest_only_and_fail_closed_env` verifies missing `DATABASE_URL` / `OIDC_*` / `R2_*` raises `ValueError` and `eval_manifest.json` hashes load without `.pt` weights. |
| **Asymmetric OIDC JWT AuthN & Algorithm Pinning** | `OIDCVerifier` (`RS256`/`ES256`/`EdDSA` only; `iss`, `aud`, `exp`, `sub` required) | `test_auth_failures_public_catalog_and_owner_isolation`: rejects missing Bearer (`401`), expired JWT (`401`), forged `HS256` token (`401`). |
| **RBAC & `owner_sub` Tenant Isolation (Anti-IDOR)** | `require_role()`, `repo.get_job_for_owner(sim_id, user.sub)` | Rejects `viewer` on `/run` (`403`), rejects `runner` on `/admin/workers/*` (`403`), returns `404` & empty list to cross-tenant reads/cancels (`tok_b`). |
| **Strict User/Worker Plane Separation** | `require_user` vs `WorkerSignatureVerifier.verify_request` | Rejects user Bearer JWT on `/api/internal/workers/*` (`403`) and worker Ed25519 headers on `/api/simulations/*` (`403`). |
| **Ed25519 Worker Auth, ±30s Skew & Multi-Replica Replay Nonce** | `WorkerSignatureVerifier`, `worker_nonces` table (`ON CONFLICT DO NOTHING`) | `test_worker_auth_replay_plane_isolation_and_revocation`: rejects >30s skew (`401`), body tampering (`401`), nonce replay (`401 worker_replay_detected`), `pending`/`revoked` status (`403`). |
| **Attempt-Scoped Owner-Safe S3 Keys & Presigned Bounds** | `build_attempt_object_key` (`sha256(owner_sub)[:32]` + `attempt_<n>`), `MAX_ARTIFACT_BYTES = 33_554_432` | `test_atomic_claim_races_lease_expiry_and_offline_policy` & `test_artifact_zip_bomb_checksum_nonfinite_and_size_caps`: Attempt-1/Attempt-2 isolated; `> 32 MiB` rejected (`422`). |
| **Anti-Zip-Bomb / Anti-Pickle / Integrity Verification** | `validate_and_load_npz_bytes` (`ZIP_STORED` central-dir check, `allow_pickle=False`, SHA-256, `np.isfinite`, shape match) | Rejects compressed `.npz`, unexpected archive entries, SHA-256 mismatches (`409`), `NaN` arrays (`422`), and post-commit corrupted objects (`409`). |
| **Streaming Edge Body Cap & Strict CORS** | Chunked `_body_size_guard` (`413` `> 262,144 B`), `CORSMiddleware` (`allow_credentials=False`, explicit headers) | Verified `270 KB` JSON rejected (`413`) and exact-origin CORS headers without `allow_credentials` or `*` header wildcard. |
| **Atomic DB Rollback & Secret Hygiene** | `_tx()` commit/rollback context ([hybrid_repo.py](../src/thermosim/backend/hybrid_repo.py)); `worker keygen` suppresses private PEM on stdout | Verified `"PRIVATE KEY" not in kg_res.stdout`; tracked files contain zero `.env` or PEM secrets; server overrides tampered `simulation_id` on `submit_simulation` & `/complete`. |
