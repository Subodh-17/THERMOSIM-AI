# Phase H5.3 — Cost & Free-Tier Compliance Report

**Date:** 2026-12-21 (IST / UTC)
**Budget Target:** **`$0 / month`** (no credit cards, no paid add-ons, no trials, no automatic upgrades)
**Status:** **COMPLIANT** *(based on current observed plan metadata and usage; free-tier policies are vendor-controlled and not guaranteed permanently free)*

---

## 1. Platform Plan Inventory

| Platform | Resource / ID | Observed Plan / Tier | Monthly Cost | Paid Add-Ons / Cards |
| :--- | :--- | :--- | :--- | :--- |
| **Vercel** | `thermosim-ai` (`prj_1AGPUToHXCYREei2Lasr97vDz5hI`, `team_s6JEwpiEa1RYHY0qXARnOQHP`) | **`hobby`** *(last verified via Vercel MCP in H5.2; MCP returned `Unauthorized` in H5.3)* | `$0` | None enabled |
| **Render** | `thermosim-cloud-api-4dkc` (`srv-dckaeotbedkc73a25jfg`, `singapore`) | **`free`** *(Blueprint `infra/render.yaml`, torch-free Docker, no persistent disk)* | `$0` | None enabled *(Render MCP/CLI absent in session)* |
| **Supabase** | `thermosim-ai` (`lydjkfrldbqlfccjbjck`, `ap-south-1`, org `fjdpvixdvahnqbwnllcn`) | **`free` / `tier_free`** *(live-verified via `supabase_mcp.get_organization` at closeout)* | `$0` | None enabled |
| **Cloudflare R2** | **Not activated** | N/A | `$0` | Explicitly excluded (`$0/mo` cardless requirement) |
| **GPU Compute** | `rtx5070-laptop-01` (`NVIDIA GeForce RTX 5070 Laptop GPU`) | Local workstation hardware | `$0` cloud | Outbound-only HTTPS to Render |

---

## 2. Live Storage & Database Consumption (Observed `2026-12-21`)

| Metric | Live Observed Value | Configured / Reference Free-Tier Cap | Utilization |
| :--- | :--- | :--- | :--- |
| Supabase PostgreSQL DB size (`pg_database_size`) | **`12,179,123` bytes** (`11.61 MiB`) | `500 MiB` (Supabase Free reference limit) | **`~2.3%`** |
| Private Storage bucket objects (`thermosim-artifacts-private`) | **`2` objects** (`d1db3b0146454726`, `a969fae22fda4e6a`) | — | — |
| Private Storage bytes (`storage.objects` & `public.jobs.committed_bytes`) | **`457,602` bytes** (`0.44 MiB`) | App soft cap: `891,289,600` B (`850 MiB`); Supabase Free Storage ref: `1 GiB` | **`0.05%`** of soft cap |
| Reserved / deleting bytes (`public.jobs`) | **`0` / `0` bytes** | — | `0%` |
| Enrolled workers / active rows (`public.workers`) | `1` (`rtx5070-laptop-01`) | — | — |
| Auth users (`auth.users`) | `1` | `50,000` MAU (Supabase Free reference limit) | `< 0.01%` |
| Audit log rows (`public.audit_log`) | `11` rows | — | negligible |

- **Peak usage during H5.3:** `3` jobs / `3` objects / `476,282` bytes (`0.45 MiB`). Returned cleanly to `457,602` bytes after owner deletion of `7a747a57293c470b`.
- **Supabase egress & Vercel/Render bandwidth/minutes:** Exact real-time billing-cycle egress counters are **`NOT VERIFIED`** via API in this session (dashboard-only); test traffic consisted of small API JSON calls and ~`1.4 MiB` total test artifact transfers.

---

## 3. Free-Tier Limitations & Operational Risks

1. **Render Free spin-down & cold starts:** Idle web services sleep after ~15 minutes and take ~30–60s to wake on the next request.
2. **Supabase Free inactivity pause:** Projects with no activity for extended periods (typically 7 days) may be paused by Supabase and require manual resume in the dashboard.
3. **No guaranteed permanent free tiers:** Vercel, Render, and Supabase can modify free-tier quotas, limits, or policies at any time.
4. **Local RTX 5070 dependency:** Cloud API is torch-free; GPU execution requires the user's laptop worker daemon to be online. When offline, `GET /api/health/ready` remains `200` with `worker_status: "offline"` and job submission fails closed with `503 worker_unavailable`.
5. **No automated off-cloud backups on Free tier:** Supabase Free does not include Point-in-Time Recovery (PITR). Scientific checkpoints remain local canonical source assets; users can fall back to local mode (`THERMOSIM_DEPLOYMENT_MODE=local`, `start_app.ps1`) for live demos (`ADR-026`).
6. **Observability gaps without dashboards:** Render HTTP logs and Vercel live billing/egress counters are not directly readable via MCP/CLI in this session.
7. **Storage soft-cap enforcement:** The `850 MiB` (`891,289,600` B) DB-backed soft cap leaves ~`150 MiB` headroom below the `1 GiB` Supabase Free Storage reference limit and never silently deletes completed user simulations.
