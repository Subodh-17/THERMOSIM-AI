# Validation & Scientific Benchmarking Plan — THERMOSIM AI (Rev 2)

**Status:** Phase 2 Validation Framework (Unified with Rev 2 Specs; Zero Fabricated Results)  
**Detailed Specifications:** [MATHEMATICAL_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/MATHEMATICAL_SPECIFICATION.md), [REFERENCE_SOLVER_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/REFERENCE_SOLVER_SPECIFICATION.md), [PARALLEL_BENCHMARK_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/PARALLEL_BENCHMARK_SPECIFICATION.md)

---

## 1. Scientific Error Metrics (Stabilizer $\epsilon = 10^{-12}$, $T_{\text{base}} := T_{\text{ref}}$)

1. **MAE $[\text{K}]$:** $\frac{1}{N}\sum_{i=1}^N |T_{\text{pinn}, i} - T_{\text{ref}, i}|$
2. **RMSE $[\text{K}]$:** $\sqrt{\frac{1}{N}\sum_{i=1}^N (T_{\text{pinn}, i} - T_{\text{ref}, i})^2}$
3. **Relative $L_2$ Error:**
   $$e_{L_2,\text{abs}} = \frac{\|T_{\text{pinn}} - T_{\text{ref}}\|_2}{\|T_{\text{ref}}\|_2 + 10^{-12}}, \qquad e_{L_2,\Delta T} = \frac{\|T_{\text{pinn}} - T_{\text{ref}}\|_2}{\|T_{\text{ref}} - T_{\text{base}}\|_2 + 10^{-12}}$$
4. **$L_\infty$ Max Error $[\text{K}]$:** $\max_{1 \le i \le N} |T_{\text{pinn}, i} - T_{\text{ref}, i}|$
5. **PDE/IC/BC Residuals:** Dimensionless $\|\mathcal{R}_{\text{pde}}\|_2$ and boundary/initial MSEs on held-out collocation points.

---

## 2. Energy Conservation Verification (Unified Definition)

Using $T_{\text{base}} := T_{\text{ref}}$, composite Simpson quadrature (odd grids: 1D $N_x=201, N_t=101$; 2D $101\times 101\times 101$), and $E_{\text{scale}} = \rho c_p |\Omega| \Delta T_{\text{ref}}$:
- $\Delta U(t) = U(t) - U(0)$, $Q_{\text{bdry,net}}(t) = \int_0^t \int_{\partial\Omega} k\nabla T\cdot\mathbf{n}\,dS\,d\tau$, $Q_{\text{gen}}(t) = \int_0^t \int_\Omega q'''\,dV\,d\tau$.
- **Imbalance $\varepsilon_E(t)$:**
  - When $|Q_{\text{bdry,net}}(t)| + |Q_{\text{gen}}(t)| > 0.01\, E_{\text{scale}}$:
    $$\varepsilon_E(t) = \frac{|\Delta U(t) - (Q_{\text{bdry,net}}(t) + Q_{\text{gen}}(t))|}{\max(|\Delta U(t)|, \; |Q_{\text{bdry,net}}(t)| + |Q_{\text{gen}}(t)|)}$$
  - Otherwise (adiabatic / near-zero flux): divide by $E_{\text{scale}}$.
- **Quadrature Sanity Gate:** Exact analytical `Case-1A` (Robin) and `Case-2A` (Dirichlet) must pass $\max_t \varepsilon_E(t) < 10^{-4}$.

---

## 3. Reference Solver Verification Gate

1. Analytical parity ($e_{L_2,\Delta T} < 0.1\%$) on `Case-1A`, `Case-1B`, `Case-2A`.
2. Smooth MMS mixed-BC + source ($q''' \ne 0$) tests in both 1D and 2D.
3. Grid/timestep order of convergence $p_x, p_t \in [1.90, 2.10]$ on smooth/MMS cases.

---

## 4. Parallel Performance Benchmarking Protocol

Benchmark `seq_cpu` vs `thread_cpu` ($P \in \{8, 24\}$) / `mp_cpu` (shared-memory `spawn`) vs `cuda_gpu` in isolated subprocesses with `torch.cuda.synchronize()`, `torch.cuda.reset_peak_memory_stats()`, 50 ms telemetry polling, $\text{Speedup} = \tau_{\text{seq,median}} / \tau_{\text{par,median}}$, dimensionless inference parity $\max|\theta_{\text{cpu}} - \theta_{\text{gpu}}| \le 10^{-5}$, and multi-seed training accuracy parity $|\Delta \bar{e}_{L_2,\Delta T}| \le 0.5\%$.
