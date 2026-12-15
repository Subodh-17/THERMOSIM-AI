# TASK 005B — Pre-Implementation & Frontend Architecture Report

**Date:** 2026-12-15  
**Project:** THERMOSIM AI (WCE Hackathon 2027 Problem Statement 3)  
**Scope:** Preflight safety verification and modular React + TypeScript frontend architecture consuming the validated Task 005A FastAPI backend without duplicating scientific physics in the browser.

---

## 1. Controlling Primary Source & Preflight Verification

1. **Original Problem Statement ([`WCE_Hackathon_2027_PS3.pdf`](file:///f:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf)) Inspection:**
   - Directly inspected both pages of the organizer PDF (`SHA-256: 7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`).
   - Exact GOOD-TO-HAVE (Optional) UI deliverables mapped to Task 005B:
     - **§3.2 Problem Focus / §3.4 GH-01:** PINN-based software application predicting temperature distribution and visualising predicted heat propagation.
     - **§3.3 GH-02 / §3.4 GH-02:** Interactive simulation inputs / controls for changing material properties, initial temperatures, or thermal boundary conditions.
     - **§3.3 GH-03 / §3.4 GH-03:** Animated or time-dependent visualisation of heat propagation.
     - **§3.3 GH-04 / §3.4 GH-05:** Multiple physical configurations (1D/2D geometries, materials, Dirichlet/Neumann/Robin BCs).
     - **§3.3 GH-05 / §3.4 GH-04:** Prediction comparison against available analytical or numerical reference solution.
     - **§3.3 GH-06:** Additional visualisation (2D/3D temperature plots and temperature profiles at selected locations).
   - Strict separation maintained: MUST-HAVE core engine items remain verified in `src/thermosim/{physics,pinn,reference,parallel}/` (`70 passed` in Task 005A) and UI conveniences/UX additions are labeled clearly outside organizer PDF wording.

2. **Environment & Repository Safety:**
   - Git branch: `master`, `HEAD = ce98ffbcadf2ffb91eb8095bd00d1014a994dcd0`; existing uncommitted Task 004F.5–005A changes preserved untouched; zero commits/pushes executed.
   - Node.js `v22.18.0`, npm `10.9.3`; no pre-existing frontend directory present in workspace.
   - Headless browser QA capability verified via `.venv` Playwright + `msedge` channel (`Launched chromium cleanly with channel=msedge`).

---

## 2. Technology Stack Selection

| Layer | Choice | Rationale |
|---|---|---|
| Core UI Framework | React 19 + TypeScript + Vite | Matches repository design preference (`ADR-003`), strict schema typing aligned directly with `TASK_005A_API_CONTRACT.md`, fast HMR & clean static bundle output. |
| Styling | Tailwind CSS v4 (`@tailwindcss/vite`) + custom dark tokens | Responsive desktop/tablet scientific layout (`#080d17` deep charcoal/navy surfaces, `#0f1726` bays, cyan `#38bdf8` accents, tabular monospace metrics) without bloated UI component frameworks or unnecessary gradients. |
| Scientific Visualisation | `plotly.js-dist-min` | Renders ALL required interactive plot families cleanly with exact physical axes & units: 2D heatmaps, 3D surface plots (`surface` for 2D fields), 1D space-time heatmaps, spatial slices, temporal curves, First-Law energy curves, boundary-flux bars, and side-by-side reference comparison / error heatmaps. |
| Icons | `lucide-react` | Minimal vector icons for simulation transport controls (play, pause, step, cancel), status pills, and navigation. |

---

## 3. Frontend Component & Data-Flow Architecture (`frontend/src/`)

```text
frontend/
  index.html
  package.json
  tsconfig.json
  vite.config.ts
  src/
    main.tsx
    index.css
    types/api.ts              # Strict TypeScript interfaces matching TASK 005A schemas
    api/client.ts             # Centralized fetch client (VITE_API_BASE_URL + structured ErrorResponse)
    components/
      Navbar.tsx              # Identity, live backend health pill, view tabs, keyboard nav
      OverviewDashboard.tsx   # System capabilities, canonical case cards, recent session runs
      SimulationWorkspace.tsx # Parameter editor, canonical-vs-custom guard, grid/budget checks
      PlotlyChart.tsx         # Managed Plotly wrapper (react/purge + ResizeObserver)
      VisualisationSuite.tsx  # Heatmap + 3D + Animation + Scientific Charts + Compare + Metadata/Export
    App.tsx                   # App state coordinator, responsible polling loop, cancel & error banners
```

### Key Integrity Safeguards
1. **Zero Client-Side Physics Fabrication:** Timeline animation steps strictly across real `[nt]` arrays returned by `/api/simulations/{id}/results` without intermediate interpolation or client-side PDE solving.
2. **Canonical Configuration Protection:** Selecting a canonical preset locks physical inputs in Canonical Mode; switching to Custom Mode explicitly flags unvalidated status (`scientifically_validated: false`) and routes execution cleanly to `reference` or bounded `pinn_train` (blocking `pinn_pretrained`).
3. **Null-Safe Scientific Reporting:** Missing comparison metrics (`delta_u_rel_diff_at_final === null` on `Case-1B`, `boundary_flux_mismatch === null` on reference runs) display explicit `N/A` explanations rather than misleading zeros.
