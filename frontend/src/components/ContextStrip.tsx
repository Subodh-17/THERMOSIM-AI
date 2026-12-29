import type { PollingStatusState, SimulationStatusResponse } from "../types/api";
import { executionModeLabel } from "../utils/formatting";
import { badgeStyleForTone, overallTone } from "../utils/validationStyles";

interface ContextStripProps {
  /** null on the sample page, which shows its own case. */
  selectedCaseId: string | null;
  activeJob: SimulationStatusResponse | null;
  activeJobCaseId: string | null;
  activeJobMode: string | null;
  pollingState: PollingStatusState;
  /** False when the run completed but its results are not loaded (Results tab disabled); default: loaded. */
  resultsLoaded?: boolean;
  /** Hybrid mode only: fleet status of the outbound GPU worker ("online" | "stale" | "offline"), or "unknown" when the API stopped answering. */
  workerStatus?: string;
  /** The API can solve reference runs itself, without the GPU worker. */
  referenceOnServer?: boolean;
}

// Compact labels: the full validation label stays in the results header (single source of truth on screen).
const SHORT_VALIDATION: Record<string, string> = {
  pass: "Validated",
  pass_with_limitations: "Validated, with limitations",
  fail: "Gates failed",
  insufficient_evidence: "Evidence incomplete",
  pending: "Validation pending",
  reference_only: "Reference only",
  unvalidated: "Not validated",
};

const STATUS_COLOR: Record<string, string> = {
  queued: "var(--text-secondary)",
  running: "var(--accent-fg)",
  completed: "var(--pass-fg)",
  failed: "var(--fail-fg)",
  cancelled: "var(--text-secondary)",
};

/** Always-visible session context (active case, run state, validation), derived only from existing state. */
export function ContextStrip({
  selectedCaseId,
  activeJob,
  activeJobCaseId,
  activeJobMode,
  pollingState,
  resultsLoaded = true,
  workerStatus,
  referenceOnServer = false,
}: ContextStripProps) {
  const jobWaiting = activeJob !== null && (activeJob.status === "queued" || activeJob.status === "running");
  const workerNote =
    workerStatus === undefined || workerStatus === "online"
      ? null
      : workerStatus === "stale"
        ? "GPU worker heartbeat delayed"
        : workerStatus === "unknown"
          ? "GPU worker status unknown · the API has not answered recent checks"
          : jobWaiting
          ? activeJob.executed_on === "server"
            ? "Runs on the server, one at a time"
            : "GPU worker offline · this run continues when it reconnects"
          : referenceOnServer
            ? "GPU worker offline · only the reference solver can run"
            : "GPU worker offline · new runs unavailable";
  const unconfirmed =
    activeJob !== null &&
    (pollingState.phase === "reconnecting" || pollingState.phase === "unavailable") &&
    pollingState.simulationId === activeJob.simulation_id;

  return (
    <section
      aria-label="Current session"
      data-testid="context-strip"
      className="border-b"
      style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-subtle)" }}
    >
      <div className="mx-auto flex max-w-[1480px] flex-wrap items-center gap-x-5 gap-y-1 px-4 py-2 text-xs sm:px-6">
        {selectedCaseId !== null && (
          <span style={{ color: "var(--text-muted)" }}>
            Selected case{" "}
            <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
              {selectedCaseId || "—"}
            </span>
          </span>
        )}

        {activeJob ? (
          <>
            <span style={{ color: "var(--text-muted)" }}>
              Active run{" "}
              <span
                className="mono-id"
                style={{ color: "var(--text-secondary)" }}
                title={activeJob.simulation_id}
              >
                {activeJob.simulation_id.slice(0, 8)}…
              </span>
              {activeJobCaseId && (
                <span style={{ color: "var(--text-secondary)" }}>
                  {" "}
                  · {activeJobCaseId}
                  {activeJobMode ? ` · ${executionModeLabel(activeJobMode)}` : ""}
                </span>
              )}
            </span>
            <span style={{ color: "var(--text-muted)" }}>
              Status{" "}
              <span className="font-semibold" style={{ color: unconfirmed ? "var(--warn-fg)" : STATUS_COLOR[activeJob.status] }}>
                {activeJob.status}
                {activeJob.status === "running" || activeJob.status === "queued" ? ` · ${activeJob.stage}` : ""}
                {unconfirmed
                  ? pollingState.phase === "unavailable"
                    ? " (last confirmed; status unavailable)"
                    : " (last confirmed, reconnecting)"
                  : ""}
              </span>
            </span>
            <span
              className="rounded border px-1.5 py-px font-medium"
              style={badgeStyleForTone(overallTone(activeJob.validation_status))}
              title={activeJob.validation_label}
            >
              {SHORT_VALIDATION[activeJob.validation_status] ?? activeJob.validation_status}
            </span>
            {/* R1-UI-8: say why Results is disabled instead of implying they are on screen. */}
            {activeJob.status === "completed" && !resultsLoaded && (
              <span data-testid="context-strip-results-note" style={{ color: "var(--text-muted)" }}>
                Results not loaded · open this run from your simulation history
              </span>
            )}
          </>
        ) : (
          <span style={{ color: "var(--text-muted)" }}>No active run</span>
        )}
        {workerNote && (
          <span role="status" data-testid="context-strip-worker-note" className="font-medium" style={{ color: "var(--warn-fg)" }}>
            {workerNote}
          </span>
        )}
      </div>
    </section>
  );
}
