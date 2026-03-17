import React from "react";

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  /** Label text displayed above the input. */
  label?: string;
  /** Error message displayed below the input. Takes precedence over hint. */
  error?: string;
  /** Hint text displayed below the input when there is no error. */
  hint?: string;
}

/**
 * Text input with optional label, error state, and hint text.
 *
 * Uses CSS classes with the `dgr-input` prefix for styling.
 */
export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  function Input({ label, error, hint, id, className, ...rest }, ref) {
    const inputId = id ?? React.useId();
    const hintId = `${inputId}-hint`;
    const errorId = `${inputId}-error`;

    const describedBy = error ? errorId : hint ? hintId : undefined;

    const inputClasses = [
      "dgr-input__field",
      error ? "dgr-input__field--error" : "",
      className ?? "",
    ]
      .filter(Boolean)
      .join(" ");

    return (
      <div className="dgr-input">
        {label && (
          <label htmlFor={inputId} className="dgr-input__label">
            {label}
          </label>
        )}
        <input
          ref={ref}
          id={inputId}
          className={inputClasses}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          {...rest}
        />
        {error && (
          <p id={errorId} className="dgr-input__error" role="alert">
            {error}
          </p>
        )}
        {!error && hint && (
          <p id={hintId} className="dgr-input__hint">
            {hint}
          </p>
        )}
      </div>
    );
  },
);
