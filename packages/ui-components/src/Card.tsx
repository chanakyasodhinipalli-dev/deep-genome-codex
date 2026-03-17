import React from "react";

export type CardPadding = "none" | "sm" | "md" | "lg";

export interface CardProps {
  /** Optional title rendered in a card header. */
  title?: string;
  children: React.ReactNode;
  className?: string;
  /** Inner padding preset. @default "md" */
  padding?: CardPadding;
}

const paddingClasses: Record<CardPadding, string> = {
  none: "dgr-card--pad-none",
  sm: "dgr-card--pad-sm",
  md: "dgr-card--pad-md",
  lg: "dgr-card--pad-lg",
};

/**
 * Container card with optional header title.
 *
 * Uses CSS classes with the `dgr-card` prefix for styling.
 */
export function Card({
  title,
  children,
  className,
  padding = "md",
}: CardProps): React.JSX.Element {
  const classes = ["dgr-card", paddingClasses[padding], className ?? ""]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={classes}>
      {title && (
        <div className="dgr-card__header">
          <h3 className="dgr-card__title">{title}</h3>
        </div>
      )}
      <div className="dgr-card__body">{children}</div>
    </div>
  );
}
