import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Alert } from '../types';
import {
  buildCefExport,
  buildExportPayload,
  buildJsonExport,
  copyText,
} from './exportPayload';

const alert: Alert = {
  alert_id: 'TR-4089',
  src_ip: '10.0.4.88',
  status: 'Ongoing',
  severity: 'threat',
  flow_count: 3,
  destination_ips: ['194.26.29.112', '203.0.113.9'],
  destination_count: 2,
  first_seen_server_ts: 1_700_000_000,
  last_seen_server_ts: 1_700_000_060,
  last_seen_client_ms: 1_700_000_000_000,
  peak_fused_risk: 0.94,
  flows: [
    {
      flow_id: 'TR-4089',
      timestamp: 1_700_000_000,
      clientReceivedMs: 0,
      src_ip: '10.0.4.88',
      src_port: 0,
      dst_ip: '194.26.29.112',
      dst_port: 443,
      protocol: 6,
      duration: 450,
      fused_risk: 0.94,
      xgb_prob: 0.9123,
      ueba_risk: 0.9611,
      is_threat: true,
      latency_ms: 18,
      severity: 'threat',
      plainMeaning: 'Unusually large upload to an unknown overseas server.',
    },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe('export payloads', () => {
  it('builds JSON from real alert fields only', () => {
    const parsed = JSON.parse(buildJsonExport(alert, 'Today, 03:14 AM'));

    expect(parsed.incident_id).toBe('SN-TR-4089');
    expect(parsed.generated_at).toBe('Today, 03:14 AM');
    expect(parsed.source_ip).toBe('10.0.4.88');
    expect(parsed.destination_ip).toBe('194.26.29.112, 203.0.113.9');
    expect(parsed.classification).toBe('Threat');
    expect(parsed.threat_score).toBe(0.94);
    expect(parsed.confidence_rating).toBe('94%');
    expect(parsed.flow_count).toBe(3);
    expect(parsed.xgb_prob).toBe(0.9123);
    expect(parsed.ueba_risk).toBe(0.9611);
    expect(parsed.plain_language_summary).toBe(
      'Unusually large upload to an unknown overseas server.'
    );
  });

  it('builds a CEF line that carries the incident and model scores', () => {
    const cef = buildCefExport(alert, 'Today, 03:14 AM');

    expect(cef.startsWith('CEF:0|Sentinel AI|Sentinel AI|1.3|TR-4089|Threat alert|10|')).toBe(true);
    expect(cef).toContain('src=10.0.4.88');
    expect(cef).toContain('dst=194.26.29.112,203.0.113.9');
    expect(cef).toContain('cs1=TR-4089');
    expect(cef).toContain('cs4=0.9123');
    expect(cef).toContain('msg=Unusually large upload to an unknown overseas server.');
  });

  it('switches formats', () => {
    expect(buildExportPayload(alert, 'json', 'now')).toContain('"incident_id"');
    expect(buildExportPayload(alert, 'cef', 'now')).toContain('CEF:0|');
  });
});

describe('copyText', () => {
  it('returns false when the Clipboard API is unavailable', async () => {
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: undefined,
    });
    await expect(copyText('payload')).resolves.toBe(false);
  });

  it('writes to the clipboard when available', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText },
    });

    await expect(copyText('payload')).resolves.toBe(true);
    expect(writeText).toHaveBeenCalledWith('payload');
  });
});
