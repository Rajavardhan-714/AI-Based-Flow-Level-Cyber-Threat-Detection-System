import { describe, it, expect, vi } from 'vitest';
import { render, fireEvent } from '@testing-library/react';
import { StatusHero, DISCONNECTED_HEADLINE } from './StatusHero';

describe('StatusHero component', () => {
  it('renders safe state with aria-live polite and green edge', () => {
    const { container, getByText } = render(
      <StatusHero
        status="safe"
        headline="Your network looks safe"
        subline="No unusual spikes detected in the last hour."
      />
    );
    expect(getByText('Your network looks safe')).not.toBeNull();
    const hero = container.querySelector('[data-status="safe"]');
    expect(hero?.getAttribute('aria-live')).toBe('polite');
    expect(hero?.className).toContain('border-safe');
  });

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
});
