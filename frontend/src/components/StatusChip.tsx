import React from 'react';
import { ShieldCheck, TriangleAlert, OctagonAlert } from 'lucide-react';
import type { Severity } from '../types';

export interface StatusChipProps {
  severity: Severity;
  label: 'Safe' | 'Suspicious' | 'Threat' | string;
  className?: string;
}

export const StatusChip: React.FC<StatusChipProps> = ({
  severity,
  label,
  className = '',
}) => {
  let chipStyles = '';
  let icon: React.ReactNode = null;

  if (severity === 'safe') {
    chipStyles = 'bg-safe-fill text-safe-text border border-safe-stroke';
    icon = <ShieldCheck className="w-3.5 h-3.5 shrink-0" strokeWidth={1.5} aria-hidden="true" />;
  } else if (severity === 'suspicious') {
    chipStyles = 'bg-suspicious-fill text-suspicious-text border border-suspicious-stroke';
    icon = <TriangleAlert className="w-3.5 h-3.5 shrink-0" strokeWidth={1.5} aria-hidden="true" />;
  } else {
    // threat: solid fill with white text
    chipStyles = 'bg-threat-solid text-on-accent border border-threat-solid font-semibold';
    icon = <OctagonAlert className="w-3.5 h-3.5 shrink-0" strokeWidth={1.5} aria-hidden="true" />;
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 h-7 rounded-full text-label-sm font-sans tracking-wide select-none ${chipStyles} ${className}`}
      data-severity={severity}
    >
      {icon}
      <span>{label}</span>
    </span>
  );
};

