# Final Quality Scorecard — Claude vs Antigravity Independent Verification

**Overall Quality:** **75.0 / 100** *(Claude self-score: 73.5 → 77.0; delta: −2.0)*  
**AI-Slop Score:** **38.0 / 100** *(lower is better; Claude self-score: 38.5 → 35.0; delta: +3.0)*

Scores are assigned independently from executed tests, live probes, code inspection, and reproduced numerical checks — not copied from Claude's reports.

---

## 8-Dimension Rubric Comparison

| Dimension | Max | Claude Before (`c0e28b0`) | Claude After (`abf3b99`*) | Antigravity Independent (`9a0deb7` + fixes) | Rationale for Delta |
|---|---:|---:|---:|---:|---|
| Functional correctness | 20 | 14.5 | 15.5 | **16.0** | All 5 PINN checkpoints pass unrelaxed gates (`test_pinn` `25/25`), `Case-2B` core thesis confirmed independently, `dimension=3` returns HTTP 422, and `t=0` IC disclosure fixed. Capped by fixed-problem checkpoints, `Case-1C` reference-only, `PARTIAL` XPINN, and no physical experiment data. |
| Security and privacy | 15 | 13.0 | 13.0 | **13.0** | Strict live Vercel CSP verified, torch-free Cloud API verified, presigned PUT only, zero real secrets, owner/replay guards tested, lockfile passes `3/3`. Not pen-tested; inherited Pillow 13.0.0 advisory note. |
| Reliability and fault tolerance | 15 | 12.0 | 12.0 | **10.5** | Strong code-level recovery, atomic PG/SQLite leasing, and verified `9a0deb7` by-value weight transfer. **−1.5 vs Claude:** live Render Cloud API currently returns **HTTP 502 (`x-render-routing: no-deploy`)**, not a working API; plus laptop-bound GPU worker. |
| Architecture and maintainability | 15 | 10.0 | 10.0 | **9.5** | Clean physics/reference/pinn/torch-free boundary, but monolithic `services.py` (`2,483` lines), `hybrid_repo.py` (`2,027` lines), `App.tsx` (`1,358` lines), dual SQLite/PG queue, and cross-worktree `node_modules` junction. |
| Test quality and verification | 15 | 11.5 | 13.0 | **13.5** | Torch-free CI (`73/78`, real local PG `2/2`), `test_dependencies_lock` **3/3 PASS**, `test_pinn` `25/25`, `test_parallel` `19/19`, frontend `109/109` + `tsc` + build, plus restored 4 portable tests in `ci.yml`. GitHub Actions run still unverified remotely. |
| Performance and resources | 10 | 7.5 | 7.5 | **7.5** | RTX 5070 verified (`float64` parity `1.99e-13`), honest solver vs PINN timings (`solver_comparison.json`). `plotly` lazy chunk is `4.84 MB` (`1.47 MB` gzip); initial JS `365.5 kB` (`106.5 kB` gzip). |
| Simplicity (little AI slop) | 5 | 2.5 | 2.5 | **2.0** | `abf3b99` trimmed unused imports cleanly, but `reports/` contains **405 tracked files (316 `.md`, 438 on disk)** — far above Claude's cited `253`. |
| Documentation and operation | 5 | 2.5 | 3.5 | **3.0** | `PROJECT_ARCHITECTURE.md`, `GETTING_STARTED.md`, `README.md` origin/PASS cleanup, and `PS3_REQUIREMENTS_TRACEABILITY.md` are solid. **−0.5 vs Claude:** missing `LICENSE`, stale Claude final report (`abf3b99` vs `9a0deb7`), `reports/` miscount, `Case-2B` `t=0` omission, and outdated Render "up" claim. |
| **Total** | **100** | **73.5** | **77.0** | **75.0** | Allow ±4 points judgement margin. |

*\*Note: Claude's report explicitly says "checked at `abf3b99`", even though `fix/engineering-excellence` HEAD is `9a0deb7`.*

---

## AI-Slop Score Breakdown (0–100, lower is better)

| Category | Max | Claude Before | Claude After | Antigravity Independent | Key Driver |
|---|---:|---:|---:|---:|---|
| Look and wording | 15 | 4.0 | 3.5 | **3.5** | Clean UI/README after TF32 jargon removal |
| Substance behind the claims | 25 | 5.0 | 4.5 | **5.5** | Stale report SHA, `Case-2B` `t=0` omission, live Render 502 vs "works" claim |
| Code | 20 | 9.0 | 8.5 | **8.5** | Dual SQLite/PG queue, 2,483/2,027/1,358-line files |
| Documents | 15 | 11.0 | 9.5 | **11.5** | `405` tracked / `316` `.md` / `438` on-disk files in `reports/` (vs cited `253`) |
| Usefulness | 15 | 7.0 | 7.0 | **7.0** | Cloud multi-user/worker complexity exceeds single-laptop hackathon need |
| Engineering habits | 10 | 2.5 | 2.0 | **2.0** | Clean git hygiene, passing lockfile, honest `PARTIAL` tags |
| **Total AI Slop** | **100** | **38.5** | **35.0** | **38.0** | |

---

## Final Verdict

**Strong engineering and scientific core (`75.0 / 100`), honest and well-tested — held back primarily by the live Render 502 (`no-deploy`) outage, bloated cloud/report surface area, missing `LICENSE`, and minor reporting drift.** All verified scientific, security, parallel-IPC, and frontend gates pass.
