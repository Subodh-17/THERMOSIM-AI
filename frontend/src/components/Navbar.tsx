import { Activity, Cpu, Flame, Gauge, Layers, Moon, SlidersHorizontal, Sun } from "lucide-react";
import type { HealthResponse, SystemInfoResponse, ThemeMode } from "../types/api";

export type ActiveTab = "overview" | "workspace" | "results" | "benchmarks";

interface NavbarProps {
  activeTab: ActiveTab;
  onSelectTab: (tab: ActiveTab) => void;
  health: HealthResponse | null;
  systemInfo: SystemInfoResponse | null;
  backendError: string | null;
  onRefreshHealth: () => void;
  hasResults: boolean;
  theme: ThemeMode;
  onToggleTheme: () => void;
}

export function Navbar({
  activeTab,
  onSelectTab,
  health,
  systemInfo,
  backendError,
  onRefreshHealth,
  hasResults,
  theme,
  onToggleTheme,
}: NavbarProps) {
  const navItems: { id: ActiveTab; label: string; icon: typeof Layers; disabled?: boolean }[] = [
    { id: "overview", label: "Overview", icon: Layers },
    { id: "workspace", label: "Simulation Workspace", icon: SlidersHorizontal },
    { id: "results", label: "Results & Visualisation", icon: Activity, disabled: !hasResults },
    { id: "benchmarks", label: "Benchmarks", icon: Gauge },
  ];

  const isConnected = Boolean(health && !backendError);

  return (
    <header
      className="sticky top-0 z-30 border-b backdrop-blur-sm"
      style={{
        backgroundColor: "var(--bg-header)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <div className="mx-auto flex max-w-[1480px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border"
            style={{
              backgroundColor: "var(--accent-bg)",
              borderColor: "var(--accent-border)",
              color: "var(--accent-fg)",
            }}
          >
            <Flame className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold tracking-wider" style={{ color: "var(--text-primary)" }}>
                THERMOSIM AI
              </span>
              <span
                className="rounded border px-1.5 py-0.5 text-[10px] font-semibold"
                style={{
                  backgroundColor: "var(--accent-bg)",
                  borderColor: "var(--accent-border)",
                  color: "var(--accent-fg)",
                }}
              >
                WCE PS3
              </span>
            </div>
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              PINN Heat Conduction &amp; Thermal Conservation Workbench
            </p>
          </div>
        </div>

        <nav aria-label="Main navigation" className="flex flex-wrap items-center gap-1.5">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                disabled={item.disabled}
                onClick={() => onSelectTab(item.id)}
                aria-current={active ? "page" : undefined}
                className="flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-45"
                style={
                  active
                    ? {
                        backgroundColor: "var(--accent-bg)",
                        borderColor: "var(--accent-border)",
                        color: "var(--accent-fg)",
                      }
                    : {
                        backgroundColor: "transparent",
                        borderColor: "transparent",
                        color: item.disabled ? "var(--text-muted)" : "var(--text-secondary)",
                      }
                }
              >
                <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="flex flex-wrap items-center gap-2">
          {systemInfo && (
            <div
              className="hidden items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] lg:flex"
              style={{
                backgroundColor: "var(--bg-subtle)",
                borderColor: "var(--border-subtle)",
                color: "var(--text-secondary)",
              }}
            >
              <Cpu className="h-3.5 w-3.5" style={{ color: "var(--accent-fg)" }} aria-hidden="true" />
              <span className="mono-num">
                {systemInfo.cuda_available ? systemInfo.cuda_device_name ?? "CUDA" : `${systemInfo.cpu_physical_cores}C CPU`}
              </span>
              <span style={{ color: "var(--border-strong)" }}>|</span>
              <span style={{ color: "var(--text-muted)" }}>TF32: {systemInfo.allow_tf32 ? "ON" : "OFF"}</span>
            </div>
          )}

          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            data-testid="theme-toggle-button"
            className="inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors"
            style={{
              backgroundColor: "var(--bg-subtle)",
              borderColor: "var(--border-subtle)",
              color: "var(--text-secondary)",
            }}
          >
            {theme === "dark" ? (
              <>
                <Sun className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Light</span>
              </>
            ) : (
              <>
                <Moon className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Dark</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={onRefreshHealth}
            title="Refresh backend connectivity status"
            className="flex items-center gap-2 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors"
            style={
              isConnected
                ? {
                    backgroundColor: "var(--pass-bg)",
                    borderColor: "var(--pass-border)",
                    color: "var(--pass-fg)",
                  }
                : {
                    backgroundColor: "var(--fail-bg)",
                    borderColor: "var(--fail-border)",
                    color: "var(--fail-fg)",
                  }
            }
          >
            <span
              className="h-2 w-2 rounded-full"
              style={{ backgroundColor: isConnected ? "var(--pass-fg)" : "var(--fail-fg)" }}
              aria-hidden="true"
            />
            <span>{isConnected && health ? `API v${health.app_version}` : "Backend Offline"}</span>
          </button>
        </div>
      </div>
    </header>
  );
}
