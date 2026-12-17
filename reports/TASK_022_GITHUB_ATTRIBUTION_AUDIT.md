# TASK 022 — GitHub Authorship & Attribution Audit Report

**Repository:** `https://github.com/Subodh-17/THERMOSIM-AI`  
**Local HEAD Audited:** `master` @ `4ab334a` (`37` commits total; tags `v1.0.0`, `v1.0.1`)  
**Policy Constraint Followed:** **Strictly read-only audit** — NO `git commit`, NO history rewrite (`git filter-repo` / `rebase`), NO `git push`, NO force-push performed.

---

## 1. Local Git Commit Authorship & Trailer Inventory

Inspected all **37 commits** in local Git history:

| Metric | Observed Count | Details |
| :--- | :---: | :--- |
| Total Commits on `master` | **37** | `100%` authored and committed by `Subodh Bansode <subodh171011@gmail.com>` |
| Commits with Claude Author or Committer | **0** | Zero commits have Claude/Anthropic in Git `Author` or `Committer` headers |
| Commits with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` | **10** | Trailer present inside commit message body of 10 historical commits |
| Commits mentioning `Claude` in subject only | **1** | `8e7c51aa4ce9347e23f6b35109c21153c4534426` (`EGM/Claude` phrase in subject; no trailer) |

### Exact 10 Commits Carrying `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`
1. `62cead9595a2146bd5a6ae6a513404b4ab04de52`
2. `4297c416687a72b4743fdccd22f9b0f92894c0ff`
3. `b9693714d3d617e0726a7164d9570c210b1313c6`
4. `18922011db09dd63143cf595efaf18a750933e95`
5. `f57faf2a0fc759a61f817c9d0eae782d56507735`
6. `38f334522c32863ebd9d80de66017aa9ca478340`
7. `2f3159a1abf60f97d4640385058585f0fa51f091`
8. `cd6a6761eace95bb5b6d8d373cbe0075b6ee3335`
9. `17f40a498bea2a4e776cf219288caa1631394e9d`
10. `a181693ca3c2c8dcb98e45c01eaac1d074f6ed04`

---

## 2. Live GitHub Remote Contributor Inspection

Inspected `https://api.github.com/repos/Subodh-17/THERMOSIM-AI/contributors?anon=1` and rendered web HTML (`/` and `/contributors_list`):

- **GitHub Contributors API:** Returned **only 1 contributor**: `Subodh-17` with **`contributions: 37`**.
- **Rendered GitHub UI HTML:** String scan for `Claude` on the repository homepage and `/contributors_list` returned **0 matches (`[]`)**.
- **Why?** GitHub's contributor attribution relies on `Author`/`Committer` email resolution (`noreply@anthropic.com` without a mapped active contributor account/author header does not show Claude in the repository Contributors sidebar for this repo; only inspecting individual commit messages reveals the `Co-Authored-By:` trailers on the 10 commits above).

---

## 3. Safest Recommendation (Awaiting Explicit User Approval)

- **Current Risk Assessment:** GitHub Contributors sidebar already shows **only `Subodh-17 (37 contributions)`**. However, the raw commit messages of those 10 commits still contain `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Recommended Safe Option (Non-Destructive First):** Do **not** rewrite public `master` history if avoiding force-push disruption on existing tags (`v1.0.0`, `v1.0.1`) and clones is preferred, **OR** if strict removal of `Co-Authored-By:` trailers from public commit messages is desired before final hackathon submission:
  1. First create a local backup tag/branch (`git branch backup/pre-trailer-clean master`).
  2. Use `git filter-repo --message-callback` (outside agent scope unless explicitly approved) solely on `Co-Authored-By:` lines while keeping all tree SHAs/diffs identical, then re-tag and force-push with explicit user confirmation.
- **Action Taken in TASK 022:** None — left Git history completely untouched per strict governance constraints.
