import { describe, expect, it } from "vitest";

// TASK 011 A-M-1: plotly.js v3 silently drops string-form `title` on axes/colorbars, hiding units on every plot.
const sources = import.meta.glob("../components/*.tsx", { query: "?raw", import: "default", eager: true }) as Record<
  string,
  string
>;

describe("Plotly layout titles", () => {
  it("scans the component sources", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(5);
  });

  it.each(Object.entries(sources))("%s uses object-form titles only", (_file, src) => {
    expect(src.match(/\btitle:\s*[`"']/g) ?? []).toEqual([]);
  });
});
