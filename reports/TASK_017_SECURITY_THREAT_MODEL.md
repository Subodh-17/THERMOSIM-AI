# TASK 017 — Security & Threat Model (Hybrid Cloud + Local GPU)

**Status:** Design specification (`no mock auth`, `no hardcoded secrets`, `no unauthenticated remote API`)

---

## 1. Trust Boundaries

1. **Zone 0 — Untrusted Public Internet / Browsers:** Attacker-controlled network, arbitrary crafted HTTP/JSON requests, XSS/CSRF vectors, compromised demo accounts.
2. **Zone 1 — Cloud TLS Edge & Static Frontend:** HTTPS (`TLS 1.3`) termination proxy (Caddy/Cloudflare/ALB) + static Vite bundle. Sets HSTS, strict CSP, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`.
3. **Zone 2 — Cloud Control Plane (FastAPI API, PostgreSQL 16, Private Object Storage):** Holds DB credentials, OIDC JWKS public verification keys, object-storage signing credentials, and authoritative `workers` (`public_key_pem`, `status`, `checkpoints_valid`). Never executes untrusted Python code (`allow_pickle=False` + strict `ZIP_STORED` `.npz` array parsing).
4. **Zone 3 — Local Workstation Worker (RTX 5070 Laptop):** Physically controlled host with CUDA GPU and canonical checkpoints (`experiments/pinn/outputs/`). Initiates **outbound-only** HTTPS calls; holds only the **worker Ed25519 private signing key** (no Postgres DSN, no master S3 bucket keys, zero OIDC user signing secrets).

---

## 2. Authentication, Authorization & Secrets Controls

### A. Demo User Authentication & Ownership Isolation
- **Mechanism:** OIDC / OAuth2 Authorization Code + PKCE in the React SPA (managed IdP issuing short-lived ES256/RS256 JWT access tokens with `iss`, `aud`, `sub`, `exp`, `scope`/`role`). Cloud API validates JWT signatures against cached JWKS (`PyJWT` / `authlib`, zero shared HS256 static secret fallback, zero mock login routes).
- **Startup Fail-Closed Auth Guard:** When `THERMOSIM_DEPLOYMENT_MODE=hybrid_api`, Cloud API binds `0.0.0.0` behind TLS proxy cleanly without needing `THERMOSIM_ALLOW_REMOTE=1`, and **refuses startup** if OIDC issuer/audience/JWKS configuration is missing (preventing accidental unauthenticated exposure unlike `app.py:81-104` warning-only behavior).
- **Authorization & Tenant Isolation:**
  - Roles: `viewer` (read-only canonical cases + own read-only demo artifacts), `runner` (submit/cancel own jobs, run `/compare` on own jobs), `admin` (view aggregate worker telemetry & promote/revoke worker keys).
  - Every `jobs` query filters strictly by `WHERE simulation_id = $1 AND owner_sub = $2` (returning HTTP `404` or `403` cleanly without leaking whether another tenant owns an ID).
  - `/api/simulations` paginated list returns strictly `WHERE owner_sub = $1`.

### B. Worker Registration & Outbound Authentication (Postgres-Authoritative)
- **Single Key & Status Authority:** Asymmetric Ed25519 keypair generated locally on the laptop (`python -m thermosim.worker keygen`). Only `worker_id` + `public_key_pem` are registered in Postgres `workers` (initially `status = 'pending'`, explicitly promoted to `'active'` or killed via `'revoked'` by operator CLI/SQL). Postgres `workers` is the **sole authoritative key/revocation source** across all Cloud API replicas (avoiding out-of-sync static env key lists).
- **Per-Request Signed Proof (Mandatory Replay Protection Across Replicas):** Every worker request (`/api/internal/workers/*`) MUST send headers:
  - `X-Worker-Id`: registered worker ID
  - `X-Worker-Timestamp`: UTC epoch seconds (rejected with `401` if `|now - ts| > 30s`)
  - `X-Worker-Nonce`: mandatory UUIDv4 / unique token
  - `X-Worker-Signature`: Ed25519 signature over `f"{method}\n{path}\n{ts}\n{nonce}\n{sha256(body)}"`
- **Multi-Replica Nonce Store:** Cloud API validates signature against `workers.public_key_pem` (`status = 'active'`), then atomically executes `INSERT INTO worker_nonces (worker_id, nonce, expires_at) VALUES ($1, $2, NOW() + INTERVAL '90 seconds') ON CONFLICT DO NOTHING` — rejecting missing or replayed nonces (`rowcount == 0`) with `401`/`403` across **all** Cloud API instances. Background reaper deletes rows where `expires_at < NOW()`.
- **Strict Plane Separation:** Middleware enforces that browser user JWTs are rejected (`403`) on `/api/internal/workers/*`, and worker Ed25519 requests are rejected (`403`) on all user `/api/simulations/*` endpoints.

### C. Browser CORS, Payload & Multi-Replica Quota Limits
- **CORS (`app.py:189` upgrade):** Replace `allow_headers=["*"]` with explicit allowlist `["Authorization", "Content-Type"]`, `allow_origins` strictly configured to the HTTPS CDN frontend origin (`allow_credentials=False` with Bearer JWTs; eliminates cross-site cookie CSRF), `allow_methods=["GET", "POST", "OPTIONS"]`, `expose_headers=["X-ThermoSim-Encoding"]`.
- **Body, Rate & Atomic DB Queue Quotas:**
  - Reverse proxy limits JSON request bodies to `<= 256 KB`.
  - Edge WAF / shared rate-limiter enforces per-identity sliding-window request limits (`60 req/min` read, `10 req/min` `/run` or `/compare`), preventing single-pod in-memory state drift across replicas.
  - Concurrency quotas (`<= 4` active jobs per `owner_sub`, `<= 16` global active jobs across `status IN ('queued', 'claimed', 'running', 'uploading')`) are enforced **atomically inside the PostgreSQL `POST /api/simulations/run` enqueue transaction** (e.g., advisory/table check before `INSERT`).
- **`THERMOSIM_ALLOW_REMOTE=1` Disclosure:** Preserved solely as a low-level `local`-mode bind escape hatch; provides zero authentication, encryption, or access control and is never used in `hybrid_api` or `worker` modes.

---

## 3. Artifact Integrity & Bounded Upload Security (Anti-OOM / Anti-Zip-Bomb)

- **Owner-Safe & Attempt-Scoped S3 Keys:** Object keys use `results/<owner_key>/<simulation_id>/attempt_<attempt>.npz` where `owner_key = sha256(owner_sub).hexdigest()[:32]` — stripping unsafe IdP `sub` characters (`|`, `:`, `/`, `..`) and preventing stale stalled upload attempts from overwriting newer attempts.
- **Presigned Upload Constraints:** Cloud API issues a short-lived (`<= 120s` TTL) presigned S3 PUT URL locked to exact `Key`, exact `ContentLength` (`<= 33,554,432` bytes / `32 MB` signed in `SignedHeaders`), and Base64-encoded `ChecksumSHA256` (`x-amz-checksum-sha256` converted from worker's hex `result_sha256` when supported by provider).
- **Cloud API `/complete` Zip-Bomb & OOM Guard Sequence:**
  1. Verify worker lease (`claimed_by_worker_id = worker_id`, `attempt = body.attempt`, `status = 'uploading'`, `cancel_requested_at IS NULL`) — preventing wasted S3 `head_object`/stream reads prior to transition commit.
  2. Call S3 `head_object(Bucket, Key)` **before** downloading: fail closed (`422`) if `ContentLength > 33_554_432` or `ContentLength != body.result_bytes`.
  3. Stream object bytes cleanly up to `33_554_432` bytes while hashing `sha256` incrementally; abort immediately if byte stream exceeds cap or hex `sha256 != body.result_sha256` (`409`/`422`).
  4. Inspect `zipfile.ZipFile` `infolist()` **prior to decompression**: mandate uncompressed `ZIP_STORED` entries (matching `store.py:307` `np.savez`), reject unexpected member names outside `{"x.npy", "y.npy", "t.npy", "T_field.npy"}`, reject any member with `compress_type != zipfile.ZIP_STORED`, and reject total `sum(info.file_size) > 33_554_432` — eliminating `< 32 MB` compressed zip-bomb OOM attacks on API pods!
  5. Load arrays with `np.load(..., allow_pickle=False)` verifying exact expected `(nt, nx[, ny])` shapes against stored DB request/metadata and `np.all(np.isfinite(...))` **before** committing `status = 'completed'`. (`jobs.is_canonical` stays authoritative from `/run`, never overwritten by worker payload.)

---

## 4. Threat Matrix (STRIDE / Concrete Attack Mitigations)

| Threat / Attack Vector | Target | Impact if Unmitigated | Control & Verification Gate |
|---|---|---|---|
| **T-1: Unauthenticated Remote Compute Abuse** | Cloud API `/run` -> Laptop RTX 5070 | Public DoS, GPU exhaustion, power/thermal cost | Mandatory OIDC JWT AuthN on `/api/*`, fail-closed startup check in `hybrid_api`, `401/403` integration tests + TLS 1.3 edge. |
| **T-2: Cross-Tenant IDOR** | `/status`, `/results`, `/compare`, `/cancel` | User B reads or cancels User A's simulation data | SQL `AND owner_sub = $sub` on every read/write/cancel; dedicated cross-tenant `403/404` tests. |
| **T-3: Rogue / Spoofed / Replayed Worker** | `/api/internal/workers/*` | Attacker steals jobs or injects fake scientific outputs | Ed25519 request signatures + Postgres `workers.status='active'` + `±30s` timestamp + Postgres `worker_nonces` replay check + immediate `'revoked'` kill. |
| **T-4: Compromised/Malicious `.npz` (Pickle / Zip-Bomb / NaN / Overwrite)** | Worker -> Object Storage -> Cloud API | RCE via `pickle`, zip-bomb OOM crash, attempt-1 overwrite, falsified NaN fields | Attempt-scoped S3 keys; `head_object` + streaming byte cap + `ZIP_STORED` header inspection + `allow_pickle=False` + SHA-256 + `shape` + `np.isfinite` gate. |
| **T-5: Laptop Inbound Intrusion / NAT Exposure** | Workstation Windows 11 host | Remote shell/LAN compromise | Outbound-only HTTPS worker (`0` listening sockets, `0` tunnels, `0` DB/S3 root keys on laptop). |
| **T-6: Request Forgery / Token Exfiltration (`CORS`/`XSS`)** | Cloud Frontend -> Cloud API | Unauthorized job submissions from rogue sites | Strict exact-origin HTTPS CORS, `allow_credentials=False`, explicit `allow_headers`, strict CSP forbidding inline scripts. |
| **T-7: Queue / VRAM Starvation Across Replicas** | Cloud API Queue -> RTX 5070 | Legitimate demo users blocked (`429`) | Atomic Postgres per-`owner_sub` (`<= 4`) & global (`<= 16`) queue quotas, edge rate limits, `job_timeout_s = 120s`, `ProblemResolver` VRAM/RAM gates. |
