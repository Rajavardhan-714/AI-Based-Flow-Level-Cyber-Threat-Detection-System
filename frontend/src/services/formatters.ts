/**
 * Derived State & "No Invented Facts" Formatters (Task 13-03-02)
 *
 * Implements strict data-driven formatting rules from DESIGN.md and REQUIREMENTS.md.
 * Strictly forbids:
 *   - Inventing attack classifications or threat actors
 *   - Inventing hostnames or encryption guarantees
 *   - Calling Date.now() or Math.random() (time is always an argument)
 */

import type {
  ConnectionState,
  DisconnectedReason,
  EngineHealth,
  FlowInputRecord,
  FlowRecord,
  PredictionResponse,
  ThresholdConfig,
} from '../types';
import { classifySeverity } from './thresholds';

export const REPLAY_DATASET_LABEL = 'Replay: simulated network data from a research dataset';
export const DEMO_BANNER_TEXT = 'Demo Mode: simulated data';
export const REPLAY_BADGE_TEXT = 'Replay: simulated data';

/**
 * Maps IANA protocol numbers to standard uppercase acronyms.
 * Representation verified against src/service/schemas.py:
 *   protocol is an integer (default 6, 0-255 range).
 * In replay mode, returns 'TCP (assumed)' per UI wording rule.
 */
export function formatProtocol(protocol: number, isReplay = false): string {
  if (isReplay) {
    return 'TCP (assumed)';
  }
  switch (protocol) {
    case 6:
      return 'TCP';
    case 17:
      return 'UDP';
    case 1:
      return 'ICMP';
    default:
      return `IP ${protocol}`;
  }
}

/**
 * Formats port numbers for UI tables.
 * Port 0 (unrecorded/raw feature omission) renders as "n/a" per UI wording rule.
 */
export function formatPort(port: number): string {
  // MUTATION: removed port === 0 guard
  return String(port);
}

/**
 * Checks whether a flow is likely encrypted.
 * Strictly requires port 443 AND flow must NOT be simulated (isSample === false).
 */
export function isLikelyEncrypted(port: number, isSample = false): boolean {
  return port === 443 && !isSample;
}

/**
 * Formats the encryption chip text according to strict rule:
 * Shown only when port is truly 443 and the flow is not simulated; otherwise null.
 */
export function formatEncryptionChip(port: number, isSample = false): string | null {
  if (isLikelyEncrypted(port, isSample)) {
    return 'Likely encrypted (based on port 443)';
  }
  return null;
}

export interface PlainMeaningFlowInput {
  protocol: number;
  dst_port: number;
  isSample?: boolean;
  sampleMeaning?: string;
}

/**
 * Returns an objective, derived description of the flow.
 * Never claims encryption, server identities, or attack narratives.
 *
 * If isSample && sampleMeaning: returns sampleMeaning.
 * If protocol === 1 (ICMP) or dst_port === 0: returns "{Protocol} flow".
 * Otherwise: returns "{Protocol} port {dst_port} flow".
 */
export function formatPlainMeaning(flow: PlainMeaningFlowInput): string {
  if (flow.isSample && flow.sampleMeaning) {
    return flow.sampleMeaning;
  }
  const proto = formatProtocol(flow.protocol);
  if (flow.protocol === 1 || flow.dst_port === 0) {
    return `${proto} flow`;
  }
  return `${proto} port ${flow.dst_port} flow`;
}

/**
 * Computes elapsed time accounting for client-server clock offset.
 * nowMs is a required argument (pure function; never calls Date.now()).
 */
export function formatRelativeTime(
  epochSeconds: number,
  clientClockOffsetMs: number,
  nowMs: number
): string {
  const serverTimeMs = epochSeconds * 1000 + clientClockOffsetMs;
  const elapsedMs = Math.max(0, nowMs - serverTimeMs);
  const seconds = Math.floor(elapsedMs / 1000);

  if (seconds < 5) {
    return '< 5s ago';
  }
  if (seconds < 60) {
    return `${seconds}s ago`;
  }
  const minutes = Math.floor(seconds / 60);
  return `${minutes}m ago`;
}

/**
 * Pure p95 calculation on numeric array.
 * Filters NaN, non-number, and negative values.
 * Nearest-rank formula: ceil(0.95 * N) - 1.
 */
export function computeP95(latencies: number[]): number | null {
  const valid = latencies.filter(
    (l) => typeof l === 'number' && Number.isFinite(l) && l >= 0
  );
  if (valid.length === 0) {
    return null;
  }
  const sorted = [...valid].sort((a, b) => a - b);
  const index = Math.max(0, Math.ceil(0.95 * sorted.length) - 1);
  return sorted[index];
}

/**
 * Formats p95 latency from an array of latency samples.
 *   - empty or all-filtered -> null
 *   - valid count < 10 -> "Calibrating ({count}/10)"
 *   - valid count >= 10 -> "{round(p95)} ms"
 */
export function formatP95Latency(latencies: number[]): string | null {
  const valid = latencies.filter(
    (l) => typeof l === 'number' && Number.isFinite(l) && l >= 0
  );
  if (valid.length === 0) {
    return null;
  }
  if (valid.length < 10) {
    return `Calibrating (${valid.length}/10)`;
  }
  const p95 = computeP95(valid);
  return p95 !== null ? `${Math.round(p95)} ms` : null;
}

/**
 * Derives top bar Engine status text according to DESIGN.md Top Bar Truth Rule:
 *
 *   loading -> "Engine: Loading"
 *   connected -> "Engine: Connected"
 *   disconnected ->
 *     thresholds_unavailable -> "Engine: Connected" (engine is reachable, classification blocked)
 *     degraded -> "Engine: Degraded"
 *     unreachable (or null/undefined) -> "Engine: Disconnected"
 */
export function formatEngineStatus(
  connection: ConnectionState,
  reason?: DisconnectedReason | null
): string {
  if (connection === 'loading') {
    return 'Engine: Loading';
  }
  if (connection === 'connected') {
    return 'Engine: Connected';
  }
  // connection === 'disconnected'
  if (reason === 'thresholds_unavailable') {
    return 'Engine: Connected';
  }
  if (reason === 'degraded') {
    return 'Engine: Degraded';
  }
  return 'Engine: Disconnected';
}

/**
 * Derives stream chip state on the Connect screen from real engine health.
 */
export function formatStreamChip(
  health: EngineHealth | null,
  connection: ConnectionState
): { label: string; active: boolean } {
  if (connection === 'connected' && health?.status === 'healthy') {
    return { label: 'Live Alert Stream: Active', active: true };
  }
  return { label: 'Live Alert Stream: Inactive', active: false };
}

/**
 * Computes safe server clock offset in milliseconds.
 * Clamps to [-300s, +300s] ([-300_000ms, +300_000ms]).
 * Checks Number.isFinite BEFORE clamping: NaN or non-finite returns 0.
 * Subtracts half of the measured round-trip time.
 */
export function computeClockOffsetMs(
  serverTimestamp: string,
  roundTripMs = 0,
  nowMs = Date.now()
): number {
  const serverMs = Date.parse(serverTimestamp);
  const rawOffset = nowMs - serverMs - roundTripMs / 2;
  if (!Number.isFinite(rawOffset)) {
    return 0;
  }
  return Math.max(-300_000, Math.min(300_000, rawOffset));
}

/**
 * Maps raw backend PredictionResponse and FlowInputRecord to application FlowRecord.
 * Fail Closed: if thresholds is null, severity is undefined (strict non-classification).
 */
export function mapPredictionToFlowRecord(
  pred: PredictionResponse,
  input: FlowInputRecord,
  thresholds: ThresholdConfig | null,
  clientReceivedMs: number,
  isSample = false
): FlowRecord {
  const severity = classifySeverity(pred.fused_risk, pred.is_threat, thresholds);

  const protocol = pred.protocol ?? input.protocol ?? 6;
  const dst_port = pred.dst_port ?? input.dst_port ?? 0;

  return {
    flow_id: pred.flow_id || input.flow_id || '',
    timestamp: pred.timestamp ?? input.timestamp ?? 0,
    clientReceivedMs,
    src_ip: pred.src_ip || input.src_ip || '',
    src_port: pred.src_port ?? input.src_port ?? 0,
    dst_ip: pred.dst_ip || input.dst_ip || '',
    dst_port,
    protocol,
    duration: pred.duration ?? input.duration ?? 0,
    fused_risk: pred.fused_risk,
    xgb_prob: pred.xgb_prob,
    ueba_risk: pred.ueba_risk,
    is_threat: pred.is_threat,
    latency_ms: pred.latency_ms,
    severity,
    plainMeaning: formatPlainMeaning({ protocol, dst_port, isSample }),
    isSample,
  };
}


