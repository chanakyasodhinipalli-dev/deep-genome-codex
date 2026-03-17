import React from "react";

export type StatusIndicatorStatus =
  | "healthy"
  | "degraded"
  | "unhealthy"
  | "pending"
  | "running"
  | "complete"
  | "error";

export interface StatusIndicatorProps {
  /** Current status value. */
  status: StatusIndicatorStatus;
  /** Optional label text shown next to the dot. */
  label?: string;
  /** Whether to render the colored dot. @default true */
  showDot?: boolean;
}

const statusClasses: Record<StatusIndicatorStatus, string> = {
  healthy: "dgr-status--healthy",
  degraded: "dgr-status--degraded",
  unhealthy: "dgr-status--unhealthy",
  pending: "dgr-status--pending",
  running: "dgr-status--running",
  complete: "dgr-status--complete",
  error: "dgr-status--error",
};

/**
 * Visual status indicator with a colored dot and optional label.
 *
 * Uses CSS classes with the `dgr-status` prefix for styling.
 */
export function StatusIndicator({
  status,
  label,
  showDot = true,
}: StatusIndicatorProps): React.JSX.Element {
  const classes = ["dgr-status", statusClasses[status]].join(" ");

  return (
    <span className={classes} role="status" aria-label={label ?? status}>
      {showDot && <span className="dgr-status__dot" aria-hidden="true" />}
      {label && <span className="dgr-status__label">{label}</span>}
    </span>
  );
}
