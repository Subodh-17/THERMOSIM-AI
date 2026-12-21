# Claude Contributor Attribution — Remediation Plan

**Status:** Option A APPROVED by the owner and APPLIED on 2026-12-21 (`31ba921` → `ad33889`). Results and the old→new SHA map: `CLAUDE_CONTRIBUTOR_ATTRIBUTION_VERIFICATION.md`. The GitHub sidebar had not yet dropped `claude` at the time of writing.
**Cause:** see `CLAUDE_CONTRIBUTOR_ATTRIBUTION_AUDIT.md` (17 co-author trailers after `v1.0.1`).

## Already done (no approval needed)

- Claude Code is instructed, in its persistent project memory, not to add `Co-Authored-By: Claude` or any Claude/Anthropic attribution to commits or pull requests in this repository. No new commit will add `claude` again.

## Option A — rewrite the 19 commit messages after `v1.0.1` (recommended if the sidebar must show only `Subodh-17`)

Exact change: delete the single line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (and the blank line before it) from the messages of the 17 trailer commits. Nothing else changes: same files (tree) in every commit, same author, committer, dates and order. Because each commit includes its parent's ID, all **19** commits from `0bf2354` to `31ba921` get new SHAs.

Steps:

1. Safety ref (local only, not pushed): `git branch backup/pre-attribution-rewrite-31ba921 31ba921`.
2. Rewrite only the range `0bf2354^..master` with a message filter that removes exactly that trailer line.
3. Check before pushing: for each of the 19 old/new pairs, the tree, author, committer and dates are identical; `v1.0.0` and `v1.0.1` are unchanged; there are 0 trailers left; the final tree equals the tree of `31ba921`.
4. Push with a lease so it can only replace the expected commit: `git push --force-with-lease=master:31ba921 origin master`. Tags and releases are not touched.
5. Commit an old→new SHA map in `CLAUDE_CONTRIBUTOR_ATTRIBUTION_VERIFICATION.md` (a normal commit, no trailer).

Consequences the owner should accept:

- **Force-push of `master`.** Anyone with a clone must reset to the new `master` (no forks or PRs exist).
- **SHA references in documents go stale.** The 19 old SHAs are cited 251 times in tracked reports (for example `ae69c44`, `f6bda94`, `0bf2354`). File contents are kept byte-identical, so those citations keep the old SHAs; the committed SHA map is the way to translate them. Render and Vercel deploy records also keep the old SHAs.
- **Auto-deploy.** Render and Vercel will redeploy the new `master`. The code is identical (same tree), at $0.
- **The sidebar may not clear by itself.** In TASK 024 the sidebar kept showing `claude` after a correct rewrite, because GitHub kept the orphaned commits. If it still shows 2 after a few days, the owner would need to send GitHub Support a request to garbage-collect the old commits (the TASK 025A text can be reused). That needs the owner's own GitHub login. Success is only claimed once the sidebar shows 1.
- **The AI-assistance record is removed** from those 17 commit messages.

## Option B — do not rewrite history

Leave the 17 commits as they are; no new trailers are added. No force-push and no SHA changes. The sidebar keeps showing `claude` permanently, which accurately reflects AI-assisted commits.

## Not proposed

- Recreating the repository again: forbidden by the brief.
- Changing tags `v1.0.0`/`v1.0.1` or their releases: already clean.
- Rewriting author or committer identities: already correct.
