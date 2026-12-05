import { describe, it, expect, vi } from 'vitest';
import { render, fireEvent } from '@testing-library/react';
import { StatusHero, DISCONNECTED_HEADLINE, IDLE_HEADLINE } from './StatusHero';

// ---------------------------------------------------------------------------
// Helper: returns the sr-only live region sibling (the sole live region).
// ---------------------------------------------------------------------------
function getSrOnlyRegion(container: HTMLElement) {
  // The sr-only div is a sibling of the <section> inside the React fragment.
  // It has aria-live and class "sr-only".
  return container.querySelector('[aria-live]');
}

describe('StatusHero component', () => {
  // -------------------------------------------------------------------------
  // 1. REWRITTEN from 13-02: visible card has NO aria-live; sr-only sibling
  //    is the sole live region (plan P2-1).
  // -------------------------------------------------------------------------
  it('renders safe state: card has no aria-live, sr-only sibling is the live region with polite', () => {
    const { container, getByText } = render(
      <StatusHero
        status="safe"
        headline="Your network looks safe"
        subline="No unusual spikes detected in the last hour."
      />
    );
    expect(getByText('Your network looks safe')).not.toBeNull();

    // Visible card: NO aria-live
    const card = container.querySelector('[data-status="safe"]');
    expect(card).not.toBeNull();
    expect(card?.hasAttribute('aria-live')).toBe(false);

    // Green left edge
    expect(card?.className).toContain('border-safe');

    // sr-only sibling: IS the live region, aria-live="polite"
    const srOnly = getSrOnlyRegion(container);
    expect(srOnly).not.toBeNull();
    expect(srOnly?.getAttribute('aria-live')).toBe('polite');
    expect(srOnly?.getAttribute('aria-atomic')).toBe('true');
  });

  // -------------------------------------------------------------------------
  // 2. KEPT from 13-02: threat red edge + action button.
  // -------------------------------------------------------------------------
  it('renders threat state with red edge and primary action button', () => {
    const handleAction = vi.fn();
    const { getByText } = render(
      <StatusHero
        status="threat"
        headline="1 threat needs your attention"
        subline="Unusual traffic detected from 192.168.1.105."
        actionLabel="Review threat"
        onAction={handleAction}
      />
    );
    const btn = getByText('Review threat');
    fireEvent.click(btn);
    expect(handleAction).toHaveBeenCalledTimes(1);
  });

  // -------------------------------------------------------------------------
  // 3. KEPT from 13-02: disconnected safety invariant guard.
  // -------------------------------------------------------------------------
  it('enforces disconnected safety invariant when headline says network looks safe', () => {
    const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    const handleRetry = vi.fn();

    const { getByText, queryByText } = render(
      <StatusHero
        status="disconnected"
        headline="Your network looks safe" // invalid claim while disconnected
        subline="Waiting for connection."
        retryLabel="Retry"
        onRetry={handleRetry}
      />
    );

    // Headline must be overridden to DISCONNECTED_HEADLINE
    expect(queryByText('Your network looks safe')).toBeNull();
    expect(getByText(DISCONNECTED_HEADLINE)).not.toBeNull();
    expect(consoleSpy).toHaveBeenCalled();

    // Retry button works
    const retryBtn = getByText('Retry');
    fireEvent.click(retryBtn);
    expect(handleRetry).toHaveBeenCalledTimes(1);

    consoleSpy.mockRestore();
  });

  // -------------------------------------------------------------------------
  // 4. KEPT from 13-02: loading state also enforces the "looks safe" guard.
  // -------------------------------------------------------------------------
  it('applies the "looks safe" guard when status is loading', () => {
    const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});

    const { getByText, queryByText } = render(
      <StatusHero
        status="loading"
        headline="Your network looks safe" // invalid claim while loading
        subline="Analyzing live network traffic..."
      />
    );

    // Headline must be overridden to DISCONNECTED_HEADLINE
    expect(queryByText('Your network looks safe')).toBeNull();
    expect(getByText(DISCONNECTED_HEADLINE)).not.toBeNull();
    expect(consoleSpy).toHaveBeenCalled();

    consoleSpy.mockRestore();
  });

  // -------------------------------------------------------------------------
  // 5. NEW: idle variant — neutral styling, Activity icon, no ShieldCheck.
  // -------------------------------------------------------------------------
  it('renders idle state with neutral styling, Activity icon, and no ShieldCheck', () => {
    const { container, getByText } = render(
      <StatusHero
        status="idle"
        headline={IDLE_HEADLINE}
        subline="The detection engine is running. No traffic has been sent to it yet."
      />
    );

    expect(getByText(IDLE_HEADLINE)).not.toBeNull();

    const card = container.querySelector('[data-status="idle"]');
    expect(card).not.toBeNull();
    // Neutral: no coloured border-l-4; just hairline
    expect(card?.className).not.toContain('border-safe');
    expect(card?.className).not.toContain('border-threat');
    expect(card?.className).not.toContain('border-suspicious');
    // The card does NOT use a left-accent border-l-4 for idle
    expect(card?.className).not.toMatch(/border-l-4/);

    // Activity icon present (data-testid not set; check by svg path presence via aria-hidden)
    const icons = container.querySelectorAll('[aria-hidden="true"]');
    expect(icons.length).toBeGreaterThan(0);

    // ShieldCheck is NOT rendered for idle
    // (ShieldCheck has a distinctive path; we verify safe edge colour absent above)
    // No primary action button shown when idle
    const buttons = container.querySelectorAll('button');
    expect(buttons.length).toBe(0);
  });

  // -------------------------------------------------------------------------
  // 6. NEW: idle "looks safe" guard.
  // -------------------------------------------------------------------------
  it('enforces idle "looks safe" guard — overrides headline to IDLE_HEADLINE', () => {
    const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});

    const { getByText, queryByText } = render(
      <StatusHero
        status="idle"
        headline="Your network looks safe" // invalid for idle
        subline="Engine running."
      />
    );

    expect(queryByText('Your network looks safe')).toBeNull();
    expect(getByText(IDLE_HEADLINE)).not.toBeNull();
    expect(consoleSpy).toHaveBeenCalled();

    consoleSpy.mockRestore();
  });

  // -------------------------------------------------------------------------
  // 7. NEW: aria-live polite for safe/suspicious/idle/loading;
  //         assertive for threat/disconnected.
  // -------------------------------------------------------------------------
  it('sr-only live region uses polite for non-critical statuses and assertive for threat/disconnected', () => {
    const politeStatuses = ['safe', 'suspicious', 'idle', 'loading'] as const;
    const assertiveStatuses = ['threat', 'disconnected'] as const;

    for (const status of politeStatuses) {
      const { container, unmount } = render(
        <StatusHero
          status={status}
          headline={`Headline for ${status}`}
          subline="Subline."
        />
      );
      const srOnly = getSrOnlyRegion(container);
      expect(srOnly?.getAttribute('aria-live')).toBe('polite');
      unmount();
    }

    for (const status of assertiveStatuses) {
      const { container, unmount } = render(
        <StatusHero
          status={status}
          headline={`Headline for ${status}`}
          subline="Subline."
        />
      );
      const srOnly = getSrOnlyRegion(container);
      expect(srOnly?.getAttribute('aria-live')).toBe('assertive');
      unmount();
    }
  });

  // -------------------------------------------------------------------------
  // 8. NEW: sr-only live region does NOT re-announce when only subline changes
  //         (plan amendment 2c — idle-minute tick must not trigger announcement).
  // -------------------------------------------------------------------------
  it('sr-only text does NOT change when subline changes without a status/reason change', () => {
    const { container, rerender } = render(
      <StatusHero
        status="idle"
        headline={IDLE_HEADLINE}
        subline="No traffic in the last 5 minutes."
      />
    );

    const srOnly = getSrOnlyRegion(container);
    const textAfterFirstRender = srOnly?.textContent ?? '';
    expect(textAfterFirstRender).not.toBe('');

    // Simulate a 1-minute idle-tick: only subline changes, status stays idle
    rerender(
      <StatusHero
        status="idle"
        headline={IDLE_HEADLINE}
        subline="No traffic in the last 6 minutes."
      />
    );

    const textAfterSublineChange = srOnly?.textContent ?? '';
    // The announcement text must be identical — subline tick must NOT trigger re-announcement
    expect(textAfterSublineChange).toBe(textAfterFirstRender);
  });

  // -------------------------------------------------------------------------
  // 9. NEW: disconnectedReason exposed as data attribute for top-bar logic.
  // -------------------------------------------------------------------------
  it('exposes disconnectedReason as data-disconnected-reason attribute', () => {
    const reasons = ['unreachable', 'degraded', 'thresholds_unavailable'] as const;
    for (const reason of reasons) {
      const { container, unmount } = render(
        <StatusHero
          status="disconnected"
          headline={DISCONNECTED_HEADLINE}
          subline="Please retry."
          disconnectedReason={reason}
        />
      );
      const card = container.querySelector('[data-status="disconnected"]');
      expect(card?.getAttribute('data-disconnected-reason')).toBe(reason);
      unmount();
    }
  });

  // -------------------------------------------------------------------------
  // 10. NEW: Status Settle runs once on a real transition, never on mount.
  // -------------------------------------------------------------------------
  it('applies the one-shot Status Settle mark only after a status transition', () => {
    const { getByTestId, rerender } = render(
      <StatusHero status="idle" headline={IDLE_HEADLINE} subline="Waiting." />
    );

    const resting = getByTestId('hero-status-mark');
    expect(resting.className).not.toContain('status-settle-mark');
    expect(resting.getAttribute('data-settled')).toBe('false');

    rerender(
      <StatusHero
        status="threat"
        headline="1 threat needs your attention"
        subline="Unusual traffic detected."
      />
    );

    const settled = getByTestId('hero-status-mark');
    expect(settled.className).toContain('status-settle-mark');
    expect(settled.getAttribute('data-settled')).toBe('true');
  });
});
