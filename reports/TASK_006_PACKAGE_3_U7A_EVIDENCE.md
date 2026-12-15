# TASK 006 — Package 3 Unit U7a Verification Evidence

- **Scope check (`git diff --stat` vs `cd6a676`):** `store.py` is standalone (`0` tracked files changed for U7a beyond prior U1–U6 edits; `protected_exit=0`).
- **Design invariants proven:**
  - `store.py` contains zero imports from `thermosim.physics`, `thermosim.pinn`, `thermosim.reference`, or `thermosim.parallel`.
  - Conditional terminal immutability (`WHERE status IN ('queued', 'running')`), bit-identical `put_result`/`load_result`, SHA-256 fail-closed corruption detection, Windows OS process-lock mutual exclusion and hard-kill recovery, 8-thread WAL concurrency, and two-tier eviction (`max_results` vs `max_history`) all verified under pytest (`51/51` backend tests passing).
