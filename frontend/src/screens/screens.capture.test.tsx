import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { CaptureStatus, TelemetryContextValue } from '../types';
import { createInitialTelemetryState, deriveHeroStatus } from '../context/telemetryReducer';
import * as captureExport from '../services/captureExport';
import { Connect } from './Connect';
import { Alerts } from './Alerts';
import { AlertDetail } from './AlertDetail';

const mocks = vi.hoisted(() => ({
  telemetry: { current: null as unknown },
}));

vi.mock('../context/TelemetryContext', () => ({
  useTelemetry: () => mocks.telemetry.current,
}));

const populatedStats: CaptureStatus = {
  captured: 9,
  labeled: 4,
  unlabeled: 5,
  eligible: 6,
  eligible_labeled: 3,
  per_category: {
    Benign: 1,
    DoS_DDoS: 2,
    Recon_Probe: 0,
    Brute_Force: 0,
    Exploit_Infiltration: 0,
    Botnet: 0,
    Web_Attack: 0,
    Other_Attack: 0,
  },
  excluded: { demo: 2, replay: 1 },
};

function makeCtx(overrides?: Partial<TelemetryContextValue>): TelemetryContextValue {
  return {
    state: createInitialTelemetryState({ isDemoMode: false }),
    ingestFlows: vi.fn(),
    retryConnection: vi.fn(),
    toggleDemoMode: vi.fn(),
    triggerDevReplay: vi.fn(),
    sendThreatFlows: vi.fn(),
    refreshCaptureStatus: vi.fn().mockResolvedValue(null),
    submitAlertVerdict: vi.fn(),
    ...overrides,
  };
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('Connect capture status and gated CSV export (UI-01, UI-03)', () => {
  it('disables Training export (CSV) with plain-language reason when eligible_labeled === 0', () => {
    const baseState = createInitialTelemetryState({ isDemoMode: false });
    mocks.telemetry.current = makeCtx({
      state: {
        ...baseState,
        captureStatus: { ...populatedStats, eligible_labeled: 0 },
      },
    });

    render(<Connect />);
    const btn = screen.getByRole('button', { name: 'Training export (CSV)' }) as HTMLButtonElement;
    expect(btn.disabled).toBe(true);
    expect(screen.getByTestId('export-disabled-reason').textContent).toContain(
      'No confirmed live labels yet.'
    );
  });

  it('surfaces operator auth failures and exposes the token field outside the collector form', () => {
    const baseState = createInitialTelemetryState({ isDemoMode: false });
    mocks.telemetry.current = makeCtx({
      state: {
        ...baseState,
        captureStatus: null,
        captureStatusError: 'Operator authentication required.',
      },
    });

    render(<Connect />);
    expect(screen.getByLabelText('Operator access token')).toBeTruthy();
    expect(screen.getByTestId('export-disabled-reason').textContent).toContain(
      'Operator authentication required.'
    );
    expect(screen.getByTestId('export-disabled-reason').textContent).toContain(
      'enter it below'
    );
  });

  it('disables Training export (CSV) when Demo Mode is active even if eligible_labeled > 0', () => {
    const baseState = createInitialTelemetryState({ isDemoMode: true });
    mocks.telemetry.current = makeCtx({
      state: {
        ...baseState,
        captureStatus: populatedStats,
      },
    });

    render(<Connect />);
    const btn = screen.getByRole('button', { name: 'Training export (CSV)' }) as HTMLButtonElement;
    expect(btn.disabled).toBe(true);
    expect(screen.getByText('demo · excluded from export')).toBeTruthy();
  });

  it('enables Training export (CSV) when live eligible_labeled > 0 and triggers downloadTrainingCsv', async () => {
    const downloadSpy = vi
      .spyOn(captureExport, 'downloadTrainingCsv')
      .mockResolvedValue('sentinel_captured_v1_test.csv');
    const baseState = createInitialTelemetryState({ isDemoMode: false });
    mocks.telemetry.current = makeCtx({
      state: {
        ...baseState,
        captureStatus: populatedStats,
      },
    });

    render(<Connect />);
    const btn = screen.getByRole('button', { name: 'Training export (CSV)' }) as HTMLButtonElement;
    expect(btn.disabled).toBe(false);

    fireEvent.click(btn);
    await waitFor(() => {
      expect(downloadSpy).toHaveBeenCalledTimes(1);
    });
    expect(screen.getByText('Downloaded sentinel_captured_v1_test.csv')).toBeTruthy();
  });
});

describe('Alerts & AlertDetail triage integration and v1.3 safety invariant (UI-02, UI-03)', () => {
  it('renders AlertTriagePanel on Alerts and AlertDetail and submits contributing flow_ids', async () => {
    const submitAlertVerdict = vi.fn().mockResolvedValue({
      applied: 1,
      applied_flow_ids: ['live-flow-1'],
      unknown_flow_ids: [],
      label: {
        label_binary: 1,
        label_multiclass: 'Web_Attack',
        label_raw: 'Web_Attack',
        labeled_at: '2026-12-08T10:00:00.000000Z',
        label_source: 'operator',
      },
    });
    const baseState = createInitialTelemetryState({ isDemoMode: false });
    const liveAlert = {
      alert_id: 'live-alert-1',
      src_ip: '10.1.2.3',
      status: 'Ongoing' as const,
      severity: 'threat' as const,
      flow_count: 1,
      destination_ips: ['10.0.0.9'],
      destination_count: 1,
      first_seen_server_ts: 1700000000,
      last_seen_server_ts: 1700000000,
      last_seen_client_ms: 1000,
      peak_fused_risk: 0.92,
      flows: [
        {
          flow_id: 'live-flow-1',
          timestamp: 1700000000,
          clientReceivedMs: 1000,
          src_ip: '10.1.2.3',
          src_port: 1234,
          dst_ip: '10.0.0.9',
          dst_port: 80,
          protocol: 6,
          duration: 0.5,
          fused_risk: 0.92,
          xgb_prob: 0.9,
          ueba_risk: 0.7,
          is_threat: true,
          latency_ms: 0.4,
          plainMeaning: 'SQL injection attempt',
          isSample: false,
        },
      ],
    };

    mocks.telemetry.current = makeCtx({
      state: {
        ...baseState,
        connection: 'connected',
        alerts: [liveAlert],
      },
      submitAlertVerdict,
    });

    const navigate = vi.fn();
    render(<Alerts navigate={navigate} />);
    fireEvent.change(screen.getByLabelText('Verdict category'), {
      target: { value: 'Web_Attack' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save verdict' }));

    await waitFor(() => {
      expect(submitAlertVerdict).toHaveBeenCalledWith(
        'live-alert-1',
        ['live-flow-1'],
        'Web_Attack',
        undefined
      );
    });

    cleanup();
    render(<AlertDetail alertId="live-alert-1" navigate={navigate} />);
    expect(screen.getByText('Operator triage')).toBeTruthy();
  });

  it('preserves v1.3 simulated-never-safe invariant in deriveHeroStatus', () => {
    const baseState = createInitialTelemetryState({ isDemoMode: false });
    const derived = deriveHeroStatus(
      {
        ...baseState,
        connection: 'connected',
        thresholds: { decision_threshold: 0.5, suspicious_lower_bound: 0.3 },
        health: {
          status: 'healthy',
          model_readiness: true,
          models_loaded: { xgboost: true },
          uptime_seconds: 100,
          timestamp: '2026-12-08T10:00:00Z',
        },
        flows: [
          {
            flow_id: 'sim-1',
            timestamp: 1700000000,
            clientReceivedMs: 1000,
            src_ip: '192.0.2.10',
            src_port: 1234,
            dst_ip: '192.0.2.20',
            dst_port: 80,
            protocol: 6,
            duration: 1.0,
            fused_risk: 0.05,
            xgb_prob: 0.05,
            ueba_risk: 0.05,
            is_threat: false,
            latency_ms: 0.3,
            plainMeaning: 'Benign sample',
            isSample: true,
          },
        ],
        lastFlowReceivedClientMs: 1000,
        lastLiveFlowReceivedClientMs: null,
      },
      1500
    );

    expect(derived.heroStatus).not.toBe('safe');
    expect(derived.heroHeadline).not.toBe('Your network looks safe');
  });
});
