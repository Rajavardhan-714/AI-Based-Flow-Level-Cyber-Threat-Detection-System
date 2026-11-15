import { describe, it, expect, vi } from 'vitest';
import { loadThresholds, ThresholdLoadError } from './thresholds';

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

    expect(dateSpy).not.toHaveBeenCalled();
    expect(mathSpy).not.toHaveBeenCalled();

    dateSpy.mockRestore();
    mathSpy.mockRestore();
  });
});
