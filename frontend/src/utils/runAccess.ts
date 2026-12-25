import type { AuthSession } from "../auth/pkceAuth";
import type { HealthResponse } from "../types/api";
import { formatIntEn } from "./formatting";

/** Why a new run cannot start right now, in words for the user, or null when it can. The server still enforces access. */
export function runBlockReason({
  health,
  connectionFailed,
  session,
  authConfigured,
  referencePoints,
}: {
  health: HealthResponse | null;
  connectionFailed: boolean;
  session: AuthSession | null;
  authConfigured: boolean;
  /** Grid points of a reference run, which the server may solve itself; leave out for a PINN run. */
  referencePoints?: number;
}): string | null {
  if (connectionFailed) return "The server is not responding, so new runs cannot start. The sample result still works.";
  if (!health) return "Connecting to the server. This can take about a minute if it was asleep. The sample result works now.";
  if (health.deployment_mode !== "hybrid_api") return null;
  const serverMax = health.server_solver_max_points ?? 0;
  if (!session) {
    if (authConfigured && serverMax > 0) return "Sign in to run the reference solver. The sample result needs no sign-in.";
    return authConfigured
      ? "Sign in with an account that has run access to start a simulation. New accounts can only view. The sample result needs no sign-in."
      : "Sign-in is not set up on this site, so new runs cannot start. The sample result needs no sign-in.";
  }
  // shortcut: a token with no role is treated as view-only, the server's default; if a deployment sets
  // THERMOSIM_OIDC_DEFAULT_ROLE=runner, have the API report the caller's role and use that instead.
  const hasRunAccess = session.role === "runner" || session.role === "admin";
  if (serverMax > 0 && referencePoints !== undefined && (!hasRunAccess || health.worker_status === "offline")) {
    return referencePoints > serverMax
      ? `The server solves up to ${formatIntEn(serverMax)} grid points and this grid has ${formatIntEn(referencePoints)}. Choose a coarser grid or fewer time steps.`
      : null;
  }
  if (!hasRunAccess) {
    if (serverMax > 0) return "This account can run the reference solver, but not PINN runs. Ask the site owner for PINN access.";
    return "This account can view results but not run simulations. Ask the site owner for run access, or view the sample result.";
  }
  if (health.worker_status === "offline") {
    if (serverMax > 0) return "The GPU worker is offline, so PINN runs cannot start. The reference solver still works.";
    return "The GPU worker is offline, so new runs cannot start. View the sample result instead, or try again later.";
  }
  return null;
}

/** Same for a reference comparison: the API computes it itself, so the GPU worker does not matter. */
export function compareBlockReason(input: Parameters<typeof runBlockReason>[0]): string | null {
  const { health, session, connectionFailed } = input;
  const reason = runBlockReason({ ...input, health: health && { ...health, worker_status: "online" } });
  return reason && session && !connectionFailed && health?.server_solver_max_points
    ? "This account cannot run comparisons. Ask the site owner for run access."
    : reason;
}
