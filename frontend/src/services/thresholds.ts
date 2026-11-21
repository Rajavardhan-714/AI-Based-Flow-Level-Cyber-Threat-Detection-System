/**
 * Threshold Loader Service (Task 13-03-02)
 *
 * Loads and validates threshold calibration for threat and suspicious classifications.
 * Fail Closed: if file is missing, corrupt, non-numeric, or violates 0 < slb < dt <= 1.0,
 * throws ThresholdLoadError. Never falls back to optimistic defaults.
 */

import type { Severity, ThresholdConfig } from '../types';

export class ThresholdLoadError extends Error {
  constructor(message: string, public readonly cause?: unknown) {
    super(message);
    this.name = 'ThresholdLoadError';
  }
}

/**
 * Classifies a flow into a Severity level given fused_risk, is_threat, and thresholds.
 * Single source of truth for flow classification across Sentinel AI.
 * Fail Closed: if thresholds is null, returns undefined (strict non-classification).
 */
export function classifySeverity(
  fused_risk: number,
  is_threat: boolean,
  thresholds: ThresholdConfig | null
): Severity | undefined {
  // CR-14: fail closed for null thresholds and non-finite scores (NaN, ±Infinity → undefined, never 'safe')
  if (thresholds === null || typeof fused_risk !== 'number' || !Number.isFinite(fused_risk)) {
    return undefined;
  }
  if (is_threat || fused_risk >= thresholds.decision_threshold) {
    return 'threat';
  }
  if (fused_risk >= thresholds.suspicious_lower_bound) {
    return 'suspicious';
  }
  return 'safe';
}

/**
 * Loads threshold calibration from JSON.
 * Validates:
 *   - decision_threshold and suspicious_lower_bound are finite positive numbers
 *   - 0 < suspicious_lower_bound < decision_threshold <= 1.0
 *   - Normalizes calibration_date from calibration_date || generated_at
 */
export async function loadThresholds(
  fetchFn: typeof fetch = fetch,
  url = '/data/threshold_calibration.json'
): Promise<ThresholdConfig> {
  let response: Response;
  try {
    response = await fetchFn(url);
  } catch (err) {
    throw new ThresholdLoadError(`Failed to fetch calibration file from ${url}`, err);
  }

  if (!response.ok) {
    throw new ThresholdLoadError(
      `Calibration file fetch returned HTTP ${response.status}: ${response.statusText}`
    );
  }

  let data: any;
  try {
    data = await response.json();
  } catch (err) {
    throw new ThresholdLoadError('Failed to parse threshold calibration JSON', err);
  }

  if (!data || typeof data !== 'object') {
    throw new ThresholdLoadError('Threshold calibration root must be a valid JSON object');
  }

  const dt = data.decision_threshold;
  const slb = data.suspicious_lower_bound;

  if (typeof dt !== 'number' || !Number.isFinite(dt)) {
    throw new ThresholdLoadError(
      `Invalid decision_threshold: expected finite number, got ${typeof dt} (${dt})`
    );
  }

  if (typeof slb !== 'number' || !Number.isFinite(slb)) {
    throw new ThresholdLoadError(
      `Invalid suspicious_lower_bound: expected finite number, got ${typeof slb} (${slb})`
    );
  }

  if (slb <= 0) {
    throw new ThresholdLoadError(
      `Invalid bounds: suspicious_lower_bound must be > 0, got ${slb}`
    );
  }

  if (slb >= dt) {
    throw new ThresholdLoadError(
      `Invalid bounds: suspicious_lower_bound (${slb}) must be strictly less than decision_threshold (${dt})`
    );
  }

  if (dt > 1.0) {
    throw new ThresholdLoadError(
      `Invalid bounds: decision_threshold must be <= 1.0, got ${dt}`
    );
  }

  const calibration_date =
    typeof data.calibration_date === 'string'
      ? data.calibration_date
      : typeof data.generated_at === 'string'
      ? data.generated_at
      : undefined;

  return {
    decision_threshold: dt,
    suspicious_lower_bound: slb,
    calibration_date,
    model_version: typeof data.model_version === 'string' ? data.model_version : undefined,
    generated_at: typeof data.generated_at === 'string' ? data.generated_at : undefined,
  };
}

