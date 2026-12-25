import type { AuthSession } from "../auth/pkceAuth";
import type { HealthResponse } from "../types/api";

/** Why a new run cannot start right now, in words for the user, or null when it can. The server still enforces access. */
export function runBlockReason({
  health,
  connectionFailed,
  session,
  authConfigured,
}: {
  health: HealthResponse | null;
  connectionFailed: boolean;
  session: AuthSession | null;
  authConfigured: boolean;
}): string | null {
  if (connectionFailed) return "The server is not responding, so new runs cannot start. The sample result still works.";
  if (!health) return "Connecting to the server. This can take about a minute if it was asleep. The sample result works now.";
  if (health.deployment_mode !== "hybrid_api") return null;
  if (!session) {
    return authConfigured
      ? "Sign in with an account that has run access to start a simulation. New accounts can only view. The sample result needs no sign-in."
      : "Sign-in is not set up on this site, so new runs cannot start. The sample result needs no sign-in.";
  }
  // shortcut: a token with no role is treated as view-only, the server's default; if a deployment sets
  // THERMOSIM_OIDC_DEFAULT_ROLE=runner, have the API report the caller's role and use that instead.
  if (session.role !== "runner" && session.role !== "admin") {
    return "This account can view results but not run simulations. Ask the site owner for run access, or view the sample result.";
  }
  if (health.worker_status === "offline") {
    return "The GPU worker is offline, so new runs cannot start. View the sample result instead, or try again later.";
  }
  return null;
}

/** Same for a reference comparison: the API computes it itself, so the GPU worker does not matter. */
export function compareBlockReason(input: Parameters<typeof runBlockReason>[0]): string | null {
  return runBlockReason({ ...input, health: input.health && { ...input.health, worker_status: "online" } });
}
