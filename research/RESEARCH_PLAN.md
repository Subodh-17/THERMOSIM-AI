# Research & Mathematical Investigation Plan — THERMOSIM AI

**Status:** Phase 1 Investigation Plan (Pre-Implementation)  
**Source of Truth:** the project specification PDF  
**Rule of Grounding:** Specification requirements are strictly separated from proposed engineering decisions. Only references explicitly provided in PDF Section 3.6 are cited below.

---

## 1. Grounded References (from PDF Section 3.6)

The following five resources are explicitly provided with the specification and will be reviewed directly in the next milestone:

1. **ASME Research Paper:** *Physics-Informed Neural Networks for Heat Transfer*, Journal of Heat Transfer, Vol. 143(6), `060801` — `https://asmedigitalcollection.asme.org/heattransfer/article/143/6/060801/1104439/Physics-Informed-Neural-Networks-for-Heat-Transfer`
2. **DeepXDE Heat Equation Example:** `https://deepxde.readthedocs.io/en/stable/demos/pinn_forward/heat.html`
3. **DeepXDE Documentation:** `https://deepxde.readthedocs.io/en/latest/`
4. **PDEBench GitHub Repository:** `https://github.com/pdebench/PDEBench`
5. **PDEBench Dataset (DaRUS):** `https://darus.uni-stuttgart.de/dataset.xhtml?persistentId=doi:10.18419/DARUS-2986`

> **Note:** Detailed findings from reading the ASME paper and DeepXDE heat-equation demo are deferred to the next research execution milestone; no unverified equations, hyperparameters, or conclusions are attributed to those sources prior to direct inspection.

---

## 2. Fifteen-Topic Mathematical & Scientific Research Plan

### Topic 1: Heat Conduction Equations
- **Specification Requirement:** Include the heat conduction equations in the PINN model to estimate temperature variations over space and time (Sections 3.1, 3.3).
- **Proposed Engineering Decision:** Formulate both:
  1. Constant-property transient heat conduction in 1D/2D:
     $$\rho c_p \frac{\partial T}{\partial t} = k \nabla^2 T + q'''(\mathbf{x}, t) \quad \Longleftrightarrow \quad \frac{\partial T}{\partial t} = \alpha \nabla^2 T + \frac{q'''(\mathbf{x}, t)}{\rho c_p}$$
  2. Spatially varying / temperature-dependent conductivity form (for heterogeneous or multi-material configs):
     $$\rho c_p \frac{\partial T}{\partial t} = \nabla \cdot (k(\mathbf{x}, T)\nabla T) + q'''(\mathbf{x}, t)$$
- **Investigation Questions:** Non-dimensionalization scaling ($\tilde{x} = x/L$, $\tilde{t} = \alpha t / L^2$ Fourier number $\text{Fo}$, $\tilde{T} = (T - T_{\text{ref}})/\Delta T$) to keep PINN gradients $O(1)$ across materials spanning orders of magnitude in $\alpha$.

### Topic 2: Thermal Conductivity ($k$)
- **Specification Requirement:** Incorporate relevant material properties (Sections 3.1, 3.3, 3.5).
- **Proposed Engineering Decision:** Enforce SI units $\text{W}/(\text{m}\cdot\text{K})$ with strict positivity $k > 0$. Model piecewise-constant $k$ for multi-material interfaces (and investigate smooth tanh/sigmoid transitions vs domain decomposition for discontinuous $k$ across interfaces).
- **Investigation Questions:** Sensitivity of autograd second derivatives when $k(x)$ is discontinuous vs using subdomain flux continuity $-k_1 \nabla T_1 \cdot \mathbf{n} = -k_2 \nabla T_2 \cdot \mathbf{n}$.

### Topic 3: Density ($\rho$) and Specific Heat Capacity ($c_p$)
- **Specification Requirement:** Incorporate relevant material properties and energy conservation (Sections 3.1, 3.3, 3.5).
- **Proposed Engineering Decision:** Store $\rho$ ($\text{kg}/\text{m}^3$, $\rho > 0$) and $c_p$ ($\text{J}/(\text{kg}\cdot\text{K})$, $c_p > 0$) independently rather than collapsing everything solely into $\alpha$, because volumetric heat capacity $\rho c_p$ is physically required for heat-flux boundary conditions (Neumann/Robin), heat source scaling ($q'''/(\rho c_p)$), and integral thermal energy $U(t) = \int_\Omega \rho c_p T\,dV$.
- **Investigation Questions:** Define benchmark material presets (e.g., Copper, Aluminum, Structural Steel, Silicon/Insulator) with verified handbook SI values and explicit citation of property source in `case_manifest.json`.

### Topic 4: Thermal Diffusivity ($\alpha$)
- **Specification Requirement:** Identify material properties or thermal diffusivity in dataset/problem metadata (Section 3.5).
- **Proposed Engineering Decision:** Compute $\alpha = \frac{k}{\rho c_p}$ ($\text{m}^2/\text{s}$) dynamically from $(k, \rho, c_p)$ when full material properties are supplied, or allow direct $\alpha$ specification solely for dimensionless canonical benchmarks (e.g., DeepXDE heat equation demo).
- **Investigation Questions:** Determine characteristic diffusion time scale $\tau_d = L^2 / \alpha$ per configuration so simulation time horizons $t_{\max}$ capture meaningful transient propagation ($\text{Fo} \in [0.05, 1.0]$) rather than trivial steady state or near-zero diffusion.

### Topic 5: Initial Conditions (IC)
- **Specification Requirement:** Incorporate initial conditions in training and identify initial temperature in data metadata (Sections 3.3 GOOD-TO-HAVE interactive inputs, 3.5).
- **Proposed Engineering Decision:** Support $T(\mathbf{x}, 0) = T_0(\mathbf{x})$ for uniform, sinusoidal, Gaussian pulse, and step/localized hotspot distributions. Investigate soft IC loss vs hard-constraint ansatz $T_\theta(\mathbf{x}, t) = T_0(\mathbf{x}) + t \cdot \hat{N}_\theta(\mathbf{x}, t)$ (or exponential decay blending) for exact $t=0$ satisfaction.
- **Investigation Questions:** Compare accuracy and gradient stability of hard-constrained IC vs soft IC loss on discontinuous (step) initial temperatures.

### Topic 6: Dirichlet Boundary Conditions
- **Specification Requirement:** Incorporate thermal boundary conditions (Sections 3.1, 3.3).
- **Proposed Engineering Decision:** Enforce prescribed boundary temperature $T(\mathbf{x}, t) = T_b(\mathbf{x}, t)$ on $\Gamma_D$ (constant or time-varying). Evaluate soft penalty vs distance-function hard enforcement on simple rectangular geometries.
- **Investigation Questions:** Corner incompatibility where initial condition $T_0(\mathbf{x}_b) \ne T_b(\mathbf{x}_b, 0)$ causes singular gradients at $t \to 0$; test smooth temporal ramp or collocation weighting near corners.

### Topic 7: Neumann Boundary Conditions
- **Specification Requirement:** Incorporate thermal boundary conditions (Sections 3.1, 3.3).
- **Proposed Engineering Decision:** Enforce prescribed heat flux $-k \nabla T \cdot \mathbf{n} = q''(\mathbf{x}, t)$ on $\Gamma_N$, covering insulated/adiabatic boundaries ($q'' = 0 \implies \frac{\partial T}{\partial n} = 0$) and constant/localized heating ($q'' \ne 0$).
- **Investigation Questions:** Sign convention verification (outward unit normal $\mathbf{n}$: positive $q''$ in $-k \nabla T \cdot \mathbf{n} = q''$ represents heat leaving the domain, or $-k \nabla T \cdot \mathbf{n} = -q''_{\text{in}}$ for heat entering — must be documented unambiguously in both code and UI).

### Topic 8: Robin (Convective) Boundary Conditions
- **Specification Requirement:** Incorporate thermal boundary conditions (Sections 3.1, 3.3).
- **Proposed Engineering Decision:** Enforce convective cooling/heating $-k \nabla T \cdot \mathbf{n} = h (T(\mathbf{x}, t) - T_\infty)$ on $\Gamma_R$ with $h \ge 0$ ($\text{W}/(\text{m}^2\cdot\text{K})$) and ambient $T_\infty$.
- **Investigation Questions:** Biot number $\text{Bi} = hL/k$ regime testing (low $\text{Bi} < 0.1$ lumped-like vs high $\text{Bi} > 10$ steep boundary layer) and loss-weighting balance between Robin derivative terms and interior PDE residuals.

### Topic 9: Energy Conservation
- **Specification Requirement:** **MUST-HAVE** — Incorporate energy conservation principles (Sections 3.1, 3.3).
- **Proposed Engineering Decision:** Implement a two-level conservation strategy:
  1. **Local conservation:** PDE in conservative divergence form $\rho c_p \partial_t T - \nabla \cdot (k \nabla T) - q''' = 0$.
  2. **Global / Control-volume integral conservation:** Track and optionally penalize
     $$\mathcal{R}_{\text{cons}}(t) = \frac{d}{dt}\int_\Omega \rho c_p T(\mathbf{x}, t)\,dV + \int_{\partial\Omega} (-k \nabla T \cdot \mathbf{n})\,dS - \int_\Omega q'''(\mathbf{x}, t)\,dV$$
     and cumulative energy change $\Delta U(t) - \int_0^t \left(Q_{\text{in}}(\tau) - Q_{\text{out}}(\tau) + Q_{\text{gen}}(\tau)\right) d\tau$.
- **Investigation Questions:** Benchmark whether adding $\mathcal{L}_{\text{cons}}$ during training improves long-horizon accuracy and physically constrains insulated/flux-driven problems, while always computing energy imbalance as a mandatory validation metric.

### Topic 10: PINN Architecture
- **Specification Requirement:** Develop a PINN neural network model (Sections 3.1, 3.3); optional distributed/domain-decomposed PINN (Section 3.3 GOOD-TO-HAVE).
- **Proposed Engineering Decision:** Investigate:
  - Baseline MLP with $\tanh$ / SiLU activations and Xavier/Glorot initialization.
  - Modified MLP (Wang et al. style dual-projection / skip gates — to be evaluated purely via controlled ablation) and Random Fourier Feature (RFF) embeddings for high-frequency/steep-gradient thermal transients.
  - Parametric PINN conditioning (inputs $(\mathbf{x}, t, \mathbf{p})$ where $\mathbf{p}$ encodes normalized $\alpha$, $T_0$, or BC parameter) vs per-case fast CUDA training, to support interactive UI parameter changes without slow delays.
  - Optional XPINN/cPINN subdomain decomposition for GOOD-TO-HAVE distributed PINN architecture.
- **Investigation Questions:** Measure accuracy vs wall-clock trade-off between parametric PINN inference and fast per-case CUDA retraining on RTX 5070 Laptop GPU.

### Topic 11: PDE Residual Formulation
- **Specification Requirement:** Incorporate heat conduction equations in the PINN (Sections 3.1, 3.3).
- **Proposed Engineering Decision:** Formulate residuals in non-dimensionalized coordinates $(\tilde{\mathbf{x}}, \tilde{t}, \tilde{T})$ using `torch.autograd.grad(..., create_graph=True)` for exact first-order time and second-order spatial derivatives. Avoid finite-difference approximations of PDE residuals during training unless benchmarking against autograd.
- **Investigation Questions:** Evaluate `float32` vs `float64` (and TF32 behavior on NVIDIA Blackwell / RTX 5070) for second-order spatial derivatives $\frac{\partial^2 T}{\partial x^2}$; verify that TF32 does not degrade PDE residual convergence.

### Topic 12: Initial and Boundary-Condition Loss
- **Specification Requirement:** Incorporate thermal boundary conditions and initial conditions (Sections 3.1, 3.3, 3.5).
- **Proposed Engineering Decision:** Construct composite loss:
  $$\mathcal{L}(\theta) = w_{\text{pde}}\mathcal{L}_{\text{pde}} + w_{\text{ic}}\mathcal{L}_{\text{ic}} + w_{\text{bc}}\mathcal{L}_{\text{bc}} + w_{\text{cons}}\mathcal{L}_{\text{cons}}$$
  with residual-based adaptive sampling (RAR) or Latin Hypercube / Sobol collocation sampling, and evaluate fixed weights vs dynamic gradient-norm balancing / NTK-inspired weighting.
- **Investigation Questions:** Quantify sensitivity of Robin/Neumann flux accuracy to $w_{\text{bc}}$ when fluxes are scaled by $k$.

### Topic 13: Training Stability
- **Specification Requirement:** Reliable convergence and maintained prediction accuracy across sequential and parallel runs (Sections 3.3, 3.4).
- **Proposed Engineering Decision:** Evaluate Adam warmup followed by L-BFGS fine-tuning (standard for smooth PINN PDEs), gradient clipping, learning-rate cosine/exponential decay, causal time-weighting (to prevent trivial $t > 0$ propagation collapse on transient diffusion), and deterministic seeding (`torch.manual_seed`, `numpy.random.Generator`).
- **Investigation Questions:** Check L-BFGS compatibility with GPU/parallel execution and measure convergence stability across multiple seeds.

### Topic 14: Reference Solutions
- **Specification Requirement:** Possible generated reference data (analytical or numerical solver), optional PDEBench if suitable, or team-defined simulation; consistent validation/comparison (Sections 3.3, 3.4, 3.5).
- **Proposed Engineering Decision:** Build an independent, verified **Reference Solver Suite**:
  1. **Exact Analytical Solutions:** 1D Dirichlet rod (Fourier series / separation of variables), 1D semi-infinite or Robin slab, 2D rectangular plate with sinusoidal IC/Dirichlet BCs.
  2. **Numerical FDM Reference Solver:** NumPy/SciPy 1D Crank-Nicolson and 2D ADI (Alternating Direction Implicit) / implicit sparse (`scipy.sparse`) solver supporting Dirichlet, Neumann, Robin, and internal heat sources.
  3. **PDEBench Evaluation:** Inspect PDEBench 1D/2D diffusion-reaction dataset structure (`PDEBench` GitHub & DaRUS DOI) to determine whether any pure diffusion ($R=0$) or matching subset is directly usable without misrepresenting reaction terms as pure conduction.
- **Investigation Questions:** Verify FDM numerical solver spatial $O(\Delta x^2)$ and temporal $O(\Delta t^2)$ convergence against exact analytical solutions before accepting it as ground truth.

### Topic 15: Parallel Computation
- **Specification Requirement:** **MUST-HAVE** — Parallel programming to accelerate temperature prediction across spatial/temporal points (multiprocessing, multithreading, GPU computing, etc.) and **Performance Benchmarking** comparing sequential vs parallel execution time, speedup, and resource utilization while maintaining accuracy (Sections 3.3, 3.4).
- **Proposed Engineering Decision:** Benchmark four distinct execution modes on the audited hardware (`i9-14900HX` 24C/32T + `RTX 5070 Laptop GPU` 8 GB):
  1. **Sequential CPU baseline:** Single-thread (`torch.set_num_threads(1)`) training and grid evaluation.
  2. **Multithreaded CPU:** Intra-op PyTorch thread parallelism across CPU cores (`torch.set_num_threads(N)`).
  3. **Multiprocess CPU (`multiprocessing` / `torch.multiprocessing`):** Parallel subdomain PINN training (domain decomposition) and/or parallel multi-case / batched spatial-temporal inference across worker processes.
  4. **CUDA GPU Parallelism:** Batched collocation training and vectorized spatiotemporal grid evaluation on RTX 5070 Laptop GPU (`cuda`), plus optional CUDA-stream concurrency for decomposed subdomains.
- **Investigation Questions:** Measure overhead of Windows `spawn` multiprocessing start method vs throughput gains on small vs large collocation grids ($N_c \in [10^3, 10^5]$) so benchmarks reflect real workloads honestly.

---

## 3. Research Milestone Exit Criteria

Before implementation of the production PINN or web app begins:
1. Directly inspect and summarize the ASME paper and DeepXDE heat equation example (from Section 3.6).
2. Finalize exact dimensionless PDE, IC, BC, and energy-conservation equations in `docs/validation/MATHEMATICAL_SPECIFICATION.md`.
3. Define exact error metrics ($L_2$ relative, RMSE, MAE, $L_\infty$, energy imbalance) and benchmark hardware protocols.
4. Submit the specification for independent EGM Goldfish review (`egm-review`).
