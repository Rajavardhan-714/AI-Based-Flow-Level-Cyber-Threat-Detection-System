import React from 'react';
import type { ButtonVariant } from '../types';

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  loading?: boolean;
  loadingText?: string;
  disabledReason?: string;
  icon?: React.ReactNode;
  children: React.ReactNode;
}

export const Button: React.FC<ButtonProps> = ({
  variant = 'primary',
  loading = false,
  loadingText,
  disabledReason,
  icon,
  children,
  className = '',
  disabled,
  ...rest
}) => {
  const isDisabled = disabled || loading;

  const baseStyles =
    'relative inline-flex items-center justify-center font-sans font-medium text-body-md rounded min-h-[44px] px-4 py-2.5 transition-all duration-fast select-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2';

  let variantStyles = '';
  if (variant === 'primary') {
    variantStyles =
      'bg-accent text-on-accent hover:bg-accent-hover active:scale-[0.97] active:bg-accent-pressed disabled:bg-disabled-fill disabled:text-disabled-ink disabled:hover:bg-disabled-fill disabled:active:scale-100 disabled:cursor-not-allowed';
  } else if (variant === 'secondary') {
    variantStyles =
      'bg-surface-sunken text-ink hover:bg-hairline-strong active:scale-[0.97] disabled:bg-disabled-fill disabled:text-disabled-ink disabled:hover:bg-disabled-fill disabled:active:scale-100 disabled:cursor-not-allowed';
  } else if (variant === 'destructive-outline') {
    variantStyles =
      'bg-transparent border border-threat text-threat hover:bg-threat-fill active:scale-[0.97] disabled:border-disabled-fill disabled:text-disabled-ink disabled:hover:bg-transparent disabled:active:scale-100 disabled:cursor-not-allowed';
  }

  const buttonElement = (
    <button
      className={`${baseStyles} ${variantStyles} ${className}`}
      disabled={isDisabled}
      aria-busy={loading}
      aria-disabled={isDisabled}
      title={disabledReason || rest.title}
      {...rest}
    >
      {loading ? (
        <span className="inline-flex items-center gap-2">
          <svg
            className="animate-spin h-4 w-4 text-current"
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            role="status"
            aria-hidden="true"
          >
            <circle
              className="opacity-25"
              cx="12"
              cy="12"
              r="10"
              stroke="currentColor"
              strokeWidth="4"
            />
            <path
              className="opacity-75"
              fill="currentColor"
              d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
            />
          </svg>
          <span>{loadingText || children}</span>
        </span>
      ) : (
        <span className="inline-flex items-center gap-2">
          {icon && <span className="inline-flex items-center" aria-hidden="true">{icon}</span>}
          <span>{children}</span>
        </span>
      )}
    </button>
  );

  if (disabledReason && disabled) {
    return (
      <span className="inline-flex flex-col items-start gap-1">
        {buttonElement}
        <span className="text-label-sm text-ink-muted" role="note">
          {disabledReason}
        </span>
      </span>
    );
  }

  return buttonElement;
};

