import { describe, it, expect, vi } from 'vitest';
import { loadThresholds, ThresholdLoadError, classifySeverity } from './thresholds';
import { mapPredictionToFlowRecord } from './formatters';
import { correlateFlows } from './alertCorrelation';
import type { FlowInputRecord, PredictionResponse, ThresholdConfig } from '../types';

describe('Threshold Loader Service', () => {
  it('rule: valid file parses decision_threshold and suspicious_lower_bound correctly', async () => {
    const mockJson = {
      decision_threshold: 0.45,
      suspicious_lower_bound: 0.35,
      calibration_date: '2026-11-09T08:37:30Z',
      model_version: 'v1.1.0',
    };
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => mockJson,
    } as unknown as Response);

    const config = await loadThresholds(mockFetch);
    expect(config.decision_threshold).toBe(0.45);
    expect(config.suspicious_lower_bound).toBe(0.35);
    expect(config.calibration_date).toBe('2026-11-09T08:37:30Z');
    expect(config.model_version).toBe('v1.1.0');
  });

  it('rule: normalizes calibration_date from generated_at when calibration_date is absent', async () => {
    const mockJson = {
      decision_threshold: 0.5,
      suspicious_lower_bound: 0.3,
      generated_at: '2026-11-09T08:37:30Z',
    };
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => mockJson,
    } as unknown as Response);

    const config = await loadThresholds(mockFetch);
    expect(config.calibration_date).toBe('2026-11-09T08:37:30Z');
    expect(config.generated_at).toBe('2026-11-09T08:37:30Z');
  });

  it('rule: missing file (HTTP 404/500) fails closed with ThresholdLoadError', async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      statusText: 'Not Found',
    } as unknown as Response);

    await expect(loadThresholds(mockFetch)).rejects.toThrow(ThresholdLoadError);
  });

  it('rule: network fetch failure fails closed with ThresholdLoadError', async () => {
    const mockFetch = vi.fn().mockRejectedValue(new Error('Network error'));
    await expect(loadThresholds(mockFetch)).rejects.toThrow(ThresholdLoadError);
  });

  it('rule: malformed JSON fails closed with ThresholdLoadError', async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => {
        throw new Error('Unexpected token');
      },
    } as unknown as Response);

    await expect(loadThresholds(mockFetch)).rejects.toThrow(ThresholdLoadError);
  });

  it('rule: missing or non-number decision_threshold fails closed with ThresholdLoadError', async () => {
    const mockFetch1 = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ suspicious_lower_bound: 0.35 }),
    } as unknown as Response);
    await expect(loadThresholds(mockFetch1)).rejects.toThrow(ThresholdLoadError);

    const mockFetch2 = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ decision_threshold: '0.45', suspicious_lower_bound: 0.35 }),
    } as unknown as Response);
    await expect(loadThresholds(mockFetch2)).rejects.toThrow(ThresholdLoadError);
  });

  it('rule: missing or non-number suspicious_lower_bound fails closed with ThresholdLoadError', async () => {
    const mockFetch1 = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ decision_threshold: 0.45 }),
    } as unknown as Response);
    await expect(loadThresholds(mockFetch1)).rejects.toThrow(ThresholdLoadError);

    const mockFetch2 = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ decision_threshold: 0.45, suspicious_lower_bound: null }),
    } as unknown as Response);
    await expect(loadThresholds(mockFetch2)).rejects.toThrow(ThresholdLoadError);
  });

  it('rule: out-of-range lower bound >= decision threshold fails closed with ThresholdLoadError', async () => {
    // Equal bounds
    const mockFetchEqual = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ decision_threshold: 0.45, suspicious_lower_bound: 0.45 }),
    } as unknown as Response);
    await expect(loadThresholds(mockFetchEqual)).rejects.toThrow(ThresholdLoadError);

    // Inverted bounds
    const mockFetchInverted = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ decision_threshold: 0.35, suspicious_lower_bound: 0.45 }),
    } as unknown as Response);
    await expect(loadThresholds(mockFetchInverted)).rejects.toThrow(ThresholdLoadError);
  });

  it('rule: non-positive lower bound <= 0 fails closed with ThresholdLoadError', async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ decision_threshold: 0.45, suspicious_lower_bound: 0 }),
    } as unknown as Response);
    await expect(loadThresholds(mockFetch)).rejects.toThrow(ThresholdLoadError);
  });

  it('rule: decision_threshold > 1.0 fails closed with ThresholdLoadError', async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ decision_threshold: 1.05, suspicious_lower_bound: 0.4 }),
    } as unknown as Response);
    await expect(loadThresholds(mockFetch)).rejects.toThrow(ThresholdLoadError);
  });

  it('rule: no function reads Date.now() or Math.random() (time is always an argument)', async () => {
    const dateSpy = vi.spyOn(Date, 'now');
    const mathSpy = vi.spyOn(Math, 'random');

    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ decision_threshold: 0.5, suspicious_lower_bound: 0.3 }),
    } as unknown as Response);

    await loadThresholds(mockFetch);
    classifySeverity(0.5, false, { decision_threshold: 0.5, suspicious_lower_bound: 0.3 });

    expect(dateSpy).not.toHaveBeenCalled();
    expect(mathSpy).not.toHaveBeenCalled();

    dateSpy.mockRestore();
    mathSpy.mockRestore();
  });

  describe('classifySeverity & Single-Source-of-Truth Agreement', () => {
    const thresholds: ThresholdConfig = {
      decision_threshold: 0.45,
      suspicious_lower_bound: 0.35,
    };

    it('rule: null thresholds returns undefined (fail-closed non-classification)', () => {
      expect(classifySeverity(0.99, true, null)).toBeUndefined();
      expect(classifySeverity(0.1, false, null)).toBeUndefined();
    });

    it('rule: classifySeverity returns undefined for NaN or non-finite fused_risk (never safe)', () => {
      expect(classifySeverity(NaN, false, thresholds)).toBeUndefined();
      expect(classifySeverity(Infinity, false, thresholds)).toBeUndefined();
      expect(classifySeverity(-Infinity, false, thresholds)).toBeUndefined();
    });

    it('rule: classifySeverity applies boundaries correctly', () => {
      // Just below suspicious lower bound
      expect(classifySeverity(0.349, false, thresholds)).toBe('safe');
      // At suspicious lower bound
      expect(classifySeverity(0.350, false, thresholds)).toBe('suspicious');
      // Just below decision threshold
      expect(classifySeverity(0.449, false, thresholds)).toBe('suspicious');
      // At decision threshold
      expect(classifySeverity(0.450, false, thresholds)).toBe('threat');
      // Above decision threshold
      expect(classifySeverity(0.850, false, thresholds)).toBe('threat');
      // is_threat true overrides fused_risk
      expect(classifySeverity(0.01, true, thresholds)).toBe('threat');
    });

    it('rule: mapPredictionToFlowRecord and correlateFlows agree on boundary values', () => {
      const cases = [
        {
          name: 'just below lower bound',
          fused_risk: 0.349,
          is_threat: false,
          expectedSeverity: 'safe' as const,
          alertGenerated: false,
        },
        {
          name: 'at lower bound',
          fused_risk: 0.350,
          is_threat: false,
          expectedSeverity: 'suspicious' as const,
          alertGenerated: true,
        },
        {
          name: 'just below decision',
          fused_risk: 0.449,
          is_threat: false,
          expectedSeverity: 'suspicious' as const,
          alertGenerated: true,
        },
        {
          name: 'at decision',
          fused_risk: 0.450,
          is_threat: false,
          expectedSeverity: 'threat' as const,
          alertGenerated: true,
        },
        {
          name: 'is_threat true regardless of score',
          fused_risk: 0.05,
          is_threat: true,
          expectedSeverity: 'threat' as const,
          alertGenerated: true,
        },
      ];

      for (const c of cases) {
        // Call site 1: mapPredictionToFlowRecord (formatters.ts)
        const pred: PredictionResponse = {
          flow_id: `flow-${c.fused_risk}`,
          src_ip: '10.0.0.1',
          dst_ip: '10.0.0.2',
          src_port: 1234,
          dst_port: 80,
          protocol: 6,
          timestamp: 1_700_000_000,
          duration: 0.1,
          fused_risk: c.fused_risk,
          xgb_prob: c.fused_risk,
          ueba_risk: c.fused_risk,
          is_threat: c.is_threat,
          latency_ms: 5,
        };
        const input: FlowInputRecord = {
          flow_id: `flow-${c.fused_risk}`,
          src_ip: '10.0.0.1',
          dst_ip: '10.0.0.2',
          src_port: 1234,
          dst_port: 80,
          protocol: 6,
        };
        const mapped = mapPredictionToFlowRecord(pred, input, thresholds, 1_700_000_000_000);
        expect(mapped.severity, `mapPredictionToFlowRecord failed on ${c.name}`).toBe(
          c.expectedSeverity
        );

        // Call site 2: correlateFlows (alertCorrelation.ts)
        const alerts = correlateFlows([], [mapped], thresholds, 0, 1_700_000_000_000);
        if (c.alertGenerated) {
          expect(alerts.length, `correlateFlows should produce 1 alert on ${c.name}`).toBe(1);
          expect(alerts[0].severity, `correlateFlows severity mismatch on ${c.name}`).toBe(
            c.expectedSeverity
          );
        } else {
          expect(alerts.length, `correlateFlows should produce 0 alerts on ${c.name}`).toBe(0);
        }
      }
    });
  });
});
