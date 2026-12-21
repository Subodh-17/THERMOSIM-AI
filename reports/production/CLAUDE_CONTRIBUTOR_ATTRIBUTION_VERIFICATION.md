# Claude Contributor Attribution — Verification

**Date:** 2026-12-21 · **Approved by the owner:** Option A (rewrite and force-push) · **Status:** history corrected; **GitHub sidebar NOT yet updated** (see §4).

## 1. What was done

1. Local safety branch `backup/pre-attribution-rewrite-31ba921` (not pushed).
2. `git filter-branch --msg-filter` on the range `0bf2354^..master` only: removed the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and the blank line before it.
3. Pushed with `git push --force-with-lease=master:31ba921… origin master` → `31ba921...ad33889 (forced update)`.
4. Later commits (`8a17508`, `6f72320`, …) carry no Claude attribution.

## 2. Commit identity and integrity checks (before the push)

| Check | Result |
|---|---|
| Commits rewritten | 19 (17 had the trailer; `f6bda94` and `09acfb9` changed SHA only because their parents did) |
| Tree per old/new pair | identical 19/19 |
| Author name/email/date, committer name/email/date per pair | identical 19/19 |
| Message per pair | identical except the removed trailer, 19/19 |
| Parent of the first rewritten commit | unchanged (`0bf2354^`) |
| Final tree | identical to `31ba921` |
| Trailers left on `master` | 0 |
| Distinct author identities on `master` | 1 (the owner) |
| Signed commits affected | none (0/19 were signed) |

## 3. Branch, tag and release integrity

| Item | Result |
|---|---|
| `refs/heads/master` (remote) | `ad33889` after the rewrite; now advanced by normal pushes |
| `v1.0.0` | tag object `7a065ed` → commit `c087a2e` (unchanged) |
| `v1.0.1` | tag object `bd05cee` → commit `cfe9d8b` (unchanged); still an ancestor of `master` |
| GitHub releases v1.0.0 / v1.0.1 | untouched |
| CI | run `50830186683` on `ad33889`: success; run `50832041243` on `6f72320`: both jobs success |
| Render | `dep-dckk1pvf3r2c739tdilg` deployed `ad33889` (identical tree); now `dep-dckk61c9v7es73brbn30` live on `6f72320` |
| Production | `/api/health/ready` ready; worker online with CUDA; 0 active / 0 queued jobs |

## 4. GitHub contributor surfaces (checked 2026-12-21, signed out)

| Surface | Result |
|---|---|
| REST `/contributors` | `Subodh-17` (59) only |
| Home page sidebar (`/contributors_list` fragment) | **still `Contributors 2`: `Subodh-17`, `claude`** |
| GraphQL `mentionableUsers` | `claude`, `Subodh-17` |
| Old commit `31ba921` fetchable on GitHub | **yes** (orphaned, no longer on any branch) |

**Not claimed as fixed.** This is the same state TASK 024 recorded after the earlier rewrite: GitHub keeps orphaned commits and keeps counting their co-authors until it garbage-collects them. If the sidebar still shows `claude` after a few days, the owner should ask GitHub Support (signed in as `Subodh-17`) to run garbage collection on the repository and refresh the contributor cache, listing the orphaned SHAs below. That request needs the owner's own login; it was not sent.

## 5. Old → new SHA map

Reports written before the rewrite cite the **old** SHAs; use this table to find the commit on `master`.

| Old | New | Subject |
|---|---|---|
| `0bf2354` | `257904f` | fix(cloud): allow DELETE in CORS preflight; redact secrets in worker logs |
| `5ad66d2` | `b30d22e` | docs(production): H4-H5.3.2 deployment, OAuth, GPU E2E and CORS diagnosis reports; TASK 026-027 records |
| `09acfb9` | `12349af` | fix(security): harden hybrid artifact and completion workflows |
| `f6bda94` | `52ae7d7` | docs(production): add H5.5 security hardening and review reports |
| `05bf2c6` | `9d4ab9c` | feat(pinn): add experimental 1D XPINN/cPINN prototype and 3-seed validation |
| `9db35f9` | `30e9df7` | fix(backend): close H5.4 L1/L2/L4 and R2-10; retry uploads with a fresh URL |
| `f9f45d4` | `50ef44a` | feat(frontend): recorded benchmark evidence, GPU-worker status and UI fixes |
| `b4c723a` | `86cb596` | docs(release): final engineering campaign reports, ADR-035 and phase records |
| `df0476c` | `3f4ca62` | docs(release): record production verification of b4c723a |
| `db30f39` | `66369ab` | fix(backend,frontend): close L3 deletion recovery; test worker-health refresh |
| `7c25d05` | `7c0fc6a` | docs(release): L3 closure, pre-push hardening record and review package |
| `744b94e` | `79b48a0` | docs(release): record RTX 5070 worker restart and PUSH READY verdict |
| `2becd42` | `e02aae3` | docs(release): record production verification of 744b94e |
| `2d68bb2` | `e8663fb` | docs(release): record final push, CI and production verification of 2becd42 |
| `4ec02af` | `4179b30` | fix(frontend): show nav scroll arrows on desktop when tabs overflow (B-01) |
| `54e130d` | `0640bfc` | docs(release): record production verification of the B-01 nav fix (4ec02af) |
| `ae69c44` | `06badc8` | fix: resolve independent review findings IR-MED-01 and IR-LOW-01..06 |
| `68d7cc9` | `2624af5` | docs(release): record CI and production verification of ae69c44 |
| `31ba921` | `ad33889` | docs(release): record migration 004 in production and worker restart |
