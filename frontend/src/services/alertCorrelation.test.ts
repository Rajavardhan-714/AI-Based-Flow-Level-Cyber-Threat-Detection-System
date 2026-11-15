import { describe, it, expect, vi } from 'vitest';
import {
  correlateFlows,
  sweepExpiredAlerts,
  evictAlerts,
} from './alertCorrelation';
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

  it('rule: grouping 15-minute maximum duration limit splits into a new Ongoing alert', () => {
    const t0 = 1_700_000_000;
    const flow1 = makeFlow({ timestamp: t0, fused_risk: 0.4 });
    // 900 seconds later (15 min)
    const flow2 = makeFlow({ timestamp: t0 + 900, fused_risk: 0.4 });

    const initial = correlateFlows([], [flow1], defaultThresholds, 0, t0 * 1000);
    const updated = correlateFlows(initial, [flow2], defaultThresholds, 0, (t0 + 900) * 1000);

    expect(updated.length).toBe(2);
    // First alert ended at 15m
    expect(updated[0].status).toBe('Ended');
    // New alert started
    expect(updated[1].status).toBe('Ongoing');
    expect(updated[1].flow_count).toBe(1);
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
  });

  // -------------------------------------------------------------------------
  // Purity
  // -------------------------------------------------------------------------
  it('rule: no function reads Date.now() or Math.random() (time is always an argument)', () => {
    const dateSpy = vi.spyOn(Date, 'now');
    const mathSpy = vi.spyOn(Math, 'random');

    const flow = makeFlow({ fused_risk: 0.4 });
    const alerts = correlateFlows([], [flow], defaultThresholds, 0, 1_700_000_000_000);
    sweepExpiredAlerts(alerts, 1_700_000_060_000);
    evictAlerts(alerts, 100);

    expect(dateSpy).not.toHaveBeenCalled();
    expect(mathSpy).not.toHaveBeenCalled();

    dateSpy.mockRestore();
    mathSpy.mockRestore();
  });
});

