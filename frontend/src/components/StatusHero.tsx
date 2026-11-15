import React from 'react';
import { ShieldCheck, TriangleAlert, OctagonAlert, AlertCircle, RefreshCw } from 'lucide-react';
import { Button } from './Button';
import type { HeroStatus } from '../types';

export const DISCONNECTED_HEADLINE = "Can't reach the detection engine";

export interface StatusHeroProps {
  status: HeroStatus;
  headline: string;
  subline: string;
  actionLabel?: string;
  onAction?: () => void;
  retryLabel?: string;
  onRetry?: () => void;
  className?: string;
}

export const StatusHero: React.FC<StatusHeroProps> = ({
  status,
  headline,
  subline,
  actionLabel,
  onAction,
  retryLabel = 'Retry connection',
  onRetry,
  className = '',
}) => {
  // Disconnected Safety Invariant Guard
  let effectiveHeadline = headline;
  if ((status === 'disconnected' || status === 'loading') && /looks safe/i.test(headline)) {
    console.error(
      `[StatusHero] Invariant violation: status "${status}" cannot claim network looks safe. Overriding headline.`
    );
    effectiveHeadline = DISCONNECTED_HEADLINE;
  } else if (status === 'disconnected' && !headline) {
    effectiveHeadline = DISCONNECTED_HEADLINE;
  }

  let edgeClass = 'border-hairline';
  let statusIcon: React.ReactNode = null;

  if (status === 'threat') {
    edgeClass = 'border-threat border-l-4';
    statusIcon = <OctagonAlert className="w-8 h-8 text-threat shrink-0" strokeWidth={1.5} aria-hidden="true" />;
  } else if (status === 'suspicious') {
    edgeClass = 'border-suspicious border-l-4';
    statusIcon = <TriangleAlert className="w-8 h-8 text-suspicious shrink-0" strokeWidth={1.5} aria-hidden="true" />;
  } else if (status === 'safe') {
    edgeClass = 'border-safe border-l-4';
    statusIcon = <ShieldCheck className="w-8 h-8 text-safe shrink-0" strokeWidth={1.5} aria-hidden="true" />;
  } else if (status === 'disconnected') {
    edgeClass = 'border-ink-muted border-l-4';
    statusIcon = <AlertCircle className="w-8 h-8 text-ink-muted shrink-0" strokeWidth={1.5} aria-hidden="true" />;
  } else {
    // loading
    edgeClass = 'border-hairline border-l-4';
    statusIcon = <RefreshCw className="w-8 h-8 text-ink-muted animate-spin shrink-0" strokeWidth={1.5} aria-hidden="true" />;
  }

  return (
    <section
      className={`relative p-6 tablet:p-8 rounded-xl bg-surface-glass border shadow-card transition-all duration-base ${edgeClass} ${className}`}
      aria-live="polite"
      role="region"
      data-status={status}
    >
      <div className="flex flex-col tablet:flex-row tablet:items-center justify-between gap-6">
        <div className="flex items-start gap-4">
          <div className="mt-1">{statusIcon}</div>
          <div className="space-y-1">
            <h1 className="font-display font-extrabold text-headline-sm tablet:text-headline-md text-ink tracking-tight">
              {effectiveHeadline}
            </h1>
            <p className="font-sans text-body-md text-ink-muted max-w-2xl">
              {subline}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          {status === 'disconnected' && onRetry && (
            <Button variant="secondary" onClick={onRetry} icon={<RefreshCw className="w-4 h-4" strokeWidth={1.5} />}>
              {retryLabel}
            </Button>
          )}

          {actionLabel && onAction && status !== 'disconnected' && status !== 'loading' && (
            <Button variant="primary" onClick={onAction}>
              {actionLabel}
            </Button>
          )}
        </div>
      </div>
    </section>
  );
};

