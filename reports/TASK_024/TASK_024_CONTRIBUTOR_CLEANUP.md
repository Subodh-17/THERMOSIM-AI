# TASK 024 — Contributor Cleanup Decision & Action Report

## 1. Evidence-Driven Decision

Based on the live Phase A forensic investigation ([`TASK_024_GITHUB_ATTRIBUTION_ROOT_CAUSE.md`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_024/TASK_024_GITHUB_ATTRIBUTION_ROOT_CAUSE.md)):

- **Published Git History Status:** `37/37` reachable commits on `master` (`dd011e8dc86e9d10d5c95a58b64b5901b1a89876`), `v1.0.0` (`7a065ed0...` -> `c087a2e5...`), and `v1.0.1` (`bd05cee4...` -> `cfe9d8b4...`) are already authored and committed solely by `Subodh Bansode <subodh171011@gmail.com>` (`Subodh-17`), with **zero** remaining `Co-Authored-By:` trailers.
- **Unreachable Refs / Branches / PRs Check:** `git ls-remote` and GitHub `/git/refs` confirm only 3 refs exist (`master`, `v1.0.0`, `v1.0.1`); `pulls?state=all` returns `[]`; no stray branch or PR head retains old commits.
- **`.mailmap` Assessment:** Adding a `.mailmap` file is ineffective and counterproductive here because `.mailmap` maps author/committer identities on *reachable* commits (all 37 reachable commits already map cleanly to `Subodh-17`), cannot evict orphaned pre-force-push objects (`62cead95...`), and violates the rule against creating unnecessary commits to force a UI cache refresh.
- **Additional History Rewrite / Force-Push:** **NOT executed and NOT justified.** Rewriting `master` again would not alter the REST `/contributors?anon=1` output (already `[Subodh-17: 37]`) or flush GitHub's orphaned commit cache.

---

## 2. Safe Path for Clearing GitHub Sidebar Cache (`Contributors 2`)

Since `git` history, refs, tags, REST `/contributors`, and `/stats/contributors` are already 100% clean (`Subodh-17` only):
1. Wait for GitHub's asynchronous contributor sidebar cache refresh + repository garbage collection (`gc`) of unreachable pre-TASK-023 commits, **or**
2. Submit a **GitHub Support** request for repository `Subodh-17/THERMOSIM-AI` requesting garbage collection / cache eviction of dangling pre-force-push commit objects (such as `62cead9595a2146bd5a6ae6a513404b4ab04de52`).
3. **Commit `8e7c51aa4ce9347e23f6b35109c21153c4534426` Prose Word Check:** Contains `"EGM/Claude"` strictly inside its commit subject line, authored/committed by `Subodh Bansode <subodh171011@gmail.com>` (`user.login = Subodh-17`). GitHub does not count commit-subject prose words toward contributors, so rewriting that message exceeds the authorized 10-commit scope and is unnecessary.
