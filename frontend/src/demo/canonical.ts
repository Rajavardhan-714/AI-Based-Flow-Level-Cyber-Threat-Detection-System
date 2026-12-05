import type {
  Alert,
  DisconnectedReason,
  FlowRecord,
  HeroStatus,
  TelemetryState,
  TrafficRowData,
} from '../types';
import { compareSeverity } from '../utils/severitySort';
import { flowToTrafficRow, isClassifiedFlow } from '../services/viewModels';

/**
 * Canonical Stitch content.
 *
 * This module is consulted ONLY when `state.isDemoMode === true`. Outside Demo
 * Mode every screen reads real telemetry. While active, the persistent
 * "Demo Mode: simulated data" banner and the sample-data chips label every
 * figure, so nothing here can be mistaken for live capture.
 */

const BASE_TS = Date.UTC(2026, 10, 9, 3, 14, 0) / 1000;

export const CANONICAL_THREAT_ID = 'TR-4089';
export const CANONICAL_CONFIDENCE = 94;

export const DEMO_THREAT_HEADLINE = '1 threat needs your attention';
export const DEMO_THREAT_SUBLINE =
  '1 active threat detected (TR-4089), 1 suspicious event, 12 systems normal.';

const threatFlow: FlowRecord = {
  flow_id: CANONICAL_THREAT_ID,
  timestamp: BASE_TS,
  clientReceivedMs: 0,
  src_ip: '10.0.4.88',
  src_port: 0,
  dst_ip: '194.26.29.112',
  dst_port: 443,
  protocol: 6,
  duration: 450,
  fused_risk: 0.94,
  xgb_prob: 0.91,
  ueba_risk: 0.96,
  is_threat: true,
  latency_ms: 18,
  severity: 'threat',
  plainMeaning: 'Unusually large upload to an unknown overseas server.',
  isSample: true,
};

const suspiciousFlow: FlowRecord = {
  flow_id: 'EV-8874-SSH',
  timestamp: BASE_TS - 29 * 60,
  clientReceivedMs: 0,
  src_ip: '10.0.12.82',
  src_port: 0,
  dst_ip: '203.0.113.9',
  dst_port: 22,
  protocol: 6,
  duration: 480,
  fused_risk: 0.38,
  xgb_prob: 0.36,
  ueba_risk: 0.41,
  is_threat: false,
  latency_ms: 18,
  severity: 'suspicious',
  plainMeaning: '3 login attempts outside office hours.',
  isSample: true,
};

export const CANONICAL_ALERTS: Alert[] = [
  {
    alert_id: CANONICAL_THREAT_ID,
    src_ip: '10.0.4.88',
    status: 'Ongoing',
    severity: 'threat',
    flow_count: 1,
    destination_ips: ['194.26.29.112'],
    destination_count: 1,
    first_seen_server_ts: BASE_TS,
    last_seen_server_ts: BASE_TS,
    last_seen_client_ms: 0,
    peak_fused_risk: 0.94,
    flows: [threatFlow],
  },
  {
    alert_id: 'EV-8874-SSH',
    src_ip: '10.0.12.82',
    status: 'Ongoing',
    severity: 'suspicious',
    flow_count: 1,
    destination_ips: [],
    destination_count: 0,
    first_seen_server_ts: BASE_TS - 29 * 60,
    last_seen_server_ts: BASE_TS - 29 * 60,
    last_seen_client_ms: 0,
    peak_fused_risk: 0.38,
    flows: [suspiciousFlow],
  },
];

export const CANONICAL_ROWS: TrafficRowData[] = [
  {
    id: CANONICAL_THREAT_ID,
    time: 'Today, 03:14 AM',
    timeIso: new Date(BASE_TS * 1000).toISOString(),
    sourceDevice: 'Unregistered Laptop (10.0.4.88)',
    destination: '194.26.29.112 (Bucharest, RO)',
    protocol: 'HTTPS / 443',
    plainMeaning: 'Unusually large upload to an unknown overseas server.',
    severity: 'threat',
  },
  {
    id: 'EV-8874-SSH',
    time: 'Today, 02:45 AM',
    timeIso: new Date((BASE_TS - 29 * 60) * 1000).toISOString(),
    sourceDevice: 'Finance Server (10.0.12.82)',
    destination: 'Unknown IP',
    protocol: 'SSH / 22',
    plainMeaning: '3 login attempts outside office hours.',
    severity: 'suspicious',
  },
  {
    id: 'demo-safe-1',
    time: 'Today, 02:18 AM',
    timeIso: new Date((BASE_TS - 56 * 60) * 1000).toISOString(),
    sourceDevice: 'Reception Mac mini',
    destination: '104.21.55.2 (Cloudflare CDN)',
    protocol: 'HTTPS / 443',
    plainMeaning: 'Routine secure cloud sync.',
    severity: 'safe',
  },
  {
    id: 'demo-safe-2',
    time: 'Today, 01:50 AM',
    timeIso: new Date((BASE_TS - 84 * 60) * 1000).toISOString(),
    sourceDevice: 'Office Floor Printer',
    destination: '192.168.1.1 (Gateway Router)',
    protocol: 'SNMP / 161',
    plainMeaning: 'Standard ink level status report sent.',
    severity: 'safe',
  },
  {
    id: 'demo-safe-3',
    time: 'Today, 01:25 AM',
    timeIso: new Date((BASE_TS - 109 * 60) * 1000).toISOString(),
    sourceDevice: 'Operations Workstation',
    destination: '142.250.190.46 (Google Workspace)',
    protocol: 'QUIC / 443',
    plainMeaning: 'Encrypted team spreadsheet update.',
    severity: 'safe',
  },
];

export interface DisplayHero {
  status: HeroStatus;
  headline: string;
  subline: string;
  disconnectedReason: DisconnectedReason | null;
}

/** Alerts sorted Threat → Suspicious → Safe, then newest first within a tier. */
export function displayAlerts(state: TelemetryState): Alert[] {
  const source = state.isDemoMode ? CANONICAL_ALERTS : state.alerts;
  return [...source].sort((a, b) => {
    const bySeverity = compareSeverity(a.severity, b.severity);
    if (bySeverity !== 0) return bySeverity;
    return b.last_seen_server_ts - a.last_seen_server_ts;
  });
}

/** Traffic rows for the table; unclassified flows are never shown as Safe. */
export function displayRows(state: TelemetryState): TrafficRowData[] {
  if (state.isDemoMode) return CANONICAL_ROWS;
  return state.flows
    .filter(isClassifiedFlow)
    .map(flowToTrafficRow)
    .slice(0, 50);
}

export function displayHero(state: TelemetryState): DisplayHero {
  if (state.isDemoMode) {
    return {
      status: 'threat',
      headline: DEMO_THREAT_HEADLINE,
      subline: DEMO_THREAT_SUBLINE,
      disconnectedReason: null,
    };
  }
  return {
    status: state.heroStatus,
    headline: state.heroHeadline,
    subline: state.heroSubline,
    disconnectedReason: state.disconnectedReason,
  };
}

/** Response speed shown on the Live Monitor: canonical 18 ms in Demo Mode. */
export function displayLatency(state: TelemetryState): number | null {
  return state.isDemoMode ? 18 : state.p95LatencyMs;
}
