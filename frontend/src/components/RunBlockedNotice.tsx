import { Info } from "lucide-react";

/** Visible reason next to a disabled run button; point the button's aria-describedby at `id`. */
export function RunBlockedNotice({
  id,
  reason,
  onViewSample,
  onUseReference,
}: {
  id: string;
  reason: string;
  onViewSample?: () => void;
  onUseReference?: () => void;
}) {
  return (
    <div
      className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md border px-3 py-2 text-xs"
      style={{ backgroundColor: "var(--neutral-bg)", borderColor: "var(--neutral-border)", color: "var(--neutral-fg)" }}
    >
      <p id={id} role="status" className="flex min-w-0 flex-1 basis-56 items-start gap-2">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>{reason}</span>
      </p>
      {onUseReference && (
        <button
          type="button"
          onClick={onUseReference}
          className="btn-primary rounded px-2.5 py-1.5 text-xs font-medium"
        >
          Use the reference solver
        </button>
      )}
      {onViewSample && (
        <button
          type="button"
          onClick={onViewSample}
          className="rounded border px-2.5 py-1.5 text-xs font-medium"
          style={{ backgroundColor: "var(--accent-bg)", borderColor: "var(--accent-border)", color: "var(--accent-fg)" }}
        >
          View sample result
        </button>
      )}
    </div>
  );
}
