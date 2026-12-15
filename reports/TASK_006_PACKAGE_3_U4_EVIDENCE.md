# TASK 006 — Package 3 Unit U4 Verification Evidence

- **Scope check (`git diff --stat` vs `cd6a676`):** Cumulative U2+U5+U4 diff touches strictly `src/thermosim/backend/{api.py,app.py,core.py,schemas.py,services.py}` (`protected_exit=0`).
- **D-04 closed:** Concurrent compare calls are capped by `BoundedSemaphore(max_concurrent_compares=2)` returning `429 too_many_compares` on overflow, accurately tracked in `/api/health` (`compares_in_flight`), always released on exceptions, and verified against both canonical 5-case parity and real Playwright cross-run compare flows (`test_package2s_frontend.py`).
