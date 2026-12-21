# Claude Contributor Attribution — Read-Only Audit

**Repository:** `Subodh-17/THERMOSIM-AI` (public) · **Audited:** 2026-12-21 · **HEAD:** `31ba921` · **Scope:** read-only; nothing was changed.

## 1. Symptom (observed)

The repository home page sidebar shows **Contributors 2**: `Subodh-17` and `claude` (checked in a signed-out browser, 2026-12-21).

## 2. Reachable refs and history

| Item | Result |
|---|---|
| Branches | `master` only (`31ba921`), `origin/master` identical |
| Tags | `v1.0.0` → `7a065ed`, `v1.0.1` → `bd05cee` |
| Pull requests, extra branches | none |
| Reachable commits | 59 (0 merge commits) |
| Author identity | 59/59 `Subodh Bansode` (the owner's configured Git identity) |
| Committer identity | 59/59 same |
| `Co-Authored-By` trailers | **17 commits**, all `Claude Opus 5.5 <noreply@anthropic.com>` |
| Trailer commits inside `v1.0.0` / `v1.0.1` | 0 / 0 — both tags are clean |

## 3. Exact cause

GitHub resolves the co-author email `noreply@anthropic.com` to the GitHub account **`claude`** (user id 81847) and counts co-authors in the home page **Contributors** sidebar. The REST API `GET /repos/…/contributors` counts commit authors only and already returns just `Subodh-17` (59), so this is **not** an author or committer problem and **not** a stale cache: it is caused by the 17 trailers below.

| Source checked | Causes `claude`? |
|---|---|
| Commit author identity | No (0/59) |
| Committer identity | No (0/59) |
| **Co-Authored-By trailers** | **Yes — 17 commits** |
| Merged branches / other refs / PRs | No (none exist) |
| GitHub aggregation cache | Not the current cause (the trailers are live on `master`); it was the cause in TASK 024 (see §5) |

### The 19 commits after `v1.0.1` that a rewrite would touch (newest first)

Trailer present in all except `f6bda94` and `09acfb9`; those two would still get new SHAs because they sit on top of `0bf2354`.

| Commit | Date | Subject |
|---|---|---|
| `31ba921` | 2026-12-21 | docs(release): record migration 004 in production and worker restart |
| `68d7cc9` | 2026-12-21 | docs(release): record CI and production verification of ae69c44 |
| `ae69c44` | 2026-12-21 | fix: resolve independent review findings IR-MED-01 and IR-LOW-01..06 |
| `54e130d` | 2026-12-21 | docs(release): record production verification of the B-01 nav fix (4ec02af) |
| `4ec02af` | 2026-12-21 | fix(frontend): show nav scroll arrows on desktop when tabs overflow (B-01) |
| `2d68bb2` | 2026-12-21 | docs(release): record final push, CI and production verification of 2becd42 |
| `2becd42` | 2026-12-21 | docs(release): record production verification of 744b94e |
| `744b94e` | 2026-12-21 | docs(release): record RTX 5070 worker restart and PUSH READY verdict |
| `7c25d05` | 2026-12-21 | docs(release): L3 closure, pre-push hardening record and review package |
| `db30f39` | 2026-12-21 | fix(backend,frontend): close L3 deletion recovery; test worker-health refresh |
| `df0476c` | 2026-12-21 | docs(release): record production verification of b4c723a |
| `b4c723a` | 2026-12-21 | docs(release): final engineering campaign reports, ADR-035 and phase records |
| `f9f45d4` | 2026-12-21 | feat(frontend): recorded benchmark evidence, GPU-worker status and UI fixes |
| `9db35f9` | 2026-12-21 | fix(backend): close H5.4 L1/L2/L4 and R2-10; retry uploads with a fresh URL |
| `05bf2c6` | 2026-12-21 | feat(pinn): add experimental 1D XPINN/cPINN prototype and 3-seed validation |
| `f6bda94` | 2026-12-21 | docs(production): add H5.5 security hardening and review reports |
| `09acfb9` | 2026-12-21 | fix(security): harden hybrid artifact and completion workflows |
| `5ad66d2` | 2026-12-21 | docs(production): H4-H5.3.2 deployment, OAuth, GPU E2E and CORS diagnosis reports; TASK 026-027 records |
| `0bf2354` | 2026-12-21 | fix(cloud): allow DELETE in CORS preflight; redact secrets in worker logs |

## 4. Is `claude` a legitimate independent contributor?

No independent person contributed. The trailers were added by Claude Code (the AI coding assistant used in these sessions) through its default commit-attribution setting, starting with `0bf2354` on 2026-12-21. The owner authored, reviewed and pushed every commit. The trailers are an accurate record that those commits were AI-assisted; removing them is a presentation choice for the owner, not a correction of a false identity.

## 5. History of this issue (from existing reports)

- **TASK 023** rewrote the history then on GitHub to drop 10 trailers and force-pushed. The REST API cleared, but the **sidebar stayed at 2** because GitHub kept the orphaned pre-rewrite commits (TASK 024 root cause; TASK 025A prepared a GitHub Support request).
- **TASK 026–027** recreated the repository (new repository id), after which the sidebar showed **1** contributor.
- **2026-12-21:** the trailer was re-introduced in 17 new commits (`0bf2354`…`31ba921`). This is what the sidebar shows now. Claude Code has since been instructed (persistent memory) to stop adding the trailer in this repository.

## 6. Conclusion

Root cause: 17 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` trailers on `master` after `v1.0.1`. No commit is authored or committed as Claude, and the tags and releases are clean. The options and their costs are in `CLAUDE_CONTRIBUTOR_ATTRIBUTION_REMEDIATION.md`; nothing is changed until the owner approves.
