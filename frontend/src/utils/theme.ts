import type { ThemeMode } from "../types/api";

const STORAGE_KEY = "thermosim-theme";

export function readInitialTheme(): ThemeMode {
  if (typeof window === "undefined") return "dark";
  try {
    const attr = document.documentElement.dataset.theme;
    if (attr === "light" || attr === "dark") return attr;
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "light" || saved === "dark") return saved;
    if (window.matchMedia?.("(prefers-color-scheme: light)").matches) {
      return "light";
    }
  } catch (error) {
    console.warn("The saved theme could not be read", error);
  }
  return "dark";
}

export function applyTheme(theme: ThemeMode): void {
  if (typeof document === "undefined") return;
  document.documentElement.dataset.theme = theme;
  document.documentElement.classList.toggle("dark", theme === "dark");
  document.documentElement.classList.toggle("light", theme === "light");
  try {
    window.localStorage.setItem(STORAGE_KEY, theme);
  } catch (error) {
    console.warn("The theme will not be remembered", error);
  }
}

export interface PlotlyThemePalette {
  paperBg: string;
  plotBg: string;
  text: string;
  grid: string;
  linePrimary: string;
  lineRef: string;
  lineMuted: string;
  lineEnergy: string;
  lineError: string;
  hoverBg: string;
  hoverBorder: string;
}

export function getPlotlyPalette(theme: ThemeMode): PlotlyThemePalette {
  if (theme === "light") {
    return {
      paperBg: "#ffffff",
      plotBg: "#fafbfc",
      text: "#2a3039",
      grid: "#e1e4ea",
      linePrimary: "#1f5f9e",
      lineRef: "#a5620f",
      lineMuted: "#6b7480",
      lineEnergy: "#2a7d58",
      lineError: "#b33a46",
      hoverBg: "#ffffff",
      hoverBorder: "#9aa2ad",
    };
  }
  return {
    paperBg: "#14181d",
    plotBg: "#101317",
    text: "#bcc5d0",
    grid: "#252b33",
    linePrimary: "#7aaae0",
    lineRef: "#e0a85a",
    lineMuted: "#8e99a6",
    lineEnergy: "#5cc69b",
    lineError: "#ef8790",
    hoverBg: "#1a1f26",
    hoverBorder: "#3b4450",
  };
}

function mergeAxis(
  baseAxis: Record<string, unknown> | undefined,
  palette: PlotlyThemePalette,
): Record<string, unknown> | undefined {
  if (!baseAxis) {
    return { gridcolor: palette.grid, zerolinecolor: palette.grid, linecolor: palette.grid };
  }
  return {
    gridcolor: palette.grid,
    zerolinecolor: palette.grid,
    linecolor: palette.grid,
    tickfont: { color: palette.text, size: 12.5 },
    ...baseAxis,
  };
}

export function mergePlotlyThemeLayout(
  layout: Record<string, unknown>,
  theme: ThemeMode,
): Record<string, unknown> {
  const palette = getPlotlyPalette(theme);
  const rawScene = layout.scene as Record<string, unknown> | undefined;
  const themedScene = rawScene
    ? {
        ...rawScene,
        xaxis: mergeAxis(rawScene.xaxis as Record<string, unknown> | undefined, palette),
        yaxis: mergeAxis(rawScene.yaxis as Record<string, unknown> | undefined, palette),
        zaxis: mergeAxis(rawScene.zaxis as Record<string, unknown> | undefined, palette),
      }
    : undefined;

  return {
    paper_bgcolor: palette.paperBg,
    plot_bgcolor: palette.plotBg,
    font: {
      color: palette.text,
      family: '"Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, sans-serif',
      size: 13,
    },
    hoverlabel: {
      bgcolor: palette.hoverBg,
      bordercolor: palette.hoverBorder,
      font: { color: palette.text, family: '"Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif', size: 13 },
    },
    margin: { t: 44, r: 24, b: 54, l: 62 },
    ...layout,
    xaxis: mergeAxis(layout.xaxis as Record<string, unknown> | undefined, palette),
    yaxis: mergeAxis(layout.yaxis as Record<string, unknown> | undefined, palette),
    ...(themedScene ? { scene: themedScene } : {}),
  };
}
