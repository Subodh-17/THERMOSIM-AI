# Organizer References Review — THERMOSIM AI

**Authority:** `WCE_Hackathon_2027_PS3.pdf`, Section 3.6 (*References & Resources*)  
**Verification Date:** 2026-12-14  
**Policy:** Every entry below distinguishes directly verified facts (HTTP checks, source code/page reads, search indexing) from limitations and engineering relevance. No citations or claims are invented.

---

## Summary Table

| # | Resource (PDF 3.6) | Direct HTTP Check | Relevance to THERMOSIM AI |
|---|---|---|---|
| 1 | ASME Research Paper (*Physics-Informed Neural Networks for Heat Transfer Problems*) | `403 Forbidden` (automated HTTP blocked by publisher; bibliographic metadata & abstract verified via indexing) | High — motivates thermal PINNs, boundary/convective problems, and real heat-transfer applications |
| 2 | DeepXDE Heat Equation Example | `200 OK` (`DeepXDE 1.15.1 documentation`) | High — canonical 1D transient heat equation benchmark ($\alpha=0.4$, $L=1$, sinusoidal IC, zero Dirichlet BCs, exact analytical solution) |
| 3 | DeepXDE Documentation | `200 OK` (`DeepXDE 0.1.dev50+g01a6e0879 documentation`) | Medium-High — documents standard PINN algorithms (RAR, gPINN, hard constraints, multi-scale Fourier features, parallel training) |
| 4 | PDEBench GitHub Repository | `200 OK` (`github.com/pdebench/PDEBench`) | Low-Medium — reference for SciML data formats (`HDF5`) and benchmark conventions; diffusion-reaction code includes non-thermal reaction terms |
| 5 | PDEBench Dataset (DaRUS) | `200 OK` (`darus.uni-stuttgart.de`) | Low — **not** a dedicated heat-transfer dataset; 2D `diff-react` solves FitzHugh-Nagumo coupled reaction-diffusion |

---

## Detailed Resource Evaluations

### 1. ASME Research Paper — *Physics-Informed Neural Networks for Heat Transfer Problems*
- **Exact Title:** *Physics-Informed Neural Networks for Heat Transfer Problems*
- **Authors:** S. Cai, Z. Wang, S. Wang, P. Perdikaris, and G. E. Karniadakis
- **Organization / Publication:** *Journal of Heat Transfer* (Transactions of the ASME), Vol. 143, Issue 6, Article `060801` (15 pages), June 2021; DOI `10.1115/1.4050542`
- **URL (from PDF):** `https://asmedigitalcollection.asme.org/heattransfer/article/143/6/060801/1104439/Physics-Informed-Neural-Networks-for-Heat-Transfer`
- **Accessibility:** Direct automated HTTP request returned `403 Forbidden` (publisher bot protection). Bibliographic details and published abstract/topic summary were verified via scholarly search indexing.
- **Mathematical & Computational Contribution:**
  - Demonstrates embedding heat-transfer governing equations (conduction/convection/Navier-Stokes + energy equation) into neural network loss functions via automatic differentiation, avoiding traditional mesh generation.
  - Covers convective heat transfer with unknown boundary conditions, two-phase Stefan phase-change problems, and practical thermal systems (e.g., power electronics cooling) bridging sparse measurements and physics.
- **Limitations & Relevance to THERMOSIM AI:**
  - Full paper PDF behind ASME paywall/403 gate; we must NOT cite unverified internal equations or hyperparameters from this paper.
  - Confirms our architectural focus on mesh-free autograd PDE residuals, convective (Robin) and flux (Neumann) thermal BCs, and engineering-relevant heat transfer setups.

### 2. DeepXDE Heat Equation Example
- **Exact Title:** *Heat equation — DeepXDE 1.15.1 documentation*
- **Author / Organization:** DeepXDE Project (Lu Lu et al.)
- **URL (from PDF):** `https://deepxde.readthedocs.io/en/stable/demos/pinn_forward/heat.html`
- **Accessibility:** `200 OK` (fully readable HTML documentation).
- **Mathematical & Computational Contribution:**
  - Solves the 1D transient heat equation on $x \in [0, 1], t \in [0, 1]$:
    $$\frac{\partial u}{\partial t} = \alpha \frac{\partial^2 u}{\partial x^2}, \qquad \alpha = 0.4, \; L = 1$$
    with homogeneous Dirichlet BCs $u(0, t) = u(1, t) = 0$ and sinusoidal IC $u(x, 0) = \sin(\frac{n\pi x}{L})$ ($n=1$).
  - Provides closed-form exact analytical reference:
    $$u(x, t) = \exp\!\left(-\frac{n^2 \pi^2 \alpha t}{L^2}\right) \sin\!\left(\frac{n \pi x}{L}\right)$$
  - Uses `GeometryXTime`, FNN `[2, 32, 32, 32, 1]` with `tanh` and `Glorot normal`, `num_domain=2500`, `num_boundary=100`, `num_initial=100`, Adam (`lr=1e-3`, 15,000 epochs, optional L-BFGS fine-tuning), and `l2 relative error` metric.
- **Limitations & Relevance to THERMOSIM AI:**
  - Uses dimensionless units without explicit $k, \rho, c_p$ separation, Neumann/Robin BCs, internal heat sources, or explicit energy-conservation diagnostics.
  - **Direct Use:** Ideal **Smoke / Parity Benchmark Case (`Case-0`)** to verify our custom PyTorch PINN engine against DeepXDE's exact mathematical problem setup before advancing to physical SI materials and mixed BCs.

### 3. DeepXDE Documentation
- **Exact Title:** *DeepXDE — DeepXDE 0.1.dev50+g01a6e0879 documentation*
- **Author / Organization:** DeepXDE Project
- **URL (from PDF):** `https://deepxde.readthedocs.io/en/latest/`
- **Accessibility:** `200 OK` (fully readable).
- **Mathematical & Computational Contribution:**
  - Documents PINN enhancements directly relevant to our risk register: residual-based adaptive sampling (RAR), gradient-enhanced PINNs (gPINN), hard-constrained PINNs (`hPINN`), multi-scale Fourier features, and parallel training demos.
- **Limitations & Relevance to THERMOSIM AI:**
  - As established in [TECHNOLOGY_ASSESSMENT.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/TECHNOLOGY_ASSESSMENT.md), `deepxde` is not installed locally and abstracts away fine-grained control over custom integral energy-conservation losses, TF32 behavior, and controlled sequential vs CPU-multiprocess vs CUDA GPU benchmarking. We use DeepXDE's documented techniques as design patterns in our transparent PyTorch engine.

### 4. PDEBench GitHub Repository
- **Exact Title:** *GitHub - pdebench/PDEBench: PDEBench: An Extensive Benchmark for Scientific Machine Learning*
- **Authors / Maintainers:** Makoto Takamoto, Timothy Praditia, Raphael Leiteritz, Dan MacKinlay, Francesco Alesiani, Dirk Pflüger, and Mathias Niepert (NEC Laboratories Europe / University of Stuttgart / CSIRO Data61)
- **URL (from PDF):** `https://github.com/pdebench/PDEBench`
- **Accessibility:** `200 OK` (repository, README, and `pdebench/data_gen/src/sim_diff_react.py` directly inspected).
- **Mathematical & Computational Contribution:**
  - Provides reference SciPy/JAX/PyTorch data-generation pipelines, HDF5 storage layouts, and neural operator/PINN baseline tooling.
  - Direct source inspection of `pdebench/data_gen/src/sim_diff_react.py` confirms the 2D diffusion-reaction generator solves the **coupled nonlinear FitzHugh-Nagumo system**:
    $$\frac{\partial u}{\partial t} = D_u \nabla^2 u + (u - u^3 - k - v), \qquad \frac{\partial v}{\partial t} = D_v \nabla^2 v + (u - v)$$
    with default $D_u = 10^{-3}, D_v = 5\times 10^{-3}, k = 5\times 10^{-3}$, zero-flux Neumann boundaries, and standard-normal random initial fields.
- **Limitations & Relevance to THERMOSIM AI:**
  - **Critical Compatibility Warning:** Because PDEBench's `diff-react` solves a coupled nonlinear FitzHugh-Nagumo chemical/biological pattern-formation PDE (not Fourier heat conduction $\rho c_p \partial_t T = \nabla\cdot(k\nabla T) + q'''$) and lacks thermal material properties ($k, \rho, c_p$) or thermal BCs, **PDEBench will NOT be used as a primary heat-transfer training or validation dataset**. Our reference data will come from exact analytical heat-conduction solutions and verified NumPy/SciPy FDM solvers per PDF Section 3.5 (*Generated reference data* / *Team-defined simulation*).

### 5. PDEBench Dataset (DaRUS)
- **Exact Title:** *PDEBench Datasets - SciML PDE Benchmark*
- **Authors:** Makoto Takamoto, Timothy Praditia, Raphael Leiteritz, Dan MacKinlay, Francesco Alesiani, Dirk Pflüger, Mathias Niepert
- **URL (from PDF):** `https://darus.uni-stuttgart.de/dataset.xhtml?persistentId=doi:10.18419/DARUS-2986`
- **Accessibility:** `200 OK` (DaRUS dataset landing page accessible).
- **Contribution & Limitations:**
  - Hosts pre-generated HDF5 PDE trajectories (`doi:10.18419/darus-2986`) including the 1D/2D diffusion-reaction datasets referenced in PDF Section 3.5.
  - Same mathematical incompatibility applies: useful only if we ever benchmark general PDE generalization separately, never disguised as pure Fourier heat conduction.
