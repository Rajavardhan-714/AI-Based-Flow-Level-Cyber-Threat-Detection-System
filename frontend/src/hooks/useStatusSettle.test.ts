import { describe, expect, it } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { useStatusSettle } from './useStatusSettle';
import type { HeroStatus } from '../types';

function transition(
  rerender: (props: { status: HeroStatus }) => void,
  status: HeroStatus
) {
  act(() => {
    rerender({ status });
  });
}

describe('useStatusSettle', () => {
  it('rests on initial mount', () => {
    const { result } = renderHook(({ status }: { status: HeroStatus }) =>
      useStatusSettle(status), { initialProps: { status: 'idle' } }
    );

    expect(result.current).toEqual({ settleKey: 0, shouldSettle: false });
  });

  it('fires once when the status changes to threat', () => {
    const { result, rerender } = renderHook(
      ({ status }: { status: HeroStatus }) => useStatusSettle(status),
      { initialProps: { status: 'idle' } }
    );

    transition(rerender, 'threat');
    expect(result.current).toEqual({ settleKey: 1, shouldSettle: true });
  });

  it('does not replay when the same status re-renders', () => {
    const { result, rerender } = renderHook(
      ({ status }: { status: HeroStatus }) => useStatusSettle(status),
      { initialProps: { status: 'idle' } }
    );

    transition(rerender, 'threat');
    transition(rerender, 'threat');
    expect(result.current.settleKey).toBe(1);
  });

  it('advances on each distinct transition', () => {
    const { result, rerender } = renderHook(
      ({ status }: { status: HeroStatus }) => useStatusSettle(status),
      { initialProps: { status: 'idle' } }
    );

    transition(rerender, 'threat');
    transition(rerender, 'suspicious');
    transition(rerender, 'safe');
    expect(result.current.settleKey).toBe(3);
  });

  it('stays calm while entering loading', () => {
    const { result, rerender } = renderHook(
      ({ status }: { status: HeroStatus }) => useStatusSettle(status),
      { initialProps: { status: 'idle' } }
    );

    transition(rerender, 'loading');
    expect(result.current.settleKey).toBe(0);

    transition(rerender, 'threat');
    expect(result.current.settleKey).toBe(1);
  });
});
