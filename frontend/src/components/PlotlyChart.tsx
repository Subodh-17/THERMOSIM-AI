import Plotly from "plotly.js-dist-min";
import { useEffect, useRef } from "react";
import type { ThemeMode } from "../types/api";
import { mergePlotlyThemeLayout, readInitialTheme } from "../utils/theme";

interface PlotlyChartProps {
  data: Record<string, unknown>[];
  layout: Record<string, unknown>;
  config?: Record<string, unknown>;
  theme?: ThemeMode;
  className?: string;
  testId?: string;
}

export function PlotlyChart({
  data,
  layout,
  config,
  theme,
  className = "h-[360px] w-full",
  testId,
}: PlotlyChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const activeTheme = theme ?? readInitialTheme();

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const themed = mergePlotlyThemeLayout({ uirevision: "thermosim-camera", ...layout }, activeTheme);
    // Narrow (phone) containers. shortcut: decided at render width, not on later resize; fine for phones, revisit for split panes.
    let mergedLayout: Record<string, unknown> = themed;
    let plotData = data;
    if (el.clientWidth > 0 && el.clientWidth < 640) {
      const margin: Record<string, unknown> = { ...(themed.margin as Record<string, unknown>) };
      mergedLayout = { ...themed, margin };
      // The always-visible touch modebar sat on top of the title (R1-UI-4): move the title below it.
      const title = themed.title as Record<string, unknown> | undefined;
      if (typeof title === "object" && title !== null) {
        margin.t = 84;
        mergedLayout.title = { ...title, yref: "container", y: 1, yanchor: "top", pad: { t: 40 } };
      }
      // A side colour bar took ~1/3 of the width and shrank equal-aspect maps (R2-02): put it under the plot.
      if (data.some((t) => t.colorbar && t.showscale !== false)) {
        plotData = data.map((t) => {
          if (!t.colorbar) return t;
          const bar = t.colorbar as Record<string, unknown>;
          const barTitle = bar.title as Record<string, unknown> | undefined;
          return {
            ...t,
            colorbar: {
              ...bar,
              orientation: "h",
              yref: "container",
              y: 0.01,
              yanchor: "bottom",
              ypad: 8,
              thickness: 12,
              len: 0.9,
              ...(barTitle ? { title: { ...barTitle, side: "bottom" } } : {}),
            },
          };
        });
        margin.b = 124;
        margin.r = 16;
        margin.l ??= 56;
      } else if (themed.legend && themed.showlegend !== false) {
        // Paper-relative legends overlapped the x-axis title on short phone plots (R2-04): pin to the container bottom.
        mergedLayout.legend = { ...(themed.legend as Record<string, unknown>), yref: "container", y: 0, yanchor: "bottom" };
        margin.b = Math.max(Number(margin.b ?? 0), 60 + 22 * data.length);
      }
    }

    const mergedConfig: Record<string, unknown> = {
      responsive: true,
      displaylogo: false,
      modeBarButtonsToRemove: ["lasso2d", "select2d"],
      ...config,
    };

    void Plotly.react(el, plotData, mergedLayout, mergedConfig).catch(() => undefined);
  }, [data, layout, config, activeTheme]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const ro =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(() => {
            try {
              Plotly.Plots.resize(el);
            } catch (error) {
              console.debug("The chart was resized before it was drawn", error);
            }
          })
        : null;
    ro?.observe(el);

    return () => {
      ro?.disconnect();
      try {
        Plotly.purge(el);
      } catch (error) {
        console.debug("The chart was removed before it was drawn", error);
      }
    };
  }, []);

  const titleText = (layout.title as { text?: string } | undefined)?.text;
  // Text alternative for the chart (figure keeps the modebar buttons reachable, unlike role="img").
  return (
    <div
      ref={containerRef}
      data-testid={testId}
      className={className}
      role="figure"
      aria-label={titleText ? `Chart: ${titleText}` : "Chart"}
    />
  );
}

export default PlotlyChart;
