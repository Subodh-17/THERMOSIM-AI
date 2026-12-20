# THERMOSIM AI — Phase F Free-Tier & Cost Audit (`$0/month` Hard Cap)

**Audit Timestamp:** `2026-12-20T22:33+05:30`  
**Hard Financial Constraint:** **`$0/month`**, zero credit cards, zero paid trials, zero automatic overages or upgrades.

## Verdict: **PASS — Entire Architecture Operates at `$0/month` Without Any Credit Card**

Cloudflare R2 (which requires a credit card on file for pay-as-you-go overages) was **not activated** and has been replaced by private Supabase Storage S3 inside the existing Free project (`lydjkfrldbqlfccjbjck`).

---

## 1. Per-Service Free-Tier Matrix

| Service | Plan | Monthly Cost | Card Required? | Over-Limit Behavior | Key Hard Limits |
| :--- | :--- | :---: | :---: | :--- | :--- |
| **Vercel** (Frontend SPA) | Hobby | **`$0/mo`** | **No** | Pauses affected project/feature until 30-day reset (no overage bill) | `100 GB` Fast Data Transfer, `1M` CDN requests, `100` deploys/day, `1` concurrent build, `200` projects. **Non-commercial / personal use only** — eligible for WCE Hackathon 2027 academic/research project; Pro (`$20/mo`) required if monetized |
| **Render** (`hybrid_api`, `singapore`) | Free Web Service | **`$0/mo`** | **No** | Suspended / throttled instead of billed | `750` instance hrs/workspace/mo, **`512 MB` RAM**, spins down after **`15 min` idle** (~30–60 s cold start), ephemeral filesystem |
| **Supabase** (`lydjkfrldbqlfccjbjck`, `ap-south-1`) | Free (`tier_free`, verified via `get_organization`) | **`$0/mo`** | **No** | Spend cap enabled by default; blocks overages instead of billing | **`500 MB` DB** (currently `11 MB`), **`1 GB` Storage** (currently `0` objects), **`50 MB` max file** (bucket capped at `32 MiB`), **`5 GB` uncached + `5 GB` cached egress** (org-wide), **`50,000` MAU**, **`7-day` inactivity pause**, **no automated backups / no S3 versioning** |
| **Local RTX 5070 Worker** | Own hardware | **`$0/mo`** | **No** | Local availability only | Outbound-only HTTPS; zero inbound ports |
| **Cloudflare R2** | *Not activated* | `$0` | *Yes (rejected)* | *Pay-as-you-go* | **Excluded** by hard no-card rule |

---

## 2. Live Supabase Account Confirmation

- `get_organization("fjdpvixdvahnqbwnllcn")` → `plan: "free"`, `tier: "tier_free"`, `opt_in_tags: []`, `allowed_release_channels: ["ga", "preview"]`.
- `get_project("lydjkfrldbqlfccjbjck")` → `region: "ap-south-1"`, `status: "ACTIVE_HEALTHY"`, `PostgreSQL 17.12.0.010`.
- Live DB & storage footprint: **`db_size: "11 MB"`**, **`stored_objects: 0`**, **`workers: 0`**, **`jobs: 0`**, **`audit_events: 0`**.
- Unrelated `INACTIVE` projects in org (`Blueledger`, `Predictive_Logistics_SIH_26251`): untouched.

---

## 3. Capacity Math & Free-Tier Exhaustion Risks

| Risk | Severity | Quantitative Impact | Mitigation Status |
| :--- | :---: | :--- | :--- |
| **1 GB Storage exhaustion** | **High** | `~120` canonical 2D runs (`~8.24 MB` each) or `~6,000` 1D runs (`~162 KB` each) or `~31` worst-case `32 MiB` artifacts | **Remediated in Phase G (Local):** `850 MiB` DB-backed soft cap (`507 storage_quota_exceeded`) + owner-scoped `DELETE /api/simulations/{id}` implemented; migration `003` pending live Supabase rollout |
| **5 GB/mo Org-Wide Egress** | Medium | `worker_complete_job()` reads back each upload (`1×`) + browser view (`1×`) ≈ `16.5 MB` per 2D cycle → `~300` full 2D cycles/month (Render `singapore` ↔ Supabase `ap-south-1` is external egress) | Monitor Supabase Dashboard pre-demo; no automated app egress meter yet |
| **7-day Supabase inactivity pause** | Medium | Pauses both DB and Storage if idle >7 days | Check/resume in Dashboard before demos |
| **Render 15-min idle sleep** | Low | First request after idle takes ~30–60 s cold start | Document for judges; warm up API before live demo |
| **No automated backups / versioning** | Low | Deleted artifacts and DB rows are permanent on Free tier | Keep canonical checkpoints & evidence in Git / local host; run manual `pg_dump` before major demos |
