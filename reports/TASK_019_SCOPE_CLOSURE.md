# TASK 019 — Phase 7 specification Scope Closure: Domain-Decomposition Distributed PINN

**Controlling Authority:** the project specification PDF (pages `1-2`, Sections `3.3` & `3.4`).

---

## 1. Exact specification Requirement Distinction

In the project specification PDF:
- **Section `3.3` MUST-HAVE:** *"Parallel Programming and Computation: Implement parallel programming techniques to accelerate temperature prediction across spatial and temporal points using multiprocessing, multithreading, GPU computing or other suitable parallel computing approaches."*
- **Section `3.4` MUST-HAVE:** *"Parallel Programming Implementation: Demonstrate a working parallel processing implementation for temperature prediction model training."*
- **Section `3.3` GOOD-TO-HAVE (Optional):** *"Distributed PINN Architecture: Explore domain decomposition by dividing the physical system into smaller subdomains and training multiple PINN models in parallel."*

As established previously in `ADR-007`, `TASK_009_REQUIREMENT_TRACEABILITY.md`, and `TASK_019_PREFLIGHT`, sample/data-parallel CPU Gloo DDP training (`src/thermosim/parallel/` — `5.18x` CPU `w8` and `19.61x` CUDA training throughput) fulfills the **MUST-HAVE** parallel computation and training requirements, whereas spatial/temporal **domain-decomposition PINN (XPINN / cPINN)** is an **explicitly optional GOOD-TO-HAVE item** distinct from DDP data parallelism.

---

## 2. Scope Decision & Release Policy

- **Decision:** **Retain Spatial/Temporal Domain-Decomposition PINN (`SPEC-3.3-GH-01`) as an explicitly documented Future Scope extension; do NOT force a last-minute unvalidated implementation into the release.**
- **Justification:**
  1. Single-network `HeatPINN` (`Case-0`, `1A`, `1B`, `2A`) and analytical step-lifted `StepLiftedHeatPINN` (`Case-2B`) already clear all canonical accuracy (`0.029%-0.305%` relative $L_2$) and Simpson energy conservation gates (`0.0018%-0.719%`) with `5/5 ALL PASS` on `reverify.py`.
  2. Introducing multi-subdomain XPINN/cPINN interface flux/temperature continuity penalties without full adaptive interface calibration, MMS/analytical verification, and energy conservation convergence benchmarking would risk regressing a verified scientific engine without an specification mandate.
  3. All documentation, UI, and presentation slides (`deliverables/THERMOSIM_AI_FINAL.pptx`) explicitly disclose `10/10 MUST-HAVE` complete and `10/11 GOOD-TO-HAVE` complete with `Domain-Decomposition Distributed PINN` marked cleanly as planned future work (`Case-2A`/`Case-2B` subdomain extension).
