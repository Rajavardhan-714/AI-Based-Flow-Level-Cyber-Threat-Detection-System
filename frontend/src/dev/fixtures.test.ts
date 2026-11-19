import { describe, it, expect } from 'vitest';
import fixtureJson from './fixtures/sample_flows.json';
import provenanceJson from './fixtures/sample_flows_provenance.json';

const REQUIRED_ROW_KEYS = [
  'flow_id',
  'src_ip',
  'dst_ip',
  'src_port',
  'dst_port',
  'protocol',
  'timestamp',
  'duration',
  'features',
];

const CANONICAL_77_FEATURES = [
  'Destination Port',
  'Flow Duration',
  'Total Fwd Packets',
  'Total Backward Packets',
  'Fwd Packets Length Total',
  'Bwd Packets Length Total',
  'Fwd Packet Length Max',
  'Fwd Packet Length Min',
  'Fwd Packet Length Mean',
  'Fwd Packet Length Std',
  'Bwd Packet Length Max',
  'Bwd Packet Length Min',
  'Bwd Packet Length Mean',
  'Bwd Packet Length Std',
  'Flow Bytes/s',
  'Flow Packets/s',
  'Flow IAT Mean',
  'Flow IAT Std',
  'Flow IAT Max',
  'Flow IAT Min',
  'Fwd IAT Total',
  'Fwd IAT Mean',
  'Fwd IAT Std',
  'Fwd IAT Max',
  'Fwd IAT Min',
  'Bwd IAT Total',
  'Bwd IAT Mean',
  'Bwd IAT Std',
  'Bwd IAT Max',
  'Bwd IAT Min',
  'Fwd PSH Flags',
  'Bwd PSH Flags',
  'Fwd URG Flags',
  'Bwd URG Flags',
  'Fwd Header Length',
  'Bwd Header Length',
  'Fwd Packets/s',
  'Bwd Packets/s',
  'Min Packet Length',
  'Max Packet Length',
  'Packet Length Mean',
  'Packet Length Std',
  'Packet Length Variance',
  'FIN Flag Count',
  'SYN Flag Count',
  'RST Flag Count',
  'PSH Flag Count',
  'ACK Flag Count',
  'URG Flag Count',
  'CWE Flag Count',
  'ECE Flag Count',
  'Down/Up Ratio',
  'Average Packet Size',
  'Avg Fwd Segment Size',
  'Avg Bwd Segment Size',
  'Fwd Avg Bytes/Bulk',
  'Fwd Avg Packets/Bulk',
  'Fwd Avg Bulk Rate',
  'Bwd Avg Bytes/Bulk',
  'Bwd Avg Packets/Bulk',
  'Bwd Avg Bulk Rate',
  'Subflow Fwd Packets',
  'Subflow Fwd Bytes',
  'Subflow Bwd Packets',
  'Subflow Bwd Bytes',
  'Init_Win_bytes_forward',
  'Init_Win_bytes_backward',
  'act_data_pkt_fwd',
  'min_seg_size_forward',
  'Active Mean',
  'Active Std',
  'Active Max',
  'Active Min',
  'Idle Mean',
  'Idle Std',
  'Idle Max',
  'Idle Min',
];

describe('Dev Replay Fixture Integrity & Provenance', () => {
  it('rule: fixture contains exactly 20 flows with 9 required keys', () => {
    expect(Array.isArray(fixtureJson)).toBe(true);
    expect(fixtureJson.length).toBe(20);

    for (const [idx, row] of fixtureJson.entries()) {
      for (const key of REQUIRED_ROW_KEYS) {
        expect(row, `Row ${idx} missing key ${key}`).toHaveProperty(key);
      }
      expect(typeof row.flow_id).toBe('string');
      expect(typeof row.src_ip).toBe('string');
      expect(typeof row.dst_ip).toBe('string');
      expect(Number.isFinite(row.src_port)).toBe(true);
      expect(Number.isFinite(row.dst_port)).toBe(true);
      expect(Number.isFinite(row.protocol)).toBe(true);
      expect(Number.isFinite(row.timestamp)).toBe(true);
      expect(Number.isFinite(row.duration)).toBe(true);
      expect(typeof row.features).toBe('object');
    }
  });

  it('rule: each flow features dictionary contains exactly 77 canonical features in order with finite values', () => {
    expect(CANONICAL_77_FEATURES.length).toBe(77);

    for (const [rowIdx, row] of fixtureJson.entries()) {
      const keys = Object.keys(row.features);
      expect(keys.length, `Row ${rowIdx} features count`).toBe(77);

      for (let f = 0; f < 77; f++) {
        const expectedName = CANONICAL_77_FEATURES[f];
        expect(keys[f], `Row ${rowIdx} feature key index ${f}`).toBe(expectedName);
        const val = (row.features as Record<string, number>)[expectedName];
        expect(Number.isFinite(val), `Row ${rowIdx} feature ${expectedName} must be finite`).toBe(true);
      }
    }
  });

  it('rule: provenance class distribution matches 12 Safe, 3 Suspicious, 5 Threat', () => {
    expect(provenanceJson.class_distribution).toEqual({
      Safe: 12,
      Suspicious: 3,
      Threat: 5,
    });
    expect(provenanceJson.rows.length).toBe(20);

    const counts = { Safe: 0, Suspicious: 0, Threat: 0 };
    for (const r of provenanceJson.rows) {
      counts[r.expected_class as keyof typeof counts]++;
      expect(Number.isFinite(r.expected_fused_risk)).toBe(true);
      expect(Number.isInteger(r.parquet_row)).toBe(true);
    }
    expect(counts).toEqual({
      Safe: 12,
      Suspicious: 3,
      Threat: 5,
    });
  });

  it('rule: 5 Threat flows arrive within 60 seconds of each other from single source IP', () => {
    const threatFlowIds = new Set(
      provenanceJson.rows.filter((r) => r.expected_class === 'Threat').map((r) => r.flow_id)
    );
    expect(threatFlowIds.size).toBe(5);

    const threatFlows = fixtureJson.filter((f) => threatFlowIds.has(f.flow_id));
    expect(threatFlows.length).toBe(5);

    const firstSrcIp = threatFlows[0].src_ip;
    expect(firstSrcIp).toBe('198.51.100.10');

    const timestamps = threatFlows.map((f) => f.timestamp);
    for (const flow of threatFlows) {
      expect(flow.src_ip).toBe(firstSrcIp);
    }

    const minTs = Math.min(...timestamps);
    const maxTs = Math.max(...timestamps);
    const windowSpan = maxTs - minTs;
    expect(windowSpan).toBeLessThanOrEqual(60);
    expect(windowSpan).toBeCloseTo(12, 1);
  });
});
