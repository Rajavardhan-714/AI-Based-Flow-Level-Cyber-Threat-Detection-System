import React from 'react';
import { AlertTriangle } from 'lucide-react';

export interface GaugeProps {
  valueMs: number | null;
  targetMs?: number;
  unitLabel?: string;
  title?: string;
  overSlaText?: string;
  overSlaIcon?: React.ReactNode;
  className?: string;
}

export const Gauge: React.FC<GaugeProps> = ({
  valueMs,
  targetMs = 50,
  unitLabel = 'ms',
  title = 'Engine Response Speed',
  overSlaText,
  overSlaIcon = <AlertTriangle className="w-3.5 h-3.5 shrink-0" strokeWidth={1.5} aria-hidden="true" />,
  className = '',
}) => {
  // Semicircle geometry
  const radius = 54;
  const strokeWidth = 10;
  const center = 64;
  // Circumference of semicircle = π * r ≈ 3.14159 * 54 ≈ 169.646
  const arcLength = Math.PI * radius;

  const isNull = valueMs === null;
  const numericValue = isNull ? 0 : valueMs;
  const isOverSla = !isNull && numericValue > targetMs;

  const fillRatio = isNull ? 0 : Math.min(Math.max(numericValue / targetMs, 0), 1);
  const strokeDashoffset = arcLength * (1 - fillRatio);

  const displayValue = isNull ? '—' : Math.round(numericValue).toString();

  return (
    <div
      className={`flex flex-col items-center justify-center p-4 ${className}`}
      role="meter"
      aria-label={title}
      aria-valuenow={isNull ? undefined : numericValue}
      aria-valuemin={0}
      aria-valuemax={targetMs}
    >
      <div className="relative w-32 h-20 flex items-end justify-center">
        <svg
          viewBox="0 0 128 72"
          className="w-32 h-20 overflow-visible"
          aria-hidden="true"
        >
          {/* Background track arc (semicircle) */}
          <path
            d={`M ${center - radius} ${center} A ${radius} ${radius} 0 0 1 ${center + radius} ${center}`}
            fill="none"
            stroke="var(--color-surface-sunken, #E4EAED)"
            strokeWidth={strokeWidth}
            strokeLinecap="round"
          />

          {/* Value fill arc */}
          {!isNull && fillRatio > 0 && (
            <path
              d={`M ${center - radius} ${center} A ${radius} ${radius} 0 0 1 ${center + radius} ${center}`}
              fill="none"
              stroke="var(--color-accent, #6E2E63)"
              strokeWidth={strokeWidth}
              strokeDasharray={`${arcLength} ${arcLength}`}
              strokeDashoffset={strokeDashoffset}
              strokeLinecap="round"
              className="transition-all duration-base ease-standard"
            />
          )}
        </svg>

        {/* Centered numeric readout & unit */}
        <div className="absolute inset-0 flex flex-col items-center justify-end pb-1 pointer-events-none">
          <span className="font-display font-extrabold text-headline-md text-ink leading-none">
            {displayValue}
          </span>
          <span className="font-sans text-label-sm text-ink-muted leading-tight">
            {unitLabel}
          </span>
        </div>
      </div>

      {/* Accessible SLA exceeded indicator (icon + text, not color alone) */}
      {isOverSla && overSlaText && (
        <div
          className="mt-2 inline-flex items-center gap-1.5 text-label-sm text-ink-muted font-sans"
          role="status"
        >
          {overSlaIcon}
          <span>{overSlaText}</span>
        </div>
      )}
    </div>
  );
};

