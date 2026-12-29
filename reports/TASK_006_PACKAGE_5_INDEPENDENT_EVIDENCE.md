# TASK 006 Package 5 Independent Evidence Log (`G-11`)

**Date:** 2026-12-16  
**Baseline Commit:** `3ae3b705ceea77ca347b57d1e6ac79a323c91f40` (`master`)

---

## 1. Command & Verification Outputs (Observed Directly After Final Edit)

### A. Full Sequential Pytest Regression Suite
```text
.venv\Scripts\python.exe -m pytest -v --durations=15
-> 163 passed in 488.42s (0:08:08)
```
Includes:
- `tests/test_backend/test_history_api.py`: `4/4 PASSED`
- `tests/test_package5_history_e2e.py::test_package5_persistent_history_browser_reload_and_backend_restart`: `PASSED` (`34.33 s`)
- `tests/test_package2r_frontend.py`, `tests/test_package3_frontend_polling.py`, `tests/test_package4_frontend_qa.py`, `tests/test_frontend_e2e.py`: all `PASSED`
- All scientific PINN, Crank-Nicolson, analytical, parallel CPU/GPU, and backend reliability tests: all `PASSED`, `0` skipped.

### B. Frontend Typecheck, Vitest & Vite Build
```text
npm --prefix frontend run typecheck   -> exit 0 (0 errors)
npm --prefix frontend test        -> Test Files 6 passed (6), Tests 30 passed (30) in 2.99s
npm --prefix frontend run build       -> exit 0 (dist/assets/index-LnRm-JrY.js 325.66 kB / 94.48 kB gzip)
```

### C. Measured History Query Latency & Payload Size (`GET /api/simulations?limit=25&offset=0`)
```text
HIST_PERF items=25 payload_bytes=15774 latency_ms=9.353
```

### D. Playwright E2E Real-Browser Artifact Manifest
File: `test-artifacts/package5_history/20261216T052451Z-000003cf78e4c398/manifest.json`
```json
{
  "axe": {
    "overview_hydrated_history": {
      "violation_count": 0,
      "blocking_count": 0
    }
  },
  "build": {
    "returncode": 0,
    "leaked_pids": [],
    "elapsed_s": 17.92
  },
  "persisted_sim_id": "1d14f149bf1642bf",
  "outcome": "passed"
}
```

### E. Protected File & Workspace Boundary Verification
```text
PDF_SHA256: 7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF
RUNS_EXISTS: False
```
`git status --short` confirms zero changes in `src/thermosim/{physics,pinn,reference,parallel}/`, `experiments/`, or the project specification PDF, and zero modifications implementing `G-17` or `D-10`.
