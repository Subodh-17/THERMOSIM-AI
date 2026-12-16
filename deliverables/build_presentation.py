"""Build the 15-slide WCE Hackathon 2027 PS3 presentation for THERMOSIM AI.

Output: deliverables/THERMOSIM_AI_WCE_2027_FINAL.pptx
Every number, provenance label, limitation, and asset traces directly to repository files.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
DELIV = ROOT / "deliverables"
ASSETS = DELIV / "presentation_assets"
CHARTS = ASSETS / "charts"
SHOTS = ASSETS / "screenshots"
OUT_PPTX = DELIV / "THERMOSIM_AI_WCE_2027_FINAL.pptx"

# Palette: Dark Graphite + Steel Blue + Semantic Badges
C_BG = RGBColor(0x0F, 0x14, 0x19)
C_PANEL = RGBColor(0x16, 0x1F, 0x2A)
C_PANEL_ALT = RGBColor(0x1C, 0x28, 0x36)
C_BORDER = RGBColor(0x2B, 0x37, 0x46)
C_FG = RGBColor(0xF1, 0xF5, 0xF9)
C_MUTED = RGBColor(0x94, 0xA3, 0xB8)
C_BLUE = RGBColor(0x38, 0xBD, 0xF8)
C_BLUE_DARK = RGBColor(0x1E, 0x3A, 0x5F)
C_GREEN = RGBColor(0x10, 0xB9, 0x81)
C_GREEN_BG = RGBColor(0x0F, 0x2E, 0x26)
C_AMBER = RGBColor(0xF5, 0x9E, 0x0B)
C_AMBER_BG = RGBColor(0x33, 0x24, 0x0F)
C_PURPLE = RGBColor(0xA8, 0x55, 0xF7)
C_RED = RGBColor(0xF8, 0x71, 0x71)

FONT_MAIN = "Segoe UI"
FONT_MONO = "Consolas"
TOTAL_SLIDES = 15


def set_bg(slide) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = C_BG


def add_rect(slide, x: float, y: float, w: float, h: float, fill: RGBColor = C_PANEL, border: RGBColor | None = C_BORDER, rounded: bool = True, border_pt: float = 1.0):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded:
        try:
            shp.adjustments[0] = 0.04
        except Exception:
            pass
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if border is not None:
        shp.line.color.rgb = border
        shp.line.width = Pt(border_pt)
    else:
        shp.line.fill.background()
    return shp


def add_textbox(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    *,
    font_size: float = 12,
    bold: bool = False,
    color: RGBColor = C_FG,
    font_name: str = FONT_MAIN,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.15,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    run = p.add_run()
    run.text = text
    run.font.name = font_name
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = color
    return tb


def add_bullets(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    items: list[tuple[str, str]],
    *,
    font_size: float = 11.5,
    lead_color: RGBColor = C_BLUE,
    body_color: RGBColor = C_FG,
    space_after: float = 6,
) -> None:
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.15
        if lead:
            r1 = p.add_run()
            r1.text = f"{lead}: " if not lead.endswith((".", ":", "—")) else f"{lead} "
            r1.font.name = FONT_MAIN
            r1.font.size = Pt(font_size)
            r1.font.bold = True
            r1.font.color.rgb = lead_color
        r2 = p.add_run()
        r2.text = body
        r2.font.name = FONT_MAIN
        r2.font.size = Pt(font_size)
        r2.font.color.rgb = body_color


def add_pill(slide, x: float, y: float, w: float, h: float, text: str, *, fill: RGBColor = C_BLUE_DARK, border: RGBColor = C_BLUE, color: RGBColor = C_BLUE, font_size: float = 9.5):
    shp = add_rect(slide, x, y, w, h, fill=fill, border=border, rounded=True, border_pt=1.0)
    tf = shp.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.01)
    tf.margin_bottom = Inches(0.01)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = text
    r.font.name = FONT_MAIN
    r.font.size = Pt(font_size)
    r.font.bold = True
    r.font.color.rgb = color
    return shp


def add_header_footer(slide, slide_num: int, kicker: str, title: str, footer_note: str) -> None:
    set_bg(slide)
    add_textbox(slide, 0.50, 0.20, 4.5, 0.24, kicker.upper(), font_size=9.5, bold=True, color=C_BLUE)
    add_textbox(slide, 0.50, 0.44, 12.33, 0.45, title, font_size=22, bold=True, color=C_FG)
    line = add_rect(slide, 0.50, 0.94, 12.33, 0.018, fill=C_BORDER, border=None, rounded=False)
    line.line.fill.background()

    foot_line = add_rect(slide, 0.50, 7.06, 12.33, 0.012, fill=C_BORDER, border=None, rounded=False)
    foot_line.line.fill.background()
    add_textbox(slide, 0.50, 7.11, 10.80, 0.28, footer_note, font_size=8.8, color=C_MUTED)
    add_textbox(slide, 11.40, 7.11, 1.43, 0.28, f"{slide_num} / {TOTAL_SLIDES}", font_size=9.0, bold=True, color=C_BLUE, align=PP_ALIGN.RIGHT)


def set_notes(slide, notes_text: str) -> None:
    notes_slide = slide.notes_slide
    notes_slide.notes_text_frame.text = notes_text


def add_card(slide, x: float, y: float, w: float, h: float, title: str, items: list[tuple[str, str]], *, accent: RGBColor = C_BLUE, font_size: float = 11.0, space_after: float = 5):
    add_rect(slide, x, y, w, h, fill=C_PANEL, border=C_BORDER)
    bar = add_rect(slide, x, y, w, 0.06, fill=accent, border=None, rounded=False)
    bar.line.fill.background()
    add_textbox(slide, x + 0.16, y + 0.14, w - 0.32, 0.34, title, font_size=13.5, bold=True, color=accent)
    add_bullets(slide, x + 0.16, y + 0.52, w - 0.32, h - 0.62, items, font_size=font_size, lead_color=C_FG, body_color=C_MUTED, space_after=space_after)


def add_image_framed(slide, path: Path, x: float, y: float, w: float, h: float, caption: str | None = None) -> None:
    add_rect(slide, x, y, w, h, fill=C_PANEL, border=C_BORDER)
    cap_h = 0.30 if caption else 0.0
    pad = 0.07
    avail_w = w - 2 * pad
    avail_h = h - 2 * pad - cap_h
    with Image.open(path) as im:
        iw, ih = im.size
    aspect = iw / max(ih, 1)
    if avail_w / max(avail_h, 1e-6) > aspect:
        draw_h = avail_h
        draw_w = draw_h * aspect
    else:
        draw_w = avail_w
        draw_h = draw_w / aspect
    pic_x = x + pad + (avail_w - draw_w) / 2.0
    pic_y = y + pad + (avail_h - draw_h) / 2.0
    slide.shapes.add_picture(str(path), Inches(pic_x), Inches(pic_y), width=Inches(draw_w), height=Inches(draw_h))
    if caption:
        add_textbox(slide, x + 0.10, y + h - cap_h - 0.02, w - 0.20, cap_h, caption, font_size=8.6, color=C_MUTED, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)


def style_table(table, col_widths: list[float], headers: list[str], rows: list[list[str]], *, font_size: float = 9.8, highlight_col: int | None = None) -> None:
    for idx, w in enumerate(col_widths):
        table.columns[idx].width = Inches(w)

    def _fmt_cell(cell, text: str, is_header: bool, row_idx: int, col_idx: int) -> None:
        cell.fill.solid()
        if is_header:
            cell.fill.fore_color.rgb = C_BLUE_DARK
        else:
            cell.fill.fore_color.rgb = C_PANEL if row_idx % 2 == 0 else C_PANEL_ALT
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.08)
        cell.margin_right = Inches(0.08)
        cell.margin_top = Inches(0.04)
        cell.margin_bottom = Inches(0.04)
        tf = cell.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        run = p.add_run()
        run.text = text
        run.font.name = FONT_MAIN
        run.font.size = Pt(font_size if not is_header else font_size + 0.4)
        run.font.bold = is_header or (col_idx == 0)
        if is_header:
            run.font.color.rgb = C_FG
        elif highlight_col is not None and col_idx == highlight_col:
            low = text.lower()
            if "reference-only" in low or "gap" in low:
                run.font.color.rgb = C_AMBER
            elif "caveat" in low:
                run.font.color.rgb = C_AMBER
            elif "validated" in low or "pass" in low:
                run.font.color.rgb = C_GREEN
            else:
                run.font.color.rgb = C_FG
        else:
            run.font.color.rgb = C_FG if col_idx == 0 else C_MUTED

    for c_idx, h_text in enumerate(headers):
        _fmt_cell(table.cell(0, c_idx), h_text, True, 0, c_idx)
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            _fmt_cell(table.cell(r_idx + 1, c_idx), val, False, r_idx, c_idx)


def build_deck() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # ── SLIDE 1: Title Slide ─────────────────────────────────────────────────
    s1 = prs.slides.add_slide(blank_layout)
    set_bg(s1)
    add_pill(s1, 0.60, 0.52, 3.60, 0.34, "WCE HACKATHON 2027 · PROBLEM STATEMENT 3")
    add_pill(s1, 4.35, 0.52, 3.15, 0.34, "HYBRID INTEGRATION VERIFIED", fill=C_GREEN_BG, border=C_GREEN, color=C_GREEN)

    add_textbox(s1, 0.60, 1.10, 6.20, 0.72, "THERMOSIM AI", font_size=40, bold=True, color=C_FG)
    add_textbox(
        s1,
        0.60,
        1.86,
        6.10,
        1.10,
        "Physics-Informed Neural Network Workbench for 1D & 2D Transient Heat Conduction with First-Law Energy Conservation & Hybrid Cloud-to-GPU Execution",
        font_size=15,
        color=C_BLUE,
        line_spacing=1.22,
    )

    # 4 Hero KPI tiles
    kpis = [
        ("0.029% – 0.305%", "Rel L2 ΔT (reverify.py 5/5)", C_GREEN),
        ("0.0018% – 0.719%", "First-Law ε_E @ Nt=401", C_GREEN),
        ("84.06× / 19.61×", "CUDA Pred / Train (Hist. a181693)", C_AMBER),
        ("0 Listen Ports", "Outbound RTX 5070 + PG 18.6", C_BLUE),
    ]
    for idx, (val, lbl, col) in enumerate(kpis):
        col_x = 0.60 + (idx % 2) * 3.02
        row_y = 3.25 + (idx // 2) * 1.15
        add_rect(s1, col_x, row_y, 2.86, 0.98, fill=C_PANEL, border=C_BORDER)
        add_textbox(slide=s1, x=col_x + 0.14, y=row_y + 0.12, w=2.58, h=0.42, text=val, font_size=17, bold=True, color=col)
        add_textbox(slide=s1, x=col_x + 0.14, y=row_y + 0.56, w=2.58, h=0.34, text=lbl, font_size=9.5, color=C_MUTED)

    add_textbox(
        s1,
        0.60,
        5.68,
        6.00,
        0.95,
        "Verified Release Targets: LOCAL SCIENTIFIC DEMO READY & HYBRID INTEGRATION VERIFIED\n"
        "Repository: f:\\wce 2027 thermosim AI (master) · Author: Subodh-17 · Organizer PDF SHA-256: 7011a8e7…b35cf",
        font_size=9.8,
        color=C_MUTED,
        line_spacing=1.30,
    )
    add_image_framed(s1, SHOTS / "ui_results_2d.png", 6.82, 1.50, 5.98, 4.30, "Live React 19 + Plotly UI: Case-2B StepLiftedHeatPINN on NVIDIA RTX 5070 Laptop GPU")
    add_textbox(s1, 0.60, 7.11, 10.80, 0.28, "Every metric shown traces to canonical checkpoints (fresh 2026-12-16) or explicitly tagged historical benchmarks (a181693).", font_size=8.8, color=C_MUTED)
    add_textbox(s1, 11.40, 7.11, 1.43, 0.28, f"1 / {TOTAL_SLIDES}", font_size=9.0, bold=True, color=C_BLUE, align=PP_ALIGN.RIGHT)
    set_notes(s1, "Welcome judges. THERMOSIM AI solves WCE Hackathon 2027 PS3: predicting transient heat conduction in solids while mathematically proving energy conservation and accelerating simulation on local CUDA GPUs.")

    # ── SLIDE 2: Problem Statement & Organizer Requirements ───────────────────
    s2 = prs.slides.add_slide(blank_layout)
    add_header_footer(s2, 2, "Problem Definition", "WCE Hackathon 2027 — PS3 Requirements & Compliance Scorecard", "Source: WCE_Hackathon_2027_PS3.pdf (§3.1–3.6) & REQUIREMENT_TRACEABILITY_MATRIX_TASK009.md")

    add_card(
        s2,
        0.50,
        1.15,
        5.95,
        3.55,
        "PS3 Mandatory Requirements (§3.3 & §3.4 — 10 / 10 PASS)",
        [
            ("Heat Conduction PINN", "Neural network constrained directly by ρ·c_p·∂T/∂t = ∇·(k∇T) + q‴ via autograd"),
            ("Materials & BCs", "Dirichlet (fixed T), Neumann (insulated/flux), Robin convection (−k∂T/∂n = h(T−T∞))"),
            ("First-Law Conservation", "Quantitative ΔU vs integrated boundary heat flow + source verification"),
            ("Temperature Prediction", "Full 1D & 2D transient distributions evaluated against verified analytical/FDM oracles"),
            ("Parallel Computation & Benchmarks", "Working parallel training (DDP/CUDA) & inference with latency, speedup, resource & accuracy telemetry"),
        ],
        accent=C_GREEN,
        font_size=10.8,
    )
    add_card(
        s2,
        6.68,
        1.15,
        6.15,
        3.55,
        "PS3 Optional Good-to-Have Features (10 / 11 Met)",
        [
            ("Interactive Application", "Web workbench with parameter sliders/inputs & bounded custom runs (labelled unvalidated)"),
            ("Heat Propagation Visualisation", "Animated 2D/3D Plotly surfaces, 1D space-time views, cross-sections & reference error maps"),
            ("Multiple Benchmarks & Provenance", "6 canonical cases (steel, copper, dimensionless) with full parameter/SHA-256 manifests"),
            ("Explicit Gap — GH-01 Domain Decomposition", "Spatial/temporal domain-decomposition Distributed PINN (XPINN/cPINN) is NOT implemented; sample-parallel DDP is distinct and honestly disclosed"),
        ],
        accent=C_AMBER,
        font_size=10.8,
    )

    add_rect(s2, 0.50, 4.90, 12.33, 1.95, fill=C_PANEL_ALT, border=C_BLUE)
    add_textbox(s2, 0.72, 5.05, 11.90, 0.32, "Verified Deliverable Scorecard Summary", font_size=13.5, bold=True, color=C_BLUE)
    add_bullets(
        s2,
        0.72,
        5.42,
        11.90,
        1.30,
        [
            ("MUST-HAVE Score", "10 / 10 verified across mathematical specs, automated tests, and canonical metrics (Case-0, 1A, 1B, 2A, 2B; Case-1C Reference-Only)"),
            ("GOOD-TO-HAVE Score", "10 / 11 delivered cleanly; Domain-Decomposition Distributed PINN remains documented future work (ADR-007)"),
            ("Framing, Data & Citations (§3.1, 3.2, 3.5, 3.6)", "5 / 5 met — ASME heat-transfer foundation, DeepXDE parity benchmark (Case-0), PDEBench & immutable manifests"),
        ],
        font_size=11.0,
        space_after=5,
    )
    set_notes(s2, "Highlight strict distinction between 10/10 MUST-HAVE items delivered and the single optional GOOD-TO-HAVE item (XPINN domain decomposition) intentionally deferred per ADR-007.")

    # ── SLIDE 3: Why Existing Approaches Fall Short ─────────────────────────
    s3 = prs.slides.add_slide(blank_layout)
    add_header_footer(s3, 3, "Motivation", "Why Existing Numerical & Black-Box ML Approaches Are Insufficient", "Source: SCIENTIFIC_METHODOLOGY.md & PROJECT_OVERVIEW.md")

    add_card(
        s3,
        0.50,
        1.15,
        3.90,
        5.65,
        "1. Classical Solvers (FDM / FEM)",
        [
            ("Strength", "Rigorous mathematical guarantees, conservation, and well-known convergence orders"),
            ("Bottleneck", "Every parameter change (k, h, geometry, IC) forces re-meshing and re-stepping from t = 0"),
            ("Interactive Latency", "2D/3D parameter sweeps on dense time grids become expensive for rapid engineering design exploration"),
            ("Our Role", "Kept as our verified independent reference oracle (Analytical & Rannacher Crank–Nicolson)"),
        ],
        accent=C_BLUE,
        font_size=11.0,
        space_after=8,
    )
    add_card(
        s3,
        4.72,
        1.15,
        3.90,
        5.65,
        "2. Pure Data-Driven ML Surrogates",
        [
            ("Strength", "Millisecond inference after offline training"),
            ("Critical Flaw — Physics Violations", "Unconstrained networks easily violate ∂T/∂t = α∇²T, boundary fluxes, and First-Law energy balance"),
            ("Data Hunger", "Requires thousands of expensive high-fidelity CFD/FEM trajectories upfront"),
            ("Silent Failure", "Low RMSE on average grid points hides severe local boundary or energy conservation errors"),
        ],
        accent=C_RED,
        font_size=11.0,
        space_after=8,
    )
    add_card(
        s3,
        8.94,
        1.15,
        3.89,
        5.65,
        "3. THERMOSIM AI (PINN + Oracle)",
        [
            ("Continuous Physics", "Embeds dimensionless PDE, IC, and Dirichlet/Neumann/Robin losses directly into autograd training"),
            ("Fast Inference", "0.0278 s CUDA compute on 1,000,000 points (84.06× vs seq_cpu in historical benchmark)"),
            ("Never Grade Ourselves", "Every canonical model is audited against analytical/Crank–Nicolson solutions & Simpson ΔU conservation"),
            ("Honest Guardrails", "Step singularities handled via erfc lifting; unvalidated custom runs are explicitly flagged"),
        ],
        accent=C_GREEN,
        font_size=11.0,
        space_after=8,
    )
    set_notes(s3, "Contrast classical solvers and unconstrained black-box neural nets against Physics-Informed Neural Networks backed by verified analytical/Crank-Nicolson oracles.")

    # ── SLIDE 4: Proposed Solution & System Innovations ─────────────────────
    s4 = prs.slides.add_slide(blank_layout)
    add_header_footer(s4, 4, "Proposed Solution", "THERMOSIM AI: End-to-End Physics-Informed Thermal Workbench", "Source: PROJECT_OVERVIEW.md, SYSTEM_ARCHITECTURE.md & TASK 019 Verification")

    add_card(
        s4,
        0.50,
        1.15,
        6.00,
        2.72,
        "Scientific Engine & Analytical Lifting",
        [
            ("Dimensionless Formulation", "Solves θ_t − Fo_max ∇̃²θ − q̃‴ = 0; prevents float32 precision loss around 400 K"),
            ("StepLiftedHeatPINN", "Analytic erfc boundary-step lift captures t→0⁺ singularities where vanilla MLPs fail"),
            ("Determinism & Precision", "allow_tf32=False, float64 L-BFGS finish, SHA-256 verified checkpoints"),
        ],
        accent=C_BLUE,
        font_size=10.8,
    )
    add_card(
        s4,
        6.83,
        1.15,
        6.00,
        2.72,
        "Verified Independent Oracle & Audit",
        [
            ("Closed-Form Analytical", "Exact eigenfunction & Fourier series for Case-0, Case-1A, Case-1B, Case-2A"),
            ("Sparse Crank–Nicolson", "scipy splu + 4 Rannacher half-steps (verified via MMS: 2nd-order convergence)"),
            ("8-Axis Validation Bar", "Reports IC error, BC flux, PDE residual, Simpson ε_E (Nt=401) & reference ΔT"),
        ],
        accent=C_GREEN,
        font_size=10.8,
    )
    add_card(
        s4,
        0.50,
        4.10,
        6.00,
        2.72,
        "High-Throughput Workbench & Binary Framing",
        [
            ("React 19 + Plotly UI", "Interactive 2D heatmaps, 3D surfaces, animation timeline, diff views & live benchmarks"),
            ("TSIM v1 Wire Protocol", "Binary float32 response shrinks 2.45 MB JSON payloads down to 544 KB (−77.8%)"),
            ("Parallel Execution", "Sample-parallel CPU threads/MP/DDP & RTX 5070 CUDA acceleration"),
        ],
        accent=C_AMBER,
        font_size=10.8,
    )
    add_card(
        s4,
        6.83,
        4.10,
        6.00,
        2.72,
        "Hybrid Cloud Control Plane + Outbound GPU",
        [
            ("Torch-Free Cloud API", "Lightweight FastAPI image runs auth, PostgreSQL jobs & CPU /compare without PyTorch"),
            ("Outbound-Only RTX 5070", "Windows GPU worker opens 0 inbound listening ports; authenticates via Ed25519 + nonces"),
            ("Presigned R2 Storage", "Direct encrypted upload/download with SHA-256 integrity checks & orphan reaper"),
        ],
        accent=C_PURPLE,
        font_size=10.8,
    )
    set_notes(s4, "Summarize the 4 architectural pillars: scientific accuracy/lifting, independent solver oracle, high-performance UI/binary transport, and torch-free hybrid cloud architecture.")

    # ── SLIDE 5: PINN & Scientific Formulation ──────────────────────────────
    s5 = prs.slides.add_slide(blank_layout)
    add_header_footer(s5, 5, "Scientific Methodology", "Governing PDE, Non-Dimensionalisation, PINN Loss & Oracle Verification", "Source: SCIENTIFIC_METHODOLOGY.md & MATHEMATICAL_SPECIFICATION.md (ADR-006, 010, 013, 017, 020, 025)")

    add_rect(s5, 0.50, 1.15, 12.33, 1.12, fill=C_PANEL_ALT, border=C_BLUE)
    add_textbox(s5, 0.72, 1.24, 11.90, 0.30, "Governing Transient Conduction & Dimensionless Scaling (ADR-006)", font_size=12.5, bold=True, color=C_BLUE)
    add_textbox(
        s5,
        0.72,
        1.56,
        11.90,
        0.58,
        "Physical PDE:  ρ · c_p · (∂T/∂t) = ∇ · (k ∇T) + q‴    |    α = k / (ρ c_p)    |    Robin BC:  −k (∂T/∂n) = h (T − T_∞),  Bi = hL / k\n"
        "Normalized:    r(x̃, t̃) = ∂θ/∂t̃ − Fo_max · ∇̃²θ − q̃‴ = 0    where  x̃ = x/L,  t̃ = t/t_max,  θ = (T − T_ref)/ΔT_ref,  Fo_max = α·t_max / L²",
        font_size=11.0,
        font_name=FONT_MONO,
        color=C_FG,
        line_spacing=1.28,
    )

    add_card(
        s5,
        0.50,
        2.45,
        6.00,
        4.38,
        "Neural Architectures & Training Discipline",
        [
            ("HeatPINN (Case-0, 1A, 1B, 2A)", "tanh MLP: 4×64 (1D) or 4×128 (2D); smooth spatial-temporal trial evaluation"),
            ("StepLiftedHeatPINN (Case-2B)", "Hard-embeds exact 1D semi-infinite erfc(x / 2√(αt)) step response; MLP learns only the smooth bounded remainder Δθ"),
            ("Composite Loss", "L = MSE_PDE(Sobol pts) + w_IC·MSE_IC + Σ w_BC·MSE_BC (Dirichlet/Neumann/Robin)"),
            ("Two-Stage Optimiser", "5,000–8,000 Adam steps followed by L-BFGS in float64 (Case-1A Adam-only per ADR-017)"),
            ("Reproducibility Lock", "allow_tf32=False + matmul 'highest' enforced at runtime; deterministic seeds + SHA-256"),
        ],
        accent=C_BLUE,
        font_size=10.6,
        space_after=6,
    )
    add_card(
        s5,
        6.83,
        2.45,
        6.00,
        4.38,
        "Independent Oracle Verification ('Never Wrong vs Wrong')",
        [
            ("Closed-Form Analytical Series", "Eigenvalue & separation-of-variables series verify Case-0, 1A, 1B & 2A"),
            ("Sparse Crank–Nicolson + Rannacher", "scipy splu matrix solver uses 4 Rannacher backward-Euler half-steps on discontinuous t=0 starts"),
            ("FDM MMS Gate (Before Judging PINNs)", "Rel L2 < 1e-4 (1D) & < 5e-4 (2D); observed spatial/temporal convergence order 1.90–2.10"),
            ("Analytical Parity Check", "FDM matches closed-form series to Rel L2 < 1e-3 (< 2e-3 on Case-1C step start)"),
            ("Energy Balance (ADR-020)", "Composite Simpson First-Law imbalance ε_E gated only after grid convergence at Nt = 401 vs 201"),
        ],
        accent=C_GREEN,
        font_size=10.6,
        space_after=6,
    )
    set_notes(s5, "Explain why dimensionless scaling avoids float32 ULP rounding around 400 K, how erfc step-lifting solves Case-2B, and why our FDM solver is independently MMS-verified before evaluating any PINN.")

    # ── SLIDE 6: Case-2B Heat Propagation & Core Architecture ───────────────
    s6 = prs.slides.add_slide(blank_layout)
    add_header_footer(s6, 6, "Physical Insight", "2D Thermal Evolution (Case-2B) & Scientific Invariants", "Source: experiments/pinn/outputs/Case-2B/fields.npz & reverify.py")

    add_image_framed(s6, CHARTS / "case2b_field_preview.png", 0.50, 1.15, 12.33, 4.15, "Canonical Case-2B StepLiftedHeatPINN (0.4 × 0.3 m steel plate): t=0 step left wall (350 K) + Gaussian hotspot diffusing toward insulated edges & right Robin (Bi=2.0)")

    invariants = [
        ("t = 20 s: Dual Transient Regime", "Gaussian peak (~400 K) diffuses radially while step-heated left Dirichlet edge penetrates smoothly via erfc lifting", C_BLUE),
        ("t = 200 s → 1000 s: Diffusion & Robin Cooling", "Central hotspot flattens while energy leaves monotonically through right convective boundary (h = 250 W/m²·K, T∞ = 300 K)", C_GREEN),
        ("Verified Post-Step First-Law Balance", "Full-interval ratio at t→0⁺ is singular (ΔU→0); gated post-step window (t ≥ 20 s) measures ε_E = 0.419% (< 1.5% gate)", C_AMBER),
    ]
    for idx, (head, desc, col) in enumerate(invariants):
        cx = 0.50 + idx * 4.18
        add_rect(s6, cx, 5.45, 3.97, 1.42, fill=C_PANEL, border=col)
        add_textbox(s6, cx + 0.14, 5.56, 3.69, 0.30, head, font_size=11.0, bold=True, color=col)
        add_textbox(s6, cx + 0.14, 5.88, 3.69, 0.90, desc, font_size=9.8, color=C_MUTED, line_spacing=1.18)
    set_notes(s6, "Walk through physical intuition in Case-2B across t=20s, 200s, and 1000s, explaining why step lifting plus post-step Simpson integration makes Case-2B scientifically sound.")

    # ── SLIDE 7: Six Canonical Benchmark Cases ──────────────────────────────
    s7 = prs.slides.add_slide(blank_layout)
    add_header_footer(s7, 7, "Benchmark Suite", "Six Canonical Benchmark Cases & Custom Simulation Guardrails", "Source: thermosim/physics/cases.py & CANONICAL_CASES.md (reverify.py fresh 2026-12-16)")

    tbl_shape = s7.shapes.add_table(7, 7, Inches(0.50), Inches(1.15), Inches(12.33), Inches(4.55))
    style_table(
        tbl_shape.table,
        col_widths=[1.05, 1.65, 3.05, 1.85, 1.25, 1.15, 2.33],
        headers=["Case", "Domain & Time", "IC & Boundary Conditions", "Model / Solver", "Rel L2 ΔT", "Gated ε_E", "Status / Provenance"],
        rows=[
            ["Case-0", "1D L=1, t=1\n(Dimless α=0.4)", "sin(πx) IC; 0 Dirichlet walls\n(DeepXDE parity case)", "HeatPINN\n4×64 · Analytical", "0.0468%", "0.0168%", "Validated (SHA ad97c249)"],
            ["Case-1A", "1D Steel\nL=0.2 m, 1000 s", "T₀=400 K; left insulated,\nright Robin Bi=2.0 (300 K)", "HeatPINN 4×64\n(Adam) · Analytical", "0.1998%", "0.7192%", "Validated w/ Caveat\n(L∞ 8.47 K @ t→0 Robin)"],
            ["Case-1B", "1D Steel\nL=0.5 m, 2000 s", "350+50cos(πx/L); adiabatic\nboth ends (ΔU=0 strict)", "HeatPINN\n4×64 · Analytical", "0.0294%", "0.0018%", "Validated (SHA 281d1f6f)"],
            ["Case-1C", "1D Copper\nL=0.5 m, 600 s", "T₀=300 K; left step 400 K,\nright 300 K fixed", "Crank–Nicolson\nOnly (No PINN)", "—", "—", "Reference-Only\n(Intentional Scope)"],
            ["Case-2A", "2D Steel Plate\n0.4×0.3 m, 1000 s", "sin·sin IC (300–400 K);\n300 K Dirichlet all 4 edges", "HeatPINN\n4×128 · Analytical", "0.0852%", "0.0400%", "Validated (SHA 4f3faa25)"],
            ["Case-2B", "2D Steel Plate\n0.4×0.3 m, 1000 s", "Gaussian IC; left step 350 K,\ntop/bot insulated, right Bi=2", "StepLiftedHeatPINN\n4×128 · CN Splu", "0.3052%", "0.4188%\n(t ≥ 20 s)", "Validated w/ Caveat\n(t→0⁺ flux singularity)"],
        ],
        font_size=9.5,
        highlight_col=6,
    )

    add_rect(s7, 0.50, 5.86, 12.33, 1.02, fill=C_PANEL_ALT, border=C_AMBER)
    add_textbox(s7, 0.70, 5.95, 11.90, 0.28, "Strict Scientific Guardrails: Case-1C & Interactive Custom Runs", font_size=11.5, bold=True, color=C_AMBER)
    add_textbox(
        s7,
        0.70,
        6.24,
        11.90,
        0.58,
        "• Case-1C is strictly Reference-Only (pre-trained PINN disabled; intentional scope boundary — future StepLiftedHeatPINN candidate).\n"
        "• Custom user simulations are resource-capped (<= 2,000 Adam steps, <= 4,096 collocation pts, <= 250k eval pts) and ALWAYS tagged UNVALIDATED.",
        font_size=10.2,
        color=C_FG,
        line_spacing=1.22,
    )
    set_notes(s7, "Explicitly point out Case-1C as Reference-Only and explain how custom UI runs are bounded and tagged unvalidated so interactive results are never confused with audited benchmarks.")

    # ── SLIDE 8: Validation & Scientific Accuracy ───────────────────────────
    s8 = prs.slides.add_slide(blank_layout)
    add_header_footer(s8, 8, "Verification Results (Fresh 2026-12-16)", "Canonical Accuracy & First-Law Energy Conservation Gates (5 / 5 PASS)", "Source: reverify.py -> reports/task019_evidence/reverify.json & RESULTS_AND_BENCHMARKS.md §1")

    add_image_framed(s8, CHARTS / "chart_accuracy.png", 0.50, 1.15, 6.05, 4.10, "FRESH 2026-12-16: All 5 canonical PINNs beat accuracy gates by 6.6×–69× margin")
    add_image_framed(s8, CHARTS / "chart_energy.png", 6.78, 1.15, 6.05, 4.10, "FRESH 2026-12-16: Converged Nt=401 Simpson First-Law energy balance passes every gate")

    add_rect(s8, 0.50, 5.42, 12.33, 1.46, fill=C_PANEL, border=C_GREEN)
    add_bullets(
        s8,
        0.70,
        5.52,
        11.90,
        1.25,
        [
            ("Deterministic Reproduction (Fresh 2026-12-16)", "reverify.py re-verified all 5 checkpoint SHA-256 digests and reproduced Rel L2 within <= 7.2e-9 and all RMSE / ε_E metrics within <= 1.2e-7"),
            ("Held-Out PDE Residual", "<= 2.2e-4 across unseen Sobol interior points on all 5 models (gate: < 0.01)"),
            ("Case-2B Accounting Transparency", "Full-interval 44.82% ratio near t→0⁺ (ΔU→0 singularity) is disclosed separately; fixed-scale imbalance is 1.16%, post-step (t ≥ 20 s) is 0.419%"),
        ],
        font_size=10.3,
        space_after=4,
    )
    set_notes(s8, "Stress that these accuracy and conservation numbers were re-evaluated fresh in this session on 2026-12-16 and reproduce stored metrics down to 1e-7 / 7e-9.")

    # ── SLIDE 9: GPU Acceleration & Parallel Speedup ────────────────────────
    s9 = prs.slides.add_slide(blank_layout)
    add_header_footer(s9, 9, "Parallel Benchmarks (Historical a181693)", "RTX 5070 CUDA, Multiprocessing & Multithreading Parallel Performance", "Source: HISTORICAL benchmarks commit a181693 (2026-12-15), 5 interleaved rotated rounds w/ bootstrap 95% CI (ADR-021)")

    add_image_framed(s9, CHARTS / "chart_pred_speedup.png", 0.50, 1.15, 6.05, 4.10, "HISTORICAL 2026-12-15: Case-2B 1M pts — CUDA 0.0278 s (84.06× compute / 72.83× E2E), Δθ <= 1.01e-6")
    add_image_framed(s9, CHARTS / "chart_train_speedup.png", 6.78, 1.15, 6.05, 4.10, "HISTORICAL 2026-12-15: Case-2B 50 steps — CUDA 2.06 s (19.61×) vs Gloo DDP-8 7.78 s compute (5.18×)")

    add_rect(s9, 0.50, 5.42, 12.33, 1.46, fill=C_PANEL, border=C_AMBER)
    add_bullets(
        s9,
        0.70,
        5.52,
        11.90,
        1.25,
        [
            ("Honest Provenance Separation", "Speedups above are HISTORICAL (2026-12-15, commit a181693) on Windows 11 + RTX 5070 Laptop GPU + 24P/32T CPU; never mixed silently with fresh tests"),
            ("Numerical Parity Under Parallelism", "thread_cpu (w8 6.09×, w16 7.38×) & mp_cpu (w8 5.52×, +4.12 s cold pool spawn) maintain 0.000 Δθ; CUDA keeps max|Δθ| <= 1.01e-6"),
            ("Short-Budget Training Caveat & Live Inference", "50-step training runs measure throughput (not final accuracy); fresh Phase 3 RTX 5070 worker runs completed Case-0 in 0.763 s and Case-2B in 1.160 s"),
        ],
        font_size=10.2,
        space_after=4,
    )
    set_notes(s9, "Clearly declare historical provenance (2026-12-15, commit a181693) for the multi-backend comparison charts, while noting fresh Phase 3 RTX 5070 job timings (0.763s Case-0, 1.160s Case-2B).")

    # ── SLIDE 10: Application UI — Overview & Workspace ─────────────────────
    s10 = prs.slides.add_slide(blank_layout)
    add_header_footer(s10, 10, "Frontend Application (1 / 2)", "Overview Portal & Locked Physics Simulation Workspace", "Live 1440×900 Playwright captures against React 19 + TypeScript + Tailwind + Vite bundle (0 axe WCAG AA violations)")

    add_image_framed(s10, SHOTS / "ui_overview.png", 0.50, 1.15, 6.05, 4.25, "Overview Dashboard: GPU telemetry, 6 benchmark cards & Reference-Only badge")
    add_image_framed(s10, SHOTS / "ui_workspace.png", 6.78, 1.15, 6.05, 4.25, "Simulation Workspace: Canonical parameter lock, live 2D SVG schematic & budget caps")

    add_rect(s10, 0.50, 5.56, 12.33, 1.32, fill=C_PANEL_ALT, border=C_BLUE)
    add_bullets(
        s10,
        0.70,
        5.65,
        11.90,
        1.14,
        [
            ("Guardrails Built into UI", "Canonical presets lock material properties, geometry & BCs (SHA-256 visible); switching to Custom immediately displays UNVALIDATED status"),
            ("Torch-Free Cloud Awareness", "Overview cleanly shows 'Torch-Free Cloud Control' when cloud API runs without local PyTorch, while PKCE Sign in/out sits in top navbar"),
            ("Accessibility & Quality Gate", "WCAG 2.0/2.1 A/AA 0 axe violations across 30 viewport captures; lazy-loaded Plotly chunk keeps initial JS bundle at ~98 kB gzipped"),
        ],
        font_size=10.3,
        space_after=4,
    )
    set_notes(s10, "Show judges how scientific integrity is built directly into the UI via locked presets, live boundary diagrams, evaluation point caps, and accessible design.")

    # ── SLIDE 11: Interactive Results, Reference Compare & Benchmarks ───────
    s11 = prs.slides.add_slide(blank_layout)
    add_header_footer(s11, 11, "Frontend Application (2 / 2)", "Visualisation Suite, Reference Comparison & Parallel Benchmark Lab", "Live 1440×900 Playwright captures showing Case-2B GPU run, PINN vs Reference comparison & sequential vs parallel lab")

    add_image_framed(s11, SHOTS / "ui_results_2d.png", 0.50, 1.25, 3.97, 3.10, "2D Heatmap / 3D Surface & 8-Axis Validation")
    add_image_framed(s11, SHOTS / "ui_results_compare.png", 4.68, 1.25, 3.97, 3.10, "PINN vs Reference Oracle & Diff Heatmap")
    add_image_framed(s11, SHOTS / "ui_benchmarks.png", 8.86, 1.25, 3.97, 3.10, "Benchmarks Tab: Sequential vs CUDA Live Runner")

    add_rect(s11, 0.50, 4.60, 12.33, 2.25, fill=C_PANEL, border=C_BORDER)
    add_textbox(s11, 0.70, 4.74, 11.90, 0.34, "Production Visualization & Performance Highlights", font_size=13.0, bold=True, color=C_BLUE)
    add_bullets(
        s11,
        0.70,
        5.12,
        11.90,
        1.60,
        [
            ("High-Efficiency Binary Streaming", "TSIM v1 Float32 payloads decode cleanly via TypedArrays into WebGL Plotly heatmaps & 3D surfaces (−77.8% wire size vs JSON)"),
            ("Fair Torch-Free Reference Comparison", "Cloud Control API executes analytical & Rannacher Crank–Nicolson reference solvers cleanly on CPU (/compare) even when PyTorch is absent"),
            ("Reproducible Provenance Export", "'Metadata & Export' exposes run IDs, checkpoint SHA-256 digests, Δt/Δx discretization, and machine-readable JSON provenance bundles"),
        ],
        font_size=10.8,
        space_after=6,
    )
    set_notes(s11, "Point out the 8-axis scientific status bar at top of Results, live PINN-vs-Reference diff plots, and the live benchmark tab.")

    # ── SLIDE 12: Hybrid Cloud Control API & Outbound RTX 5070 Worker ───────
    s12 = prs.slides.add_slide(blank_layout)
    add_header_footer(s12, 12, "Distributed Hybrid Architecture", "Torch-Free Cloud Control Plane + Outbound-Only Local RTX 5070 Execution", "Verified locally E2E on PostgreSQL 18.6 + OIDC PKCE + SigV4 Object Store + Detached Windows RTX 5070 Worker")

    add_image_framed(s12, CHARTS / "diagram_hybrid_arch.png", 0.50, 1.15, 12.33, 3.65)

    add_card(
        s12,
        0.50,
        4.95,
        6.00,
        1.93,
        "Cloud Control Plane (Zero GPU / Zero Torch)",
        [
            ("Image Hygiene", "Dockerfile.api installs zero PyTorch/CUDA packages (enforced by CI sys.modules['torch']=None test)"),
            ("Atomic Job Dispatch", "PostgreSQL FOR UPDATE OF j SKIP LOCKED guarantees safe concurrent multi-worker claims + lease expiry reaper"),
            ("Artifact Integrity", "Presigned S3/R2 PUTs validated against size caps, .npz decompression limit (<=32 MiB) & SHA-256"),
        ],
        accent=C_GREEN,
        font_size=9.9,
        space_after=3,
    )
    add_card(
        s12,
        6.83,
        4.95,
        6.00,
        1.93,
        "Verified Phase 3 E2E Metrics (PostgreSQL 18.6 + RTX 5070)",
        [
            ("Zero Inbound Surface", "Worker psutil check confirmed worker_listening_sockets_count = 0 across whole lifecycle"),
            ("Real GPU Execution", "Case-0 (0.763 s, rel_l2=0.000468, max|diff|=2.49e-8) & Case-2B (1.160 s, rel_l2=0.003052)"),
            ("Resilience Proven", "Cloud API survived full OS process restart cleanly & re-hydrated results from PostgreSQL + S3/R2"),
        ],
        accent=C_PURPLE,
        font_size=9.9,
        space_after=3,
    )
    set_notes(s12, "Explain why separating the torch-free control plane from the outbound-only RTX 5070 worker lets us host on free/lightweight CPU PaaS without exposing home PC ports.")

    # ── SLIDE 13: Security, Auth & Engineering Hardening ────────────────────
    s13 = prs.slides.add_slide(blank_layout)
    add_header_footer(s13, 13, "Security & Reliability", "Authentication, Worker Signing, Hardening & Honest Deployment Boundary", "Source: frontend/src/auth/pkceAuth.ts, src/thermosim/backend/{auth,hybrid_repo,hybrid_service}.py & TASK 019 Phase 4")

    add_card(
        s13,
        0.50,
        1.15,
        6.00,
        3.60,
        "User Authentication & Multi-Tenant Isolation",
        [
            ("OAuth2 PKCE S256", "Browser uses WebCrypto SHA-256 code challenge, single-use CSRF state & URL scrubbing"),
            ("JWKS Verification", "Cloud API validates RS256/ES256 JWTs with issuer, audience, exp/nbf checks & JWKS cache refresh"),
            ("Fail-Closed Default", "Unauthenticated users see public /cases only; /jobs, /results & /compare enforce 401/403 owner scoping"),
            ("No Dev Backdoor", "HS256 symmetric test tokens strictly rejected whenever hybrid_api mode is active"),
        ],
        accent=C_BLUE,
        font_size=10.6,
        space_after=6,
    )
    add_card(
        s13,
        6.83,
        1.15,
        6.00,
        3.60,
        "Worker Crypto, Anti-Replay & API Hardening",
        [
            ("Ed25519 Signed Requests", "Worker signs METHOD + PATH + BODY_SHA256 + TIMESTAMP + NONCE with asymmetric Ed25519 private key"),
            ("Atomic Nonce Anti-Replay", "PostgreSQL/SQLite unique nonce registry rejects any replayed signed request (HTTP 401)"),
            ("Idempotency & Orphan Cleanup", "Bounded retry idempotent /complete commits; cancelled/abandoned R2 objects queued & reaped cleanly"),
            ("Abuse Controls", "Sliding-window rate limiting (HTTP 429), 32 MiB .npz bomb cap, CORS allowlist & HSTS security headers"),
        ],
        accent=C_GREEN,
        font_size=10.6,
        space_after=6,
    )

    add_rect(s13, 0.50, 4.95, 12.33, 1.92, fill=C_AMBER_BG, border=C_AMBER)
    add_textbox(s13, 0.72, 5.05, 11.90, 0.30, "Honest Deployment & Security Boundary (Zero Exaggeration)", font_size=12.5, bold=True, color=C_AMBER)
    add_bullets(
        s13,
        0.72,
        5.38,
        11.90,
        1.40,
        [
            ("Verified Locally", "Full PostgreSQL 18.6 cluster + Playwright PKCE login + RTX 5070 GPU worker + orphan reaper + idempotency + rate limits all passed in automated tests"),
            ("Blocked External Gate", "Live public deployment (Supabase Auth, Render API, Cloudflare Pages/R2) is NOT yet provisioned — requires external account creation & secrets"),
            ("Local Mode Trade-Off", "THERMOSIM_DEPLOYMENT_MODE=local intentionally runs unauthenticated for zero-friction offline single-workstation lab use"),
        ],
        font_size=10.4,
        lead_color=C_FG,
        body_color=C_FG,
        space_after=4,
    )
    set_notes(s13, "Walk judges transparently through PKCE, JWKS, Ed25519 worker signing, nonce replay defense, and clearly separate locally verified security from unprovisioned public cloud infrastructure.")

    # ── SLIDE 14: Limitations & Future Scope ────────────────────────────────
    s14 = prs.slides.add_slide(blank_layout)
    add_header_footer(s14, 14, "Transparency & Roadmap", "Known Limitations, PS3 Scope Disclosure & Engineering Roadmap", "Source: LIMITATIONS_AND_FUTURE_WORK.md & TASK_019_PS3_SCOPE_CLOSURE.md")

    tbl14 = s14.shapes.add_table(7, 3, Inches(0.50), Inches(1.15), Inches(12.33), Inches(5.68))
    style_table(
        tbl14.table,
        col_widths=[3.10, 4.85, 4.38],
        headers=["Known Limitation / Scope Boundary", "Measured Detail & Honest Disclosure", "Planned Future Engineering / Research"],
        rows=[
            ["PS3-3.3-GH-01: Domain-Decomposition Distributed PINN", "Optional GOOD-TO-HAVE; NOT implemented. Existing Gloo DDP splits collocation samples, not physical subdomains.", "Implement XPINN / cPINN subdomain continuity losses on Case-2A & benchmark vs single-network HeatPINN."],
            ["Case-1C Reference-Only", "No pretrained PINN checkpoint shipped (100 K step singularity at t=0); Crank–Nicolson oracle active.", "Apply Case-2B analytical StepLiftedHeatPINN lifting and certify against Rel L2 & Simpson gates."],
            ["Case-2B t→0⁺ Step Discontinuity", "Full-interval energy ratio hits 44.82% as ΔU→0 (infinite step flux); gated post-step window t≥20 s is 0.419%.", "Time-graded collocation & quadrature refinement near t=0⁺ plus L-BFGS corner-transient tuning (Case-1A 8.47 K L∞)."],
            ["Custom Runs Unvalidated & Linear Physics", "Interactive custom solves are capped (<=2k steps / 4k pts) & flagged UNVALIDATED; constant isotropic k, ρ, c_p.", "Support background long-budget GPU queues with automated gate checks, k(T), orthotropic & 3D domains."],
            ["Public Cloud Deploy & Docker Daemon", "Dockerfile.api statically checked (0 torch deps), but live Docker build & public cloud hosts await user credentials.", "Provision Supabase + Neon/Postgres + R2 + Render + CF Pages using infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md."],
            ["Hardware & Clean-Machine Envelope", "Benchmarks measured on single Windows 11 laptop (RTX 5070 Laptop GPU); clean-machine install unexecuted.", "Add GitHub Actions self-hosted / clean Linux container benchmark matrix & pip-audit CI gating."],
        ],
        font_size=9.7,
    )
    set_notes(s14, "Proactively owning every limitation—especially XPINN vs DDP and Case-1C—demonstrates scientific maturity and matches every audit file in the repo.")

    # ── SLIDE 15: Demo Workflow, Acceptance Status & Impact ─────────────────
    s15 = prs.slides.add_slide(blank_layout)
    add_header_footer(s15, 15, "Conclusion & Demo Guide", "Live Demo Workflow, Release Readiness Classification & Impact", "Source: TASK_019_FINAL_ACCEPTANCE.md & TASK_019_FINAL_INDEPENDENT_REVIEW.md")

    add_card(
        s15,
        0.50,
        1.15,
        6.10,
        3.55,
        "5-Step Live Judge Demonstration Path",
        [
            ("1. Overview & Provenance", "Show GPU telemetry, 6 benchmark cards, Case-1C Reference-Only & Case-2B caveat badges"),
            ("2. Workspace Guardrails", "Select Case-2B (locked), inspect physical SVG preview; show custom mode flips badge to UNVALIDATED"),
            ("3. Execute & Stream", "Run Case-2B on CUDA (~1.16 s worker / ~0.5 s local warm) via TSIM binary Float32 stream"),
            ("4. Heat Propagation & Compare", "Animate 2D Gaussian + step diffusion, toggle 3D surface, run PINN vs Reference diff heatmap"),
            ("5. Hybrid Control Proof", "Show outbound-only RTX 5070 worker claiming from PostgreSQL 18.6 via Ed25519 w/ 0 open ports"),
        ],
        accent=C_BLUE,
        font_size=10.4,
        space_after=5,
    )
    add_card(
        s15,
        6.83,
        1.15,
        6.00,
        3.55,
        "Final Acceptance Classification & Impact",
        [
            ("LOCAL SCIENTIFIC DEMO READY", "PASS — 5/5 canonical checks pass, 250+ automated tests, 0 WCAG violations"),
            ("HYBRID INTEGRATION VERIFIED", "PASS — Live PG 18.6 + PKCE S256 + SigV4 R2 + RTX 5070 worker + API restart passed E2E"),
            ("CLOUD DEMO DEPLOYED", "BLOCKED BY EXTERNAL PREREQUISITE — Awaiting Supabase/Render/Cloudflare account & GitHub push approval"),
            ("Engineering Impact", "Bridges university thermal physics rigor, GPU speedup (84.06× hist. inference), and zero-port-exposure hybrid cloud security"),
        ],
        accent=C_GREEN,
        font_size=10.4,
        space_after=5,
    )

    add_rect(s15, 0.50, 4.90, 12.33, 1.98, fill=C_PANEL_ALT, border=C_GREEN)
    add_textbox(s15, 0.72, 5.02, 11.90, 0.34, "What Is Proven Today — No Unverified Claims", font_size=13.5, bold=True, color=C_GREEN)
    add_textbox(
        s15,
        0.72,
        5.40,
        11.90,
        1.35,
        "• Science: 10/10 PS3 MUST-HAVE met; 0.029%–0.305% Rel L2 & 0.0018%–0.719% Simpson First-Law energy balance verified fresh (2026-12-16).\n"
        "• Performance: 84.06× CUDA inference (historical a181693) & −77.8% TSIM binary payload compression; 1.16 s Case-2B live hybrid GPU round-trip.\n"
        "• Quality & Security: PostgreSQL 18.6 concurrency/recovery, WebCrypto PKCE, Ed25519 nonces, torch-free cloud API, and 17-module acyclic backend.",
        font_size=10.8,
        color=C_FG,
        line_spacing=1.28,
    )
    set_notes(s15, "Close strongly on verified numbers: 10/10 PS3 MUST-HAVE, fresh 5/5 scientific pass, live PostgreSQL 18.6 + RTX 5070 hybrid proof, and transparent readiness status.")

    prs.save(str(OUT_PPTX))
    print(f"Saved 15-slide presentation to {OUT_PPTX}")
    return OUT_PPTX


if __name__ == "__main__":
    build_deck()
