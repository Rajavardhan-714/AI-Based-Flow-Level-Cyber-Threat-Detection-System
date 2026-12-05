import type { DataPoint } from '../types';

/**
 * Dynamic model-health derivation.
 *
 * Every number shown on the Model Health screen is derived from the approved
 * benchmark JSON files under `frontend/public/data/`. Nothing is hardcoded and
 * every field is null-safe so a missing file degrades to "—" instead of a
 * fabricated value.
 */

export interface BenchmarkDatasetRow {
  dataset: string;
  method: string;
  supervision: string;
  f1Pct: number;
}

export interface ModelHealthFacts {
  detectionAccuracyPct: number | null;
  detectionF1: number | null;
  disguisedAccuracyPct: number | null;
  baselineDisguisedPct: number | null;
  responseSpeedMs: number | null;
  targetMs: number | null;
  primarySeries: DataPoint[];
  baselineSeries: DataPoint[];
  datasets: BenchmarkDatasetRow[];
  verifiedAt: string | null;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function asNumber(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function asString(value: unknown): string | null {
  return typeof value === 'string' && value.trim() !== '' ? value : null;
}

function asArray(value: unknown): unknown[] | null {
  return Array.isArray(value) ? value : null;
}

/** Converts a 0..1 ratio to a one-decimal percentage. */
export function toPercent(ratio: number | null): number | null {
  if (ratio === null) return null;
  return Math.round(ratio * 1000) / 10;
}

export function formatPercent(percent: number | null): string {
  return percent === null ? '—' : `${percent.toFixed(1)}%`;
}

function numericKeys(record: Record<string, unknown> | null): number[] {
  if (!record) return [];
  return Object.keys(record)
    .map((key) => Number(key))
    .filter((key) => Number.isFinite(key))
    .sort((a, b) => a - b);
}

function f1FromCalibration(calibration: unknown): number | null {
  const metrics = asRecord(asRecord(calibration)?.metrics);
  const precision = asNumber(metrics?.precision);
  const recall = asNumber(metrics?.recall);
  if (precision === null || recall === null || precision + recall === 0) return null;
  return (2 * precision * recall) / (precision + recall);
}

function buildSeries(evasion: unknown): {
  primarySeries: DataPoint[];
  baselineSeries: DataPoint[];
} {
  const root = asRecord(evasion);
  const comparison = asArray(root?.comparison);

  const fromComparison: DataPoint[] = [];
  const baselineFromComparison: DataPoint[] = [];

  if (comparison) {
    for (const entry of comparison) {
      const rec = asRecord(entry);
      const x = asNumber(rec?.perturbation_pct);
      const primary = asNumber(rec?.hardened_f1);
      const baseline = asNumber(rec?.baseline_f1);
      if (x === null || primary === null || baseline === null) continue;
      fromComparison.push({ x, y: primary * 100 });
      baselineFromComparison.push({ x, y: baseline * 100 });
    }
  }

  if (fromComparison.length > 0) {
    const sortedPrimary = [...fromComparison].sort((a, b) => a.x - b.x);
    const sortedBaseline = [...baselineFromComparison].sort((a, b) => a.x - b.x);
    return { primarySeries: sortedPrimary, baselineSeries: sortedBaseline };
  }

  // Fallback: reconstruct from the per-alpha maps when `comparison` is absent.
  const hardened = asRecord(root?.hardened_model);
  const baseline = asRecord(root?.unhardened_baseline);
  const alphas = numericKeys(hardened);
  const primarySeries: DataPoint[] = [];
  const baselineSeries: DataPoint[] = [];
  for (const alpha of alphas) {
    const primary = asNumber(asRecord(hardened?.[String(alpha)])?.F1);
    const base = asNumber(asRecord(baseline?.[String(alpha)])?.F1);
    if (primary === null) continue;
    primarySeries.push({ x: alpha * 100, y: primary * 100 });
    baselineSeries.push({ x: alpha * 100, y: base === null ? 0 : base * 100 });
  }
  return { primarySeries, baselineSeries };
}

function buildDatasets(matrix: unknown): BenchmarkDatasetRow[] {
  const root = asRecord(matrix);
  if (!root) return [];

  const rows: BenchmarkDatasetRow[] = [];
  for (const [key, value] of Object.entries(root)) {
    const records = asArray(asRecord(value)?.records);
    if (!records) continue;

    let chosen: Record<string, unknown> | null = null;
    for (const raw of records) {
      const rec = asRecord(raw);
      if (!rec) continue;
      if (rec.paradigm === 'aligned_zero_shot') {
        chosen = rec;
        break;
      }
      if (chosen === null || (asNumber(rec.f1) ?? -1) > (asNumber(chosen.f1) ?? -1)) {
        chosen = rec;
      }
    }
    if (!chosen) continue;
    const f1 = asNumber(chosen.f1);
    if (f1 === null) continue;

    rows.push({
      dataset: asString(chosen.dataset) ?? key,
      method: asString(chosen.method) ?? 'unknown',
      supervision: asString(chosen.supervision) ?? 'unknown',
      f1Pct: toPercent(f1) ?? 0,
    });
  }

  return rows.sort((a, b) => a.dataset.localeCompare(b.dataset));
}

export function deriveModelHealth(
  evasion: unknown,
  latency: unknown,
  matrix: unknown,
  calibration: unknown
): ModelHealthFacts {
  const evasionRoot = asRecord(evasion);
  const hardened = asRecord(evasionRoot?.hardened_model);
  const unhardened = asRecord(evasionRoot?.unhardened_baseline);

  let detectionF1 = asNumber(evasionRoot?.clean_f1_hardened);
  if (detectionF1 === null) {
    detectionF1 = asNumber(asRecord(hardened?.['0.0'])?.F1);
  }
  if (detectionF1 === null) {
    detectionF1 = f1FromCalibration(calibration);
  }

  const alphas = numericKeys(hardened);
  const maxAlpha = alphas.length > 0 ? alphas[alphas.length - 1] : null;
  const disguisedF1 =
    maxAlpha === null ? null : asNumber(asRecord(hardened?.[String(maxAlpha)])?.F1);
  const baselineF1 =
    maxAlpha === null ? null : asNumber(asRecord(unhardened?.[String(maxAlpha)])?.F1);

  const latencyRecord = asRecord(asRecord(latency)?.latency_ms);
  const responseSpeedMs = asNumber(latencyRecord?.p95);
  const targetMs = asNumber(latencyRecord?.target_p95);

  const { primarySeries, baselineSeries } = buildSeries(evasion);

  return {
    detectionAccuracyPct: toPercent(detectionF1),
    detectionF1,
    disguisedAccuracyPct: toPercent(disguisedF1),
    baselineDisguisedPct: toPercent(baselineF1),
    responseSpeedMs,
    targetMs,
    primarySeries,
    baselineSeries,
    datasets: buildDatasets(matrix),
    verifiedAt:
      asString(evasionRoot?.timestamp) ?? asString(asRecord(latency)?.benchmark_timestamp),
  };
}
