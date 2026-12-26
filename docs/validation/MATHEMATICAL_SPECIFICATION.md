# Mathematical Specification — THERMOSIM AI (Rev 2 — Post-Audit Remediation)

**Status:** Phase 2 Specification (Remediated after EGM Goldfish & Claude Pro Audits; Pending Final Owner Approval)  
**Authority:** original requirements document (kept locally, not distributed) (Sections 3.1, 3.3, 3.4, 3.5)  
**Traceability & Risks:** [PS3_REQUIREMENTS_TRACEABILITY.md](../requirements/PS3_REQUIREMENTS_TRACEABILITY.md), [MATHEMATICAL_RISK_REGISTER.md](../../research/MATHEMATICAL_RISK_REGISTER.md)

**Epistemic Labels:** **[Verified Fact]** | **[Research Finding]** | **[Engineering Proposal]** | **[Unresolved Decision]**

---

## 1. General Governing Equations & Physical Assumptions

### 1.1 General 3D Transient Heat Conduction Equation **[Verified Fact]**
From conservation of thermal energy in a stationary, incompressible solid continuum (zero bulk advection, no mechanical work, no phase change) and Fourier's law of heat conduction $\mathbf{q}'' = -k \nabla T$ (isotropic form):

$$\rho c_p \frac{\partial T}{\partial t} = \nabla \cdot (k \nabla T) + q'''(\mathbf{x}, t), \qquad \mathbf{x} \in \Omega \subset \mathbb{R}^d, \; t \in (0, t_{\max}]$$

where:
- $T(\mathbf{x}, t)$: Temperature field $[\text{K}]$ (all internal SI computations and energy calculations use Kelvin; temperature intervals $\Delta T$ have equal magnitude in $\text{K}$ and $^\circ\text{C}$).
- $\rho$: Mass density $[\text{kg}/\text{m}^3]$, $\rho > 0$.
- $c_p$: Specific heat capacity at constant pressure $[\text{J}/(\text{kg}\cdot\text{K})]$, $c_p > 0$.
- $k$: Isotropic thermal conductivity $[\text{W}/(\text{m}\cdot\text{K})]$, $k > 0$.
- $q'''(\mathbf{x}, t)$: Volumetric internal heat generation rate $[\text{W}/\text{m}^3]$ ($q''' > 0$ heat source, $q''' < 0$ heat sink).
- $\mathbf{q}''$: Heat flux vector $[\text{W}/\text{m}^2]$.

### 1.2 Baseline Homogeneous Constant-Property Equations **[Engineering Proposal]**
Under homogeneous, isotropic, temperature-independent properties ($k, \rho, c_p$ constant in space and time), thermal diffusivity is $\alpha = \frac{k}{\rho c_p} \; [\text{m}^2/\text{s}]$:

$$\frac{\partial T}{\partial t} = \alpha \nabla^2 T + \frac{q'''(\mathbf{x}, t)}{\rho c_p}$$

- **1D Transient Conduction ($d = 1$, $\Omega = (0, L)$):**
  $$\frac{\partial T}{\partial t} = \alpha \frac{\partial^2 T}{\partial x^2} + \frac{q'''(x, t)}{\rho c_p}$$
  *Assumption:* Lateral surfaces of the 1D rod are perfectly adiabatic (planar 1D conduction).
- **2D Transient Conduction ($d = 2$, $\Omega = (0, L_x) \times (0, L_y)$):**
  $$\frac{\partial T}{\partial t} = \alpha \left(\frac{\partial^2 T}{\partial x^2} + \frac{\partial^2 T}{\partial y^2}\right) + \frac{q'''(x, y, t)}{\rho c_p}$$
  *Assumption:* Top/bottom faces ($z$-normal) are perfectly adiabatic (planar 2D plate conduction).

### 1.3 Material Properties & Physical Bounds **[Engineering Proposal]**

| Parameter | Symbol | SI Unit | Strict Physical Domain |
|---|---|---|---|
| Thermal conductivity | $k$ | $\text{W}/(\text{m}\cdot\text{K})$ | $k > 0$ |
| Density | $\rho$ | $\text{kg}/\text{m}^3$ | $\rho > 0$ |
| Specific heat capacity | $c_p$ | $\text{J}/(\text{kg}\cdot\text{K})$ | $c_p > 0$ |
| Thermal diffusivity | $\alpha$ | $\text{m}^2/\text{s}$ | $\alpha = k / (\rho c_p) > 0$ |
| Convective coefficient | $h$ | $\text{W}/(\text{m}^2\cdot\text{K})$ | $h \ge 0$ |
| Ambient fluid temperature | $T_\infty$ | $\text{K}$ | $T_\infty > 0$ (physical SI cases) |

### 1.4 Explicit Modeling Assumptions & Implications **[Engineering Proposal]**
- **Homogeneity & Isotropy (Baseline Phase 3–4):** Single uniform scalar $k, \rho, c_p$ per domain. Multi-material discontinuous-$k$ interfaces are deferred to optional subdomain decomposition (`REQ-3.3-GH-01`).
- **Constant Properties:** $k, \rho, c_p$ independent of $T$. Linear PDE permits closed-form analytical benchmarks and exact sparse Crank-Nicolson solves; excludes strongly nonlinear high-$\Delta T$ regimes where $k(T)$ varies significantly.
- **No Phase Change / Radiation:** Solid phase only, no Stefan moving boundary, no $\sigma \varepsilon (T^4 - T_\infty^4)$ radiative loss.

---

## 2. Initial & Boundary Conditions (Canonical Sign Conventions) **[Engineering Proposal]**

Let the boundary $\partial\Omega$ be partitioned into open edge segments $\Gamma_D, \Gamma_N, \Gamma_R$ (in 2D, corner nodes shared by two edges follow strict precedence: **Dirichlet overrides Robin/Neumann**; if two Neumann/Robin edges meet at a corner, both edge flux relations hold simultaneously). Let $\mathbf{n}$ denote the **outward unit normal** vector (in 1D: $n_x = -1$ at $x=0$ and $n_x = +1$ at $x=L$).

1. **Initial Condition (IC):** $T(\mathbf{x}, 0) = T_0(\mathbf{x}), \; \mathbf{x} \in \overline{\Omega}$.
2. **Dirichlet BC (Prescribed Temperature on $\Gamma_D$):**
   $$T(\mathbf{x}, t) = T_b(\mathbf{x}, t)$$
3. **Neumann BC (Prescribed Inward Heat Flux $q''_{\text{in}}$ on $\Gamma_N$):**
   Since outward Fourier flux is $q''_{\text{out}} = \mathbf{q}'' \cdot \mathbf{n} = -k \nabla T \cdot \mathbf{n}$, prescribed inward heat flux $q''_{\text{in}} = -q''_{\text{out}}$ satisfies:
   $$k \nabla T(\mathbf{x}, t) \cdot \mathbf{n} = q''_{\text{in}}(\mathbf{x}, t)$$
   - Adiabatic / insulated boundary: $q''_{\text{in}} = 0 \implies \nabla T \cdot \mathbf{n} = 0$.
   - 1D check at $x = 0$ ($n_x = -1$): $-k \frac{\partial T}{\partial x}\big|_{x=0} = q''_{\text{in}}$ (heat entering from left gives $\partial_x T < 0$). At $x = L$ ($n_x = +1$): $k \frac{\partial T}{\partial x}\big|_{x=L} = q''_{\text{in}} = -q''_{\text{out}}$.
4. **Robin BC (Convective Exchange on $\Gamma_R$):**
   $$-k \nabla T(\mathbf{x}, t) \cdot \mathbf{n} = h \left(T(\mathbf{x}, t) - T_\infty(\mathbf{x}, t)\right)$$

---

## 3. Deterministic Non-Dimensionalization & Coordinate Normalization **[Engineering Proposal]**

Define deterministic problem reference scales for every simulation case:
- **Length scale:** $L_{\text{ref}} = L$ (1D) or $L_{\text{ref}} = \max(L_x, L_y)$ (2D).
- **Temperature scales (with positive floor to prevent zero division):**
  $$T_{\text{ref}} = \min\!\left(\min_{\overline{\Omega}} T_0, \; \min_{\Gamma_D} T_b, \; \min_{\Gamma_R} T_\infty\right), \qquad T_{\text{hi}} = \max\!\left(\max_{\overline{\Omega}} T_0, \; \max_{\Gamma_D} T_b, \; \max_{\Gamma_R} T_\infty\right)$$
  $$\Delta T_{\text{ref}} = \max\!\left(T_{\text{hi}} - T_{\text{ref}}, \; \frac{|q'''_{\max}| L_{\text{ref}}^2}{k}, \; \frac{|q''_{\text{in},\max}| L_{\text{ref}}}{k}, \; 1.0\,\text{K}\right)$$
  *(For dimensionless `Case-0`, $T_{\text{ref}} = 0$, $\Delta T_{\text{ref}} = 1$, $L_{\text{ref}} = 1$.)*
- **Normalized coordinates and dimensionless temperature $\theta$:**
  $$\tilde{x} = \frac{x}{L_{\text{ref}}} \in \left[0, \frac{L_x}{L_{\text{ref}}}\right], \quad \tilde{y} = \frac{y}{L_{\text{ref}}} \in \left[0, \frac{L_y}{L_{\text{ref}}}\right], \quad \tilde{t} = \frac{t}{t_{\max}} \in [0, 1], \quad \theta(\tilde{\mathbf{x}}, \tilde{t}) = \frac{T(\mathbf{x}, t) - T_{\text{ref}}}{\Delta T_{\text{ref}}}$$

Define the simulation **Fourier number** $\text{Fo}_{\max} = \frac{\alpha t_{\max}}{L_{\text{ref}}^2}$ and **Biot number** $\text{Bi} = \frac{h L_{\text{ref}}}{k}$. The **dimensionless PDE residual** $\mathcal{R}_{\text{pde}}$ is:

$$\mathcal{R}_{\text{pde}}(\tilde{\mathbf{x}}, \tilde{t}) := \frac{\partial \theta}{\partial \tilde{t}} - \text{Fo}_{\max} \nabla^2_{\tilde{\mathbf{x}}} \theta - \tilde{q}'''(\tilde{\mathbf{x}}, \tilde{t}) = 0, \qquad \tilde{q}''' = \frac{t_{\max}}{\rho c_p \Delta T_{\text{ref}}} q'''$$

*(Dimensional PDE residual when referenced explicitly is denoted $\mathcal{R}_{\text{pde,dim}} = \rho c_p \partial_t T - k\nabla^2 T - q'''$ in $\text{W}/\text{m}^3$.)*

Normalized boundary conditions:
- **Dirichlet:** $\theta(\tilde{\mathbf{x}}, \tilde{t}) = \theta_b(\tilde{\mathbf{x}}, \tilde{t}) := \frac{T_b(\mathbf{x}, t) - T_{\text{ref}}}{\Delta T_{\text{ref}}}$
- **Neumann:** $\nabla_{\tilde{\mathbf{x}}}\theta(\tilde{\mathbf{x}}, \tilde{t}) \cdot \mathbf{n} = \tilde{q}''_{\text{in}}(\tilde{\mathbf{x}}, \tilde{t}) := \frac{L_{\text{ref}}\, q''_{\text{in}}(\mathbf{x}, t)}{k\,\Delta T_{\text{ref}}}$
- **Robin:** $-\nabla_{\tilde{\mathbf{x}}}\theta(\tilde{\mathbf{x}}, \tilde{t}) \cdot \mathbf{n} = \text{Bi}\left(\theta(\tilde{\mathbf{x}}, \tilde{t}) - \theta_\infty(\tilde{\mathbf{x}}, \tilde{t})\right), \quad \theta_\infty := \frac{T_\infty - T_{\text{ref}}}{\Delta T_{\text{ref}}}$

*Numerical Conditioning Advisory:* If $\text{Fo}_{\max} < 10^{-3}$, thermal penetration depth $\delta / L_{\text{ref}} \sim \sqrt{\text{Fo}_{\max}}$ is very thin near boundaries; if $\text{Fo}_{\max} > 2.0$, transient modes decay early and most of $\tilde{t} \in [0, 1]$ sits near steady state. Benchmark presets target $\text{Fo}_{\max} \in [0.05, 1.0]$.

---

## 4. Starting Configuration Selection & Canonical Benchmark Suite **[Engineering Proposal]**

### 4.1 1D Rod vs 2D Plate Trade-Off
- **1D Transient Rod:** Lower dimensionality ($2\text{D}$ input $(\tilde{x}, \tilde{t})$), fast CPU/GPU training, closed-form analytical solutions across Dirichlet/Neumann/Robin BCs, ideal for verifying physics, sign conventions, and energy conservation first.
- **2D Transient Plate:** Higher dimensionality ($3\text{D}$ input $(\tilde{x}, \tilde{y}, \tilde{t})$), higher collocation workload ($2\times 10^4$–$6\times 10^4$ points) needed to demonstrate meaningful CUDA GPU speedup (`REQ-3.3-MH-06`, `REQ-3.4-MH-04`) and 2D/3D visual heat propagation (`REQ-3.3-GH-06`).
- **Decision:** Validate **1D first** (`Case-0`, `Case-1A`, `Case-1B`, `Case-1C`), then **2D** (`Case-2A`, `Case-2B`).

### 4.2 Exact Canonical Benchmark Cases (All Parameters Locked)

| Case ID | Dimension & Material | Geometry & Time | Initial & Boundary Conditions | Primary Purpose & Reference |
|---|---|---|---|---|
| **`Case-0`** | 1D Dimensionless (DeepXDE Parity) | $x \in [0, 1], t \in [0, 1]$, $\alpha = 0.4$ (dimless) | IC: $u(x,0) = \sin(\pi x)$; BCs: $u(0,t)=u(1,t)=0$ | Smoke/parity against DeepXDE `heat.html` exact solution |
| **`Case-1A`** | 1D Carbon Steel ($k=50\,\text{W}/(\text{m}\cdot\text{K})$, $\rho=7850\,\text{kg}/\text{m}^3$, $c_p=460\,\text{J}/(\text{kg}\cdot\text{K})$, $\alpha \approx 1.3847\times 10^{-5}\,\text{m}^2/\text{s}$) | $L = 0.2\,\text{m}$, $t_{\max} = 1000\,\text{s}$ ($\text{Fo}_{\max} \approx 0.3462$) | IC: $T(x,0) = 400\,\text{K}$; Left ($x=0$): Insulated $\partial_x T = 0$; Right ($x=L$): **Robin convection** $h = 500\,\text{W}/(\text{m}^2\cdot\text{K}), T_\infty = 300\,\text{K}$ ($\mathbf{Bi = 2.0}$) | **Primary 1D Physical & Robin BC Benchmark** — 100% Robin-driven cooling, zero corner $t^{-1/2}$ singularity, exact eigenvalue series |
| **`Case-1B`** | 1D Carbon Steel (same $k, \rho, c_p$ as `Case-1A`) | $L = 0.5\,\text{m}$, $t_{\max} = 2000\,\text{s}$ ($\text{Fo}_{\max} \approx 0.1108$) | IC: $T(x,0) = 350 + 50\cos(\pi x / L)\,\text{K}$; Left & Right: Insulated $\partial_x T = 0$ | **Strict Adiabatic Energy-Conservation Benchmark** ($\Delta U(t) \equiv 0$, smooth analytical) |
| **`Case-1C`** | 1D Copper ($k=401, \rho=8960, c_p=385$, $\alpha \approx 1.1625\times 10^{-4}\,\text{m}^2/\text{s}$) | $L = 0.5\,\text{m}$, $t_{\max} = 600\,\text{s}$ ($\text{Fo}_{\max} \approx 0.2790$) | IC: $T(x,0) = 300\,\text{K}$; Left: $T(0,t)=400\,\text{K}$; Right: $T(L,t)=300\,\text{K}$ | **Step-Dirichlet Benchmark** (evaluated for $t \ge t_{\min} = 0.5\,\text{s}$ in Fourier series & Rannacher FDM) |
| **`Case-2A`** | 2D Carbon Steel (same $k, \rho, c_p$) | $L_x = 0.4\,\text{m}, L_y = 0.3\,\text{m}$, $t_{\max} = 1000\,\text{s}$ ($\text{Fo}_{\max} \approx 0.0865$) | IC: $T(x,y,0) = 300 + 100\sin(\pi x/L_x)\sin(\pi y/L_y)\,\text{K}$; All 4 edges: Dirichlet $T = 300\,\text{K}$ | **Primary 2D Analytical Benchmark** (non-square plate, smooth boundary fluxes) |
| **`Case-2B`** | 2D Carbon Steel (same $k, \rho, c_p$) | $L_x = 0.4\,\text{m}, L_y = 0.3\,\text{m}$, $t_{\max} = 1000\,\text{s}$ | IC: $T(x,y,0) = 300 + 100\exp\!\left(-\frac{(x-0.2)^2+(y-0.15)^2}{0.005}\right)\,\text{K}$; Left ($x=0$): Dirichlet $350\,\text{K}$; Top/Bottom: Insulated Neumann; Right ($x=L_x$): Robin $h=250, T_\infty=300\,\text{K}$ ($\text{Bi}=2.0$ based on $L_{\text{ref}}=0.4\,\text{m}$) | **Mixed-BC 2D Parallel Benchmark Workload** (validated against verified 2D sparse Crank-Nicolson `splu`) |

*(Note: Notice why `Case-1A` uses $\text{Bi} = 2.0$ instead of Copper $\text{Bi} = 0.0623$: at $\text{Bi}=0.0623$, Robin cooling alters the temperature field by only $\sim 1\,\text{K}$, making Robin BC bugs undetectable under a $2\%$ $L_2$ threshold; at $\text{Bi}=2.0$, Robin cooling drives the entire thermal transient.)*

---

## 5. Energy Conservation Verification Specification **[Engineering Proposal]**

### 5.1 Differential Residual vs Integral First-Law Balance
Minimizing pointwise $\mathcal{R}_{\text{pde}}$ does not verify global energy conservation across finite grids or boundary fluxes. Conservation is audited **post-training / at validation checkpoints** (not inside the MVA backprop loss, preventing autograd quadrature overhead and Divergence-Theorem circularity).

### 5.2 Integral First-Law Energy Balance
With unit cross-section $A_c = 1\,\text{m}^2$ (1D, $|\Omega| = L A_c$) or unit thickness $H_z = 1\,\text{m}$ (2D, $|\Omega| = L_x L_y H_z$), and baseline $T_{\text{base}} := T_{\text{ref}}$:

$$U(t) = \int_\Omega \rho c_p \left(T(\mathbf{x}, t) - T_{\text{base}}\right)\,dV$$

$$\Delta U(t) = U(t) - U(0), \qquad Q_{\text{bdry,net}}(t) = \int_0^t \left(\int_{\partial\Omega} k \nabla T(\mathbf{x}, \tau) \cdot \mathbf{n}\,dS\right) d\tau, \qquad Q_{\text{gen}}(t) = \int_0^t \left(\int_\Omega q'''(\mathbf{x}, \tau)\,dV\right) d\tau$$

*(Boundary fluxes are evaluated using the PINN's `autograd` normal derivative $\nabla T_\theta \cdot \mathbf{n}$ on boundary quadrature nodes, AND additionally cross-checked against prescribed Neumann/Robin target fluxes $q''_{\text{in}}$ / $h(T_\infty - T_\theta)$ so boundary-condition errors cannot hide inside self-consistent PDE residuals!)*

### 5.3 Unified Conservation Metric & Quadrature Protocol
- **Spatial & Temporal Quadrature:** Composite **Simpson's 1/3 rule** on deterministic odd-count uniform validation grids:
  - 1D: $N_x = 201$, $N_t = 101$ (both odd).
  - 2D: $N_x = 101, N_y = 101, N_t = 101$ (all odd).
- **Normalized Cumulative Energy Imbalance $\varepsilon_E(t)$:**
  Let $E_{\text{active}}(t) = |\Delta U(t)| + |Q_{\text{bdry,net}}(t)| + |Q_{\text{gen}}(t)|$ and $E_{\text{scale}} = \rho c_p |\Omega| \Delta T_{\text{ref}}$.
  - **Active-flux cases (`Case-1A`, `Case-2A`, `Case-2B`, when $|Q_{\text{bdry,net}}(t)| + |Q_{\text{gen}}(t)| > 0.01\, E_{\text{scale}}$):**
    $$\varepsilon_E(t) = \frac{\left|\Delta U(t) - \left(Q_{\text{bdry,net}}(t) + Q_{\text{gen}}(t)\right)\right|}{\max\left(|\Delta U(t)|, \; |Q_{\text{bdry,net}}(t)| + |Q_{\text{gen}}(t)|\right)}$$
  - **Adiabatic / near-zero-flux cases (`Case-1B`, or early $t$ before $0.01\,E_{\text{scale}}$ threshold):**
    $$\varepsilon_E(t) = \frac{\left|\Delta U(t) - \left(Q_{\text{bdry,net}}(t) + Q_{\text{gen}}(t)\right)\right|}{E_{\text{scale}}}$$
- **Quadrature Sanity Check (Non-Vacuous):** Run smooth exact analytical / MMS solutions with non-zero fluxes (`Case-2A` 2D Dirichlet and smooth 1D mixed-BC + $q'''$ `MMS-1D` on $N_x=201, N_t=101$) through the Simpson quadrature audit and assert $\max_t \varepsilon_E(t) < 10^{-4}$ before evaluating any PINN.
- **Step-BC & Flux-Jump Window Note:** Step-Dirichlet boundaries (`Case-1C`, `Case-2B` left edge) have a $t^{-1/2}$ singular flux at $t=0$, and `Case-1A` ($T_0 = 400\,\text{K}$ vs Robin $T_\infty = 300\,\text{K}$) has a $\sqrt{t}$ initial boundary-layer transient ($O(\Delta t^{1.5})$ under uniform Simpson). Therefore:
  - `Case-1A` exact quadrature convergence is verified with fine temporal resolution ($N_t = 1001$, $\varepsilon_E(t_{\max}) < 10^{-4}$), and FDM/PINN audits on `Case-1A` evaluate boundary fluxes via physical Robin/autograd fluxes ($1.0\%$ tolerance).
  - Step-Dirichlet integral energy audits exclude the $t=0$ singular startup (`Case-1C` for $t \ge 1.0\,\text{s}$; `Case-2B` for $t \ge 20\,\text{s}$), and full-interval behavior is reported transparently alongside the post-step window.
- **Target Tolerances:** $\max_t \varepsilon_E(t) \le 0.5\%$ (`Case-1B`, plus non-symmetric multi-mode adiabatic check), $\le 1.0\%$ (`Case-1A`, `Case-2A`), $\le 1.5\%$ (`Case-2B` post-step $t \ge 20\,\text{s}$).
- **Converged Gate Evaluation (amended by ADR-020, Task 004F.5 audit F-01/F-03):** Tolerances above are unchanged; *where* they are evaluated changes.
  - PINN $\max_t \varepsilon_E$ (post-step window for step-Dirichlet cases, full interval otherwise) is computed at $N_t = 201$ and $N_t = 401$ on the same $N_x$ / $N_y$. The $N_t = 401$ value is the gated value, and it counts only if the two agree within $\max(10\%\text{ relative}, 0.1\text{ pp})$. Coarse-grid ($N_t = 101$) values are reported, not gated. `Case-1A` uses $N_t = 401$ and $N_t = 801$ with the same tolerance (ADR-038): its $\sqrt{t}$ start leaves even the exact solution $0.128$ pp apart between $201$ and $401$.
  - The full-interval $\max_t \varepsilon_E$ for step-Dirichlet data is **informational only**: with uniform Simpson in time the relative error of $\int_0^t t^{-1/2}$ at node $m$ is independent of $\Delta t$, and the maximum sits on the first node where the $0.01\,E_{\text{scale}}$ switch activates, so it does not converge under refinement.
  - Two quadrature-robust diagnostics are reported alongside: $\max_t |\Delta U - Q| / E_{\text{scale}}$ (fixed denominator), and $\max |\Delta U_{\text{PINN}} - \Delta U_{\text{ref}}| / |\Delta U_{\text{ref}}|$ over nodes with $|\Delta U_{\text{ref}}| > 0.01\,E_{\text{scale}}$ (stored energy needs no singular flux quadrature).
