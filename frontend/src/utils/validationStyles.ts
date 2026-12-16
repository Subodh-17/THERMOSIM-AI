import type { CSSProperties } from "react";
import type {
  CaseSummaryResponse,
  OverallValidationStatusCode,
  RecentRunSummary,
  ValidationAxisStatusCode,
} from "../types/api";

export type BadgeTone = "pass" | "warn" | "fail" | "info" | "neutral";

export function badgeStyleForTone(tone: BadgeTone): CSSProperties {
  switch (tone) {
    case "pass":
      return {
        backgroundColor: "var(--pass-bg)",
        borderColor: "var(--pass-border)",
        color: "var(--pass-fg)",
      };
    case "warn":
      return {
        backgroundColor: "var(--warn-bg)",
        borderColor: "var(--warn-border)",
        color: "var(--warn-fg)",
      };
    case "fail":
      return {
        backgroundColor: "var(--fail-bg)",
        borderColor: "var(--fail-border)",
        color: "var(--fail-fg)",
      };
    case "info":
      return {
        backgroundColor: "var(--info-bg)",
        borderColor: "var(--info-border)",
        color: "var(--info-fg)",
      };
    case "neutral":
      return {
        backgroundColor: "var(--neutral-bg)",
        borderColor: "var(--neutral-border)",
        color: "var(--neutral-fg)",
      };
  }
}

export function axisTone(status: ValidationAxisStatusCode): BadgeTone {
  switch (status) {
    case "pass":
      return "pass";
    case "pass_with_limitations":
    case "warning":
    case "unvalidated":
      return "warn";
    case "fail":
    case "insufficient_evidence":
      return "fail";
    case "not_run":
    case "not_applicable":
      return "neutral";
    default: {
      const _exhaustive: never = status;
      void _exhaustive;
      return "fail";
    }
  }
}

export function overallTone(status?: OverallValidationStatusCode | "unknown"): BadgeTone {
  if (!status) return "fail";
  switch (status) {
    case "pass":
      return "pass";
    case "reference_only":
      return "info";
    case "fail":
    case "insufficient_evidence":
    case "unknown":
      return "fail";
    case "pass_with_limitations":
    case "unvalidated":
      return "warn";
    case "pending":
      return "neutral";
    default: {
      const _exhaustive: never = status;
      void _exhaustive;
      return "fail";
    }
  }
}

export function caseBadgeMeta(c: CaseSummaryResponse): {
  tone: BadgeTone;
  label: string;
  title: string;
} {
  const arch = c.model_type === "step_lifted" ? "StepLiftedHeatPINN" : "HeatPINN";
  const v = c.validation_summary_status;
  if (v === "pass" && c.checkpoint_available && c.scientifically_validated) {
    return {
      tone: "pass",
      label: arch,
      title: "Canonical verification gates passed with audited metrics.",
    };
  }
  if (v === "pass_with_limitations" && c.checkpoint_available && c.scientifically_validated) {
    return {
      tone: "warn",
      label: `${arch} (Caveats)`,
      title: "Canonical artifact passes gates with disclosed methodological/evidence limitations.",
    };
  }
  if (v === "reference_only" || !c.checkpoint_available) {
    return {
      tone: "info",
      label: "Reference Only",
      title: "No canonical pretrained PINN checkpoint is shipped for this configuration.",
    };
  }
  if (v === "insufficient_evidence" || v === "fail") {
    return {
      tone: "fail",
      label: v === "fail" ? "Validation Failed" : "Insufficient Evidence",
      title: "Canonical evidence check failed or missing required provenance metrics.",
    };
  }
  return {
    tone: "fail",
    label: "Unvalidated / Unknown",
    title: "Unrecognized or unverified validation status; treated fail-closed.",
  };
}

export function recentRunBadgeMeta(run: RecentRunSummary): { tone: BadgeTone; label: string } {
  if (run.status_unavailable || run.validation_status === "unknown") {
    return { tone: "warn", label: "Status Unknown" };
  }
  if (run.status === "queued" || run.status === "running") {
    return { tone: "neutral", label: "Pending Validation" };
  }
  if (run.status === "cancelled") {
    return { tone: "fail", label: "Cancelled (Not Validated)" };
  }
  if (run.is_interrupted) {
    return { tone: "fail", label: "Interrupted (Not Validated)" };
  }
  if (run.status === "failed") {
    return { tone: "fail", label: "Failed (Not Validated)" };
  }
  switch (run.validation_status) {
    case "pass":
      return run.status === "completed" && run.scientifically_validated
        ? { tone: "pass", label: "Canonical Validated" }
        : { tone: "fail", label: "Insufficient Evidence" };
    case "pass_with_limitations":
      return { tone: "warn", label: "Validated (Caveats)" };
    case "reference_only": {
      const isCoarse = run.validation_label.toLowerCase().includes("coarse");
      return {
        tone: isCoarse ? "warn" : "info",
        label: isCoarse ? "Reference (Coarse Grid)" : "Reference Solver",
      };
    }
    case "fail":
      return { tone: "fail", label: "Validation Failed" };
    case "insufficient_evidence":
      return { tone: "fail", label: "Insufficient Evidence" };
    case "unvalidated":
      return { tone: "warn", label: "Custom / Unvalidated" };
    case "pending":
      return { tone: "neutral", label: "Pending Validation" };
    default: {
      const _exhaustive: never = run.validation_status;
      void _exhaustive;
      return { tone: "warn", label: "Status Unknown" };
    }
  }
}
