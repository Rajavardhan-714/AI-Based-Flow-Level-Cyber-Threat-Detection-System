import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { Alert, TelemetryContextValue } from '../types';
import { createInitialTelemetryState } from '../context/telemetryReducer';
import { AlertTriagePanel } from './AlertTriagePanel';

const mocks = vi.hoisted(() => ({
  telemetry: { current: null as unknown },
}));

vi.mock('../context/TelemetryContext', () => ({
  useTelemetry: () => mocks.telemetry.current,
}));

function makeAlert(isSample = false): Alert {
  return {
    alert_id: 'alert-1',
    src_ip: '192.168.1.50',
    status: 'Ongoing',
    severity: 'threat',
    flow_count: 2,
    destination_ips: ['10.0.0.1'],
    destination_count: 1,
    first_seen_server_ts: 1700000000,
    last_seen_server_ts: 1700000005,
    last_seen_client_ms: 1000,
    peak_fused_risk: 0.94,
    flows: [
      {
        flow_id: 'flow-1',
        timestamp: 1700000000,
        clientReceivedMs: 1000,
        src_ip: '192.168.1.50',
        src_port: 50000,
        dst_ip: '10.0.0.1',
        dst_port: 443,
        protocol: 6,
        duration: 1.0,
        fused_risk: 0.94,
        xgb_prob: 0.9,
        ueba_risk: 0.85,
        is_threat: true,
        latency_ms: 0.5,
        plainMeaning: 'High-rate traffic burst',
        isSample,
      },
      {
        flow_id: 'flow-2',
        timestamp: 1700000005,
        clientReceivedMs: 1005,
        src_ip: '192.168.1.50',
        src_port: 50001,
        dst_ip: '10.0.0.1',
        dst_port: 443,
        protocol: 6,
        duration: 1.0,
        fused_risk: 0.91,
        xgb_prob: 0.88,
        ueba_risk: 0.82,
        is_threat: true,
        latency_ms: 0.5,
        plainMeaning: 'High-rate traffic burst',
        isSample,
      },
    ],
  };
}

function makeCtx(overrides?: Partial<TelemetryContextValue>): TelemetryContextValue {
  return {
    state: createInitialTelemetryState({ isDemoMode: false }),
    ingestFlows: vi.fn(),
    retryConnection: vi.fn(),
    toggleDemoMode: vi.fn(),
    triggerDevReplay: vi.fn(),
    sendThreatFlows: vi.fn(),
    refreshCaptureStatus: vi.fn(),
    submitAlertVerdict: vi.fn(),
    ...overrides,
  };
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('AlertTriagePanel', () => {
  it('submits all contributing flow_ids and chosen category', async () => {
    const submitAlertVerdict = vi.fn().mockResolvedValue({
      applied: 2,
      applied_flow_ids: ['flow-1', 'flow-2'],
      unknown_flow_ids: [],
      label: {
        label_binary: 1,
        label_multiclass: 'DoS_DDoS',
        label_raw: 'DoS_DDoS',
        labeled_at: '2026-12-08T10:00:00.000000Z',
        label_source: 'operator',
      },
    });
    mocks.telemetry.current = makeCtx({ submitAlertVerdict });

    render(<AlertTriagePanel alert={makeAlert()} />);
    fireEvent.change(screen.getByLabelText('Verdict category'), {
      target: { value: 'DoS_DDoS' },
    });
    fireEvent.change(screen.getByLabelText('Operator note (optional)'), {
      target: { value: 'Confirmed SYN flood' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save verdict' }));

    await waitFor(() => {
      expect(submitAlertVerdict).toHaveBeenCalledWith(
        'alert-1',
        ['flow-1', 'flow-2'],
        'DoS_DDoS',
        'Confirmed SYN flood'
      );
    });
  });

  it('surfaces error message truthfully and renders labeled badge when verdict exists', async () => {
    const submitAlertVerdict = vi.fn().mockRejectedValue(new Error('Capture store is not enabled.'));
    const baseState = createInitialTelemetryState({ isDemoMode: false });
    mocks.telemetry.current = makeCtx({
      state: {
        ...baseState,
        alertVerdicts: {
          'alert-1': {
            label_binary: 0,
            label_multiclass: 'Benign',
            label_raw: 'Benign',
            labeled_at: '2026-12-08T10:00:00.000000Z',
            label_source: 'operator',
          },
        },
      },
      submitAlertVerdict,
    });

    render(<AlertTriagePanel alert={makeAlert()} />);
    expect(screen.getByTestId('labeled-badge-alert-1').textContent).toContain('Labeled: Benign');

    fireEvent.click(screen.getByRole('button', { name: 'Save verdict' }));
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain(
        'Could not save verdict: Capture store is not enabled.'
      );
    });
  });

  it('re-syncs the form when switching to a different alert', () => {
    mocks.telemetry.current = makeCtx();
    const { rerender } = render(<AlertTriagePanel alert={makeAlert()} />);

    fireEvent.change(screen.getByLabelText('Verdict category'), {
      target: { value: 'DoS_DDoS' },
    });
    fireEvent.change(screen.getByLabelText('Operator note (optional)'), {
      target: { value: 'stale note' },
    });

    const nextAlert: Alert = { ...makeAlert(), alert_id: 'alert-2' };
    rerender(<AlertTriagePanel alert={nextAlert} />);

    expect((screen.getByLabelText('Verdict category') as HTMLSelectElement).value).toBe(
      'Benign'
    );
    expect(
      (screen.getByLabelText('Operator note (optional)') as HTMLInputElement).value
    ).toBe('');
  });

  it('marks sample/demo flows as excluded from export', () => {
    mocks.telemetry.current = makeCtx();
    render(<AlertTriagePanel alert={makeAlert(true)} />);
    expect(screen.getByText('demo · excluded from export')).toBeTruthy();
  });
});
