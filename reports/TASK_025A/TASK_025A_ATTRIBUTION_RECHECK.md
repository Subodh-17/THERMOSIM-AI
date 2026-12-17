# TASK 025A — Live GitHub & Fresh-Clone Attribution Re-Verification

**Verification Timestamp:** `2026-12-18T00:35:58+05:30` (`2026-12-17T19:05:58Z`)  
**Repository:** `https://github.com/Subodh-17/THERMOSIM-AI`  
**Fresh Verification Clone:** `F:\THERMOSIM_AI_GIT_MIGRATION\fresh_verify_task025a\`  
**Raw Saved Evidence:** [`reports/TASK_025A/raw_evidence/reverify_snapshot.json`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_025A/raw_evidence/reverify_snapshot.json)

---

## 1. Fresh Clone & Advertised Ref Verification

| Item | Verified Result |
| :--- | :--- |
| Default Branch & Exact `HEAD` | `master` @ `dd011e8dc86e9d10d5c95a58b64b5901b1a89876` |
| Advertised Remote Refs (`git ls-remote`) | Strictly 3 refs: `refs/heads/master` (`dd011e8d...`), `refs/tags/v1.0.0` (`7a065ed0...` -> `c087a2e5...`), `refs/tags/v1.0.1` (`bd05cee4...` -> `cfe9d8b4...`); **0** pull-request or secondary branch refs (`pulls?state=all = []`, `git_refs_count = 3`) |
| Reachable Commit Count | `37` commits (`git log --all`) |
| Author Identities (All `37/37`) | `["Subodh Bansode <subodh171011@gmail.com>"]` |
| Committer Identities (All `37/37`) | `["Subodh Bansode <subodh171011@gmail.com>"]` |
| `Co-Authored-By:` Trailers | **`[]` (0 matches)** |
| `anthropic` / `noreply@anthropic.com` References | **`[]` (0 matches)** |
| Plain Prose Subject Match | Single commit `8e7c51aa4ce9347e23f6b35109c21153c4534426` contains `"EGM/Claude"` in commit subject prose only (`author = Subodh Bansode`, `user.login = Subodh-17`) |

---

## 2. Live GitHub REST, GraphQL, Insights & Sidebar Audit

| GitHub Surface | Live Observed Result (`2026-12-18T00:36 IST`) | Expected (`Subodh-17` only) |
| :--- | :--- | :---: |
| `GET /repos/Subodh-17/THERMOSIM-AI/contributors?anon=1` | `[{"login": "Subodh-17", "contributions": 37}]` | **PASS (`Subodh-17` only)** |
| `GET /repos/Subodh-17/THERMOSIM-AI/stats/contributors` | `[{"total": 37, "author": {"login": "Subodh-17"}}]` | **PASS (`Subodh-17` only)** |
| Insights Contributors Graph (`/graphs/contributors`, [`github_graphs_contributors.png`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_025A/github_graphs_contributors.png)) | Displays **`#1 Subodh-17` (`37 commits`, `1,04,012 ++`, `5,985 --`)** only; `0` `claude` entries | **PASS (`Subodh-17` only)** |
| Homepage `/contributors_list` HTML Fragment & Rendered Sidebar ([`github_homepage_full.png`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_025A/github_homepage_full.png)) | **STALE:** Renders `Contributors 2` listing `Subodh-17` (`Subodh`) AND `claude` (`Claude`, `<img src=".../u/81847">`) | **STALE / FAIL (Server Cache / Index)** |
| GraphQL `repository.mentionableUsers` & Retained Pre-Rewrite Object | `mentionableUsers` returns `claude` + `Subodh-17`; orphaned commit `62cead9595a2146bd5a6ae6a513404b4ab04de52` still resolves via SHA query with `@claude` author attribution | **ROOT CAUSE CONFIRMED** |
