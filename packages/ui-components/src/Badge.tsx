import React from "react";

export type BadgeVariant = "info" | "success" | "warning" | "error" | "neutral";
export type BadgeSize = "sm" | "md";

export interface BadgeProps {
  /** Color variant. @default "neutral" */
  variant?: BadgeVariant;
  /** Size preset. @default "md" */
  size?: BadgeSize;
  children: React.ReactNode;
}

const variantClasses: Record<BadgeVariant, string> = {
  info: "dgr-badge--info",
  success: "dgr-badge--success",
  warning: "dgr-badge--warning",
  error: "dgr-badge--error",
  neutral: "dgr-badge--neutral",
};

const sizeClasses: Record<BadgeSize, string> = {
  sm: "dgr-badge--sm",
  md: "dgr-badge--md",
};

/**
 * Status indicator pill / badge.
 *
 * Uses CSS classes with the `dgr-badge` prefix for styling.
 */
export function Badge({
  variant = "neutral",
  size = "md",
  children,
}: BadgeProps): React.JSX.Element {
  const classes = ["dgr-badge", variantClasses[variant], sizeClasses[size]].join(" ");

  return <span className={classes}>{children}</span>;
}
