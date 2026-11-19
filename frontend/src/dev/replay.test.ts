import { describe, it, expect, vi, afterEach } from 'vitest';
import { rebaseFlowTimestamps, chunkFlows, runReplay } from './replay';
import type { FlowInputRecord, BatchPredictResponse, PredictionResponse, ThresholdConfig } from '../types';

describe('Dev Replay Utility', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  const sampleThresholds: ThresholdConfig = {
    decision_threshold: 0.45,
    suspicious_lower_bound: 0.35,
  };

  const sampleFlows: FlowInputRecord[] = [
    {
      flow_id: 'flow-1',
      src_ip: '198.51.100.10',
      dst_ip: '198.51.100.200',
      protocol: 6,
      dst_port: 443,
      timestamp: 1_700_000_000,
    },
    {
      flow_id: 'flow-2',
      src_ip: '198.51.100.20',
      dst_ip: '198.51.100.200',
      protocol: 6,
      dst_port: 80,
      timestamp: 1_700_000_010,
    },
  ];

  it('rule: replay does not mutate the fixture, re-bases timestamps with constant shift, marks flows simulated, never sends a batch over 1000', async () => {
    // Deep clone copy to assert absolute purity
    const frozenFixture: FlowInputRecord[] = JSON.parse(JSON.stringify(sampleFlows));
    const nowSeconds = 1_700_100_000;

    // 1. Re-base timestamps check (constant shift preserves original 10s gap, ends at nowSeconds)
    const rebased = rebaseFlowTimestamps(sampleFlows, nowSeconds);
    expect(rebased.length).toBe(2);
    // flow 0: 1_700_000_000 + (nowSeconds - 1_700_000_010) = nowSeconds - 10
    expect(rebased[0].timestamp).toBe(nowSeconds - 10);
    // flow 1: 1_700_000_010 + (nowSeconds - 1_700_000_010) = nowSeconds
    expect(rebased[1].timestamp).toBe(nowSeconds);
    // Preserves inter-flow gap exactly (10 seconds)
    expect(rebased[1].timestamp! - rebased[0].timestamp!).toBe(10);

    // Assert input fixture was NOT mutated
    expect(sampleFlows).toEqual(frozenFixture);

    // 2. Mock batch prediction service
    const mockPostBatch = vi.fn().mockImplementation(async (batch: FlowInputRecord[]) => {
      // Must never send batch over 1000
      expect(batch.length).toBeLessThanOrEqual(1000);
      const predictions: PredictionResponse[] = batch.map((b) => ({
        flow_id: b.flow_id || 'test',
        src_ip: b.src_ip || '198.51.100.1',
        dst_ip: b.dst_ip || '198.51.100.2',
        src_port: 1234,
        dst_port: b.dst_port || 443,
        protocol: 6,
        timestamp: b.timestamp || 0,
        duration: 0.1,
        xgb_prob: 0.5,
        ueba_risk: 0.5,
        fused_risk: 0.5,
        is_threat: true,
        latency_ms: 5.5,
      }));
      const resp: BatchPredictResponse = {
        predictions,
        count: predictions.length,
        batch_latency_ms: 10,
      };
      return resp;
    });

    // 3. Run replay
    const results = await runReplay({
      flows: sampleFlows,
      thresholds: sampleThresholds,
      postBatchFn: mockPostBatch,
      nowSeconds,
    });

    expect(results.length).toBe(2);
    // Every row must be marked simulated/isSample = true
    for (const rec of results) {
      expect(rec.isSample).toBe(true);
      expect(rec.severity).toBe('threat');
    }

    // Input array must still be completely unmutated
    expect(sampleFlows).toEqual(frozenFixture);
  });

  it('rule: chunkFlows rejects chunks larger than 1000 and splits large arrays properly', () => {
    // Rejects maxChunkSize > 1000
    expect(() => chunkFlows([], 1001)).toThrow(/Cannot create chunks larger than 1000/);

    // Splits 2500 items into [1000, 1000, 500]
    const largeList = Array.from({ length: 2500 }, (_, i) => i);
    const chunks = chunkFlows(largeList, 1000);
    expect(chunks.length).toBe(3);
    expect(chunks[0].length).toBe(1000);
    expect(chunks[1].length).toBe(1000);
    expect(chunks[2].length).toBe(500);
  });

  it('rule: runReplay returns empty array when given empty flows and sends nothing', async () => {
    const postSpy = vi.fn();
    const result = await runReplay({
      flows: [],
      thresholds: sampleThresholds,
      postBatchFn: postSpy,
    });
    expect(result).toEqual([]);
    expect(postSpy).not.toHaveBeenCalled();
  });

  it('rule: rebaseFlowTimestamps preserves relative gaps between flows across arbitrary non-uniform intervals', () => {
    const flowsWithGaps: FlowInputRecord[] = [
      { flow_id: 'g-1', timestamp: 100 },
      { flow_id: 'g-2', timestamp: 105.5 }, // +5.5s gap
      { flow_id: 'g-3', timestamp: 130 },   // +24.5s gap
      { flow_id: 'g-4', timestamp: 190.2 }, // +60.2s gap
      { flow_id: 'g-5', timestamp: 220 },   // +29.8s gap (last)
    ];

    const targetNow = 1_700_500_000;
    const rebased = rebaseFlowTimestamps(flowsWithGaps, targetNow);

    expect(rebased.length).toBe(5);
    // Last flow lands precisely at targetNow
    expect(rebased[4].timestamp).toBe(targetNow);

    // Assert every original delta equals rebased delta
    for (let i = 1; i < flowsWithGaps.length; i++) {
      const origDelta = flowsWithGaps[i].timestamp! - flowsWithGaps[i - 1].timestamp!;
      const rebasedDelta = rebased[i].timestamp! - rebased[i - 1].timestamp!;
      expect(rebasedDelta).toBeCloseTo(origDelta, 5);
    }
  });

  it('rule: JSON serialization round-trip preserves full float precision with 17 significant digits', () => {
    const fullPrecisionFloat = 0.12345678901234567;
    const testRecord: FlowInputRecord = {
      flow_id: 'precision-test',
      src_ip: '198.51.100.1',
      dst_ip: '203.0.113.1',
      protocol: 6,
      dst_port: 443,
      timestamp: 1_700_000_000,
      features: {
        'Flow Bytes/s': fullPrecisionFloat,
        'Active Mean': 987654.3210987654,
      },
    };

    const serialized = JSON.stringify(testRecord);
    const parsed = JSON.parse(serialized) as FlowInputRecord;

    expect(parsed.features!['Flow Bytes/s']).toBe(fullPrecisionFloat);
    expect(parsed.features!['Flow Bytes/s']).toBe(0.12345678901234567);
    expect(parsed.features!['Active Mean']).toBe(987654.3210987654);
  });
});

