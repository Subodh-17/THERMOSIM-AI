import sampleJson from "../../public/samples/case-1b.json?raw";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";

vi.mock("../components/PlotlyChart", () => ({
  PlotlyChart: ({ testId, data }: { testId?: string; data: { y?: number[] }[] }) => (
    <div data-testid={testId}>{JSON.stringify(data[0]?.y?.slice(0, 3))}</div>
  ),
}));

function serveOnlyTheSample(status = 200) {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL) =>
      String(input).includes("/samples/")
        ? Promise.resolve(new Response(sampleJson, { status }))
        : Promise.reject(new TypeError("Failed to fetch")),
    ),
  );
}

describe("public sample result", () => {
  beforeEach(() => window.sessionStorage.clear());
  afterEach(() => vi.unstubAllGlobals());

  it("plays from the home page while signed out with the API unreachable", async () => {
    serveOnlyTheSample();
    render(<App />);
    const heroButtons = screen.getByRole("region", { name: "See how heat moves through metal" }).querySelectorAll("button");
    expect(heroButtons[0]).toHaveTextContent("View sample result");
    fireEvent.click(heroButtons[0]);

    expect(await screen.findByTestId("sample-label")).toHaveTextContent(
      "Precomputed result, recorded 14 December 2026. Not a live run.",
    );
    expect(screen.getByRole("heading", { name: "Insulated steel rod, hot at one end" })).toBeInTheDocument();
    const firstFrame = screen.getByTestId("sample-profile-plot").textContent;
    fireEvent.click(screen.getByRole("button", { name: "Play animation" }));
    await waitFor(() => expect(screen.getByTestId("sample-profile-plot").textContent).not.toBe(firstFrame), { timeout: 3000 });
    expect(screen.getByTestId("sample-label")).toBeInTheDocument();
  });

  it("says so when the sample file cannot be loaded", async () => {
    serveOnlyTheSample(404);
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "View sample result" }));
    expect(await screen.findByText(/sample result could not be loaded/i)).toBeInTheDocument();
  });
});
