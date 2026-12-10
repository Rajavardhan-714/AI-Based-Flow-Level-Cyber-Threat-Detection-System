/**
 * Fail-Closed Bounded Alert Correlation Engine (Task 13-03-02)
 *
 * Implements pure correlation, sweeping, and eviction logic:
 *   - Pure functions only: time is always passed explicitly as nowMs
 *   - Never reads Date.now() or Math.random()
 *   - Never mutates incoming flow arrays or existing alert arrays
 *   - Fail-closed: when thresholds is null, classifies nothing and returns existing alerts untouched
 *   - Bounds memory: caps flows per alert at 50, destination_ips at 50, and total alerts at cap (100)
 *   - Eviction priority: Ended oldest-first, then Ongoing Suspicious lowest-risk, NEVER evicts Ongoing Threat
 *     while lower-severity alerts exist.
 */

import type { Alert, FlowRecord, ThresholdConfig } from '../types';
import { classifySeverity } from './thresholds';

function generateUniqueAlertId(srcIp: string, ts: number, alerts: Alert[]): string {
  const base = `alt-${srcIp.replace(/[^a-zA-Z0-9]/g, '_')}-${Math.floor(ts)}`;
  let suffix = 1;
  while (alerts.some((a) => a.alert_id === `${base}-${suffix}`)) {
    suffix++;
  }
  return `${base}-${suffix}`;
}

function findMatchingOngoingIndex(alerts: Alert[], flow: FlowRecord): number {
  const direct = alerts.findIndex(
    (a) => a.status === 'Ongoing' && a.src_ip === flow.src_ip
  );
  if (direct !== -1) {
    return direct;
  }
  return alerts.findIndex(
    (a) =>
      a.status === 'Ongoing' &&
      a.src_ip === flow.dst_ip &&
      a.destination_ips.includes(flow.src_ip)
  );
}

/**
 * Correlates incoming flows into ongoing or new alerts.
 * Pure function: shallow-clones and sorts newFlows; does NOT mutate action payloads.
 */
export function correlateFlows(
  existingAlerts: Alert[],
  newFlows: FlowRecord[],
  thresholds: ThresholdConfig | null,
  _clientClockOffsetMs: number,
  nowMs: number
): Alert[] {
  // Fail-Closed Invariant: if calibration thresholds are missing or invalid,
  // classify NOTHING, create NO alerts, and return existing alerts untouched.
  if (thresholds === null) {
    return existingAlerts;
  }

  // Pure shallow copy and sort by timestamp ascending before processing (Amendment 2b / P2-2)
  const sortedFlows = [...newFlows].sort((a, b) => a.timestamp - b.timestamp);

  // Clone existing alerts to ensure immutability
  const alerts: Alert[] = existingAlerts.map((a) => ({
    ...a,
    destination_ips: [...a.destination_ips],
    flows: [...a.flows],
  }));

  for (const flow of sortedFlows) {
    const flowSeverity = classifySeverity(flow.fused_risk, flow.is_threat, thresholds);
    if (!flowSeverity || flowSeverity === 'safe') {
      continue;
    }

    const isThreat = flowSeverity === 'threat';

    const ongoingIndex = findMatchingOngoingIndex(alerts, flow);

    if (ongoingIndex !== -1) {
      const existing = alerts[ongoingIndex];
      // Inactivity gap rule (>= 60s) OR 15-minute maximum duration limit (>= 900s)
      const gapSeconds = flow.timestamp - existing.last_seen_server_ts;
      const durationSeconds = flow.timestamp - existing.first_seen_server_ts;
      if (gapSeconds >= 60 || durationSeconds >= 900) {
        // Mark existing alert Ended, start a new Ongoing alert with unique deterministic ID
        existing.status = 'Ended';
        const newAlertId = generateUniqueAlertId(flow.src_ip, flow.timestamp, alerts);
        alerts.push({
          alert_id: newAlertId,
          src_ip: flow.src_ip,
          status: 'Ongoing',
          severity: flowSeverity,
          flow_count: 1,
          destination_ips: [flow.dst_ip],
          destination_count: 1,
          first_seen_server_ts: flow.timestamp,
          last_seen_server_ts: flow.timestamp,
          last_seen_client_ms: nowMs,
          peak_fused_risk: flow.fused_risk,
          flows: [flow],
        });
      } else {
        // Update existing Ongoing alert with monotonic timestamps
        existing.last_seen_server_ts = Math.max(existing.last_seen_server_ts, flow.timestamp);
        existing.first_seen_server_ts = Math.min(existing.first_seen_server_ts, flow.timestamp);

        // Destination IP tracking (capped at 50 entries, accurate destination_count)
        const isResponder = existing.src_ip !== flow.src_ip && flow.dst_ip === existing.src_ip;
        if (!isResponder && !existing.destination_ips.includes(flow.dst_ip)) {
          existing.destination_count += 1;
          if (existing.destination_ips.length < 50) {
            existing.destination_ips.push(flow.dst_ip);
          }
        }

        existing.flow_count += 1;
        // Memory bound cap: retain most recent 50 flows
        existing.flows = [flow, ...existing.flows].slice(0, 50);
        existing.last_seen_client_ms = nowMs;
        existing.peak_fused_risk = Math.max(existing.peak_fused_risk, flow.fused_risk);

        // Escalation: if any flow is a threat, alert severity escalates to threat
        if (isThreat) {
          existing.severity = 'threat';
        }
      }
    } else {
      // Create new Ongoing alert with unique deterministic ID
      const newAlertId = generateUniqueAlertId(flow.src_ip, flow.timestamp, alerts);
      alerts.push({
        alert_id: newAlertId,
        src_ip: flow.src_ip,
        status: 'Ongoing',
        severity: flowSeverity,
        flow_count: 1,
        destination_ips: [flow.dst_ip],
        destination_count: 1,
        first_seen_server_ts: flow.timestamp,
        last_seen_server_ts: flow.timestamp,
        last_seen_client_ms: nowMs,
        peak_fused_risk: flow.fused_risk,
        flows: [flow],
      });
    }
  }

  return alerts;
}

/**
 * Sweeps inactive alerts: Ongoing transitions to Ended if 60 seconds of client
 * silence have elapsed since last_seen_client_ms.
 * Boundary: elapsed >= 60,000 ms -> Ended.
 */
export function sweepExpiredAlerts(alerts: Alert[], nowMs: number): Alert[] {
  return alerts.map((alert) => {
    if (alert.status === 'Ongoing' && nowMs - alert.last_seen_client_ms >= 60_000) {
      return {
        ...alert,
        status: 'Ended',
      };
    }
    return alert;
  });
}

/**
 * Enforces memory cap on alert list (default cap = 100).
 *
 * Eviction Priority (first evicted):
 *   1. Ended alerts, oldest-first (by last_seen_server_ts ascending).
 *   2. Ongoing alerts: lowest severity ('suspicious' before 'threat'), then lowest peak_fused_risk.
 *   - NEVER evicts an Ongoing Threat while any lower-severity alert exists.
 *
 * Returns remaining alerts (preserving original order) and evictedCount.
 */
export function evictAlerts(
  alerts: Alert[],
  cap = 100
): { alerts: Alert[]; evictedCount: number } {
  if (alerts.length <= cap) {
    return { alerts: [...alerts], evictedCount: 0 };
  }

  const toEvictCount = alerts.length - cap;

  // Build eviction priority sort
  // Lower sort rank -> evicted first
  const candidates = [...alerts].sort((a, b) => {
    // 1. Ended alerts evicted before Ongoing
    if (a.status === 'Ended' && b.status !== 'Ended') return -1;
    if (a.status !== 'Ended' && b.status === 'Ended') return 1;

    // Both are Ended: oldest first (by last_seen_server_ts ascending)
    if (a.status === 'Ended' && b.status === 'Ended') {
      return a.last_seen_server_ts - b.last_seen_server_ts;
    }

    // Both are Ongoing:
    // 2. Ongoing Suspicious evicted before Ongoing Threat
    if (a.severity === 'suspicious' && b.severity === 'threat') return -1;
    if (a.severity === 'threat' && b.severity === 'suspicious') return 1;

    // Same severity Ongoing: lowest peak_fused_risk first
    if (a.peak_fused_risk !== b.peak_fused_risk) {
      return a.peak_fused_risk - b.peak_fused_risk;
    }

    // Tie-breaker: oldest last_seen_server_ts first
    return a.last_seen_server_ts - b.last_seen_server_ts;
  });

  const evictedSet = new Set<string>();
  for (let i = 0; i < toEvictCount; i++) {
    evictedSet.add(candidates[i].alert_id);
  }

  const remaining = alerts.filter((a) => !evictedSet.has(a.alert_id));
  return {
    alerts: remaining,
    evictedCount: toEvictCount,
  };
}
