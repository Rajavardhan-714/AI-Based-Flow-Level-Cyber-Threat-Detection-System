/**
 * Derived State & "No Invented Facts" Formatters (Task 13-03-02)
 *
 * Implements strict data-driven formatting rules from DESIGN.md and REQUIREMENTS.md.
 * Strictly forbids:
 *   - Inventing attack classifications or threat actors
 *   - Inventing hostnames or encryption guarantees
 *   - Calling Date.now() or Math.random() (time is always an argument)
 */

import type { ConnectionState, DisconnectedReason, EngineHealth } from '../types';

/**
 * Maps IANA protocol numbers to standard uppercase acronyms.
 * Representation verified against src/service/schemas.py:
 *   protocol is an integer (default 6, 0-255 range).
 */
export function formatProtocol(protocol: number): string {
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
 * Formats p95 latency.
 * Supports:
 *   1. formatP95Latency(latencies: number[]): string | null
 *      - empty or all-filtered -> null
 *      - valid count < 10 -> "Calibrating ({count}/100)"
 *      - valid count >= 10 -> "{round(p95)} ms"
 *   2. formatP95Latency(latencyMs: number | null, sampleCount: number): string
 */
export function formatP95Latency(latencies: number[]): string | null;
export function formatP95Latency(latencyMs: number | null, sampleCount: number): string;
export function formatP95Latency(
  arg1: number[] | number | null,
  arg2?: number
): string | null {
  if (Array.isArray(arg1)) {
    const valid = arg1.filter(
      (l) => typeof l === 'number' && Number.isFinite(l) && l >= 0
    );
    if (valid.length === 0) {
      return null;
    }
    if (valid.length < 10) {
      return `Calibrating (${valid.length}/100)`;
    }
    const p95 = computeP95(valid);
    return p95 !== null ? `${Math.round(p95)} ms` : null;
  }

  const latencyMs = arg1;
  const sampleCount = arg2 ?? 0;
  if (sampleCount < 10 || latencyMs === null) {
    return `Calibrating (${sampleCount}/100)`;
  }
  return `${Math.round(latencyMs)} ms`;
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

