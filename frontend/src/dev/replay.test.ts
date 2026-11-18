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

  it('rule: replay does not mutate the fixture, re-bases timestamps, marks flows simulated, never sends a batch over 1000', async () => {
    // Deep clone copy to assert absolute purity
    const frozenFixture: FlowInputRecord[] = JSON.parse(JSON.stringify(sampleFlows));
    const nowSeconds = 1_700_100_000;

    // 1. Re-base timestamps check
    const rebased = rebaseFlowTimestamps(sampleFlows, nowSeconds);
    expect(rebased.length).toBe(2);
    // flow 0 (idx 0, total 2): 1_700_100_000 - (2 - 0)*2 = 1_700_100_000 - 4 = 1_700_099_996
    expect(rebased[0].timestamp).toBe(nowSeconds - 4);
    // flow 1 (idx 1, total 2): 1_700_100_000 - (2 - 1)*2 = 1_700_100_000 - 2 = 1_700_099_998
    expect(rebased[1].timestamp).toBe(nowSeconds - 2);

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
});

