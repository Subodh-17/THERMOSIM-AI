# TASK 027 — Independent Contributor Attribution Verification Report

Every Git, REST API, GraphQL, Insights, and live browser UI attribution surface on the newly recreated `Subodh-17/THERMOSIM-AI` repository (ID `1501123779`) was verified independently after cutover and indexing completion.

| Verification Surface | Observed Live Result | `claude` / `anthropic` Present? | Verdict |
| :--- | :--- | :---: | :---: |
| Fresh Clone Author & Committer Identities (`38/38` commits) | Exclusively `Subodh Bansode <subodh171011@gmail.com>` (`authors == committers == 1`) | **NO (`0`)** | **PASS** |
| Co-Author Trailers & Anthropic Email Scan (`git log --all`) | `0` `Co-Authored-By:` trailers, `0` `@anthropic.com` / `anthropic` matches | **NO (`0`)** | **PASS** |
| `GET /repos/Subodh-17/THERMOSIM-AI/contributors?anon=1` | `[("Subodh-17", 38)]` (`1` contributor) | **NO (`0`)** | **PASS** |
| `GET /repos/Subodh-17/THERMOSIM-AI/stats/contributors` | `[("Subodh-17", 38)]` | **NO (`0`)** | **PASS** |
| GraphQL `repository.mentionableUsers` | `[{"login": "Subodh-17", "name": "Subodh"}]` | **NO (`0`)** | **PASS** |
| Insights Contributors Graph (`/graphs/contributors`, [`github_graphs_contributors_after_cutover.png`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_027/github_graphs_contributors_after_cutover.png)) | Displays `#1 Subodh-17` (`38 commits`, `1,13,478 ++`, `12,819 --`) only | **NO (`0`)** | **PASS** |
| Homepage Contributors Sidebar & `/contributors_list` Fragment ([`github_homepage_after_cutover.png`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_027/github_homepage_after_cutover.png)) | Displays **`Contributors 1` -> `Subodh-17` (`Subodh`)** only (`HOME_CLAUDE_VISIBLE: 0`, `claude_in_fragment: false`) | **NO (`0`)** | **PASS** |
