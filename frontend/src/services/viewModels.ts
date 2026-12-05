import type { Alert, FlowRecord, Severity, TrafficRowData } from '../types';
import { formatPlainMeaning, formatPort, formatProtocol } from './formatters';

/**
 * Pure view-model helpers shared by the dashboard screens.
 */

export function formatUtcClock(epochSeconds: number): string {
  if (!Number.isFinite(epochSeconds) || epochSeconds <= 0) return 'n/a';
  const d = new Date(epochSeconds * 1000);
  const hh = String(d.getUTCHours()).padStart(2, '0');
  const mm = String(d.getUTCMinutes()).padStart(2, '0');
  const ss = String(d.getUTCSeconds()).padStart(2, '0');
  return `${hh}:${mm}:${ss} UTC`;
}

export function formatUptime(seconds: number | null): string {
  if (seconds === null || !Number.isFinite(seconds) || seconds < 0) return 'n/a';
  const total = Math.floor(seconds);
  const days = Math.floor(total / 86_400);
  const hours = Math.floor((total % 86_400) / 3_600);
  const minutes = Math.floor((total % 3_600) / 60);
  if (days > 0) return `${days}d ${hours}h`;
  if (hours > 0) return `${hours}h ${minutes}m`;
  return `${minutes}m`;
}

export function isClassifiedFlow(
  flow: FlowRecord
): flow is FlowRecord & { severity: Severity } {
  return flow.severity === 'safe' || flow.severity === 'suspicious' || flow.severity === 'threat';
}

export function flowToTrafficRow(flow: FlowRecord): TrafficRowData {
  const protocol = formatProtocol(flow.protocol, flow.isSample);
  const sourceDevice =
    flow.src_port > 0 ? `${flow.src_ip}:${formatPort(flow.src_port)}` : flow.src_ip;
  const destination =
    flow.dst_port > 0 ? `${flow.dst_ip}:${formatPort(flow.dst_port)}` : flow.dst_ip;

  return {
    id: flow.flow_id,
    time: formatUtcClock(flow.timestamp),
    timeIso: Number.isFinite(flow.timestamp)
      ? new Date(flow.timestamp * 1000).toISOString()
      : '',
    sourceDevice,
    destination,
    protocol,
    plainMeaning:
      flow.plainMeaning ||
      formatPlainMeaning({
        protocol: flow.protocol,
        dst_port: flow.dst_port,
        isSample: flow.isSample,
        sampleMeaning: flow.plainMeaning,
      }),
    severity: flow.severity ?? 'safe',
  };
}

export function alertToRowTime(alert: Alert): string {
  return formatUtcClock(alert.last_seen_server_ts);
}

/** Detection confidence derived only from the alert's peak fused risk. */
export function confidencePercent(alert: Alert): number {
  return Math.round(Math.max(0, Math.min(1, alert.peak_fused_risk)) * 100);
}

export function severityLabel(severity: Severity): string {
  if (severity === 'threat') return 'Threat';
  if (severity === 'suspicious') return 'Suspicious';
  return 'Safe';
}
