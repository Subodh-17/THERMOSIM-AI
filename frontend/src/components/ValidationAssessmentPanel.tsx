import { ChevronDown, ChevronUp } from "lucide-react";
import { useState } from "react";
import type { ValidationAssessment, ValidationAxisStatus } from "../types/api";
import { evidenceScopeLabel } from "../utils/formatting";
import { axisTone, badgeStyleForTone } from "../utils/validationStyles";

interface ValidationAssessmentPanelProps {
  assessment: ValidationAssessment;
}

export function ValidationAssessmentPanel({ assessment }: ValidationAssessmentPanelProps) {
  const [expanded, setExpanded] = useState(false);

  const axes: [string, ValidationAxisStatus][] = [
    ["Model", assessment.model_validation],
    ["Initial condition", assessment.initial_condition_compliance],
    ["Boundary conditions", assessment.boundary_condition_compliance],
    ["PDE Residual", assessment.pde_residual_compliance],
    ["Energy conservation", assessment.energy_conservation_compliance],
    ["Comparison with reference", assessment.reference_comparison_quality],
    ["Configuration", assessment.configuration_validity],
    ["Execution", assessment.execution_status],
  ];

  return (
    <div
      data-testid="validation-assessment-panel"
      className="rounded-lg border p-4"
      style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
    >
      <div className="mb-2 flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
          Validation checks
        </h2>
        <button
          type="button"
          aria-expanded={expanded}
          onClick={() => setExpanded((v) => !v)}
          className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-xs font-medium"
          style={{
            backgroundColor: "var(--bg-subtle)",
            borderColor: "var(--border-subtle)",
            color: "var(--text-secondary)",
          }}
        >
          <span>{expanded ? "Hide details" : "Show details"}</span>
          {expanded ? <ChevronUp className="h-3 w-3" aria-hidden="true" /> : <ChevronDown className="h-3 w-3" aria-hidden="true" />}
        </button>
      </div>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-4">
        {axes.map(([title, axis]) => {
          const tone = axisTone(axis.status);
          // Neutral tile + tone-coloured edge and verdict: eight fully tinted tiles read as noise.
          const toneColor = badgeStyleForTone(tone).color;
          return (
            <div
              key={title}
              title={`${axis.summary}\nEvidence scope: ${evidenceScopeLabel(axis.evidence_scope)}`}
              data-validation-tone={tone}
              className="rounded border px-2.5 py-2 text-xs"
              style={{
                backgroundColor: "var(--bg-subtle)",
                borderColor: "var(--border-subtle)",
                borderLeftColor: toneColor,
                borderLeftWidth: 3,
              }}
            >
              <div className="flex items-center justify-between gap-1 text-xs" style={{ color: "var(--text-secondary)" }}>
                <span className="font-medium">{title}</span>
                {/* Scope stays one click (or hover) away so the field itself is above the fold. */}
                {expanded && <span title={`Evidence scope: ${axis.evidence_scope}`}>{evidenceScopeLabel(axis.evidence_scope)}</span>}
              </div>
              <div className="mt-0.5 text-xs font-semibold leading-snug" style={{ color: toneColor }}>
                {axis.label}
              </div>
              {expanded && (
                <p
                  className="mt-1 border-t pt-1 text-xs leading-snug"
                  style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                >
                  {axis.summary}
                </p>
              )}
            </div>
          );
        })}
      </div>

      {assessment.disclosed_limitations.length > 0 && (
        <ul className="mt-2.5 list-disc space-y-0.5 pl-4 text-xs" style={{ color: "var(--warn-fg)" }}>
          {assessment.disclosed_limitations.map((lim) => (
            <li key={lim}>{lim}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
