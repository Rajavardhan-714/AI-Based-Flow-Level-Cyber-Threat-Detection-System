import { useEffect, useState } from 'react';
import { fetchBenchmarkSummary } from '../services/api';

/**
 * Loads the four approved benchmark JSON files once per mount.
 *
 * Each file resolves independently: a missing file yields `null` for that
 * slice instead of failing the whole screen. The abort signal is raised on
 * unmount so a slow request can never update state after teardown.
 */

export interface Benchmarks {
  calibration: unknown;
  evasion: unknown;
  latency: unknown;
  matrix: unknown;
}

export interface UseBenchmarksResult {
  benchmarks: Benchmarks;
  loading: boolean;
  error: string | null;
}

const EMPTY: Benchmarks = {
  calibration: null,
  evasion: null,
  latency: null,
  matrix: null,
};

const FILES: Array<[keyof Benchmarks, string]> = [
  ['calibration', 'threshold_calibration'],
  ['evasion', 'evasion_hardening_benchmark'],
  ['latency', 'streaming_latency_benchmark'],
  ['matrix', 'cross_dataset_generalization_matrix'],
];

export function useBenchmarks(): UseBenchmarksResult {
  const [result, setResult] = useState<UseBenchmarksResult>({
    benchmarks: EMPTY,
    loading: true,
    error: null,
  });

  useEffect(() => {
    const controller = new AbortController();
    let alive = true;

    Promise.all(
      FILES.map(async ([key, name]) => {
        try {
          const data = await fetchBenchmarkSummary(name, controller.signal);
          return [key, data] as const;
        } catch {
          return [key, null] as const;
        }
      })
    ).then((entries) => {
      if (!alive) return;
      const next: Benchmarks = { ...EMPTY };
      for (const [key, value] of entries) {
        next[key] = value;
      }
      const anyLoaded = entries.some(([, value]) => value !== null);
      setResult({
        benchmarks: next,
        loading: false,
        error: anyLoaded ? null : 'Approved benchmark files could not be loaded.',
      });
    });

    return () => {
      alive = false;
      controller.abort();
    };
  }, []);

  return result;
}
