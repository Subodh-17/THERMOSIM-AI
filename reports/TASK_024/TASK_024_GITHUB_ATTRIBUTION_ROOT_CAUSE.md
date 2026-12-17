# TASK 024 — Forensic GitHub Attribution Root-Cause Report

**Repository Audited:** `https://github.com/Subodh-17/THERMOSIM-AI` (`Subodh-17/THERMOSIM-AI`)  
**Default Branch (`master`):** `dd011e8dc86e9d10d5c95a58b64b5901b1a89876`  
**Audit Timestamp:** `2026-12-17T21:00:35+05:30`

---

## 1. Live Observed State vs Symptom

- **User Observation:** The GitHub repository UI sidebar displays `Contributors 2` (`Subodh-17` and `claude`) even after the TASK 023 history rewrite pushed clean `master`, `v1.0.0`, and `v1.0.1` refs.
- **Direct HTTP Fragment Observation:** Fetching `https://github.com/Subodh-17/THERMOSIM-AI/contributors_list?current_repository=THERMOSIM-AI&deferred=true` returned:
  ```html
  <h2 class="h4 tmp-mb-3">
    <a href="/Subodh-17/THERMOSIM-AI/graphs/contributors" ...>Contributors
        <span title="2" data-view-component="true" class="Counter ml-1 tmp-ml-1">2</span></a></h2>
  ```
  confirming GitHub's deferred sidebar widget counter still reports **`2`** contributors.

---

## 2. Five-Axis Identity Decomposition (A–E)

| Axis | Verified Evidence on Rewritten Remote | Contains `claude` / `noreply@anthropic.com`? |
| :--- | :--- | :---: |
| **A. Git Author Identity** | All `37/37` reachable commits on `master`, `v1.0.0`, `v1.0.1`: `Subodh Bansode <subodh171011@gmail.com>` | **NO (`0/37`)** |
| **B. Git Committer Identity** | All `37/37` reachable commits on `master`, `v1.0.0`, `v1.0.1`: `Subodh Bansode <subodh171011@gmail.com>` | **NO (`0/37`)** |
| **C. Co-Author Trailers** | `git log --all` in fresh clone (`dd011e8d...`, `v1.0.0`, `v1.0.1`): **0** `Co-Authored-By:` lines (`8e7c51aa...` mentions `"EGM/Claude"` solely in prose subject text; GitHub API confirms `authors = [Subodh-17]`) | **NO (`0/37`)** |
| **D. Reachable GitHub API Contributors** | `GET /repos/Subodh-17/THERMOSIM-AI/contributors?anon=1` returns `[{"login": "Subodh-17", "contributions": 37}]`; `GET /stats/contributors` returns `[{"total": 37, "author": {"login": "Subodh-17"}}]` (`1` contributor only); GraphQL `defaultBranchRef.target.history(first:50)` shows `NON_SUBODH_IN_REACHABLE_37 = []` | **NO (`1` contributor)** |
| **E. Retained Server-Side Objects & Cached Indexes** | **ROOT CAUSE CONFIRMED:** Pre-rewrite orphaned commits (e.g., `62cead9595a2146bd5a6ae6a513404b4ab04de52`, `a181693ca3c2c8dcb98e45c01eaac1d074f6ed04`) remain stored and queryable via GitHub GraphQL `repository.object(expression: ...)` with `"authors": [{"login": "Subodh-17"}, {"name": "Claude Opus 5.5", "email": "noreply@anthropic.com", "user": {"login": "claude"}}]`, and `repository.mentionableUsers` retains `[{"login": "claude", "name": "Claude"}, {"login": "Subodh-17", "name": "Subodh"}]` alongside cached sidebar `Counter = 2` | **YES (Cached/Dangling)** |

---

## 3. Forensic Root Cause Statement

1. **Exact Mechanism:** Before TASK 023, 10 reachable commits carried the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. GitHub resolves `noreply@anthropic.com` to the real GitHub account **`@claude`** and credits both `Subodh-17` and `claude` on those commit objects.
2. **Why It Persisted After Force-Push:** TASK 023 rewrote and atomically force-pushed `refs/heads/master`, `refs/tags/v1.0.0`, and `refs/tags/v1.0.1` cleanly; `0` other branches, `0` PRs (`pulls?state=all = []`), `0` forks, `0` issues/discussions, and `0` `.mailmap` overrides exist. However, a Git force-push detaches old commits from branch/tag refs **without** running immediate server-side garbage collection or evicting GitHub's repository contributor/mentionable-user caches (`git ls-remote` already shows only the 3 clean rewritten refs, yet `repository.object("62cead95...")` still resolves on GitHub with `user.login = "claude"`).
3. **Additional Rewrite Required?** **NO.** Every reachable commit (`37/37`) across `master`, `v1.0.0`, and `v1.0.1` already belongs exclusively to `Subodh Bansode <subodh171011@gmail.com>` (`Subodh-17`) with zero `Co-Authored-By:` trailers.
4. **Independent Refresh Status:** REST `/contributors?anon=1` and `/stats/contributors` have already updated to show **only `Subodh-17` (`37`)**, while the sidebar `Counter title="2"` HTML fragment and GraphQL `mentionableUsers` remain cached against GitHub's pre-rewrite object/index state and cannot be forcefully refreshed from client Git without server-side GC / support cache purge.
