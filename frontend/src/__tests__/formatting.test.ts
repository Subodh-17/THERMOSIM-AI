import { describe, expect, it } from "vitest";
import {
  computeDiffusivity,
  evidenceScopeLabel,
  executionModeLabel,
  formatIntEn,
  formatScientific,
  getPhysicalUnitLabels,
  isCaseDimensionless,
} from "../utils/formatting";

describe("formatting utilities (G-27)", () => {
  it("formats integers strictly in en-US Western grouping rather than Indian lakhs", () => {
    expect(formatIntEn(250000)).toBe("250,000");
    expect(formatIntEn(1030301)).toBe("1,030,301");
    expect(formatIntEn(54621)).toBe("54,621");
    expect(formatIntEn(1000)).toBe("1,000");
  });

  it("formats scientific numbers safely for non-finite, zero, mid-range, and tiny/huge values", () => {
    expect(formatScientific(NaN)).toBe("—");
    expect(formatScientific(Infinity)).toBe("—");
    expect(formatScientific(0)).toBe("0");
    expect(formatScientific(0.00011234)).toBe("1.123e-4");
    expect(formatScientific(45.6789)).toBe("45.68");
  });

  it("computes thermal diffusivity alpha = k / (rho * cp) and guards non-positive inputs", () => {
    const cuAlpha = computeDiffusivity(385, 8960, 385);
    expect(cuAlpha).toBeCloseTo(1 / 8960, 10);
    expect(computeDiffusivity(0, 8960, 385)).toBeNull();
    expect(computeDiffusivity(385, -1, 385)).toBeNull();
    expect(computeDiffusivity(385, 8960, 0)).toBeNull();
  });

  it("returns typographic SI units vs dimensionless units accurately", () => {
    expect(isCaseDimensionless("Dimensionless (normalized)")).toBe(true);
    expect(isCaseDimensionless("SI (m, s, K)")).toBe(false);
    expect(isCaseDimensionless(null)).toBe(false);

    const si = getPhysicalUnitLabels(false);
    expect(si.alpha).toBe("m²/s");
    expect(si.k).toBe("W/(m·K)");
    expect(si.rho).toBe("kg/m³");
    expect(si.cp).toBe("J/(kg·K)");
    expect(si.h).toBe("W/(m²·K)");
    expect(si.flux).toBe("W/m²");

    const dimless = getPhysicalUnitLabels(true);
    expect(dimless.alpha).toBe("dimensionless");
    expect(dimless.temperature).toBe("dimensionless");
  });
});

describe("enum display labels (TASK 011 A-L-1)", () => {
  it("humanizes known execution modes and evidence scopes", () => {
    expect(executionModeLabel("pinn_pretrained")).toBe("Pretrained PINN");
    expect(executionModeLabel("reference")).toBe("Reference solver");
    expect(evidenceScopeLabel("historical_canonical")).toBe("Historical canonical record");
    expect(evidenceScopeLabel("current_run")).toBe("This run");
  });

  it("passes unknown values through unchanged rather than hiding them", () => {
    expect(executionModeLabel("future_mode")).toBe("future_mode");
    expect(evidenceScopeLabel("future_scope")).toBe("future_scope");
  });
});
