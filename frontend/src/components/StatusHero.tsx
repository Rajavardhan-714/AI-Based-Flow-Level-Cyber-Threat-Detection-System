import React, { useRef } from 'react';
import {
  ShieldCheck,
  TriangleAlert,
  OctagonAlert,
  AlertCircle,
  RefreshCw,
  Activity,
} from 'lucide-react';
import { Button } from './Button';
import { useStatusSettle } from '../hooks/useStatusSettle';
import type { HeroStatus, DisconnectedReason } from '../types';

export const DISCONNECTED_HEADLINE = "Can't reach the detection engine";
export const IDLE_HEADLINE = 'Ready and waiting for traffic';

export interface StatusHeroProps {
  status: HeroStatus;
  headline: string;
  subline: string;
  /** Required when status === 'disconnected'. */
  disconnectedReason?: DisconnectedReason | null;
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
  disconnectedReason = null,
  actionLabel,
  onAction,
  retryLabel = 'Retry connection',
  onRetry,
  className = '',
}) => {
  // -------------------------------------------------------------------------
  // Safety invariant guards
  // -------------------------------------------------------------------------

  // Guard 1: disconnected / loading may never claim "looks safe"
  let effectiveHeadline = headline;
  if ((status === 'disconnected' || status === 'loading') && /looks safe/i.test(headline)) {
    console.error(
      `[StatusHero] Invariant violation: status "${status}" cannot claim network looks safe. Overriding headline.`
    );
    effectiveHeadline = DISCONNECTED_HEADLINE;
  } else if (status === 'disconnected' && !headline) {
    effectiveHeadline = DISCONNECTED_HEADLINE;
  }

  // Guard 2: idle may never claim "looks safe"
  if (status === 'idle' && /looks safe/i.test(effectiveHeadline)) {
    console.error(
      `[StatusHero] Invariant violation: status "idle" cannot claim network looks safe. Overriding headline.`
    );
    effectiveHeadline = IDLE_HEADLINE;
  }

  // -------------------------------------------------------------------------
  // Visual variant selection
  // -------------------------------------------------------------------------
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
  } else if (status === 'idle') {
    edgeClass = 'border-hairline';
    statusIcon = <Activity className="w-8 h-8 text-ink-muted shrink-0" strokeWidth={1.5} aria-hidden="true" />;
  } else {
    // loading
    edgeClass = 'border-hairline border-l-4';
    statusIcon = <RefreshCw className="w-8 h-8 text-ink-muted shrink-0" strokeWidth={1.5} aria-hidden="true" />;
  }

  // -------------------------------------------------------------------------
  // Screen-reader live region: fires ONCE per (status, disconnectedReason)
  // pair change, NOT on idle-minute subline ticks (plan P2-1, amendment 2c).
  // -------------------------------------------------------------------------
  const prevPairRef = useRef<string | null>(null);
  const announcementRef = useRef<string>('');

  const currentPair = `${status}::${disconnectedReason ?? ''}`;
  if (currentPair !== prevPairRef.current) {
    prevPairRef.current = currentPair;
    announcementRef.current = `${effectiveHeadline}. ${subline}`;
  }

  const ariaLive =
    status === 'threat' || status === 'disconnected' ? 'assertive' : 'polite';

  // Status Settle: one spring pass per real status transition, then rest.
  const { settleKey, shouldSettle } = useStatusSettle(status);

  // -------------------------------------------------------------------------
  // Render
  // -------------------------------------------------------------------------
  return (
    <>
      {/*
        sr-only sibling — the SOLE live region.
        The visible card has NO aria-live (plan P2-1).
        aria-atomic ensures the full sentence is announced atomically.
        Text updates only when (status, disconnectedReason) pair changes.
      */}
      <div
        className="sr-only"
        aria-live={ariaLive}
        aria-atomic="true"
      >
        {announcementRef.current}
      </div>

      <section
        className={`relative p-6 tablet:p-8 rounded-xl bg-surface-glass border shadow-card transition-all duration-base ${edgeClass} ${className}`}
        role="region"
        data-status={status}
        data-disconnected-reason={disconnectedReason ?? undefined}
      >
        <div className="flex flex-col tablet:flex-row tablet:items-center justify-between gap-6">
          <div className="flex items-start gap-4">
            <div className="mt-1">
              <span
                key={settleKey}
                data-testid="hero-status-mark"
                data-settled={shouldSettle ? 'true' : 'false'}
                className={shouldSettle ? 'status-settle-mark' : undefined}
              >
                {statusIcon}
              </span>
            </div>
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

            {actionLabel && onAction && status !== 'disconnected' && status !== 'loading' && status !== 'idle' && (
              <Button variant="primary" onClick={onAction}>
                {actionLabel}
              </Button>
            )}
          </div>
        </div>
      </section>
    </>
  );
};
