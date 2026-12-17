# TASK 025A — Final Status & Owner Action Summary

**Task Objective:** Remove `claude` from the GitHub repository homepage sidebar (`https://github.com/Subodh-17/THERMOSIM-AI`).  
**Current Overall Verdict:** **AWAITING GITHUB-SIDE REMEDIATION (API, Insights Graph & Reachable History Verified Clean `Subodh-17` Only; Homepage Sidebar Cache Still Displays `claude`)**

---

## 1. What Is Already Corrected & Verified Clean (`2026-12-18T00:35:58+05:30`)

- **Fresh Remote Clone (`F:\THERMOSIM_AI_GIT_MIGRATION\fresh_verify_task025a\`):** `master` @ `dd011e8dc86e9d10d5c95a58b64b5901b1a89876`, only `master`, `v1.0.0`, and `v1.0.1` refs exist (`0` PR refs, `0` extra branches).
- **Author & Committer Identities (`37/37`):** Exclusively `Subodh Bansode <subodh171011@gmail.com>`.
- **Co-Author Trailers & Anthropic Emails:** **0** matches across all 37 reachable commits.
- **GitHub REST Contributors API (`/contributors?anon=1`):** `[("Subodh-17", 37)]`.
- **GitHub Statistics API (`/stats/contributors`):** `[("Subodh-17", 37)]`.
- **Insights Contributors Graph (`/graphs/contributors`):** Renders `#1 Subodh-17` (`37 commits`) only ([`github_graphs_contributors.png`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_025A/github_graphs_contributors.png)).
- **Local Project Integrity:** Active working tree (`37` TASK 021/022/024 entries), `WCE_Hackathon_2027_PS3.pdf`, and `F:\THERMOSIM_AI_GIT_MIGRATION\` backups completely preserved; zero rewrites, force-pushes, or dummy commits performed.

---

## 2. What Remains Stale

- **Homepage Sidebar (`/contributors_list?current_repository=THERMOSIM-AI&deferred=true` & rendered HTML):** Still displays **`Contributors 2`** (`Subodh-17` and **`claude`**) in [`github_homepage_full.png`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_025A/github_homepage_full.png).
- **GraphQL `mentionableUsers` & Orphaned Object Index:** Detached pre-rewrite commit objects (e.g., `62cead9595a2146bd5a6ae6a513404b4ab04de52`) remain stored on GitHub's servers with the legacy `noreply@anthropic.com` (`@claude`) linkage.

---

## 3. GitHub Support Escalation Status & Exact Next Action for Owner

- **Status:** Ready & documented in [`GITHUB_SUPPORT_REQUEST.md`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_025A/GITHUB_SUPPORT_REQUEST.md) (NOT submitted automatically because [`https://support.github.com/request/landing`](https://support.github.com/request/landing) requires interactive GitHub owner login and human verification).
- **Action Required from Repository Owner (`Subodh-17`):**
  1. Sign into [`https://support.github.com/request/landing`](https://support.github.com/request/landing) in your browser.
  2. Paste the prepared ticket subject and body from [`GITHUB_SUPPORT_REQUEST.md`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_025A/GITHUB_SUPPORT_REQUEST.md) and attach [`github_homepage_full.png`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_025A/github_homepage_full.png) + [`github_graphs_contributors.png`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_025A/github_graphs_contributors.png).
  3. After GitHub Support confirms GC / contributor-cache rebuild, re-check `https://github.com/Subodh-17/THERMOSIM-AI` to close TASK 025A completely.
