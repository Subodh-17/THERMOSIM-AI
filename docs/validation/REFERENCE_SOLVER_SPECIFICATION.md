# Reference Solver & Validation Methodology Specification — THERMOSIM AI (Rev 2)

**Status:** Phase 2 Specification (Remediated after EGM & Claude Pro Audits)  
**Authority:** [WCE_Hackathon_2027_PS3.pdf](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) (Sections 3.3, 3.4, 3.5)

> **Scope Clarification [Verified Fact]:** Under PDF Sections 3.3–3.4, user-facing *Comparison plots* are **GOOD-TO-HAVE (Optional)**, whereas **MUST-HAVE** benchmarking requires proving accuracy parity across sequential/parallel runs and Section 3.5 requires consistent validation against analytical or numerical references. In our Minimum Viable Architecture (MVA), **closed-form analytical solutions** (`Case-0`, `Case-1A`, `Case-1B`, `Case-1C`, `Case-2A`) serve as zero-discretization-error primary validation, paired with verified `float64` **1D Crank-Nicolson** and **2D Sparse Crank-Nicolson (`splu`)** solvers for mixed-BC cases (`Case-2B`) and interactive presets.

---

## 1. Closed-Form Analytical Reference Solutions **[Verified Fact]**

1. **`Case-0` (DeepXDE 1D Parity):** $x \in [0, 1], t \in [0, 1], \alpha = 0.4$:
   $$u(x,t) = e^{-\pi^2 \alpha t}\sin(\pi x)$$
2. **`Case-1A` (1D Steel Robin Cooling, $\text{Bi} = hL/k = 2.0$):** $T(x,0) = 400\,\text{K}$, $\partial_x T(0,t)=0$, $-k\partial_x T(L,t)=h(T(L,t)-T_\infty)$:
   $$T(x, t) = T_\infty + (T_0 - T_\infty)\sum_{m=1}^{M_{\text{eig}}} \frac{4\sin\lambda_m}{2\lambda_m + \sin(2\lambda_m)} \cos\!\left(\frac{\lambda_m x}{L}\right) e^{-\lambda_m^2 \alpha t / L^2}$$
   where $\lambda_m > 0$ are the positive roots of $\lambda_m \tan\lambda_m = \text{Bi}$ located bracket-by-bracket in $((m-1)\pi, (m-\tfrac{1}{2})\pi)$ via `scipy.optimize.brentq` ($M_{\text{eig}} = 100$, machine-precision root tolerance `1e-13`).
3. **`Case-1B` (1D Adiabatic Cosine Redistribution):** $T_{\text{mean}}=350\,\text{K}, \Delta T_0=50\,\text{K}$:
   $$T(x, t) = 350 + 50 e^{-\pi^2 \alpha t / L^2}\cos\!\left(\frac{\pi x}{L}\right)$$
4. **`Case-1C` (1D Copper Step-Dirichlet Series, evaluated for $t \ge t_{\min} = 0.5\,\text{s}$):**
   $$T(x, t) = T_L + (T_R - T_L)\frac{x}{L} + \sum_{m=1}^{N_{\text{modes}}} b_m \sin\!\left(\frac{m\pi x}{L}\right) e^{-(m\pi/L)^2 \alpha t}$$
   $$b_m = \frac{2}{m\pi}\left[(T_0 - T_L)\left(1 - (-1)^m\right) + (T_R - T_L)(-1)^m\right]$$
   For $t \ge 0.5\,\text{s}$ ($L=0.5, \alpha=1.1625\times 10^{-4}$), adaptive $N_{\text{modes}} = 250$ guarantees tail bound $|b_m| e^{-(m\pi/L)^2 \alpha t_{\min}} < 10^{-12}$ (at $t=0$, exact $T_0$ is used directly without series truncation).
5. **`Case-2A` (2D Steel Rectangular Plate Sinusoidal Decay):** $L_x=0.4\,\text{m}, L_y=0.3\,\text{m}, T_{\text{wall}}=300\,\text{K}, \Delta T_0=100\,\text{K}$:
   $$T(x, y, t) = T_{\text{wall}} + \Delta T_0 \sin\!\left(\frac{\pi x}{L_x}\right)\sin\!\left(\frac{\pi y}{L_y}\right)\exp\!\left[-\alpha \pi^2\left(\frac{1}{L_x^2} + \frac{1}{L_y^2}\right) t\right]$$

---

## 2. Numerical Finite Difference Reference Solvers (`float64`) **[Engineering Proposal]**

### 2.1 1D Crank-Nicolson (Tridiagonal `scipy.linalg.solve_banded`)
- Spatial nodes: $x_i = i \Delta x$, $i=0,\dots,N_x-1$, $\Delta x = L/(N_x-1)$. Temporal nodes: $t_n = n \Delta t$, $\Delta t = t_{\max}/(N_t-1)$.
- Interior discrete Laplacian: $\delta_{xx} T_i^n = \frac{T_{i-1}^n - 2T_i^n + T_{i+1}^n}{\Delta x^2}$.
- **Second-Order Ghost-Node BCs with Crank-Nicolson Time Averaging** (illustrated at $x=0$, $n_x=-1$, evaluated symmetrically at $t_n$ and $t_{n+1}$ to preserve $O(\Delta t^2)$):
  - *Dirichlet:* Set matrix row $0$ to identity and RHS to $T_b(0, t_{n+1})$.
  - *Neumann ($-k\partial_x T|_{0} = q''_{\text{in}}$):* $T_{-1}^n = T_1^n + \frac{2\Delta x}{k} q''_{\text{in}}(0, t_n)$, giving boundary stencil $\delta_{xx} T_0^n = \frac{2T_1^n - 2T_0^n}{\Delta x^2} + \frac{2}{k\Delta x} q''_{\text{in}}(0, t_n)$.
  - *Robin ($k\partial_x T|_{0} = h(T_0 - T_\infty)$):* $T_{-1}^n = T_1^n - \frac{2h\Delta x}{k}(T_0^n - T_\infty(0, t_n))$, giving $\delta_{xx} T_0^n = \frac{2T_1^n - 2(1 + \frac{h\Delta x}{k})T_0^n}{\Delta x^2} + \frac{2h}{k\Delta x}T_\infty(0, t_n)$.
  *(Symmetric expressions hold at $x = L$ with $n_x = +1$.)*

### 2.2 2D Sparse Crank-Nicolson (`scipy.sparse.linalg.splu`)
- **Indexing:** Uniform $(N_x, N_y)$ grid flattened in **row-major C order** (`idx(i, j) = i * N_y + j` for $x_i, y_j$, matching NumPy `indexing='ij'`).
- **Linear Solver:** Assemble sparse $N_x N_y \times N_x N_y$ `csc_matrix` $A = I - \frac{\alpha \Delta t}{2} L_{\text{bc}}$ and factorize once with `scipy.sparse.linalg.splu(A)` when $k, h, \Delta t$ are time-invariant (fall back to `spsolve` per step only if $h(t)$ varies with time). *(Peaceman-Rachford ADI is dropped to avoid intermediate half-step BC splitting errors.)*
- **2D Corner Precedence & Stencils:**
  - If either intersecting edge at a corner is **Dirichlet**, the corner node is Dirichlet ($T_{\text{corner}}^{n+1} = T_b(\mathbf{x}_{\text{corner}}, t_{n+1})$).
  - If both intersecting edges are **Neumann or Robin**, eliminate both perpendicular ghost nodes simultaneously in the 5-point corner stencil (e.g., at $(0,0)$, eliminate both $T_{-1,0}$ and $T_{0,-1}$ using $x=0$ and $y=0$ flux equations).

### 2.3 Stability, Rannacher Smoothing & Convergence Verification Gate
- **No Explicit CFL Cap on Smooth Problems:** Crank-Nicolson is unconditionally $L_2$-stable. Default reference grids: **1D** $N_x = 201, N_t = 201$; **2D** $N_x = 101, N_y = 101, N_t = 201$.
- **Discontinuous Step-Data Guard (Rannacher Time-Stepping):** When IC/BC has a step discontinuity (`Case-1C`), Crank-Nicolson modes with amplification factor $\frac{1 - 2(r_x + r_y)}{1 + 2(r_x + r_y)} \to -1$ (for $r_x + r_y > 0.5$, where $r_x = \frac{\alpha\Delta t}{\Delta x^2}, r_y = \frac{\alpha\Delta t}{\Delta y^2}$) oscillate. On step-discontinuous runs, execute **4 Backward Euler half-steps** of size $\Delta t_{\text{half}} = \Delta t / 2$ (requiring one extra sparse factorization `splu(I - alpha * (dt/2) * L_bc)` for $t \in [0, 2\Delta t]$) before switching to Crank-Nicolson!
- **Mandatory Verification Gate (Must Pass Before Benchmarking PINNs):**
  1. **Analytical Parity:** Test 1D & 2D solvers on `Case-1B` and `Case-2A` (and 1D Robin `Case-1A`) asserting $e_{L_2,\Delta T} < 0.1\%$ ($10\times$ tighter than the $1\%$–$2\%$ PINN threshold).
  2. **MMS Mixed-BC + Source Test:** Verify both 1D and 2D FDM solvers on smooth manufactured solution $T^*(x,y,t) = 300 + 50 e^{-0.2 t/t_{\max}}\cos(\pi x/L_x)\cos(\pi y/L_y)$ with **non-zero Robin, non-zero Neumann, and derived $q'''(\mathbf{x}, t) \ne 0$**.
  3. **Order-of-Convergence Check (Smooth/MMS Cases):** Measure empirical spatial order $p_x = \log_2(e_{\Delta x}/e_{\Delta x/2}) \in [1.90, 2.10]$ across $N_x \in \{51, 101, 201\}$ (at fixed fine $N_t = 401$) and temporal order $p_t \in [1.90, 2.10]$ across $N_t \in \{51, 101, 201\}$ (at fixed fine $N_x = 401$ in 1D / $201\times 201$ in 2D) using $e_{L_2,\Delta T}$.

---

## 3. PINN Evaluation Metrics Against Reference **[Engineering Proposal]**

Evaluated on uniform held-out validation grids (1D: $201 \times 101$; 2D: $101 \times 101 \times 101$, with stabilizer $\epsilon = 10^{-12}$):

1. **MAE $[\text{K}]$:** $\frac{1}{N}\sum_{i=1}^N |T_{\text{pinn}, i} - T_{\text{ref}, i}|$
2. **RMSE $[\text{K}]$:** $\sqrt{\frac{1}{N}\sum_{i=1}^N (T_{\text{pinn}, i} - T_{\text{ref}, i})^2}$
3. **Relative $L_2$ Error ($e_{L_2,\text{abs}}$ and baseline-subtracted $e_{L_2,\Delta T}$, using $T_{\text{base}} := T_{\text{ref}}$):**
   $$e_{L_2,\text{abs}} = \frac{\|T_{\text{pinn}} - T_{\text{ref}}\|_2}{\|T_{\text{ref}}\|_2 + 10^{-12}}, \qquad e_{L_2,\Delta T} = \frac{\|T_{\text{pinn}} - T_{\text{ref}}\|_2}{\|T_{\text{ref}} - T_{\text{base}}\|_2 + 10^{-12}}$$
   *(Primary scientific accuracy metric is $e_{L_2,\Delta T}$ for physical SI cases where $T_{\text{base}} > 0\,\text{K}$; on `Case-0` where $T_{\text{base}}=0$, both coincide.)*
4. **Maximum Absolute Error ($e_{L_\infty}$, $[\text{K}]$):** $\max_{1 \le i \le N} |T_{\text{pinn}, i} - T_{\text{ref}, i}|$.
5. **Spatial & Temporal Error Distributions:**
   - Per-time-slice RMSE: $\text{RMSE}(t_m) = \sqrt{\frac{1}{N_{\text{space}}}\sum_{k=1}^{N_{\text{space}}} (T_{\text{pinn}, k, m} - T_{\text{ref}, k, m})^2}$ and $e_{L_\infty}(t_m) = \max_k |T_{\text{pinn}, k, m} - T_{\text{ref}, k, m}|$.
   - Time-averaged spatial RMSE: $\text{RMSE}(\mathbf{x}_k) = \sqrt{\frac{1}{N_t}\sum_{m=1}^{N_t} (T_{\text{pinn}, k, m} - T_{\text{ref}, k, m})^2}$.
6. **Unified Acceptance Thresholds:**
   - `Case-0`: $e_{L_2,\Delta T} \le 1.0\%$.
   - `Case-1A`, `Case-1B`: $e_{L_2,\Delta T} \le 2.0\%$, $\varepsilon_E \le 0.5\%$ (`1B`) / $\le 1.0\%$ (`1A`).
   - `Case-2A`, `Case-2B`: $e_{L_2,\Delta T} \le 2.0\%$ (`2A`) / $\le 3.0\%$ (`2B`), $\varepsilon_E \le 1.0\%$ (`2A`) / $\le 1.5\%$ (`2B`).
