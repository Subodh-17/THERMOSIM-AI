# GitHub Support Escalation Request — Stale Repository Contributor Sidebar

**Status:** **Prepared for Owner Review & Submission** (not auto-submitted; `https://support.github.com/request/landing` requires owner browser session authentication & CAPTCHA verification)

---

## 1. Support Form Navigation & Required Inputs

1. Open [`https://support.github.com/request/landing`](https://support.github.com/request/landing) while signed into GitHub as **`Subodh-17`**.
2. Select category: **Account & Repository Management / Repository Issues** -> **Remove/Refresh Cached Data or Contributors List (History Rewrite / Force-Push GC)**.
3. **Repository:** `Subodh-17/THERMOSIM-AI` (`https://github.com/Subodh-17/THERMOSIM-AI`)
4. **Subject (Copy-Paste):**
   ```text
   Stale homepage Contributors sidebar still displays "claude" (2) after history rewrite on Subodh-17/THERMOSIM-AI
   ```
5. **Attachments to Upload from `reports/TASK_025A/`:**
   - [`github_homepage_full.png`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_025A/github_homepage_full.png) (shows `Contributors 2` with `claude` on homepage sidebar at `2026-12-18T00:36+05:30`)
   - [`github_graphs_contributors.png`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_025A/github_graphs_contributors.png) (shows `Insights -> Contributors` cleanly listing `Subodh-17` only)

---

## 2. Support Ticket Body (Ready to Copy-Paste)

```markdown
Hello GitHub Support,

I am the repository owner of `Subodh-17/THERMOSIM-AI` (https://github.com/Subodh-17/THERMOSIM-AI).

Earlier, 10 historical commits contained the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. On 2026-12-17, I performed a controlled Git history rewrite using `git-filter-repo` (`--preserve-commit-hashes`) to remove that co-author trailer and atomically force-pushed all branch and tag refs (`refs/heads/master`, `refs/tags/v1.0.0`, `refs/tags/v1.0.1`).

Current verified state of the repository:
- Default branch: `master`
- Rewritten `HEAD`: `dd011e8dc86e9d10d5c95a58b64b5901b1a89876` (previous `HEAD`: `4ab334acac5f8a050c0d0a03eab0694b1c2ba2d9`)
- Reachable tags: `v1.0.0` (`7a065ed039f0a54e8f8451a95bf07b6c35cd20d8` -> `c087a2e5ebd91859e474e3e309bb788feff778ec`), `v1.0.1` (`bd05cee45d6d51420da63fe4551bf40288906b0d` -> `cfe9d8b46ab31f740c5034db7f3f87b7e7b2537e`)
- Open/closed pull requests: 0; other branches: 0
- All 37/37 reachable commits are authored and committed exclusively by `Subodh Bansode <subodh171011@gmail.com>` (`Subodh-17`), with ZERO `Co-Authored-By:` trailers and ZERO `@anthropic.com` email references anywhere in reachable history.
- REST `/repos/Subodh-17/THERMOSIM-AI/contributors?anon=1` returns ONLY `Subodh-17` (37 contributions).
- REST `/repos/Subodh-17/THERMOSIM-AI/stats/contributors` returns ONLY `Subodh-17` (37 total).
- Insights -> Contributors (`/Subodh-17/THERMOSIM-AI/graphs/contributors`) displays ONLY `Subodh-17`.

Observed issue:
Despite the corrected history and APIs, the repository homepage sidebar (`/contributors_list?current_repository=THERMOSIM-AI&deferred=true`) still renders `Contributors 2` and displays `claude` (`https://github.com/claude`), and GraphQL `repository.mentionableUsers` still includes `claude`. Pre-rewrite detached commits (e.g., `62cead9595a2146bd5a6ae6a513404b4ab04de52`) also remain directly queryable via GraphQL with the old `noreply@anthropic.com` co-author mapping.

Affected commit mappings (old -> rewritten):
- 62cead9595a2146bd5a6ae6a513404b4ab04de52 -> bd2e8d05e994b74e542ce7d34ee1ba2ea203d881
- 4297c416687a72b4743fdccd22f9b0f92894c0ff -> f035325f87aace2a985de72ef7e38defe6c2b29b
- b9693714d3d617e0726a7164d9570c210b1313c6 -> 7da09d478e488e5178eaf460f27d6af7be85aeab
- 18922011db09dd63143cf595efaf18a750933e95 -> 690ed13aeef7a7cd9696e4ef1b729bcba6af18ca
- f57faf2a0fc759a61f817c9d0eae782d56507735 -> f83115287ab8b49a5f26f1d2e926c489df049db7
- 38f334522c32863ebd9d80de66017aa9ca478340 -> 43be0f6b07ec14f56c14bb49e23108a7e56190d3
- 2f3159a1abf60f97d4640385058585f0fa51f091 -> 0eb00ac01c8a754561df230d424694610eb38fa1
- cd6a6761eace95bb5b6d8d373cbe0075b6ee3335 -> 6c7918e4ee30c06d27ac7c4db588075df811427c
- 17f40a498bea2a4e776cf219288caa1631394e9d -> f8cd43b7cbb3ffa435c8d63b60ead643091da909
- a181693ca3c2c8dcb98e45c01eaac1d074f6ed04 -> 6412acd1ef64ca5b8bd310aaa937c08189b5977d

Request:
Please run server-side garbage collection / prune unreachable pre-force-push commits on `Subodh-17/THERMOSIM-AI` and rebuild/refresh the repository homepage `Contributors` sidebar cache and `mentionableUsers` index so that the repository reflects its true single contributor (`Subodh-17`).

Thank you!
Subodh Bansode (`Subodh-17`)
```
