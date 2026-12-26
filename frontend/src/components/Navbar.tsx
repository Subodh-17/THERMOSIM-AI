import { Activity, ChevronLeft, ChevronRight, Flame, Gauge, Layers, LogIn, LogOut, Moon, SlidersHorizontal, Sun, UserCheck } from "lucide-react";
import type { AuthSession } from "../auth/pkceAuth";
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import type { HealthResponse, SystemInfoResponse, ThemeMode } from "../types/api";

export type ActiveTab = "overview" | "workspace" | "results" | "benchmarks" | "sample";

interface NavbarProps {
  activeTab: ActiveTab;
  onSelectTab: (tab: ActiveTab) => void;
  health: HealthResponse | null;
  systemInfo: SystemInfoResponse | null;
  backendError: string | null;
  connectionState?: "connecting" | "waking" | "ready" | "reconnecting" | "unavailable";
  onRefreshHealth: () => void;
  hasResults: boolean;
  theme: ThemeMode;
  onToggleTheme: () => void;
  authSession?: AuthSession | null;
  authConfigured?: boolean;
  onSignIn?: () => void;
  onSignOut?: () => void;
}

export function Navbar({
  activeTab,
  onSelectTab,
  health,
  systemInfo,
  backendError,
  connectionState,
  onRefreshHealth,
  hasResults,
  theme,
  onToggleTheme,
  authSession = null,
  authConfigured = false,
  onSignIn,
  onSignOut,
}: NavbarProps) {
  const navItems: { id: ActiveTab; label: string; icon: typeof Layers; disabled?: boolean }[] = [
    { id: "overview", label: "Overview", icon: Layers },
    { id: "workspace", label: "Simulation Workspace", icon: SlidersHorizontal },
    { id: "results", label: "Results & Visualisation", icon: Activity, disabled: !hasResults },
    { id: "benchmarks", label: "Benchmarks", icon: Gauge },
  ];

  const isConnected = Boolean(health && !backendError);
  const navRef = useRef<HTMLElement | null>(null);
  const scrollTimerRef = useRef<number | null>(null);
  const [canScrollLeft, setCanScrollLeft] = useState(false);
  const [canScrollRight, setCanScrollRight] = useState(false);

  const updateScrollAffordance = useCallback(() => {
    const el = navRef.current;
    if (!el) return;
    const maxScroll = el.scrollWidth - el.clientWidth;
    setCanScrollLeft(el.scrollLeft > 2);
    setCanScrollRight(maxScroll > 2 && el.scrollLeft < maxScroll - 2);
  }, []);

  useEffect(() => {
    updateScrollAffordance();
    const el = navRef.current;
    if (!el) return;
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(updateScrollAffordance) : null;
    ro?.observe(el);
    window.addEventListener("resize", updateScrollAffordance);
    return () => {
      ro?.disconnect();
      window.removeEventListener("resize", updateScrollAffordance);
      if (scrollTimerRef.current !== null) {
        window.clearTimeout(scrollTimerRef.current);
      }
    };
  }, [updateScrollAffordance, hasResults]);

  useEffect(() => {
    const el = navRef.current;
    if (!el) return;
    const activeBtn = el.querySelector<HTMLElement>('[aria-current="page"]');
    activeBtn?.scrollIntoView?.({ behavior: "smooth", block: "nearest", inline: "center" });
    updateScrollAffordance();
  }, [activeTab, updateScrollAffordance]);

  const scrollTabsBy = (delta: number) => {
    const el = navRef.current;
    if (!el) return;
    el.scrollBy?.({ left: delta, behavior: "smooth" });
    if (typeof el.scrollBy !== "function") {
      el.scrollLeft = Math.max(0, el.scrollLeft + delta);
    }
    if (scrollTimerRef.current !== null) {
      window.clearTimeout(scrollTimerRef.current);
    }
    scrollTimerRef.current = window.setTimeout(() => {
      scrollTimerRef.current = null;
      updateScrollAffordance();
    }, 180);
  };

  const handleNavKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    const el = navRef.current;
    if (!el) return;
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft" && e.key !== "Home" && e.key !== "End") {
      return;
    }
    const buttons = Array.from(el.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"));
    if (buttons.length === 0) return;
    const currentIdx = buttons.findIndex((btn) => btn === document.activeElement);
    let nextIdx = currentIdx;
    if (e.key === "ArrowRight") nextIdx = currentIdx < 0 ? 0 : (currentIdx + 1) % buttons.length;
    else if (e.key === "ArrowLeft") nextIdx = currentIdx < 0 ? 0 : (currentIdx - 1 + buttons.length) % buttons.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = buttons.length - 1;
    e.preventDefault();
    const target = buttons[nextIdx];
    target.focus();
    target.scrollIntoView?.({ behavior: "smooth", block: "nearest", inline: "center" });
    updateScrollAffordance();
  };

  return (
    <header
      className="sticky top-0 z-30 border-b"
      style={{
        backgroundColor: "var(--bg-header)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <div className="mx-auto flex max-w-[1480px] flex-wrap items-center gap-x-3 gap-y-0 px-4 sm:gap-x-6 sm:px-6">
        <div className="flex h-14 shrink-0 items-center gap-2.5">
          <Flame className="h-5 w-5 shrink-0" style={{ color: "var(--accent-fg)" }} aria-hidden="true" />
          <div className="leading-tight">
            <span className="text-[15px] font-semibold tracking-wide" style={{ color: "var(--text-primary)" }}>
              THERMOSIM AI
            </span>
            <p className="hidden text-xs 2xl:block" style={{ color: "var(--text-muted)" }}>
              Physics-Informed Heat Transfer Simulation
            </p>
          </div>
        </div>

        <div
          className="relative order-last -mx-4 flex w-[calc(100%+2rem)] min-w-0 items-center overflow-hidden border-t sm:-mx-6 sm:w-[calc(100%+3rem)] lg:order-none lg:mx-0 lg:w-auto lg:flex-1 lg:border-t-0"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          {/* Arrows render only while the tabs overflow (also on desktop, where Sign-in can squeeze the nav at 1024–1070 px).
              They overlay the nav's edges instead of taking flex space, so showing one never narrows the nav and
              cannot itself keep the overflow alive (IR-LOW-04 hysteresis). */}
          {canScrollLeft && (
            <button
              type="button"
              data-testid="nav-scroll-left"
              aria-label="Scroll navigation tabs left"
              onClick={() => scrollTabsBy(-160)}
              className="absolute inset-y-0 left-0 z-10 flex w-11 items-center justify-center border-r transition-colors"
              style={{
                backgroundColor: "var(--bg-header)",
                borderColor: "var(--border-subtle)",
                color: "var(--text-primary)",
              }}
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
          <nav
            ref={navRef}
            aria-label="Main navigation"
            onScroll={updateScrollAffordance}
            onKeyDown={handleNavKeyDown}
            className="scrollbar-none flex min-w-0 flex-1 scroll-px-11 items-stretch gap-1 overflow-x-auto px-3 sm:px-5 lg:px-0"
          >
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                disabled={item.disabled}
                title={item.disabled ? "Run a simulation, or open one from Session History, first" : undefined}
                onClick={() => onSelectTab(item.id)}
                aria-current={active ? "page" : undefined}
                className="-mb-px flex h-11 shrink-0 items-center gap-1.5 border-b-2 px-2.5 text-[13px] font-medium whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-50 lg:h-14"
                style={{
                  borderColor: active ? "var(--accent-fg)" : "transparent",
                  color: active ? "var(--text-primary)" : item.disabled ? "var(--text-muted)" : "var(--text-secondary)",
                }}
              >
                <Icon className="h-4 w-4 shrink-0" style={active ? { color: "var(--accent-fg)" } : undefined} aria-hidden="true" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
          {canScrollRight && (
            <button
              type="button"
              data-testid="nav-scroll-right"
              aria-label="Scroll navigation tabs right"
              onClick={() => scrollTabsBy(160)}
              className="absolute inset-y-0 right-0 z-10 flex w-11 items-center justify-center border-l transition-colors"
              style={{
                backgroundColor: "var(--bg-header)",
                borderColor: "var(--border-subtle)",
                color: "var(--text-primary)",
                boxShadow: "-8px 0 12px -8px rgba(0,0,0,0.35)",
              }}
            >
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
        </div>

        <div className="ml-auto flex h-14 items-center gap-2">
          {(systemInfo?.deployment_mode === "hybrid_api" || authSession !== null) && (
            authSession ? (
              <div className="flex items-center gap-1.5">
                <span
                  data-testid="auth-user-badge"
                  title={authSession.subject ?? undefined}
                  className="hidden items-center gap-1.5 rounded border px-2 py-1 text-xs font-medium sm:inline-flex"
                  style={{
                    backgroundColor: "var(--bg-elevated)",
                    borderColor: "var(--border-subtle)",
                    color: "var(--text-primary)",
                  }}
                >
                  <UserCheck className="h-3.5 w-3.5" style={{ color: "var(--pass-fg)" }} aria-hidden="true" />
                  <span className="max-w-[140px] truncate">{authSession.email ?? authSession.subject ?? "Signed in"}</span>
                  {authSession.role && (
                    <span
                      className="rounded border px-1 text-[10px] uppercase"
                      style={{ borderColor: "var(--border-strong)", color: "var(--text-muted)" }}
                    >
                      {authSession.role}
                    </span>
                  )}
                </span>
                {onSignOut && (
                  <button
                    type="button"
                    data-testid="auth-signout-button"
                    onClick={onSignOut}
                    aria-label="Sign out"
                    className="inline-flex h-11 items-center gap-1.5 rounded border px-2.5 text-xs font-medium transition-colors sm:h-8"
                    style={{
                      backgroundColor: "transparent",
                      borderColor: "var(--border-subtle)",
                      color: "var(--text-secondary)",
                    }}
                  >
                    <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                    <span className="hidden sm:inline">Sign out</span>
                  </button>
                )}
              </div>
            ) : authConfigured && onSignIn ? (
              <button
                type="button"
                data-testid="auth-signin-button"
                onClick={onSignIn}
                className="inline-flex h-11 items-center gap-1.5 rounded border px-2.5 text-xs font-medium transition-colors sm:h-8"
                style={{
                  backgroundColor: "var(--accent-bg)",
                  borderColor: "var(--accent-border)",
                  color: "var(--accent-fg)",
                }}
              >
                <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Sign in</span>
              </button>
            ) : (
              <span
                data-testid="auth-unconfigured-badge"
                className="hidden rounded border px-2 py-1 text-[11px] font-medium sm:inline-flex"
                style={{
                  backgroundColor: "var(--warn-bg)",
                  borderColor: "var(--warn-border)",
                  color: "var(--warn-fg)",
                }}
              >
                Auth Unconfigured
              </span>
            )
          )}

          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            data-testid="theme-toggle-button"
            className="inline-flex h-11 min-w-[44px] items-center justify-center gap-1.5 rounded border px-2.5 text-xs font-medium transition-colors sm:h-8 sm:min-w-0"
            style={{
              backgroundColor: "transparent",
              borderColor: "var(--border-subtle)",
              color: "var(--text-secondary)",
            }}
          >
            {theme === "dark" ? (
              <>
                <Sun className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden sm:inline">Light</span>
              </>
            ) : (
              <>
                <Moon className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden sm:inline">Dark</span>
              </>
            )}
          </button>

          {(() => {
            const isTransitional = !isConnected && (connectionState === "connecting" || connectionState === "waking" || connectionState === "reconnecting");
            const badgeLabel =
              isConnected && health
                ? `API v${health.app_version}`
                : connectionState === "waking"
                  ? "Waking server…"
                  : connectionState === "connecting"
                    ? "Connecting…"
                    : connectionState === "reconnecting"
                      ? "Reconnecting…"
                      : "Backend Offline";
            const badgeStyle = isConnected
              ? { backgroundColor: "var(--pass-bg)", borderColor: "var(--pass-border)", color: "var(--pass-fg)" }
              : isTransitional
                ? { backgroundColor: "var(--warn-bg)", borderColor: "var(--warn-border)", color: "var(--warn-fg)" }
                : { backgroundColor: "var(--fail-bg)", borderColor: "var(--fail-border)", color: "var(--fail-fg)" };
            const dotColor = isConnected ? "var(--pass-fg)" : isTransitional ? "var(--warn-fg)" : "var(--fail-fg)";
            return (
              <button
                type="button"
                onClick={onRefreshHealth}
                title="Refresh backend connectivity status"
                className="inline-flex h-11 items-center gap-2 rounded border px-2.5 text-xs font-medium transition-colors sm:h-8"
                style={badgeStyle}
              >
                <span
                  className={`h-2 w-2 rounded-full${isTransitional ? " animate-pulse" : ""}`}
                  style={{ backgroundColor: dotColor }}
                  aria-hidden="true"
                />
                <span>{badgeLabel}</span>
              </button>
            );
          })()}
        </div>
      </div>
      <div className="thermal-rule" aria-hidden="true" />
    </header>
  );
}
