import React from "react";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  /** Visual style variant. @default "primary" */
  variant?: ButtonVariant;
  /** Size preset. @default "md" */
  size?: ButtonSize;
  /** Show a loading spinner and disable interaction. @default false */
  loading?: boolean;
}

const variantClasses: Record<ButtonVariant, string> = {
  primary: "dgr-btn--primary",
  secondary: "dgr-btn--secondary",
  ghost: "dgr-btn--ghost",
  danger: "dgr-btn--danger",
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: "dgr-btn--sm",
  md: "dgr-btn--md",
  lg: "dgr-btn--lg",
};

function SpinnerIcon({ className }: { className?: string }) {
  return (
    <svg
      className={`dgr-btn__spinner ${className ?? ""}`}
      width="16"
      height="16"
      viewBox="0 0 16 16"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <circle
        cx="8"
        cy="8"
        r="6.5"
        stroke="currentColor"
        strokeOpacity="0.25"
        strokeWidth="3"
      />
      <path
        d="M14.5 8a6.5 6.5 0 0 0-6.5-6.5"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
      >
        <animateTransform
          attributeName="transform"
          type="rotate"
          from="0 8 8"
          to="360 8 8"
          dur="0.75s"
          repeatCount="indefinite"
        />
      </path>
    </svg>
  );
}

/**
 * Polymorphic button component with variant, size, and loading support.
 *
 * Uses CSS classes with the `dgr-btn` prefix for styling.
 */
export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  function Button(
    {
      variant = "primary",
      size = "md",
      loading = false,
      disabled,
      children,
      className,
      type = "button",
      onClick,
      ...rest
    },
    ref,
  ) {
    const isDisabled = disabled || loading;

    const classes = [
      "dgr-btn",
      variantClasses[variant],
      sizeClasses[size],
      loading ? "dgr-btn--loading" : "",
      className ?? "",
    ]
      .filter(Boolean)
      .join(" ");

    const handleClick = (e: React.MouseEvent<HTMLButtonElement>) => {
      if (isDisabled) return;
      onClick?.(e);
    };

    return (
      <button
        ref={ref}
        type={type}
        className={classes}
        disabled={isDisabled}
        aria-disabled={isDisabled}
        aria-busy={loading}
        onClick={handleClick}
        {...rest}
      >
        {loading && <SpinnerIcon />}
        <span className={loading ? "dgr-btn__content--loading" : "dgr-btn__content"}>
          {children}
        </span>
      </button>
    );
  },
);
