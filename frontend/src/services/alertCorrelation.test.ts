import { describe, it, expect, vi } from 'vitest';
import {
  correlateFlows,
  sweepExpiredAlerts,
  evictAlerts,
} from './alertCorrelation';
import { loadThresholds, ThresholdLoadError } from './thresholds';
import {
  formatProtocol,
  formatPlainMeaning,
  formatRelativeTime,
  computeP95,
  formatP95Latency,
  formatEngineStatus,
  formatStreamChip,
} from './formatters';
import type { Alert, FlowRecord, ThresholdConfig } from '../types';

const defaultThresholds: ThresholdConfig = {
  decision_threshold: 0.45,
  suspicious_lower_bound: 0.35,
};

function makeFlow(overrides: Partial<FlowRecord> = {}): FlowRecord {
  return {
    flow_id: 'flow-test-1',
    timestamp: 1_700_000_000,
    clientReceivedMs: 1_700_000_000_000,
    src_ip: '198.51.100.10',
    src_port: 54321,
    dst_ip: '198.51.100.200',
    dst_port: 443,
    protocol: 6,
    duration: 0.1,
    fused_risk: 0.2,
    xgb_prob: 0.1,
    ueba_risk: 0.1,
    is_threat: false,
    latency_ms: 12.5,
    plainMeaning: 'TCP port 443 flow',
    ...overrides,
  };
}

describe('Bounded Alert Correlation Engine', () => {
  // -------------------------------------------------------------------------
  // Fail-Closed & Null Thresholds
  // -------------------------------------------------------------------------
  it('rule: null thresholds correlateFlows returns no alerts and classifies nothing', () => {
    const threatFlow = makeFlow({
      fused_risk: 0.95,
      is_threat: true,
    });
    const existing: Alert[] = [];
    const result = correlateFlows(existing, [threatFlow], null, 0, 1_700_000_000_000);

    // Strict non-classification: returns existing untouched, zero alerts generated
    expect(result).toEqual([]);
    expect(result.length).toBe(0);
  });

  // -------------------------------------------------------------------------
  // Classification Boundaries
  // -------------------------------------------------------------------------
  it('rule: classification boundary just below lower bound is safe', () => {
    const flow = makeFlow({
      fused_risk: 0.349999,
      is_threat: false,
    });
    const result = correlateFlows([], [flow], defaultThresholds, 0, 1_700_000_000_000);
    expect(result.length).toBe(0);
  });

  it('rule: classification boundary equal to lower bound is suspicious', () => {
    const flow = makeFlow({
      fused_risk: 0.35,
      is_threat: false,
    });
    const result = correlateFlows([], [flow], defaultThresholds, 0, 1_700_000_000_000);
    expect(result.length).toBe(1);
    expect(result[0].severity).toBe('suspicious');
  });

  it('rule: classification boundary just below decision threshold is suspicious', () => {
    const flow = makeFlow({
      fused_risk: 0.449999,
      is_threat: false,
    });
    const result = correlateFlows([], [flow], defaultThresholds, 0, 1_700_000_000_000);
    expect(result.length).toBe(1);
    expect(result[0].severity).toBe('suspicious');
  });

  it('rule: classification boundary equal to decision threshold is threat', () => {
    const flow = makeFlow({
      fused_risk: 0.45,
      is_threat: false,
    });
    const result = correlateFlows([], [flow], defaultThresholds, 0, 1_700_000_000_000);
    expect(result.length).toBe(1);
    expect(result[0].severity).toBe('threat');
  });

  it('rule: is_threat true is threat regardless of score', () => {
    const flow = makeFlow({
      fused_risk: 0.05, // well below suspicious_lower_bound
      is_threat: true,
    });
    const result = correlateFlows([], [flow], defaultThresholds, 0, 1_700_000_000_000);
    expect(result.length).toBe(1);
    expect(result[0].severity).toBe('threat');
  });

  // -------------------------------------------------------------------------
  // Grouping Rules
  // -------------------------------------------------------------------------
  it('rule: grouping 60 s inactivity window maintains Ongoing alert for traffic within window', () => {
    const nowMs = 1_700_000_050_000;
    const flow1 = makeFlow({ timestamp: 1_700_000_000, fused_risk: 0.4 });
    const flow2 = makeFlow({ timestamp: 1_700_000_040, fused_risk: 0.4 }); // 40s later

    const initial = correlateFlows([], [flow1], defaultThresholds, 0, 1_700_000_000_000);
    const updated = correlateFlows(initial, [flow2], defaultThresholds, 0, nowMs);

    expect(updated.length).toBe(1);
    expect(updated[0].status).toBe('Ongoing');
    expect(updated[0].flow_count).toBe(2);
    expect(updated[0].last_seen_server_ts).toBe(1_700_000_040);
  });

  it('rule: a gap of exactly 60 s between flows starts a NEW alert while 59.9 s continues the old one', () => {
    const t0 = 1_700_000_000;
    const flow1 = makeFlow({ flow_id: 'f1', timestamp: t0, fused_risk: 0.4 });
    const alerts1 = correlateFlows([], [flow1], defaultThresholds, 0, t0 * 1000);
    expect(alerts1.length).toBe(1);
    expect(alerts1[0].status).toBe('Ongoing');
    expect(alerts1[0].flow_count).toBe(1);

    // 59.9 seconds later: continues the old alert
    const flow2 = makeFlow({ flow_id: 'f2', timestamp: t0 + 59.9, fused_risk: 0.4 });
    const alerts2 = correlateFlows(alerts1, [flow2], defaultThresholds, 0, (t0 + 59.9) * 1000);
    expect(alerts2.length).toBe(1);
    expect(alerts2[0].status).toBe('Ongoing');
    expect(alerts2[0].flow_count).toBe(2);
    expect(alerts2[0].last_seen_server_ts).toBe(t0 + 59.9);

    // Exactly 60.0 seconds after flow 2 (timestamp = t0 + 59.9 + 60.0 = t0 + 119.9):
    // starts a NEW alert and marks the previous alert as Ended
    const flow3 = makeFlow({ flow_id: 'f3', timestamp: t0 + 119.9, fused_risk: 0.4 });
    const alerts3 = correlateFlows(alerts2, [flow3], defaultThresholds, 0, (t0 + 119.9) * 1000);
    expect(alerts3.length).toBe(2);
    expect(alerts3[0].status).toBe('Ended');
    expect(alerts3[1].status).toBe('Ongoing');
    expect(alerts3[1].flow_count).toBe(1);
    expect(alerts3[1].first_seen_server_ts).toBe(t0 + 119.9);
  });

  it('rule: a duration of exactly 900 s starts a new alert while 899.9 s does not', () => {
    const t0 = 1_700_000_000;
    // Send periodic flows every 50 seconds up to t0 + 850 so gap is never >= 60s
    let currentAlerts: Alert[] = [];
    for (let offset = 0; offset <= 850; offset += 50) {
      const flow = makeFlow({ flow_id: `f-${offset}`, timestamp: t0 + offset, fused_risk: 0.4 });
      currentAlerts = correlateFlows(currentAlerts, [flow], defaultThresholds, 0, (t0 + offset) * 1000);
    }
    expect(currentAlerts.length).toBe(1);
    expect(currentAlerts[0].status).toBe('Ongoing');

    // At 899.9 s (duration = 899.9 < 900s, gap from 850 is 49.9s < 60s): continues old alert
    const flow899 = makeFlow({ flow_id: 'f-899.9', timestamp: t0 + 899.9, fused_risk: 0.4 });
    const alerts899 = correlateFlows(currentAlerts, [flow899], defaultThresholds, 0, (t0 + 899.9) * 1000);
    expect(alerts899.length).toBe(1);
    expect(alerts899[0].status).toBe('Ongoing');
    expect(alerts899[0].last_seen_server_ts).toBe(t0 + 899.9);

    // At exactly 900.0 s (duration = 900.0 >= 900s, gap from 899.9 is 0.1s < 60s):
    // starts a new alert and marks old alert Ended
    const flow900 = makeFlow({ flow_id: 'f-900', timestamp: t0 + 900.0, fused_risk: 0.4 });
    const alerts900 = correlateFlows(alerts899, [flow900], defaultThresholds, 0, (t0 + 900.0) * 1000);
    expect(alerts900.length).toBe(2);
    expect(alerts900[0].status).toBe('Ended');
    expect(alerts900[1].status).toBe('Ongoing');
    expect(alerts900[1].flow_count).toBe(1);
  });

  it('rule: grouping an out-of-order batch does NOT mutate input array and maintains monotonic timestamps', () => {
    const t = 1_700_000_000;
    const f1 = makeFlow({ flow_id: 'f1', timestamp: t + 5, fused_risk: 0.4 });
    const f2 = makeFlow({ flow_id: 'f2', timestamp: t + 1, fused_risk: 0.4 });
    const f3 = makeFlow({ flow_id: 'f3', timestamp: t + 3, fused_risk: 0.4 });

    const batch = [f1, f2, f3];
    // Shallow copy for purity verification
    const orderBefore = batch.map((f) => f.flow_id);

    const result = correlateFlows([], batch, defaultThresholds, 0, (t + 10) * 1000);

    // Purity check: input array must not have been re-ordered in place
    expect(batch.map((f) => f.flow_id)).toEqual(orderBefore);

    expect(result.length).toBe(1);
    expect(result[0].first_seen_server_ts).toBe(t + 1);
    expect(result[0].last_seen_server_ts).toBe(t + 5);
  });

  it('rule: grouping handles flows from two source IPs into separate alerts', () => {
    const f1 = makeFlow({ src_ip: '198.51.100.10', fused_risk: 0.4 });
    const f2 = makeFlow({ src_ip: '198.51.100.20', fused_risk: 0.4 });

    const result = correlateFlows([], [f1, f2], defaultThresholds, 0, 1_700_000_000_000);
    expect(result.length).toBe(2);
    expect(result.map((a) => a.src_ip).sort()).toEqual(['198.51.100.10', '198.51.100.20']);
  });

  it('rule: alert IDs get deterministic sequence suffix so two alerts from one IP in the same second never collide', () => {
    const f1 = makeFlow({ src_ip: '198.51.100.10', timestamp: 1000, fused_risk: 0.4 });
    const batch1 = correlateFlows([], [f1], defaultThresholds, 0, 1_700_000_000_000);
    expect(batch1).toHaveLength(1);
    const id1 = batch1[0].alert_id;

    // Mark ended
    batch1[0].status = 'Ended';

    // Ingest another flow for same IP at exact same second (timestamp 1000)
    const f2 = makeFlow({ src_ip: '198.51.100.10', timestamp: 1000, fused_risk: 0.4 });
    const batch2 = correlateFlows(batch1, [f2], defaultThresholds, 0, 1_700_000_000_000);
    expect(batch2).toHaveLength(2);
    const id2 = batch2[1].alert_id;

    expect(id1).not.toBe(id2);
  });

  it('rule: grouping destination_ips capped at 50 with a true destination_count', () => {
    // 60 flows with different destination IPs
    const flows = Array.from({ length: 60 }, (_, i) =>
      makeFlow({
        flow_id: `f-${i}`,
        dst_ip: `198.51.100.${i % 250}`,
        fused_risk: 0.4,
      })
    );

    const result = correlateFlows([], flows, defaultThresholds, 0, 1_700_000_000_000);
    expect(result.length).toBe(1);
    expect(result[0].destination_ips.length).toBe(50);
    expect(result[0].destination_count).toBe(60);
  });

  it('rule: grouping Alert.flows capped at 50 with a true flow_count', () => {
    // 70 flows for the same source IP
    const flows = Array.from({ length: 70 }, (_, i) =>
      makeFlow({
        flow_id: `flow-${i}`,
        timestamp: 1_700_000_000 + i,
        fused_risk: 0.4,
      })
    );

    const result = correlateFlows([], flows, defaultThresholds, 0, 1_700_000_100_000);
    expect(result.length).toBe(1);
    expect(result[0].flow_count).toBe(70);
    expect(result[0].flows.length).toBe(50);
    // Flows list has most recent first
    expect(result[0].flows[0].flow_id).toBe('flow-69');
  });

  // -------------------------------------------------------------------------
  // Sweeper Rules
  // -------------------------------------------------------------------------
  describe('sweepExpiredAlerts', () => {
    it('rule: sweeper uses client receipt time and transitions Ongoing to Ended after 60 s of silence with boundary at exactly 60 s', () => {
      const alert: Alert = {
        alert_id: 'alt-1',
        src_ip: '198.51.100.10',
        status: 'Ongoing',
        severity: 'suspicious',
        flow_count: 1,
        destination_ips: ['198.51.100.200'],
        destination_count: 1,
        first_seen_server_ts: 1_700_000_000,
        last_seen_server_ts: 1_700_000_000,
        last_seen_client_ms: 1_000_000,
        peak_fused_risk: 0.4,
        flows: [],
      };

      // Exactly 59,999 ms -> still Ongoing (< 60s)
      const r1 = sweepExpiredAlerts([alert], 1_059_999);
      expect(r1[0].status).toBe('Ongoing');

      // Exactly 60,000 ms -> boundary condition: becomes Ended
      const r2 = sweepExpiredAlerts([alert], 1_060_000);
      expect(r2[0].status).toBe('Ended');

      // 60,001 ms -> Ended
      const r3 = sweepExpiredAlerts([alert], 1_060_001);
      expect(r3[0].status).toBe('Ended');
    });
  });

  // -------------------------------------------------------------------------
  // evictAlerts Rules
  // -------------------------------------------------------------------------
  describe('evictAlerts', () => {
    it('rule: evictAlerts cap 100 returns unchanged alerts when count <= cap', () => {
      const alerts: Alert[] = Array.from({ length: 50 }, (_, i) => ({
        alert_id: `alt-${i}`,
        src_ip: `198.51.100.${i}`,
        status: 'Ongoing',
        severity: 'suspicious',
        flow_count: 1,
        destination_ips: ['198.51.100.200'],
        destination_count: 1,
        first_seen_server_ts: 1000 + i,
        last_seen_server_ts: 1000 + i,
        last_seen_client_ms: 1000 + i,
        peak_fused_risk: 0.4,
        flows: [],
      }));

      const res = evictAlerts(alerts, 100);
      expect(res.alerts.length).toBe(50);
      expect(res.evictedCount).toBe(0);
    });

    it('rule: evictAlerts evicts Ended oldest first, then lowest-risk Ongoing', () => {
      const endedOld: Alert = {
        alert_id: 'ended-old',
        src_ip: '198.51.100.1',
        status: 'Ended',
        severity: 'threat',
        flow_count: 1,
        destination_ips: ['198.51.100.200'],
        destination_count: 1,
        first_seen_server_ts: 100,
        last_seen_server_ts: 100,
        last_seen_client_ms: 100,
        peak_fused_risk: 0.9,
        flows: [],
      };
      const endedNewer: Alert = {
        alert_id: 'ended-newer',
        src_ip: '198.51.100.2',
        status: 'Ended',
        severity: 'suspicious',
        flow_count: 1,
        destination_ips: ['198.51.100.200'],
        destination_count: 1,
        first_seen_server_ts: 200,
        last_seen_server_ts: 200,
        last_seen_client_ms: 200,
        peak_fused_risk: 0.4,
        flows: [],
      };
      const ongoingLowRisk: Alert = {
        alert_id: 'ongoing-low',
        src_ip: '198.51.100.3',
        status: 'Ongoing',
        severity: 'suspicious',
        flow_count: 1,
        destination_ips: ['198.51.100.200'],
        destination_count: 1,
        first_seen_server_ts: 300,
        last_seen_server_ts: 300,
        last_seen_client_ms: 300,
        peak_fused_risk: 0.36,
        flows: [],
      };

      // Cap at 2 (evicts 1 out of 3)
      const res = evictAlerts([endedNewer, ongoingLowRisk, endedOld], 2);
      expect(res.evictedCount).toBe(1);
      // 'ended-old' was evicted
      expect(res.alerts.map((a) => a.alert_id)).not.toContain('ended-old');
      expect(res.alerts.map((a) => a.alert_id)).toEqual(['ended-newer', 'ongoing-low']);
    });

    it('rule: evictAlerts NEVER evicts an Ongoing Threat while a lower-severity alert exists (tested with 150 mixed)', () => {
      // 150 alerts:
      // 20 Ended alerts (various risks/times)
      // 50 Ongoing Suspicious alerts (risks 0.35 - 0.44)
      // 80 Ongoing Threat alerts (risks 0.45 - 0.99)
      const alerts: Alert[] = [];

      for (let i = 0; i < 20; i++) {
        alerts.push({
          alert_id: `ended-${i}`,
          src_ip: `198.51.100.${i}`,
          status: 'Ended',
          severity: i % 2 === 0 ? 'threat' : 'suspicious',
          flow_count: 1,
          destination_ips: ['198.51.100.200'],
          destination_count: 1,
          first_seen_server_ts: 1000 + i,
          last_seen_server_ts: 1000 + i,
          last_seen_client_ms: 1000 + i,
          peak_fused_risk: 0.5,
          flows: [],
        });
      }

      for (let i = 0; i < 50; i++) {
        alerts.push({
          alert_id: `ongoing-suspicious-${i}`,
          src_ip: `198.51.100.${20 + i}`,
          status: 'Ongoing',
          severity: 'suspicious',
          flow_count: 1,
          destination_ips: ['198.51.100.200'],
          destination_count: 1,
          first_seen_server_ts: 2000 + i,
          last_seen_server_ts: 2000 + i,
          last_seen_client_ms: 2000 + i,
          peak_fused_risk: 0.35 + (i * 0.001),
          flows: [],
        });
      }

      for (let i = 0; i < 80; i++) {
        alerts.push({
          alert_id: `ongoing-threat-${i}`,
          src_ip: `198.51.100.${70 + i}`,
          status: 'Ongoing',
          severity: 'threat',
          flow_count: 1,
          destination_ips: ['198.51.100.200'],
          destination_count: 1,
          first_seen_server_ts: 3000 + i,
          last_seen_server_ts: 3000 + i,
          last_seen_client_ms: 3000 + i,
          peak_fused_risk: 0.45 + (i * 0.005),
          flows: [],
        });
      }

      expect(alerts.length).toBe(150);

      // Evict down to 100 (50 to evict)
      const { alerts: remaining, evictedCount } = evictAlerts(alerts, 100);

      expect(evictedCount).toBe(50);
      expect(remaining.length).toBe(100);

      // Invariant check: ALL 80 Ongoing Threat alerts must still be present!
      const remainingThreatCount = remaining.filter(
        (a) => a.status === 'Ongoing' && a.severity === 'threat'
      ).length;
      expect(remainingThreatCount).toBe(80);

      // All 20 Ended alerts must be evicted
      const remainingEndedCount = remaining.filter((a) => a.status === 'Ended').length;
      expect(remainingEndedCount).toBe(0);

      // Exactly 30 Ongoing Suspicious alerts were evicted, leaving 20
      const remainingSuspiciousCount = remaining.filter(
        (a) => a.status === 'Ongoing' && a.severity === 'suspicious'
      ).length;
      expect(remainingSuspiciousCount).toBe(20);
    });

    it('rule: evictAlerts returns the exact evicted count and never exceeds the cap', () => {
      const alerts: Alert[] = Array.from({ length: 125 }, (_, i) => ({
        alert_id: `alt-${i}`,
        src_ip: `198.51.100.${i % 200}`,
        status: i < 50 ? 'Ended' : 'Ongoing',
        severity: i % 2 === 0 ? 'threat' : 'suspicious',
        flow_count: 1,
        destination_ips: ['198.51.100.200'],
        destination_count: 1,
        first_seen_server_ts: 1000 + i,
        last_seen_server_ts: 1000 + i,
        last_seen_client_ms: 1000 + i,
        peak_fused_risk: 0.4 + (i * 0.001),
        flows: [],
      }));

      // Test with cap = 100
      const res100 = evictAlerts(alerts, 100);
      expect(res100.alerts.length).toBe(100);
      expect(res100.evictedCount).toBe(25);
      expect(res100.alerts.length).toBeLessThanOrEqual(100);

      // Test with cap = 50
      const res50 = evictAlerts(alerts, 50);
      expect(res50.alerts.length).toBe(50);
      expect(res50.evictedCount).toBe(75);
      expect(res50.alerts.length).toBeLessThanOrEqual(50);

      // Test with cap = 150 (cap > alerts count)
      const res150 = evictAlerts(alerts, 150);
      expect(res150.alerts.length).toBe(125);
      expect(res150.evictedCount).toBe(0);
      expect(res150.alerts.length).toBeLessThanOrEqual(150);
    });
  });

  // -------------------------------------------------------------------------
  // Purity (Comprehensive across all services)
  // -------------------------------------------------------------------------
  it('rule: no function reads Date.now() or Math.random() (spy on them across all exported functions in thresholds, formatters, and alertCorrelation)', async () => {
    const dateSpy = vi.spyOn(Date, 'now');
    const mathSpy = vi.spyOn(Math, 'random');

    // 1. thresholds.ts exports:
    //    - ThresholdLoadError
    const err = new ThresholdLoadError('test error');
    expect(err.name).toBe('ThresholdLoadError');
    //    - loadThresholds
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ decision_threshold: 0.5, suspicious_lower_bound: 0.3 }),
    } as unknown as Response);
    await loadThresholds(mockFetch);

    // 2. formatters.ts exports:
    //    - formatProtocol
    formatProtocol(6);
    //    - formatPlainMeaning
    formatPlainMeaning({ protocol: 6, dst_port: 443 });
    //    - formatRelativeTime
    formatRelativeTime(1000, 0, 2000);
    //    - computeP95
    computeP95([10, 20]);
    //    - formatP95Latency
    formatP95Latency([10, 20]);
    //    - formatEngineStatus
    formatEngineStatus('connected');
    //    - formatStreamChip
    formatStreamChip(null, 'disconnected');

    // 3. alertCorrelation.ts exports:
    //    - correlateFlows
    const testFlow = makeFlow({ fused_risk: 0.4 });
    const alerts = correlateFlows([], [testFlow], defaultThresholds, 0, 1_700_000_000_000);
    //    - sweepExpiredAlerts
    sweepExpiredAlerts(alerts, 1_700_000_060_000);
    //    - evictAlerts
    evictAlerts(alerts, 100);

    expect(dateSpy).not.toHaveBeenCalled();
    expect(mathSpy).not.toHaveBeenCalled();

    dateSpy.mockRestore();
    mathSpy.mockRestore();
  });

  // -------------------------------------------------------------------------
  // Bidirectional Responder-Flow Correlation (CORR-01)
  // -------------------------------------------------------------------------
  it('CORR-01: merges responder flow (dst -> src) into active Ongoing initiator alert within 60s', () => {
    const initiator = makeFlow({
      flow_id: 'flow-init',
      src_ip: '198.51.100.10',
      dst_ip: '198.51.100.200',
      timestamp: 1_700_000_000,
      fused_risk: 0.4,
    });
    const responder = makeFlow({
      flow_id: 'flow-resp',
      src_ip: '198.51.100.200',
      dst_ip: '198.51.100.10',
      timestamp: 1_700_000_005,
      fused_risk: 0.85,
      is_threat: true,
    });

    const alerts = correlateFlows([], [initiator, responder], defaultThresholds, 0, 1_700_000_005_000);
    expect(alerts).toHaveLength(1);
    expect(alerts[0].src_ip).toBe('198.51.100.10');
    expect(alerts[0].flow_count).toBe(2);
    expect(alerts[0].severity).toBe('threat');
    expect(alerts[0].destination_ips).toEqual(['198.51.100.200']);
    expect(alerts[0].flows.map((f) => f.flow_id)).toEqual(['flow-resp', 'flow-init']);
  });

  it('CORR-01: responder flow after >= 60s gap closes old alert and starts a new Ongoing alert', () => {
    const initiator = makeFlow({
      flow_id: 'flow-init',
      src_ip: '198.51.100.10',
      dst_ip: '198.51.100.200',
      timestamp: 1_700_000_000,
      fused_risk: 0.4,
    });
    const lateResponder = makeFlow({
      flow_id: 'flow-resp-late',
      src_ip: '198.51.100.200',
      dst_ip: '198.51.100.10',
      timestamp: 1_700_000_060,
      fused_risk: 0.4,
    });

    const alerts = correlateFlows([], [initiator, lateResponder], defaultThresholds, 0, 1_700_000_060_000);
    expect(alerts).toHaveLength(2);
    expect(alerts[0].status).toBe('Ended');
    expect(alerts[1].status).toBe('Ongoing');
  });
});

