import { describe, expect, it } from 'vitest';
import { deriveModelHealth, formatPercent, toPercent } from './modelHealth';

const evasion = {
  timestamp: '2026-11-08T08:10:46.532064',
  clean_f1_hardened: 0.9798516768392729,
  hardened_model: {
    '0.0': { F1: 0.9798516768392729 },
    '0.1': { F1: 0.9821896280775275 },
    '0.5': { F1: 0.9821896280775275 },
  },
  unhardened_baseline: {
    '0.0': { F1: 0.9947104117843991 },
    '0.5': { F1: 0 },
  },
  comparison: [
    { perturbation_pct: 0, hardened_f1: 0.9798516768392729, baseline_f1: 0.9947104117843991 },
    { perturbation_pct: 50, hardened_f1: 0.9821896280775275, baseline_f1: 0 },
  ],
};

const latency = {
  benchmark_timestamp: '2026-11-08T08:40:15Z',
  latency_ms: { p95: 0.7928, target_p95: 50 },
};

const matrix = {
  unsw_nb15: {
    records: [
      {
        dataset: 'unsw_nb15',
        paradigm: 'v1_raw_baseline',
        method: 'unaligned_11feat',
        supervision: 'unsupervised',
        f1: 0.0056,
      },
      {
        dataset: 'unsw_nb15',
        paradigm: 'aligned_zero_shot',
        method: 'semantic_alignment',
        supervision: 'unsupervised',
        f1: 0.9473684210526316,
      },
    ],
  },
};

describe('deriveModelHealth', () => {
  it('derives every metric from the benchmark payloads', () => {
    const facts = deriveModelHealth(evasion, latency, matrix, null);

    expect(facts.detectionAccuracyPct).toBe(98);
    expect(facts.detectionF1).toBeCloseTo(0.97985, 4);
    expect(facts.disguisedAccuracyPct).toBe(98.2);
    expect(facts.baselineDisguisedPct).toBe(0);
    expect(facts.responseSpeedMs).toBeCloseTo(0.7928, 4);
    expect(facts.targetMs).toBe(50);
    expect(facts.primarySeries).toHaveLength(2);
    expect(facts.primarySeries[1]).toEqual({ x: 50, y: 98.21896280775275 });
    expect(facts.baselineSeries[1]).toEqual({ x: 50, y: 0 });
    expect(facts.verifiedAt).toBe('2026-11-08T08:10:46.532064');
  });

  it('prefers the aligned zero-shot matrix row', () => {
    const facts = deriveModelHealth(evasion, latency, matrix, null);
    expect(facts.datasets).toEqual([
      {
        dataset: 'unsw_nb15',
        method: 'semantic_alignment',
        supervision: 'unsupervised',
        f1Pct: 94.7,
      },
    ]);
  });

  it('falls back to calibration precision/recall when no F1 exists', () => {
    const facts = deriveModelHealth(null, null, null, {
      metrics: { precision: 1, recall: 0.5 },
    });
    expect(facts.detectionF1).toBeCloseTo(0.6667, 3);
    expect(facts.detectionAccuracyPct).toBe(66.7);
    expect(facts.disguisedAccuracyPct).toBeNull();
    expect(facts.responseSpeedMs).toBeNull();
    expect(facts.primarySeries).toEqual([]);
    expect(facts.datasets).toEqual([]);
  });

  it('never throws on malformed input', () => {
    const facts = deriveModelHealth('nope', 42, [], { metrics: 'bad' });
    expect(facts.detectionAccuracyPct).toBeNull();
    expect(facts.disguisedAccuracyPct).toBeNull();
    expect(facts.baselineDisguisedPct).toBeNull();
    expect(facts.responseSpeedMs).toBeNull();
    expect(facts.verifiedAt).toBeNull();
  });

  it('formats percentages with one decimal place', () => {
    expect(toPercent(0.97985)).toBe(98);
    expect(formatPercent(98)).toBe('98.0%');
    expect(formatPercent(null)).toBe('—');
  });
});
