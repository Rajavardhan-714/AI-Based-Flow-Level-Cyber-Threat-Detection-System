import React from 'react';
import { Button } from './Button';
import type { ButtonVariant } from '../types';

export interface ActionRowProps {
  title: string;
  description: string;
  buttonLabel: string;
  onAction: () => void;
  disabled?: boolean;
  disabledReason?: string;
  buttonVariant?: ButtonVariant;
  className?: string;
}

export const ActionRow: React.FC<ActionRowProps> = ({
  title,
  description,
  buttonLabel,
  onAction,
  disabled = false,
  disabledReason,
  buttonVariant = 'secondary',
  className = '',
}) => {
  return (
    <div
      className={`flex flex-col tablet:flex-row tablet:items-center justify-between gap-4 py-3.5 border-b border-hairline last:border-b-0 ${className}`}
    >
      <div className="space-y-0.5">
        <h4 className="font-sans font-semibold text-body-md text-ink">
          {title}
        </h4>
        <p className="font-sans text-label-md text-ink-muted">
          {description}
        </p>
      </div>

      <div className="shrink-0">
        <Button
          variant={buttonVariant}
          onClick={onAction}
          disabled={disabled}
          disabledReason={disabledReason}
        >
          {buttonLabel}
        </Button>
      </div>
    </div>
  );
};

