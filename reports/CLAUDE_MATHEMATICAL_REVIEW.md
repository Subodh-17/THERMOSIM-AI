# Independent Claude Pro Mathematical & Technical Audit — THERMOSIM AI

**Review Date:** 2026-12-14  
**Auditor:** Claude Code (`2.1.346`, Pro Plan `planTier: "pro"`) invoked in strict read-only mode (`-p --allowedTools "Read,Glob,Grep" --disallowedTools "Edit,Write,Bash"`, no file modifications permitted)  
**Documents Audited:**
- `docs/validation/MATHEMATICAL_SPECIFICATION.md`
- `docs/validation/REFERENCE_SOLVER_SPECIFICATION.md`
- `docs/validation/PINN_TRAINING_SPECIFICATION.md`
- `docs/validation/PARALLEL_BENCHMARK_SPECIFICATION.md`
- `docs/validation/VALIDATION_PLAN.md`
- `research/REFERENCES_REVIEW.md`

---

## Verbatim Claude Pro Audit Output

# THERMOSIM AI specification audit

**Verdict:** The physics core is sound. The PDE, sign conventions, nondimensionalization, ghost-node stencils and the Case-0, 1B and 2A closed forms are all correct. But three acceptance checks would fail or prove nothing as written, and there are several consistency gaps. Fix the items under "Blocking" before writing engine code.

*(Note from Claude Pro auditor: Script execution was disabled via read-only flags, so numerical checks were worked out by hand with stated approximation margins.)*

## What checks out
- **Governing PDE and its forms:** the variable-$k$ form, the $\alpha$ form, the fin-loss term (units come out to $\text{s}^{-1}$) and the expansion $\nabla\cdot(k(T)\nabla T) = k\nabla^2 T + k'|\nabla T|^2$ are all correct.
- **Boundary conditions:** the Neumann and Robin signs are consistent with the outward normal. The 1D checks at $x=0$ and $x=L$ are right, and so are the dimensionless forms $\nabla_{\tilde{\mathbf{x}}}\theta\cdot\mathbf{n} = L\,q''_{\text{in}}/(k\Delta T_{\text{ref}})$ and $-\nabla_{\tilde{\mathbf{x}}}\theta\cdot\mathbf{n} = \text{Bi}(\theta-\theta_\infty)$.
- **Dimensionless residual:** $\theta_{\tilde{t}} - \text{Fo}_{\max}\nabla_{\tilde{\mathbf{x}}}^2\theta - \tilde{q}'''$, with $\tilde{q}''' = t_{\max}\cdot q'''/(\rho c_p\Delta T_{\text{ref}})$, is correct.
- **Numbers:**
  - Copper: $\alpha = 1.1625\times 10^{-4}\,\text{m}^2/\text{s}$, $\text{Fo} = 0.279$, $\text{Bi} = 0.0623$.
  - Steel: $\alpha = 1.385\times 10^{-5}\,\text{m}^2/\text{s}$.
  - Case-1B: $U(t) = 50\rho c_p L$ is invariant, because $\int\cos(\pi x/L)\,dx = 0$. Its analytical solution is correct.
- **Case-0:** matches the DeepXDE heat demo ($\alpha=0.4$, $\sin(\pi x)$).
- **Case-2A:** the exponent $\alpha\pi^2(1/L_x^2 + 1/L_y^2)$ is correct.
- **Ghost nodes:** both the Neumann form $T_{-1} = T_1 + 2\Delta x\cdot q''_{\text{in}}/k$ and the Robin stencil are correct.
- **Energy balance:** the divergence-theorem identity in §6.2 is correct.
- **Grid sizes:** Simpson needs an odd number of points, and 201, 101 and $101\times 101$ all are.

## Blocking

**1. The energy audit fails on the step-Dirichlet case from quadrature error alone** (`MATHEMATICAL_SPECIFICATION.md` §6.3, Case-1A step variant).
- At a step Dirichlet face the boundary flux behaves like $q(t) \approx k\Delta T/\sqrt{\pi\alpha t}$, which is singular at $t=0$.
- Trapezoid rule with $N_t=101$ and $q(0)$ unusable: computed $= c\sqrt{\Delta t}\cdot(\sum_{i=1}^{99} i^{-1/2} + 0.05) \approx 18.54\,c\sqrt{\Delta t}$. Exact $= 20\,c\sqrt{\Delta t}$.
- That misses about $7.3\%$ of $Q_{\text{bdry}}$. Simpson does worse.
- Measured against the $\varepsilon_E$ denominator (about $172\,\text{MJ}$ if $\Delta T_{\text{ref}} = 100\,\text{K}$), this alone gives $\varepsilon_E \approx 4\%$, against a $1\%$ target.
- The exact solution would fail the audit, so the metric would blame the PINN for a quadrature artefact.
- **Fix:** compute $\Delta U$ from the field, and handle the flux with one of: $\sqrt{t}$-graded time nodes, subtracting the analytical singular part, or running the energy audit only on the ramped or smooth variant.

**2. Case-1A cannot detect a Robin boundary-condition bug.**
- Hand estimate uses the Dirichlet-left, insulated-right series at $\text{Fo}=0.279$.
- $T(L)$ rises only about $36\,\text{K}$ by $600\,\text{s}$. Total Robin heat loss is about $50 \times 8{,}000\,\text{K}\cdot\text{s} \approx 0.4\,\text{MJ}$.
- Stored energy change is about $102\,\text{MJ}$, so Robin is roughly $0.4\%$ of the energy budget.
- Its effect on the temperature field is about $1\,\text{K}$, localised near $x=L$. That puts it well under the $e_{L_2,\Delta T} \le 2\%$ acceptance target.
- So a PINN that drops the Robin term, or flips its sign, still passes.
- $\varepsilon_E$ cannot catch this either: it uses the PINN's own $\nabla T\cdot\mathbf{n}$, so it tests whether the PDE is self-consistent, not whether the boundary condition is correct.
- The gap is compounded because no analytical case anywhere has a Robin BC, a non-zero Neumann flux, or $q''' \ne 0$, despite §4 claiming "Robin (eigenvalue)" closed forms.
- **Fix:** add a $\text{Bi} \sim 1\text{--}10$ slab case with the classical $\lambda\tan\lambda = \text{Bi}$ eigen-solution, plus a method-of-manufactured-solutions (MMS) case with a source term for the FDM solver. Today the validation plan's MMS step only checks autograd.

**3. The CPU/GPU inference parity gate is impossible as worded** (`PARALLEL_BENCHMARK_SPECIFICATION.md` §4).
- "Max pointwise difference $< 10^{-5}$ in `float32`" cannot be met in Kelvin: `float32` spacing at $400\,\text{K}$ is $2^{-15} \approx 3.05\times 10^{-5}\,\text{K}$.
- **Fix:** state it on dimensionless $\theta$, or as a relative tolerance of about $10^{-6}$ times the scale.

## Important

**4. The 2D Crank-Nicolson oscillation guard is wrong by a factor of 2** (`REFERENCE_SOLVER_SPECIFICATION.md` §2.3).
- $\Delta t \le 0.5\min(\Delta x^2, \Delta y^2)/\alpha$ only gives $r_x \le 0.5$. With $\Delta x = \Delta y$, the worst-case amplification is $(1 - 2(r_x + r_y))/(1 + 2(r_x + r_y)) = -1/3$, which still oscillates.
- The 2D bound needs to be $\Delta t \le 0.5/(\alpha(1/\Delta x^2 + 1/\Delta y^2))$.
- The guard also contradicts §2.2's "$101^2$ over 200 steps". The guard binds whenever $\text{Fo} > 0.01$, so $\text{Fo} = 0.3$ needs about $6{,}000$ steps.
- It only matters for discontinuous data, so apply it, or Rannacher start-up steps, only there.

**5. The Case-1C "200 modes, tail $< 10^{-12}$" claim fails at early times** (`REFERENCE_SOLVER_SPECIFICATION.md` §1.3).
- The tail factor is $e^{-(200\pi/L)^2 \alpha t}$. For copper with $L = 0.5$ that needs $t > \sim 0.15\,\text{s}$.
- At $t = 0$ the series is Gibbs-limited ($b_m \sim 1/m$), and the validation grid includes the $t = 0$ slice.
- The $b_m$ formula is also missing. It should be $b_m = \frac{2}{m\pi}\left[(T_0 - T_L)(1 - (-1)^m) + (T_R - T_L)(-1)^m\right]$.
- **Fix:** set a $t_{\min}$, or use the $\text{erfc}$ short-time form.

**6. Case-1A's smooth variants are not like-for-like** (`MATHEMATICAL_SPECIFICATION.md` §5).
- $T_0 = 300 + 100(1 - x/L)^2$ is a different problem (different initial energy), so it cannot "quantify corner impact". It is also called "cosine-compatible" but it is quadratic. It is compatible at both ends, though.
- The exponential ramp is only continuous at the corner. Its time derivative there is $\partial_t T(0,0) = 100/\tau$, while the PDE gives $\alpha T_{xx} = 0$, so first-order compatibility still fails.
- $\tau_{\text{ramp}}$ is never given a value.

**7. The $\varepsilon_E$ metric is defined differently in two documents.**
- The math spec uses a $T_{\text{base}}$ reference, $|Q_{\text{bdry}}| + |Q_{\text{gen}}|$ and a floor of $\rho c_p |\Omega| \Delta T_{\text{ref}}$.
- The validation plan uses a $T_{\text{ref},0}$ reference, $|E_{\text{net}}|$ and an $E_{\text{scale}}$ floor.
- $\Delta T_{\text{ref}}$ is never set per case, and the floor usually dominates the denominator. Pick one definition and fix $\Delta T_{\text{ref}}$ for every case.

**8. Causal weights are missing a stop-gradient** (`PINN_TRAINING_SPECIFICATION.md` §3).
- Following Wang et al., $w_{\text{causal}}$ must be detached. Otherwise the optimizer can lower the loss by inflating residuals at earlier times.

**9. The reference-solver error budget doesn't match its own rule** (`REFERENCE_SOLVER_SPECIFICATION.md` §2.3).
- "$10\times$ below the PINN tolerance" applied to the $2\%$ target gives $0.2\%$, not "$< 0.05\%$". Choose one.
- The temporal convergence-order gate ($p_t \approx 2$) must use smooth cases only. Crank-Nicolson on step data loses order unless it uses Rannacher start-up steps.

## Minor
- **Case-1 inconsistencies:** §4 says $h = 25$ and "Aluminum/Copper", while §5 says $h = 50$ and Copper. Case-1B says "Copper (or Steel)", so the material is ambiguous.
- **Undefined cases:** `Case-2B` (benchmark Tier 3) and the Gaussian-hotspot `Case-2` are not defined anywhere.
- **Undefined terms:** $P_{\text{scale}}$ in $\mathcal{L}_{\text{cons}}$ and $Z^{(l)}$ in the Modified MLP are never defined. $\tau_d = L^2/\alpha_{\text{ref}}$ is defined but never used, because time is scaled by $t_{\max}$.
- **Network size mismatch:** Tier 1 uses a `3x64` MLP, but the PINN spec uses `4x64`.
- **Sampling domain:** the domain is written $[0, L_x/L_{\text{ref}}]^d$, which assumes a square domain.
- **Boundary partition:** in 2D, corner nodes belong to two edges, so $\Gamma_D, \Gamma_N$ and $\Gamma_R$ cannot be strictly disjoint as stated.
- **Parallel efficiency:** $E = S/P$ with $P$ up to 24 on an `i9-14900HX` mixes 8 performance and 16 efficiency cores, so it understates efficiency. Report P-core-only runs too.
- **Training parity:** the $|\Delta e_{L_2}| \le 0.5\%$ gate between CPU and GPU training will be noisy, because the two runs follow different floating-point paths. Use a statistic over several seeds rather than single runs.
- **TF32 flags:** recent PyTorch is moving these to a newer `fp32_precision` API, and runtime verification should confirm TF32 is actually off on `torch 2.14`.

*(Scope note from Claude Pro: Did not audit `WCE_Hackathon_2027_PS3.pdf`, `PS3_REQUIREMENTS_TRACEABILITY.md`, or `MATHEMATICAL_RISK_REGISTER.md` in depth; Robin estimate in item 2 has roughly $\pm 30\%$ margin, leaving the conclusion unchanged.)*
