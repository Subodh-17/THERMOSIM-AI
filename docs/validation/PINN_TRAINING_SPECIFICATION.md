# PINN Training & Formulation Specification — THERMOSIM AI (Rev 2)

**Status:** Phase 2 Specification (Remediated after EGM & Claude Pro Audits)  
**Authority:** original requirements document (kept locally, not distributed)

> **Symbol Discipline:** $\theta$ denotes dimensionless temperature ONLY. Trainable neural network parameters are denoted $\mathbf{w}$ (never $\theta$). Subdomain fields are denoted $\theta^{(1)}, \theta^{(2)}$ (never $\theta_b$).

---

## 1. Minimum Viable Baseline (MVA) vs Optional Extensions **[Engineering Proposal]**

Per Zoom-Out architectural discipline, Phase 3–4 builds and verifies a **clean Minimum Viable Baseline** first; advanced enhancements are activated **only** if a benchmark fails accuracy targets (`> 2%` $e_{L_2,\Delta T}$):
- **MVA Baseline:** Dimensionless `tanh` MLP + Sobol collocation sampling + fixed dimensionless loss weights + Adam (cosine LR decay) + optional `float64` L-BFGS polish.
- **Optional Extensions (Deferred unless needed / GOOD-TO-HAVE):** Modified MLP, Random Fourier Features (RFF), causal time-weighting, Residual-based Adaptive Refinement (RAR), and domain-decomposed XPINN/cPINN (`REQ-3.3-GH-01`). *(Parametric PINN across physical inputs is deferred out of Phase 3–4; interactive UI changes will use cached verified presets or fast on-demand CUDA runs.)*

---

## 2. Inputs, Outputs & Network Architectures **[Engineering Proposal]**

### 2.1 Inputs & Output Mapping
- **Inputs:** $\tilde{\mathbf{z}} = (\tilde{x}, \tilde{t}) \in [0, 1] \times [0, 1]$ ($d_{\text{in}} = 2$ for 1D) or $\tilde{\mathbf{z}} = (\tilde{x}, \tilde{y}, \tilde{t}) \in [0, L_x/L_{\text{ref}}] \times [0, L_y/L_{\text{ref}}] \times [0, 1]$ ($d_{\text{in}} = 3$ for 2D).
- **Physical Temperature Reconstruction:**
  $$T_{\mathbf{w}}(\mathbf{x}, t) = T_{\text{ref}} + \Delta T_{\text{ref}} \, \theta_{\mathbf{w}}(\tilde{\mathbf{x}}, \tilde{t})$$
  *(Soft-constraint IC/BCs are default so step-BC presets like `Case-1C` never suffer singular $1/\tilde{t}$ ansatz blowup `M1`.)*

### 2.2 MVA Backbone & Optional Candidates
- **MVA Primary Backbone (Baseline MLP):**
  - **1D (`Case-0`, `Case-1A/B/C`):** `d_in=2 -> [64, 64, 64, 64] -> 1` (4 hidden layers of width 64), **`tanh`** activation, Xavier/Glorot normal weights, zero biases. `Case-1A` adds the exact short-time cooling solution to the network output (`model_type: "step_lifted"`, ADR-038).
  - **2D (`Case-2A/B`):** `d_in=3 -> [128, 128, 128, 128] -> 1` (4 hidden layers of width 128), **`tanh`** activation, Xavier/Glorot normal weights.
- **Activation Rule:** Smooth $C^\infty$ activations (`tanh`, optional `SiLU`). `ReLU`/`LeakyReLU` strictly prohibited ($\partial_{\tilde{x}\tilde{x}}\text{ReLU} \equiv 0$).
- **Optional Candidate B — Modified MLP (if needed):**
  With hidden width $W$ and $L_{\text{hid}}$ layers, $\sigma = \tanh$:
  $$U = \sigma(W_U \tilde{\mathbf{z}} + b_U), \quad V = \sigma(W_V \tilde{\mathbf{z}} + b_V), \quad H^{(1)} = \sigma(W^{(1)} \tilde{\mathbf{z}} + b^{(1)})$$
  $$Z^{(l)} = \sigma(W^{(l)} H^{(l)} + b^{(l)}), \quad H^{(l+1)} = (1 - Z^{(l)}) \odot U + Z^{(l)} \odot V \quad (l = 1,\dots,L_{\text{hid}}-1)$$
  $$\theta_{\mathbf{w}} = W_{\text{out}} H^{(L_{\text{hid}})} + b_{\text{out}}$$
  where $\odot$ is elementwise Hadamard multiplication.
- **Optional Candidate C — RFF MLP (if spectral bias arises on `Case-2B`):**
  Embed $\gamma(\tilde{\mathbf{z}}) = [\sin(2\pi B \tilde{\mathbf{z}}), \cos(2\pi B \tilde{\mathbf{z}})] \in \mathbb{R}^{2m}$ ($m = 64$, entries $B_{j,k} \sim \mathcal{N}(0, \sigma_B^2)$ with $\sigma_B \in [1.0, 3.0]$ bounded to prevent $\nabla^2\gamma$ gradient explosion) before passing $\gamma(\tilde{\mathbf{z}})$ into the MLP.

---

## 3. Autograd PDE Residual & Loss Formulations **[Engineering Proposal]**

With $\tilde{\mathbf{z}}$ having `requires_grad=True`, compute exact derivatives via `torch.autograd.grad(..., create_graph=True)`:
- 1D Laplacian: $\nabla^2_{\tilde{\mathbf{x}}}\theta_{\mathbf{w}} = \partial_{\tilde{x}\tilde{x}}\theta_{\mathbf{w}}$.
- 2D Laplacian: $\nabla^2_{\tilde{\mathbf{x}}}\theta_{\mathbf{w}} = \partial_{\tilde{x}\tilde{x}}\theta_{\mathbf{w}} + \partial_{\tilde{y}\tilde{y}}\theta_{\mathbf{w}}$.

1. **PDE Loss** ($N_r$ interior Sobol collocation points):
   $$r_{\text{pde}, i} = \frac{\partial \theta_{\mathbf{w}}}{\partial \tilde{t}}(\tilde{\mathbf{x}}_i, \tilde{t}_i) - \text{Fo}_{\max}\,\nabla^2_{\tilde{\mathbf{x}}}\theta_{\mathbf{w}}(\tilde{\mathbf{x}}_i, \tilde{t}_i) - \tilde{q}'''(\tilde{\mathbf{x}}_i, \tilde{t}_i)$$
   $$\mathcal{L}_{\text{pde}} = \frac{1}{N_r}\sum_{i=1}^{N_r} w_{\text{causal}, i} \, r_{\text{pde}, i}^2$$
   - In **MVA baseline**, $w_{\text{causal}, i} \equiv 1.0$.
   - If **optional causal weighting** is enabled: partition $\tilde{t} \in [0, 1]$ into $M_t = 20$ uniform bins $B_k = [\frac{k-1}{M_t}, \frac{k}{M_t})$, compute per-bin mean squared residual $\bar{\mathcal{L}}_k = \text{mean}_{i \in B_k}(r_{\text{pde}, i}^2)$, set $w_k = \exp\!\left(-\epsilon_{\text{causal}}\sum_{j=1}^{k-1} \bar{\mathcal{L}}_j\right).\text{detach}()$ ($\epsilon_{\text{causal}} = 1.0$, explicitly **detached** from autograd!), and freeze $w_{\text{causal}} \equiv 1$ before any L-BFGS stage.
2. **Initial Condition Loss** ($N_{\text{ic}}$ points at $\tilde{t}=0$):
   $$\mathcal{L}_{\text{ic}} = \frac{1}{N_{\text{ic}}}\sum_{i=1}^{N_{\text{ic}}} \left(\theta_{\mathbf{w}}(\tilde{\mathbf{x}}_i, 0) - \theta_0(\tilde{\mathbf{x}}_i)\right)^2$$
3. **Boundary Condition Losses** (evaluated on normalized coordinates $(\tilde{\mathbf{x}}_i, \tilde{t}_i)$):
   - **Dirichlet ($\Gamma_D$):** $\mathcal{L}_{\text{bc}, D} = \frac{1}{N_D}\sum_{i=1}^{N_D} \left(\theta_{\mathbf{w}}(\tilde{\mathbf{x}}_i, \tilde{t}_i) - \theta_b(\tilde{\mathbf{x}}_i, \tilde{t}_i)\right)^2$
   - **Neumann ($\Gamma_N$):** $\mathcal{L}_{\text{bc}, N} = \frac{1}{N_N}\sum_{i=1}^{N_N} \left(\nabla_{\tilde{\mathbf{x}}}\theta_{\mathbf{w}}(\tilde{\mathbf{x}}_i, \tilde{t}_i)\cdot \mathbf{n}_i - \tilde{q}''_{\text{in}}(\tilde{\mathbf{x}}_i, \tilde{t}_i)\right)^2$
   - **Robin ($\Gamma_R$, High-$\text{Bi}$ Normalized Inside Square):** Let $s_{\text{Bi}} = \max(1.0, \text{Bi})$:
     $$\mathcal{L}_{\text{bc}, R} = \frac{1}{N_R}\sum_{i=1}^{N_R} \left(\frac{\nabla_{\tilde{\mathbf{x}}}\theta_{\mathbf{w}}(\tilde{\mathbf{x}}_i, \tilde{t}_i)\cdot \mathbf{n}_i}{s_{\text{Bi}}} + \frac{\text{Bi}}{s_{\text{Bi}}}\left(\theta_{\mathbf{w}}(\tilde{\mathbf{x}}_i, \tilde{t}_i) - \theta_\infty(\tilde{\mathbf{x}}_i, \tilde{t}_i)\right)\right)^2$$
     *(Recovers standard Robin loss for $\text{Bi} \le 1$ and smooth Dirichlet loss as $\text{Bi} \to \infty$.)*
   - Total BC loss: $\mathcal{L}_{\text{bc}} = \mathcal{L}_{\text{bc}, D} + \mathcal{L}_{\text{bc}, N} + \mathcal{L}_{\text{bc}, R}$.
4. **Optional Subdomain Interface Loss ($\mathcal{L}_{\text{if}}$, GOOD-TO-HAVE `REQ-3.3-GH-01`):**
   For two adjacent subdomains $\Omega^{(1)}, \Omega^{(2)}$ sharing interface $\Gamma_{12}$ with fixed shared unit normal $\mathbf{n}_{12}$ pointing from $\Omega^{(1)}$ to $\Omega^{(2)}$, and conductivity ratio $\tilde{k}_m = k_m / k_{\text{ref}}$ ($k_{\text{ref}} = \max(k_1, k_2)$):
   $$\mathcal{L}_{\text{if}}^{(1\leftarrow 2)} = \frac{1}{N_{\text{if}}}\sum_{i=1}^{N_{\text{if}}} \left[\left(\theta^{(1)}_{\mathbf{w}_1} - \text{sg}(\theta^{(2)}_{\mathbf{w}_2})\right)^2 + \left(\tilde{k}_1\nabla_{\tilde{\mathbf{x}}}\theta^{(1)}_{\mathbf{w}_1}\cdot\mathbf{n}_{12} - \text{sg}(\tilde{k}_2\nabla_{\tilde{\mathbf{x}}}\theta^{(2)}_{\mathbf{w}_2}\cdot\mathbf{n}_{12})\right)^2\right]$$
   where $\text{sg}(\cdot)$ denotes detached (frozen-neighbor) targets exchanged at each Schwarz synchronization step $E_{\text{sync}}$.

### Composite Objective (MVA)
$$\mathcal{L}(\mathbf{w}) = w_{\text{pde}}\mathcal{L}_{\text{pde}} + w_{\text{ic}}\mathcal{L}_{\text{ic}} + w_{\text{bc}}\mathcal{L}_{\text{bc}}$$
Default MVA weights: **$w_{\text{pde}} = 1.0, \; w_{\text{ic}} = 5.0, \; w_{\text{bc}} = 5.0$** ($w_{\text{if}} = 5.0$ when decomposed).

---

## 4. Sampling, Optimizer Schedule, Precision & Reproducibility **[Engineering Proposal]**

### 4.1 Fixed Collocation Counts (Sobol Sequence via `scipy.stats.qmc.Sobol`)
- **1D Cases (`Case-0`, `Case-1A/B/C`):** $N_r = 4{,}096$ interior, $N_{\text{ic}} = 256$ ($\tilde{t}=0$), $N_{\text{bc}} = 256$ per face ($512$ total), fixed throughout training.
- **2D Cases (`Case-2A/B`):** $N_r = 16{,}384$ interior, $N_{\text{ic}} = 1{,}024$, $N_{\text{bc}} = 512$ per edge ($2{,}048$ total), fixed throughout training.
- *(Optional RAR if baseline misses accuracy: evaluate $|r_{\text{pde}}|$ on $32{,}768$ Sobol pool every $1{,}000$ Adam steps after step $2{,}000$, append top $512$ points up to $2\times$ budget, strictly prior to L-BFGS.)*

### 4.2 Optimizer Schedule
1. **Stage 1 — Adam (`torch.optim.Adam`):**
   - `lr = 1e-3`, `CosineAnnealingLR(T_max=N_adam, eta_min=1e-5)`.
   - Default `N_adam`: **`5,000` steps (1D)**, **`8,000` steps (2D)** (ensuring convergence on `Case-0`, `Case-1A/B`, `Case-2A/B`).
   - Gradient clipping: `clip_grad_norm_(model.parameters(), max_norm=5.0)`.
2. **Stage 2 — Optional L-BFGS Polish (`float64`):**
   - Triggered if Adam validation $e_{L_2,\Delta T} > 1.0\%$ (or for high-precision 1D benchmarks): cast model & fixed collocation batch to **`float64`**, **disable gradient clipping**, run `LBFGS(lr=1.0, max_iter=500, history_size=50, line_search_fn="strong_wolfe", tolerance_grad=1e-7, tolerance_change=1e-9)`.

### 4.3 Precision & TF32 Runtime Verification
- Execute at startup of every PyTorch run:
  ```python
  torch.backends.cuda.matmul.allow_tf32 = False
  torch.backends.cudnn.allow_tf32 = False
  torch.set_float32_matmul_precision("highest")
  ```
- Run an explicit runtime assertion checking `torch.backends.cuda.matmul.allow_tf32 is False` (and `torch.get_float32_matmul_precision() == "highest"`).

### 4.4 Reproducibility & Shared Initialization
- `set_seed(seed=42)` sets `random`, `numpy`, `torch.manual_seed`, `torch.cuda.manual_seed_all`.
- **Cross-Device Weight Parity Rule:** Initialize network weights once on CPU under `seed`, save initial `state_dict`, and load it onto target device (`cpu` or `cuda`) alongside identical pre-generated Sobol collocation arrays so CPU vs GPU comparisons start from **bit-identical weights and data**.
- Persist run summary `manifest.json` (`seed`, `dtype`, `allow_tf32`, `N_r`, `N_ic`, `N_bc`, architecture, optimizer config, hardware info, package versions).
