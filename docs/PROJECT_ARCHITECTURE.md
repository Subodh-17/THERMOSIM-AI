# Project Architecture

THERMOSIM AI runs in two modes that share the same scientific core (`src/thermosim/physics`, `reference`, `pinn`, `parallel`).

## Local mode (default, single machine)

Everything runs on one computer with no accounts or cloud services.

```mermaid
flowchart LR
  B[Browser<br/>React + Plotly] -- "/api via Vite proxy" --> A[FastAPI backend<br/>127.0.0.1:8000]
  A --> S[(SQLite WAL<br/>runs/backend/index.db)]
  A --> R[".npz results<br/>runs/backend/"]
  A --> C[Canonical checkpoints<br/>experiments/pinn/outputs/Case-*]
  A --> P["PINN inference + reference solvers<br/>(CPU or CUDA)"]
```

- `THERMOSIM_DEPLOYMENT_MODE=local`. The backend binds to loopback only and has no user authentication, so it is meant for one user on their own machine.
- Runs execute in a thread pool inside the backend; GPU is used when PyTorch sees CUDA, otherwise CPU.

## Cloud (hybrid) mode

```mermaid
flowchart LR
  U[Browser<br/>Vercel static site] -- "HTTPS + Supabase JWT" --> API[Cloud API<br/>FastAPI on Render<br/>torch-free]
  U -- "OAuth PKCE" --> AUTH[Supabase Auth]
  API --> DB[(Supabase PostgreSQL<br/>jobs, workers, audit log)]
  ST -- "result file" --> API
  API -- "results" --> U
  W[Local GPU worker<br/>RTX 5070] -- "outbound HTTPS,<br/>Ed25519-signed poll" --> API
  W --> G[GPU computation<br/>PyTorch CUDA]
  W -- "presigned PUT (.npz)" --> ST[(Supabase Storage<br/>private bucket, S3 API)]
  W -- "complete job + SHA-256" --> API
```

Job flow:

1. The signed-in user submits a run; the API validates it, checks quota and inserts a queued job in PostgreSQL.
2. The worker polls (outbound only), claims the job with a lease (`FOR UPDATE ... SKIP LOCKED`) and sends heartbeats while it computes on the GPU.
3. The worker asks the API for a short-lived presigned upload URL, uploads the result `.npz` with its SHA-256, and reports completion.
4. The browser asks the API for the status and then for the result. The API reads the file from storage, checks it and returns the numbers; the browser never gets a storage link. Deletion removes the stored object before the database row and records an audit entry.

Security boundaries: the API never imports PyTorch; the worker never opens a listening port; every table has row-level security and the public Supabase roles have no access; the frontend sends a strict Content-Security-Policy.

## Directory map

| Path | Contents |
|---|---|
| `src/thermosim/physics/` | Governing equations, material and case definitions, energy audit |
| `src/thermosim/reference/` | Analytical solutions, Crank–Nicolson solver |
| `src/thermosim/pinn/` | PINN models, losses, training, evaluation, experimental XPINN/cPINN |
| `src/thermosim/parallel/` | Threaded, multiprocess, CUDA and DDP prediction/training, benchmarks |
| `src/thermosim/backend/` | FastAPI app (local and hybrid), storage, auth, artifacts |
| `src/thermosim/worker/` | Outbound-only GPU worker and Ed25519 signing |
| `frontend/` | React/Vite application |
| `infra/` | Dockerfile, Render blueprint, cloud requirements, SQL migrations, env examples, runbook |
| `experiments/pinn/` | Canonical checkpoints (`outputs/Case-*`), candidates, validation scripts |
| `experiments/benchmarks/` | Parallel benchmark suite and recorded results |
| `tests/` | pytest suites (unit, scientific, API, hybrid, Playwright) |
| `docs/`, `research/` | Specifications, plans, technology notes |
| `reports/` | Engineering, scientific and production verification reports |
