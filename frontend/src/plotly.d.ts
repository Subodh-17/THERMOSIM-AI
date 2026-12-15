declare module "plotly.js-dist-min" {
  export interface PlotlyHTMLElement extends HTMLElement {
    data: unknown[];
    layout: Record<string, unknown>;
  }
  export function react(
    root: HTMLElement | string,
    data: Record<string, unknown>[],
    layout?: Record<string, unknown>,
    config?: Record<string, unknown>,
  ): Promise<PlotlyHTMLElement>;
  export function purge(root: HTMLElement | string): void;
  export const Plots: {
    resize(root: HTMLElement | string): void;
  };
}
