# Technology Stack

Every technology below was confirmed in this repository's manifests (`frontend/package.json`, `pyproject.toml`, `requirements.lock.txt`, `infra/requirements-cloud.txt`, `infra/render.yaml`, `.github/workflows/ci.yml`) or in its source code. Versions are the pinned or declared ones. Labels: **core** (always used), **cloud** (hybrid deployment only), **optional**, **experimental**, **dev tool**.

## Frontend (`frontend/`)

| Technology | Version | Role | Label |
|---|---|---|---|
| React | ^19.1 | UI components and state | core |
| TypeScript | ^5.8 | Typed source; `tsc --noEmit` gate before every build | core |
| Vite | ^6.3 | Dev server with `/api` proxy, production bundler | core |
| Tailwind CSS | ^4.1 (`@tailwindcss/vite`) | Styling and design tokens | core |
| Plotly.js (`plotly.js-dist-min`) | ^3.0 | Lazy-loaded heatmaps, 3D surfaces, 1D and comparison plots | core |
| lucide-react | ^0.511 | Icons | core |
| Web Crypto API (`crypto.subtle`) | browser | SHA-256 code challenge and random verifier for PKCE (`src/auth/pkceAuth.ts`) | cloud |
| OAuth 2.0 Authorization Code + PKCE (S256) | — | Sign-in against Supabase Auth; tokens kept in `sessionStorage` | cloud |
| Custom binary transport (`TSIM v1`) | — | Packed float arrays for result fields (`src/utils/`) | core |

Accessibility: semantic landmarks, labelled controls and keyboard navigation in the components; axe-core checks run in the Playwright suites (see Quality).

## Backend and API (`src/thermosim/backend/`)

| Technology | Version | Role | Label |
|---|---|---|---|
| Python | 3.11 (`>=3.11,<3.12`) | Runtime for API, worker and science | core |
| FastAPI / Starlette | 0.141.1 / 1.6.0 | REST API (`/api/health`, `/api/simulations/...`) | core |
| Pydantic | 2.13 | Request/response schemas, settings validation (`extra="forbid"`) | core |
| Uvicorn | 0.52 | ASGI server (local launcher and Render container) | core |
| SQLite, WAL mode | stdlib | Local job history and results index (`store.py`) | core (local mode) |
| PostgreSQL via psycopg 3 | 3.3.6 | Job queue (`FOR UPDATE ... SKIP LOCKED`), workers, audit log, quotas (`hybrid_repo.py`) | cloud |
| OIDC / JWT (PyJWT, cryptography) | 2.15.1 / 50.0.2 | RS256/ES256 token verification against the Supabase JWKS (`auth.py`) | cloud |
| AWS Signature Version 4 | in-house (`artifacts.py`) | Presigned PUT/GET and deletes on the S3-compatible store | cloud |
| httpx | 0.28 | Worker HTTP client, JWKS fetch, test clients | core |
| psutil | 7.2 | Process and socket checks (worker, tests) | core |

The cloud API image is built **without PyTorch** (`infra/requirements-cloud.txt`, enforced by CI). Environment variables named `THERMOSIM_R2_*` are historical names; production uses Supabase Storage's S3 endpoint, not Cloudflare R2.

## AI, machine learning and scientific computing (`physics/`, `reference/`, `pinn/`)

| Technology / method | Role | Label |
|---|---|---|
| PyTorch 2.14 (`+cu130` in the lock file) | Neural networks, automatic differentiation (`torch.autograd.grad`) for PDE residuals | core |
| Physics-Informed Neural Networks | Residual of ρ·cₚ·∂T/∂t = ∇·(k∇T) + q‴ plus boundary and initial losses, non-dimensionalised | core |
| `HeatPINN` | Canonical Case-0, 1B, 2A models | core |
| `StepLiftedHeatPINN` | Case-1A and Case-2B models with an analytical lift for the sudden cooling (1A) or boundary step (2B) | core |
| XPINN / cPINN domain decomposition (`pinn/domain_decomp.py`) | 1D two-subdomain prototype with interface losses; trained sequentially, not exposed in the UI or API | experimental |
| NumPy 2.4, SciPy 1.17 | Arrays, sparse linear algebra for the reference solver | core |
| Analytical heat-equation solutions | Exact references for verification (`reference/`) | core |
| Crank–Nicolson solver with Rannacher start-up | float64 numerical reference, damped start for discontinuous data | core |
| Composite Simpson integration | First-law energy audit of predicted fields (`physics/conservation.py`) | core |
| matplotlib | Comparison plots written by validation and benchmark scripts | dev tool |

## Parallel and GPU computing (`parallel/`)

| Approach | Role | Label |
|---|---|---|
| CPU sequential | Baseline for every benchmark | core |
| CPU multithreading (`ThreadPoolExecutor`) | Parallel batched inference | core |
| Spawn-based multiprocessing | Process-parallel inference and training workers | core |
| NVIDIA CUDA | Batched inference and training on the GPU; tested on an RTX 5070 Laptop GPU | optional (falls back to CPU) |
| PyTorch DistributedDataParallel, Gloo backend | **Sample-parallel** training: every process holds the full model and a share of the collocation points | core |

Sample-parallel DDP and spatial domain decomposition are different approaches. DDP splits the *training samples* and averages gradients; the model and the domain are not split. XPINN/cPINN splits the *spatial domain* into subdomains with their own networks. The XPINN/cPINN prototype here trains its subdomains in one process and does **not** provide parallel multi-GPU domain-decomposed training.

## Cloud and infrastructure (`infra/`)

| Service / component | Role | Label |
|---|---|---|
| Vercel | Static frontend hosting, strict CSP and security headers (`frontend/vercel.json`) | cloud |
| Render (free web service, Docker runtime) | Cloud API built from `infra/Dockerfile.api` (`infra/render.yaml`) | cloud |
| Supabase PostgreSQL | Jobs, workers, audit log; migrations `001`–`004`, row-level security, Data API locked down | cloud |
| Supabase Storage (S3 endpoint, private bucket) | Result artifacts via presigned URLs | cloud |
| Supabase Auth | OAuth sign-in and JWKS for token verification | cloud |
| Outbound-only GPU worker (`src/thermosim/worker/`) | Runs on a local Windows machine, polls the API over HTTPS, never listens on a port | cloud |
| Ed25519 request signing (cryptography) | Worker authentication with nonces and a ±30 s clock window | cloud |
| PostgreSQL-backed job coordination | Leases, heartbeats, retries and quota accounting | cloud |

All services run on free tiers ($0/month).

## Testing and quality

| Tool | Role |
|---|---|
| pytest 9 + Hypothesis 6 | Physics, solvers, PINNs, parallel backends, API, hybrid control plane, full-stack tests; markers `convergence`, `conservation`, `mms`, `hardware` |
| Playwright 1.63 (Python) | End-to-end browser tests (Edge on Windows, Chromium elsewhere) |
| axe-core 4 | Accessibility checks injected into Playwright pages |
| Vitest 5 + Testing Library + jsdom | Frontend unit and component tests |
| TypeScript compiler | `tsc --noEmit` type gate |
| Vite production build | Bundle check in CI |
| GitHub Actions | `cloud-api-torch-free` and `frontend-build-and-test` jobs on every push |
| Scientific verification | pytest suites compare the 5 canonical checkpoints with analytical and Crank–Nicolson references and audit energy conservation; `experiments/pinn/run_validation_suite.py --reeval-only` regenerates their metrics |

## Development environment

| Tool | Role | Label |
|---|---|---|
| Git and GitHub | Version control, CI, releases | core |
| Python virtual environment (`.venv`, Python 3.11) | Isolated dependencies from `requirements.lock.txt` | core |
| npm (Node.js 20+; CI uses 22) | Frontend dependencies and scripts | core |
| Windows 11 | Primary development and GPU-worker machine; the code also runs on Linux (CI) | dev tool |
| Docker | Only to build the cloud API image (Render builds it); not needed for local development | optional |
| WSL | Not used | — |
