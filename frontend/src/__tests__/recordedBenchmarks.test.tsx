import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { RecordedBenchmarks } from "../components/RecordedBenchmarks";
import { RECORDED_BENCHMARKS } from "../data/recordedBenchmarks";

// IR-LOW-06: test the rendered copy and numbers, not just the data file. recordedBenchmarks.ts itself is
// pinned to the committed result files by tests/test_recorded_benchmarks_export.py.

afterEach(cleanup);

const fmtS = (s: number): string => (s < 0.1 ? `${(s * 1000).toFixed(1)} ms` : `${s.toFixed(s < 10 ? 3 : 2)} s`);
const fmtX = (x: number): string => `${x.toFixed(2)}×`;
const fmtPct = (v: number): string => `${(v * 100).toFixed(3)}%`;
const norm = (s: string | null): string => (s ?? "").replace(/\s+/g, " ").trim();

type Row = (typeof RECORDED_BENCHMARKS.parallel)[number];

function inRenderOrder(rows: Row[]): Row[] {
  const cases = [...new Set(rows.map((r) => r.case_id))];
  return cases.flatMap((c) => rows.filter((r) => r.case_id === c));
}

function region(name: RegExp): HTMLElement {
  return screen.getByRole("region", { name });
}

function expectRowsMatchEvidence(table: HTMLElement, rows: Row[]): void {
  const trs = within(table).getAllByRole("row").slice(1); // skip the header row
  const expected = inRenderOrder(rows);
  expect(trs).toHaveLength(expected.length);
  trs.forEach((tr, i) => {
    const r = expected[i];
    const cells = within(tr).getAllByRole("cell").map((c) => norm(c.textContent));
    expect(cells[2]).toBe(fmtS(r.compute_median_s));
    expect(cells[3]).toBe(`${fmtX(r.speedup_compute)} [${r.speedup_ci95[0].toFixed(2)}–${r.speedup_ci95[1].toFixed(2)}]`);
    expect(cells[4]).toBe(fmtX(r.speedup_e2e));
    expect(cells[5]).toBe(fmtPct(r.relative_l2_delta_t));
  });
}

describe("RecordedBenchmarks rendered evidence (IR-LOW-06)", () => {
  it("labels DDP as sample-parallel Gloo training and never as domain decomposition", () => {
    render(<RecordedBenchmarks />);
    const training = region(/^Training: data-parallel PINN training/);
    const trainingText = norm(training.textContent);
    expect(trainingText).toContain("sample parallelism");
    expect(trainingText).toContain("It does not split the spatial domain");

    const ddpRows = RECORDED_BENCHMARKS.parallel.filter((r) => r.mode.includes("ddp"));
    expect(ddpRows.length).toBeGreaterThan(0);
    expect(ddpRows.every((r) => r.category === "training")).toBe(true);
    const ddpCells = within(training).getAllByText(/^DDP × \d$/);
    expect(ddpCells).toHaveLength(ddpRows.length);
    for (const cell of ddpCells) {
      expect(norm(cell.closest("td")?.textContent ?? null)).toMatch(/^DDP × \d sample-parallel \(Gloo\)$/);
    }

    const inference = region(/^Inference: parallel prediction/);
    expect(norm(inference.textContent)).not.toMatch(/DDP|Gloo/);
    const dd = region(/^Spatial domain decomposition comparison/);
    expect(norm(dd.textContent)).not.toMatch(/DDP|Gloo|sample-parallel/);
  });

  it("keeps XPINN/cPINN experimental and separate from the production HeatPINN", () => {
    render(<RecordedBenchmarks />);
    const dd = region(/^Spatial domain decomposition comparison/);
    expect(within(dd).getByRole("heading", { level: 3 })).toHaveTextContent(
      "Spatial domain decomposition (experimental, not used in production)",
    );
    const text = norm(dd.textContent);
    expect(text).toContain("trained in one process on one GPU");
    expect(text).toContain("Production keeps the canonical HeatPINN");
    expect(text).toContain(`mean ± std over ${RECORDED_BENCHMARKS.domain_decomposition.xpinn.seeds} seeds`);
  });

  it("separates inference from training and shows the committed numbers row by row", () => {
    render(<RecordedBenchmarks />);
    const all = RECORDED_BENCHMARKS.parallel;
    expect(new Set(all.map((r) => r.category))).toEqual(new Set(["prediction", "training"]));
    expectRowsMatchEvidence(region(/^Inference: parallel prediction/), all.filter((r) => r.category === "prediction"));
    expectRowsMatchEvidence(region(/^Training: data-parallel PINN training/), all.filter((r) => r.category === "training"));

    const { xpinn, single_domain: single } = RECORDED_BENCHMARKS.domain_decomposition;
    const ddRows = within(region(/^Spatial domain decomposition comparison/)).getAllByRole("row").slice(1);
    const relL2 = within(ddRows[0]).getAllByRole("cell").map((c) => norm(c.textContent));
    expect(relL2).toEqual([
      "Rel. L2 (ΔT), lower is better",
      `${fmtPct(xpinn.rel_l2_delta_t.mean)} ± ${fmtPct(xpinn.rel_l2_delta_t.std)}`,
      `${fmtPct(single.rel_l2_delta_t.mean)} ± ${fmtPct(single.rel_l2_delta_t.std)}`,
    ]);
    const train = within(ddRows[1]).getAllByRole("cell").map((c) => norm(c.textContent));
    expect(train[1]).toBe(`${xpinn.training_time_s.mean.toFixed(2)} ± ${xpinn.training_time_s.std.toFixed(2)} s`);
    expect(train[2]).toBe(`${single.training_time_s.mean.toFixed(2)} ± ${single.training_time_s.std.toFixed(2)} s`);
    // The page's conclusion must agree with the numbers it shows.
    expect(single.rel_l2_delta_t.mean).toBeLessThan(xpinn.rel_l2_delta_t.mean);
    expect(single.training_time_s.mean).toBeLessThan(xpinn.training_time_s.mean);
  });

  it("names the committed source files and their hashes", () => {
    render(<RecordedBenchmarks />);
    const { parallel, domain_decomposition } = RECORDED_BENCHMARKS.sources;
    const text = norm(screen.getByRole("region", { name: /^Recorded Benchmark Evidence$/ }).textContent);
    expect(text).toContain(`${parallel.path} (SHA-256 ${parallel.sha256.slice(0, 12)}…)`);
    expect(text).toContain(`${domain_decomposition.path} (SHA-256 ${domain_decomposition.sha256.slice(0, 12)}…)`);
  });
});
