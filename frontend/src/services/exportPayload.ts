import type { Alert } from '../types';

/**
 * Export payload builders for "Send to security tools".
 *
 * The payload is assembled only from a scored alert's real fields. No attack
 * classification, hostname, or threat actor is invented.
 */

export type ExportFormat = 'json' | 'cef';

export function buildJsonExport(alert: Alert, generatedAt: string): string {
  const flow = alert.flows[0];
  const body: Record<string, unknown> = {
    incident_id: `SN-${alert.alert_id}`,
    generated_at: generatedAt,
    source_ip: alert.src_ip,
    destination_ip: alert.destination_ips.join(', ') || 'n/a',
    device_name: alert.src_ip,
    classification: alert.severity === 'threat' ? 'Threat' : 'Suspicious',
    threat_score: Number(alert.peak_fused_risk.toFixed(4)),
    confidence_rating: `${Math.round(alert.peak_fused_risk * 100)}%`,
    plain_language_summary:
      flow?.plainMeaning || 'No plain-language summary was recorded for this alert.',
    recommended_action:
      'Review this alert and confirm whether the source device should be isolated.',
    flow_count: alert.flow_count,
    status: alert.status,
  };

  if (flow) {
    body.xgb_prob = Number(flow.xgb_prob.toFixed(4));
    body.ueba_risk = Number(flow.ueba_risk.toFixed(4));
    body.fused_risk = Number(flow.fused_risk.toFixed(4));
    body.protocol = flow.protocol;
    body.destination_port = flow.dst_port;
  }

  return JSON.stringify(body, null, 2);
}

function escapeCef(value: string): string {
  return value.replace(/\\/g, '\\\\').replace(/\|/g, '\\|').replace(/\n/g, ' ');
}

export function buildCefExport(alert: Alert, generatedAt: string): string {
  const flow = alert.flows[0];
  const severityNumber = alert.severity === 'threat' ? 10 : 6;
  const name = alert.severity === 'threat' ? 'Threat alert' : 'Suspicious alert';
  const header = [
    'CEF:0',
    'Sentinel AI',
    'Sentinel AI',
    '1.3',
    escapeCef(alert.alert_id),
    name,
    String(severityNumber),
  ].join('|');
  const extensions = [
    `src=${escapeCef(alert.src_ip)}`,
    `dst=${escapeCef(alert.destination_ips.join(',') || 'n/a')}`,
    `cnt=${alert.flow_count}`,
    `cs1Label=IncidentId`,
    `cs1=${escapeCef(alert.alert_id)}`,
    `cs2Label=GeneratedAt`,
    `cs2=${escapeCef(generatedAt)}`,
    `cs3Label=FusedRisk`,
    `cs3=${alert.peak_fused_risk.toFixed(4)}`,
    `msg=${escapeCef(
      flow?.plainMeaning || 'No plain-language summary was recorded for this alert.'
    )}`,
  ];
  if (flow) {
    extensions.push(`cs4Label=XGBoostProb`, `cs4=${flow.xgb_prob.toFixed(4)}`);
    extensions.push(`cs5Label=UEBARisk`, `cs5=${flow.ueba_risk.toFixed(4)}`);
  }
  return `${header}|${extensions.join(' ')}`;
}

export function buildExportPayload(
  alert: Alert,
  format: ExportFormat,
  generatedAt: string
): string {
  return format === 'cef'
    ? buildCefExport(alert, generatedAt)
    : buildJsonExport(alert, generatedAt);
}

/**
 * Copies text to the clipboard. Resolves false when the Clipboard API is
 * missing or the browser rejects the write (e.g. insecure context).
 */
export async function copyText(text: string): Promise<boolean> {
  if (typeof navigator === 'undefined' || !navigator.clipboard?.writeText) {
    return false;
  }
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}
