# Presentation Build & Visual Verification Report (`TASK 019 — Phase 8`)

**Date:** `2026-12-16`  
**Output Deck:** `deliverables/THERMOSIM_AI_WCE_2027_FINAL.pptx` (`1,522,300` bytes, `15` slides, `16:9` widescreen `13.333 × 7.5 in`)  
**Editable Source:** `deliverables/build_presentation.py` (`python-pptx`)  
**Exported Previews:** `deliverables/slide_previews/Slide1.PNG` – `Slide15.PNG` (`1920 × 1080`, exported via Microsoft PowerPoint COM automation `POWERPNT.EXE`)  

---

## 1. Visual & Layout Audit Summary

Every slide preview (`Slide1.PNG` – `Slide15.PNG`) was rendered through desktop Microsoft PowerPoint (`Office16`) and inspected directly as PNG images:

- **First-pass visual findings caught & remediated:**
  1. Initial chart `chart_pred_speedup.png` clipped the right end of its provenance footnote (`72.83× E2...`), and `case2b_field_preview.png` crowded adjacent `y (m)` axis labels -> fixed layout margins and `sharey=True`, regenerated cleanly, and re-inspected.
  2. Initial `ui_results_compare.png` had not switched to the `PINN vs Reference` `role="tab"` -> fixed selector (`get_by_role("tab", name="PINN vs Reference", exact=True)`), triggered `"Run Reference Comparison"`, and re-captured genuine side-by-side comparison heatmaps and metrics.
  3. Initial Slide 1, Slide 10, and Slide 11 screenshots had vertical stretching or 2-line caption overflow at frame edges -> updated `add_image_framed()` in `deliverables/build_presentation.py` to compute exact aspect-ratio-preserving bounds (`PIL.Image.size`) and shortened captions to crisp 1-line labels. Rebuilt `.pptx`, re-exported all 15 PNGs, and re-verified `Slide1.PNG`, `Slide6.PNG`, `Slide8.PNG`, `Slide9.PNG`, `Slide10.PNG`, `Slide11.PNG`, and `Slide12.PNG`.
- **Post-remediation visual check:**
  - All 15 slides show zero overlapping shapes, zero clipped borders, zero stretched charts/screenshots, dark graphite `#0F1419` canvas + `#38BDF8` steel-blue accent + Inferno colormap strictly on temperature fields, and readable body fonts throughout.

---

## 2. Slide-by-Slide Content & Provenance Verification

| Slide | Title / Topic | Embedded Visual Asset(s) | Provenance & Guardrail Verification |
|---|---|---|---|
| **1** | `THERMOSIM AI` Title & Hero Metrics | `ui_results_2d.png` | Fresh `0.029%–0.305%` Rel $L_2$, `0.0018%–0.719%` $\varepsilon_E$, historical `a181693` speedups labelled `Hist. a181693`, Organizer PDF `7011a8e7…b35cf` |
| **2** | WCE PS3 Problem & Compliance Scorecard | Structured cards | `10/10 MUST-HAVE PASS`, `10/11 GOOD-TO-HAVE`, explicitly discloses `GH-01 Domain Decomposition` NOT implemented |
| **3** | Why Classical FDM & Black-Box ML Fall Short | 3-column comparison | Contrasts FDM/FEM re-stepping vs physics-violating surrogates vs `THERMOSIM AI` |
| **4** | Proposed Solution & Key Innovations | 4-card architecture grid | Dimensionless PDE + `StepLiftedHeatPINN`, analytical/CN oracle, `TSIM v1` (`-77.8%`), torch-free hybrid cloud |
| **5** | Scientific Formulation & Oracle Verification | Equation panel + 2 cards | $\theta_t - \text{Fo}_{\max}\tilde{\nabla}^2\theta - \tilde{q}'''=0$ (ADR-006), `allow_tf32=False`, MMS `< 1e-4`/`< 5e-4` (order `1.90–2.10`) |
| **6** | Case-2B Heat Propagation & Physical Invariants | `case2b_field_preview.png` | `t = 20, 200, 1000 s` snapshots from canonical `fields.npz`, post-step `0.419%` $\varepsilon_E$ ($t \ge 20\,\text{s}$) |
| **7** | Six Canonical Benchmark Cases & Guardrails | 6-row verified table | `Case-1C` marked **Reference-Only**, custom runs `<= 2k` steps / `<= 4,096` pts / `<= 250k` grid tagged **UNVALIDATED** |
| **8** | Canonical Accuracy & First-Law Conservation | `chart_accuracy.png`, `chart_energy.png` | **FRESH 2026-12-16** `reverify.py 5/5 PASS`; Rel $L_2$ within `<= 7.2e-9` of recorded metrics; Case-2B $t \to 0^+$ ratio disclosed |
| **9** | GPU & CPU Parallel Performance | `chart_pred_speedup.png`, `chart_train_speedup.png` | Explicitly labelled **HISTORICAL (2026-12-15, commit a181693)** (`84.06×` CUDA inference, `19.61×` CUDA / `5.18×` DDP-8 training); 50-step caveat stated |
| **10** | Application UI: Overview & Workspace | `ui_overview.png`, `ui_workspace.png` | Live 1440×900 Playwright captures; locked presets, live 2D domain SVG, WCAG 0 axe violations |
| **11** | Visualisation Suite, Compare & Benchmarks | `ui_results_2d.png`, `ui_results_compare.png`, `ui_benchmarks.png` | Live heatmaps, 8-axis diagnostics, side-by-side PINN vs Reference diff map, live sequential/thread/CUDA runner |
| **12** | Hybrid Cloud Control Plane + Outbound RTX 5070 | `diagram_hybrid_arch.png` | PostgreSQL 18.6 `SKIP LOCKED`, torch-free API (`0` torch imports), `0` listening sockets on worker, `Case-0 0.763 s` / `Case-2B 1.160 s` |
| **13** | Security, PKCE Auth & Deployment Boundary | 2 cards + amber boundary banner | OAuth2 PKCE `S256`, JWKS, Ed25519 + nonces, idempotency & reaper locally verified; external cloud accounts disclosed as not provisioned |
| **14** | Known Limitations, PS3 Scope & Future Work | 6-row transparency matrix | `PS3-3.3-GH-01` XPINN/cPINN roadmap, `Case-1C` lifting candidate, Case-2B transient, clean-machine & cloud deploy gaps |
| **15** | Live Demo Workflow, Acceptance & Impact | 2 cards + summary banner | 5-step demo workflow + honest `LOCAL SCIENTIFIC DEMO READY` / `HYBRID INTEGRATION VERIFIED` / `CLOUD DEMO DEPLOYED (BLOCKED)` |
