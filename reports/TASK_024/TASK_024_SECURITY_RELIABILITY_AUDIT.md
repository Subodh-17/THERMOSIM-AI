# TASK 024 — Security, Reliability & Production Baseline Audit

## 1. Security Controls Verified in Source Code (Read-Only Inspection)

| Control Surface | Source Verified | Assessment |
| :--- | :--- | :--- |
| **OIDC Authentication & RBAC** | [`src/thermosim/backend/auth.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/auth.py) (`OIDCVerifier`, `require_role`) | **Strong / Fail-Closed:** Strictly enforces asymmetric `RS256`/`ES256`/`EdDSA` (`iss`, `aud`, `exp`, `sub` required), `default_role="viewer"` fallback (`GPU` compute requires explicit `runner`/`admin`), cross-plane blocking (`Authorization` rejected on worker endpoints; `X-Worker-Signature` rejected on user endpoints) |
| **Worker Authentication** | [`auth.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/auth.py) + [`worker/crypto.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/worker/crypto.py) | **Strong:** Canonical `METHOD\nPATH\nTS\nNONCE\nSHA256(BODY)` Ed25519 signature, ±30 s clock-skew check, `worker_nonces` replay protection, `0o600` private key file creation |
| **Resource Isolation & Data API** | [`hybrid_api.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/hybrid_api.py), [`002_lock_down_data_api.sql`](file:///f:/wce%202027%20thermosim%20AI/infra/migrations/002_lock_down_data_api.sql) | **Strong:** User queries scoped by `owner_sub`; RLS enabled on all 5 tables with zero policies and `anon`/`authenticated` revoked |
| **Artifact Upload / Zip-Bomb Safety** | [`artifacts.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/artifacts.py) | **Strong:** `32 MiB` hard cap (`MAX_ARTIFACT_BYTES`), `ZIP_STORED` uncompressed check rejecting compressed zip bombs, strict member whitelist `{x.npy, y.npy, t.npy, T_field.npy}`, `allow_pickle=False`, finite/shape/SHA-256 verification, canonicalized `owner_key` |
| **HTTP Body, Bind & CORS/CSP** | [`app.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py), [`frontend/public/_headers`](file:///f:/wce%202027%20thermosim%20AI/frontend/public/_headers) | **Strong:** Streaming body size cap (`413`), loopback default bind (`THERMOSIM_ALLOW_REMOTE=1` required in local mode), explicit CORS origins with `allow_credentials=False`, strict CSP (zero remote fonts) |
| **Local Job Lifecycle & Device Integrity** | [`problem_resolver.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/problem_resolver.py), [`services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py) | **Fixed in TASK 022:** Enforced SI bounds on `Case-0` material overrides, rejected `reference` + `cuda_gpu` (`422`), and rolled back failed executor submissions (`503`) |
| **Secrets Scan** | Tracked code (`git grep`) | **Clean (`0` secret matches)** |

---

## 2. Unresolved Production Blockers & Operational Risks (Documented Honestly)

1. **External Cloud Infrastructure Not Provisioned:** Render Cloud API, Supabase Auth + PostgreSQL 16, Cloudflare Pages, and Cloudflare R2 are prepared in code/manifests but not live-deployed; live PostgreSQL 16 specifically remains untested (verified against local PostgreSQL 18.6 in TASK 019).
2. **Local Mode Lacks Built-In AuthN / TLS:** As documented in [`app.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py) (`L211-216`), `local` mode trusts loopback callers (`THERMOSIM_ALLOW_REMOTE=1` must sit behind a TLS/auth reverse proxy).
3. **Hybrid Mode Object Retention (`R1-ARCH-4`):** Hybrid mode cleans up orphaned/failed R2 objects via background reaper, but completed user artifacts have no automated TTL expiration policy yet (disclosed in [`DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md`](file:///f:/wce%202027%20thermosim%20AI/infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md) `L28`).
4. **Windows `0o600` Limitation (`worker/crypto.py:47`):** POSIX `os.chmod(0o600)` sets read-only/permissions cleanly on Linux, whereas Windows ACL user isolation relies on the OS user profile directory (`%USERPROFILE%` / `runs/` permissions).
5. **No Live Docker Image Build Execution Yet:** [`Dockerfile.api`](file:///f:/wce%202027%20thermosim%20AI/infra/Dockerfile.api) follows best practices (non-root `thermosim` user, torch-free `requirements-cloud.txt`, `/api/health/live`), but Docker Desktop daemon build/run was not executed in this workspace.
