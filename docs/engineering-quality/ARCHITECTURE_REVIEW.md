# THERMOSIM AI: architecture review

Science core (physics, reference solver, networks), a local FastAPI app, a cloud API with a job queue, a GPU worker and a React front end.

**Good:** equations, boundary conditions and scaling are in one place, used by both solver and networks. The cloud API needs no PyTorch.

**Weak:** two queue implementations, one 2,485-line service file and a 1,358-line App.tsx. The first script the browser loads is 107 kB, but the chart library adds 1.47 MB (compressed) when a chart opens.

## Findings

### T7. The cloud part is larger than the need (Medium, open)

- **Files:** src/thermosim/backend/hybrid_repo.py (2,028 lines), services.py (2,485)
- **Cause:** The job queue exists twice: for SQLite and for PostgreSQL.
- **Status:** Can shrink once the new CI job has proved the PostgreSQL version.

## Evidence and limits

Work of 26 December 2026, on the branch `fix/engineering-excellence`, starting from commit `c0e28b0` and checked at `abf3b99`. Nothing was deployed.
