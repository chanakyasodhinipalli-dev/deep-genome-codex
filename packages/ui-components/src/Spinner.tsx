import React from "react";

export type SpinnerSize = "sm" | "md" | "lg";

export interface SpinnerProps {
  /** Size preset. @default "md" */
  size?: SpinnerSize;
  className?: string;
}

const sizeDimensions: Record<SpinnerSize, number> = {
  sm: 16,
  md: 24,
  lg: 40,
};

const sizeClasses: Record<SpinnerSize, string> = {
  sm: "dgr-spinner--sm",
  md: "dgr-spinner--md",
  lg: "dgr-spinner--lg",
};

/**
 * SVG-based animated loading spinner.
 *
 * Uses CSS classes with the `dgr-spinner` prefix for styling.
 */
export function Spinner({ size = "md", className }: SpinnerProps): React.JSX.Element {
  const dim = sizeDimensions[size];
  const classes = ["dgr-spinner", sizeClasses[size], className ?? ""]
    .filter(Boolean)
    .join(" ");

  return (
    <svg
      className={classes}
      width={dim}
      height={dim}
      viewBox="0 0 24 24"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="status"
      aria-label="Loading"
    >
      <circle
        cx="12"
        cy="12"
        r="10"
        stroke="currentColor"
        strokeOpacity="0.2"
        strokeWidth="4"
      />
      <path
        d="M22 12a10 10 0 0 0-10-10"
        stroke="currentColor"
        strokeWidth="4"
        strokeLinecap="round"
      >
        <animateTransform
          attributeName="transform"
          type="rotate"
          from="0 12 12"
          to="360 12 12"
          dur="0.75s"
          repeatCount="indefinite"
        />
      </path>
    </svg>
  );
}
