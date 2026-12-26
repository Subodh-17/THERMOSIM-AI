import { RECORDED_ACCURACY } from "../data/recordedAccuracy";

const INT_FORMATTER = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

export function formatIntEn(value: number): string {
  return INT_FORMATTER.format(Math.round(value));
}

/** "cpu (THERMOSIM server)": the device and, in hybrid mode, the machine that solved the run. */
export function deviceLabel(meta: { compute_device: string; executed_on?: "server" | "workstation" | null }): string {
  if (!meta.executed_on) return meta.compute_device;
  return `${meta.compute_device} (${meta.executed_on === "server" ? "THERMOSIM server" : "GPU workstation"})`;
}

export function formatScientific(value: number, sigFigs = 4): string {
  if (!Number.isFinite(value)) return "—";
  if (value === 0) return "0";
  const abs = Math.abs(value);
  if (abs >= 1e-3 && abs < 1e4) {
    return value.toPrecision(sigFigs);
  }
  return value.toExponential(sigFigs - 1);
}

export function computeDiffusivity(k: number, rho: number, cp: number): number | null {
  if (!(k > 0) || !(rho > 0) || !(cp > 0)) return null;
  return k / (rho * cp);
}

export interface PhysicalUnitLabels {
  k: string;
  rho: string;
  cp: string;
  alpha: string;
  length: string;
  time: string;
  temperature: string;
  flux: string;
  h: string;
}

export function getPhysicalUnitLabels(isDimensionless: boolean): PhysicalUnitLabels {
  if (isDimensionless) {
    return {
      k: "dimensionless",
      rho: "dimensionless",
      cp: "dimensionless",
      alpha: "dimensionless",
      length: "dimensionless",
      time: "dimensionless",
      temperature: "dimensionless",
      flux: "dimensionless",
      h: "dimensionless",
    };
  }
  return {
    k: "W/(m·K)",
    rho: "kg/m³",
    cp: "J/(kg·K)",
    alpha: "m²/s",
    length: "m",
    time: "s",
    temperature: "K",
    flux: "W/m²",
    h: "W/(m²·K)",
  };
}

export function isCaseDimensionless(unitsText: string | undefined | null): boolean {
  return Boolean(unitsText && unitsText.toLowerCase().startsWith("dimensionless"));
}

// TASK 011 A-L-1: human-readable labels for backend enums. The raw value stays in data, exports and tooltips.
const EXECUTION_MODE_LABELS: Record<string, string> = {
  pinn: "PINN",
  pinn_pretrained: "Pretrained PINN",
  pinn_train: "On-demand PINN training",
  reference: "Reference solver",
};

const EVIDENCE_SCOPE_LABELS: Record<string, string> = {
  current_run: "This run",
  historical_canonical: "Historical canonical record",
  hybrid: "Run + record",
  none: "No evidence",
};

export function executionModeLabel(mode: string): string {
  return EXECUTION_MODE_LABELS[mode] ?? mode;
}

export function evidenceScopeLabel(scope: string): string {
  return EVIDENCE_SCOPE_LABELS[scope] ?? scope;
}

/** Largest recorded PINN error of a canonical case and when it happens, e.g. "0.030 K at t = 890 s". */
export function formatLargestError(caseId: string): string {
  const a = RECORDED_ACCURACY[caseId];
  if (!a) return "not recorded";
  const unit = a.units === "dimensionless" ? "" : ` ${a.units}`;
  const when = a.l_inf_time === 0 ? "time zero" : `t = ${a.l_inf_time}${unit ? " s" : ""}`;
  return `${a.l_inf >= 1 ? a.l_inf.toFixed(2) : a.l_inf.toPrecision(2)}${unit} at ${when}`;
}
