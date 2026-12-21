import type { CaseDetailResponse, InitialConditionKind } from "../types/api";
import { computeDiffusivity, formatScientific, getPhysicalUnitLabels } from "../utils/formatting";
import type { BcDraft } from "../utils/simulationRequest";

interface DomainSchematicProps {
  dim: 1 | 2;
  customMode: boolean;
  isDimensionless: boolean;
  caseDetail: CaseDetailResponse | null;
  lx: number;
  ly: number;
  k: number;
  rho: number;
  cp: number;
  icKind: InitialConditionKind;
  t0: number;
  amp: number;
  cx: number;
  cy: number;
  sigma: number;
  bcs: Record<string, BcDraft>;
}

function formatBcShort(bc: BcDraft | undefined, uTemp: string, uFlux: string, uH: string): string {
  if (!bc) return "unset";
  if (bc.kind === "dirichlet") return `T = ${bc.value} ${uTemp}`;
  if (bc.kind === "neumann") {
    const q = Number(bc.value);
    return q === 0 ? "q'' = 0 (Adiabatic)" : `q'' = ${bc.value} ${uFlux}`;
  }
  return `h=${bc.h} ${uH}, T∞=${bc.t_inf} ${uTemp}`;
}

/** Side labels split onto two lines so they fit beside the plate at a readable size (R1-UI-3). */
function formatBcLines(bc: BcDraft | undefined, uTemp: string, uFlux: string, uH: string): string[] {
  if (!bc) return ["unset"];
  if (bc.kind === "dirichlet") return [`T = ${bc.value} ${uTemp}`];
  if (bc.kind === "neumann") return Number(bc.value) === 0 ? ["q'' = 0", "(Adiabatic)"] : [`q'' = ${bc.value}`, uFlux];
  return [`h = ${bc.h} ${uH}`, `T∞ = ${bc.t_inf} ${uTemp}`];
}

function bcStrokeColor(bc: BcDraft | undefined): string {
  if (!bc) return "var(--border-strong)";
  if (bc.kind === "dirichlet") return "var(--warn-fg)";
  if (bc.kind === "robin") return "var(--accent-fg)";
  return Number(bc.value) === 0 ? "var(--text-muted)" : "var(--pass-fg)";
}

export function DomainSchematic({
  dim,
  customMode,
  isDimensionless,
  caseDetail,
  lx,
  ly,
  k,
  rho,
  cp,
  icKind,
  t0,
  amp,
  cx,
  cy,
  sigma,
  bcs,
}: DomainSchematicProps) {
  const units = getPhysicalUnitLabels(isDimensionless);
  const alpha = computeDiffusivity(k, rho, cp);

  // Truthful canonical IC summary (Case-1B uses cosine T0=350+50cos(...) even if workspace form holds uniform defaults)
  const fmtBound = (v: number): string => (Number.isInteger(v) ? String(v) : String(Number(v.toFixed(2))));
  const manifestIc = !customMode ? caseDetail?.manifest.initial_temperature : undefined;
  const icSummary = manifestIc
    ? manifestIc.is_uniform
      ? `Uniform ${fmtBound(manifestIc.min)} ${units.temperature}`
      : manifestIc.description.includes(" in [")
        ? manifestIc.description
        : `${manifestIc.description} [${fmtBound(manifestIc.min)}..${fmtBound(manifestIc.max)} ${units.temperature}]`
    : icKind === "uniform"
      ? `Uniform T₀ = ${t0} ${units.temperature}`
      : icKind === "gaussian_hotspot"
        ? `Gaussian T₀=${t0}+${amp} (${units.temperature}), σ=${sigma} ${units.length}`
        : `Sinusoidal T₀=${t0}+${amp} (${units.temperature})`;

  const leftStr = formatBcShort(bcs.left, units.temperature, units.flux, units.h);
  const rightStr = formatBcShort(bcs.right, units.temperature, units.flux, units.h);
  const bottomStr = formatBcShort(bcs.bottom, units.temperature, units.flux, units.h);
  const topStr = formatBcShort(bcs.top, units.temperature, units.flux, units.h);
  const leftLines = formatBcLines(bcs.left, units.temperature, units.flux, units.h);
  const rightLines = formatBcLines(bcs.right, units.temperature, units.flux, units.h);

  const plateW = 180;
  const plateH = dim === 2 ? Math.max(90, Math.min(165, Math.round((plateW * Math.max(ly, 1e-6)) / Math.max(lx, 1e-6)))) : 52;
  const x0 = 155;
  const y0 = dim === 2 ? Math.round((210 - plateH) / 2) : 78;

  const isGaussianVisual = !manifestIc ? icKind === "gaussian_hotspot" : manifestIc.description.toLowerCase().includes("gaussian");
  const isCosineOrSineVisual =
    !manifestIc
      ? icKind === "sine"
      : manifestIc.description.toLowerCase().includes("cos") || manifestIc.description.toLowerCase().includes("sin");

  const spotX = x0 + Math.max(0.05, Math.min(0.95, lx > 0 ? cx / lx : 0.5)) * plateW;
  const spotY = y0 + plateH - Math.max(0.05, Math.min(0.95, ly > 0 ? cy / ly : 0.5)) * plateH;

  return (
    <div
      className="rounded-lg border p-3.5"
      style={{
        backgroundColor: "var(--bg-subtle)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
          Physical Domain &amp; Boundary Schematic ({dim}D)
        </span>
        <span className="mono-num text-[11px]" style={{ color: "var(--accent-fg)" }}>
          α = {alpha !== null ? `${formatScientific(alpha)} ${units.alpha}` : "—"}
        </span>
      </div>

      <svg
        viewBox="0 0 490 216"
        role="img"
        aria-label={`${dim}D thermal domain Lx=${lx} ${units.length}${dim === 2 ? `, Ly=${ly} ${units.length}` : ""}, initial condition ${icSummary}, left ${leftStr}, right ${rightStr}${dim === 2 ? `, top ${topStr}, bottom ${bottomStr}` : ""}`}
        className="mt-2 h-auto w-full max-w-[490px]"
      >
        <defs>
          <radialGradient id="ts-hotspot" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#f59e0b" stopOpacity="0.65" />
            <stop offset="60%" stopColor="#ea580c" stopOpacity="0.25" />
            <stop offset="100%" stopColor="#0284c7" stopOpacity="0.06" />
          </radialGradient>
          <linearGradient id="ts-wave" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#f59e0b" stopOpacity="0.45" />
            <stop offset="50%" stopColor="#0284c7" stopOpacity="0.18" />
            <stop offset="100%" stopColor="#f59e0b" stopOpacity="0.45" />
          </linearGradient>
        </defs>

        {/* Domain interior */}
        <rect
          x={x0}
          y={y0}
          width={plateW}
          height={plateH}
          rx={3}
          fill={isGaussianVisual ? "url(#ts-hotspot)" : isCosineOrSineVisual ? "url(#ts-wave)" : "var(--accent-bg)"}
          stroke="var(--border-strong)"
          strokeWidth={1}
        />

        {isGaussianVisual && (
          <circle
            cx={spotX}
            cy={dim === 2 ? spotY : y0 + plateH / 2}
            r={Math.max(8, Math.min(34, (sigma / Math.max(lx, 1e-6)) * plateW))}
            fill="none"
            stroke="var(--chart-line-ref)"
            strokeDasharray="3 2"
            strokeWidth={1.2}
          />
        )}

        {/* Active Boundary Edge Highlights */}
        <line x1={x0} y1={y0} x2={x0} y2={y0 + plateH} stroke={bcStrokeColor(bcs.left)} strokeWidth={4} />
        <line x1={x0 + plateW} y1={y0} x2={x0 + plateW} y2={y0 + plateH} stroke={bcStrokeColor(bcs.right)} strokeWidth={4} />
        {dim === 2 && (
          <>
            <line x1={x0} y1={y0} x2={x0 + plateW} y2={y0} stroke={bcStrokeColor(bcs.top)} strokeWidth={4} />
            <line x1={x0} y1={y0 + plateH} x2={x0 + plateW} y2={y0 + plateH} stroke={bcStrokeColor(bcs.bottom)} strokeWidth={4} />
          </>
        )}

        {/* Labels: hidden on phones, where the scaled SVG renders them at ~7.5 px (R2-03); the list below replaces them. */}
        <g className="max-sm:hidden">
        <text
          x={x0 + plateW / 2}
          y={y0 + plateH / 2 + 4}
          textAnchor="middle"
          fontSize="13"
          fontFamily="monospace"
          fill="var(--text-primary)"
        >
          {dim === 2 ? `Lx=${lx} × Ly=${ly} ${units.length}` : `Rod Length Lx = ${lx} ${units.length}`}
        </text>

        {/* Left & Right Labels */}
        <text x={x0 - 8} y={y0 + plateH / 2 - 12} textAnchor="end" fontSize="13" fontWeight="600" fill={bcStrokeColor(bcs.left)}>
          LEFT
        </text>
        <text x={x0 - 8} y={y0 + plateH / 2 + 5} textAnchor="end" fontSize="12.5" fontFamily="monospace" fill="var(--text-secondary)">
          {leftLines.map((ln, i) => (
            <tspan key={i} x={x0 - 8} dy={i === 0 ? 0 : 15}>
              {ln}
            </tspan>
          ))}
        </text>

        <text x={x0 + plateW + 8} y={y0 + plateH / 2 - 12} textAnchor="start" fontSize="13" fontWeight="600" fill={bcStrokeColor(bcs.right)}>
          RIGHT
        </text>
        <text x={x0 + plateW + 8} y={y0 + plateH / 2 + 5} textAnchor="start" fontSize="12.5" fontFamily="monospace" fill="var(--text-secondary)">
          {rightLines.map((ln, i) => (
            <tspan key={i} x={x0 + plateW + 8} dy={i === 0 ? 0 : 15}>
              {ln}
            </tspan>
          ))}
        </text>

        {/* Top & Bottom Labels (2D only) */}
        {dim === 2 && (
          <>
            <text x={x0 + plateW / 2} y={y0 - 7} textAnchor="middle" fontSize="12.5" fontFamily="monospace" fill="var(--text-secondary)">
              TOP: {topStr}
            </text>
            <text
              x={x0 + plateW / 2}
              y={y0 + plateH + 17}
              textAnchor="middle"
              fontSize="12.5"
              fontFamily="monospace"
              fill="var(--text-secondary)"
            >
              BOTTOM: {bottomStr}
            </text>
          </>
        )}
        </g>
      </svg>

      <dl className="mt-2 grid gap-1 text-xs sm:hidden" style={{ color: "var(--text-secondary)" }}>
        {[
          ["Domain", dim === 2 ? `Lx = ${lx} ${units.length} × Ly = ${ly} ${units.length}` : `Lx = ${lx} ${units.length}`, "var(--border-strong)"],
          ["Left", leftStr, bcStrokeColor(bcs.left)],
          ["Right", rightStr, bcStrokeColor(bcs.right)],
          ...(dim === 2
            ? [
                ["Top", topStr, bcStrokeColor(bcs.top)],
                ["Bottom", bottomStr, bcStrokeColor(bcs.bottom)],
              ]
            : []),
        ].map(([label, value, color]) => (
          <div key={label} className="flex gap-2">
            <dt className="w-16 shrink-0 border-l-[3px] pl-1.5 font-semibold" style={{ borderColor: color, color: "var(--text-primary)" }}>
              {label}
            </dt>
            <dd className="mono-num min-w-0 break-words">{value}</dd>
          </div>
        ))}
      </dl>

      <div className="mt-2 border-t pt-2 text-[11px]" style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}>
        <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
          Initial Field T₀:
        </span>{" "}
        <span className="mono-num">{icSummary}</span>
      </div>
    </div>
  );
}
