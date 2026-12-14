# THERMOSIM AI

**WCE Hackathon 2027 — Problem Statement 3:** *AI-Based Prediction of Heat Transfer and Temperature Distribution*

THERMOSIM AI is a Physics-Informed Neural Network (PINN) engineering workbench designed to predict transient heat conduction and temperature distribution across space and time, enforce material physics and energy conservation, accelerate computation via CPU/GPU parallelism, and visualize heat propagation against verified analytical and numerical reference solutions.

> **Current Project Stage:** Phase 3.5 Independent Scientific & Reproducibility Audit (Physics core and analytical/Crank-Nicolson reference solvers verified; PINN implementation awaits Phase 4 approval).

## Quick Bootstrap (Python 3.11 + CUDA 13.0)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m pytest
# On non-RTX-5070 / CPU-only hosts:
.\.venv\Scripts\python.exe -m pytest -m "not hardware"
```

---

## Documentation Index

| Document | Purpose |
|---|---|
| [WCE_Hackathon_2027_PS3.pdf](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) | Original organizer problem statement (source of truth, unmodified) |
| [TASK_001_INITIALIZATION_REPORT.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_001_INITIALIZATION_REPORT.md) | Master Phase 1 initialization report synthesizing all 11 required deliverables |
| [PS3_REQUIREMENTS_TRACEABILITY.md](file:///F:/wce%202027%20thermosim%20AI/docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md) | Full requirement-by-requirement traceability matrix (MUST-HAVE vs GOOD-TO-HAVE) |
| [ENVIRONMENT_AUDIT.md](file:///F:/wce%202027%20thermosim%20AI/reports/ENVIRONMENT_AUDIT.md) | Read-only verified hardware, CUDA, Python environment, and tool audit |
| [RESEARCH_PLAN.md](file:///F:/wce%202027%20thermosim%20AI/research/RESEARCH_PLAN.md) | 15-topic mathematical & PINN research plan grounded in PDF Section 3.6 |
| [MATHEMATICAL_RISK_REGISTER.md](file:///F:/wce%202027%20thermosim%20AI/research/MATHEMATICAL_RISK_REGISTER.md) | Numerical, physics, and parallel-parity risk register |
| [TECHNOLOGY_ASSESSMENT.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/TECHNOLOGY_ASSESSMENT.md) | Evaluation of 13 candidate technologies with recommendations & alternatives |
| [SYSTEM_ARCHITECTURE.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/SYSTEM_ARCHITECTURE.md) | Decoupled 13-layer system architecture proposal |
| [AI_TOOL_COORDINATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/architecture/AI_TOOL_COORDINATION.md) | Audited AI tool capabilities and role allocation / anti-collision rules |
| [VALIDATION_PLAN.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/VALIDATION_PLAN.md) | Scientific error metrics, energy conservation checks, and benchmark protocol |
| [PROJECT_CONTEXT.md](file:///F:/wce%202027%20thermosim%20AI/PROJECT_CONTEXT.md) | Core mission, invariants, and repository map |
| [DECISIONS.md](file:///F:/wce%202027%20thermosim%20AI/DECISIONS.md) | Architecture Decision Records (ADRs) |
| [PROGRESS.md](file:///F:/wce%202027%20thermosim%20AI/PROGRESS.md) | Milestone ledger |
| [TASK_PROMPT.md](file:///F:/wce%202027%20thermosim%20AI/TASK_PROMPT.md) | Next-milestone charter (`TASK 002`) |
