import { useEffect, useRef, useState } from 'react';
import type { HeroStatus } from '../types';

/**
 * Tracks hero status transitions so the Status Settle spring can run exactly
 * once per real change.
 *
 * - No settle on first mount (the page loads at rest).
 * - No settle while entering `loading` (the interface stays calm).
 * - Every other transition increments `settleKey`; using it as a React key
 *   remounts the mark so the one-shot CSS animation replays exactly once.
 */
export interface StatusSettleState {
  settleKey: number;
  shouldSettle: boolean;
}

export function useStatusSettle(status: HeroStatus): StatusSettleState {
  const previousStatus = useRef<HeroStatus | null>(null);
  const [settle, setSettle] = useState<StatusSettleState>({
    settleKey: 0,
    shouldSettle: false,
  });

  useEffect(() => {
    const previous = previousStatus.current;
    previousStatus.current = status;

    if (previous === null || previous === status || status === 'loading') {
      return;
    }

    setSettle((current) => ({
      settleKey: current.settleKey + 1,
      shouldSettle: true,
    }));
  }, [status]);

  return settle;
}
