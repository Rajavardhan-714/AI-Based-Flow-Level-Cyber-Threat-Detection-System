import { describe, it, expect } from 'vitest';
import type { FlowInputRecord } from '../types';
import {
  MAX_THREAT_BATCH,
  THREAT_TIMESTAMP_SPACING_SECONDS,
  buildThreatBatch,
  clampThreatCount,
  loadThreatFixtureFlows,
  selectThreatFlows,
} from './threats';

const flow = (flowId: string): FlowInputRecord => ({
  flow_id: flowId,
  src_ip: '198.51.100.10',
  dst_ip: '203.0.113.10',
  src_port: 0,
  dst_port: 443,
  protocol: 6,
  timestamp: 1_700_000_000,
  duration: 1,
});

describe('Threat traffic generator', () => {
  const flows = [flow('flow-sample-01'), flow('flow-sample-16'), flow('flow-sample-17')];
  const provenance = [
    { flow_id: 'flow-sample-01', expected_class: 'Safe' },
    { flow_id: 'flow-sample-16', expected_class: 'Threat' },
    { flow_id: 'flow-sample-17', expected_class: 'Suspicious' },
  ];

  it('selects only Threat-classified fixtures, preserving fixture order', () => {
    expect(selectThreatFlows(flows, provenance).map((f) => f.flow_id)).toEqual([
      'flow-sample-16',
    ]);
  });

  it('clamps a requested count into 1-100', () => {
    expect(clampThreatCount(Number.NaN)).toBe(1);
    expect(clampThreatCount(0)).toBe(1);
    expect(clampThreatCount(-5)).toBe(1);
    expect(clampThreatCount(7.9)).toBe(7);
    expect(clampThreatCount(MAX_THREAT_BATCH + 1)).toBe(MAX_THREAT_BATCH);
  });

  it('builds N uniquely identified clones ending at now, without mutating the fixture', () => {
    const threatFlows = [flow('flow-sample-16'), flow('flow-sample-17')];
    const frozen = JSON.parse(JSON.stringify(threatFlows));
    const nowSeconds = 1_700_100_000;

    const batch = buildThreatBatch(threatFlows, 5, { nowSeconds, runTag: 'run1' });

    expect(batch).toHaveLength(5);
    expect(new Set(batch.map((f) => f.flow_id)).size).toBe(5);
    expect(batch.every((f) => (f.flow_id ?? '').startsWith('flow-sample-'))).toBe(true);
    expect(batch.map((f) => f.flow_id)).toEqual([
      'flow-sample-16-trun1-1',
      'flow-sample-17-trun1-2',
      'flow-sample-16-trun1-3',
      'flow-sample-17-trun1-4',
      'flow-sample-16-trun1-5',
    ]);
    expect(batch[4].timestamp).toBe(nowSeconds);
    expect(batch[0].timestamp).toBe(
      nowSeconds - 4 * THREAT_TIMESTAMP_SPACING_SECONDS
    );
    expect(threatFlows).toEqual(frozen);
  });

  it('uses a distinct run tag so repeated sends cannot collide', () => {
    const threatFlows = [flow('flow-sample-16')];
    const first = buildThreatBatch(threatFlows, 2, { runTag: 'a' });
    const second = buildThreatBatch(threatFlows, 2, { runTag: 'b' });
    const ids = new Set([...first, ...second].map((f) => f.flow_id));
    expect(ids.size).toBe(4);
  });

  it('refuses to build a batch when the fixture has no threat flows', () => {
    expect(() => buildThreatBatch([], 1)).toThrow(/no threat flows/i);
  });

  it('loads the five approved threat flows from the real fixture and provenance', async () => {
    const threatFlows = await loadThreatFixtureFlows();
    expect(threatFlows.map((f) => f.flow_id)).toEqual([
      'flow-sample-16',
      'flow-sample-17',
      'flow-sample-18',
      'flow-sample-19',
      'flow-sample-20',
    ]);
  });
});
