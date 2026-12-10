import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import type { EngineHealth, TelemetryContextValue, TelemetryState } from '../types';
import { createInitialTelemetryState } from '../context/telemetryReducer';
import { CANONICAL_ALERTS } from '../demo/canonical';
import { Alerts } from './Alerts';
import { AlertDetail } from './AlertDetail';
import { Connect } from './Connect';
import { LiveMonitor } from './LiveMonitor';
import { ModelHealth } from './ModelHealth';

const mocks = vi.hoisted(() => ({
  telemetry: { current: null as unknown },
  benchmarks: { current: null as unknown },
}));

vi.mock('../context/TelemetryContext', () => ({
  useTelemetry: () => mocks.telemetry.current,
}));

vi.mock('../hooks/useBenchmarks', () => ({
  useBenchmarks: () => mocks.benchmarks.current,
}));

const health: EngineHealth = {
  status: 'healthy',
  model_readiness: true,
  models_loaded: { xgboost: true, ueba: true, dann: true },
  uptime_seconds: 3600,
  timestamp: '2026-11-09T03:14:00Z',
};

const benchmarkData = {
  calibration: { metrics: { precision: 0.9, recall: 0.99 } },
  evasion: {
    timestamp: '2026-11-08T08:10:46.532064',
    clean_f1_hardened: 0.9798516768392729,
    hardened_model: { '0.0': { F1: 0.9798 }, '0.5': { F1: 0.9821 } },
    unhardened_baseline: { '0.0': { F1: 0.9947 }, '0.5': { F1: 0 } },
    comparison: [
      { perturbation_pct: 0, hardened_f1: 0.9798, baseline_f1: 0.9947 },
      { perturbation_pct: 50, hardened_f1: 0.9822, baseline_f1: 0 },
    ],
  },
  latency: {
    benchmark_timestamp: '2026-11-08T08:40:15Z',
    latency_ms: { p95: 0.7928, target_p95: 50 },
  },
  matrix: {
    unsw_nb15: {
      records: [
        {
          dataset: 'unsw_nb15',
          paradigm: 'aligned_zero_shot',
          method: 'semantic_alignment',
          supervision: 'unsupervised',
          f1: 0.9473684210526316,
        },
      ],
    },
  },
};

function makeState(overrides: Partial<TelemetryState> = {}): TelemetryState {
  return {
    ...createInitialTelemetryState(),
    connection: 'connected',
    health,
    thresholds: { decision_threshold: 0.45, suspicious_lower_bound: 0.35 },
    heroStatus: 'idle',
    heroHeadline: 'Ready and waiting for traffic',
    heroSubline: 'The detection engine is running. No live traffic has been sent to it yet.',
    ...overrides,
  };
}

function setTelemetry(state: TelemetryState) {
  const value: TelemetryContextValue = {
    state,
    ingestFlows: vi.fn(),
    retryConnection: vi.fn(),
    toggleDemoMode: vi.fn(),
    triggerDevReplay: vi.fn().mockResolvedValue(undefined),
    sendThreatFlows: vi.fn().mockResolvedValue(0),
  };
  mocks.telemetry.current = value;
}

function setBenchmarks(
  data: typeof benchmarkData = benchmarkData,
  loading = false,
  error: string | null = null
) {
  mocks.benchmarks.current = { benchmarks: data, loading, error };
}

beforeEach(() => {
  setBenchmarks();
  window.location.hash = '';
  Object.defineProperty(navigator, 'clipboard', {
    configurable: true,
    value: { writeText: vi.fn().mockResolvedValue(undefined) },
  });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('Live Monitor', () => {
  it('shows canonical sample content and labels it in Demo Mode', () => {
    setTelemetry(makeState({ isDemoMode: true }));
    render(<LiveMonitor navigate={vi.fn()} />);

    expect(
      screen.getByRole('heading', { level: 1, name: '1 threat needs your attention' })
    ).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Review threat' })).toBeTruthy();
    expect(
      screen.getByText('Unusually large upload to an unknown overseas server.')
    ).toBeTruthy();
    expect(screen.getAllByText('sample data').length).toBeGreaterThan(0);
  });

  it('renders an honest idle state with no safety claim and gated actions', () => {
    setTelemetry(makeState());
    render(<LiveMonitor navigate={vi.fn()} />);

    expect(
      screen.getByRole('heading', { level: 1, name: 'Ready and waiting for traffic' })
    ).toBeTruthy();
    expect(screen.queryByText(/looks safe/i)).toBeNull();
    expect(
      screen.getByText('No live traffic has been sent to the detection engine yet.')
    ).toBeTruthy();
    expect(screen.getAllByText('Not connected to your network yet').length).toBeGreaterThan(0);
  });
});

describe('Alerts inbox', () => {
  it('lists threat-first canonical alerts and filters by severity', () => {
    setTelemetry(makeState({ isDemoMode: true }));
    render(<Alerts navigate={vi.fn()} />);

    expect(screen.getByText(/ID: TR-4089/)).toBeTruthy();
    expect(screen.getByText(/ID: EV-8874-SSH/)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /^Suspicious \(1\)$/ }));

    expect(screen.queryByText(/ID: TR-4089/)).toBeNull();
    expect(screen.getByText(/ID: EV-8874-SSH/)).toBeTruthy();
  });

  it('navigates to the alert detail when Investigate is pressed', () => {
    const navigate = vi.fn();
    setTelemetry(makeState({ isDemoMode: true }));
    render(<Alerts navigate={navigate} />);

    fireEvent.click(screen.getByRole('button', { name: 'Investigate alert TR-4089' }));
    expect(navigate).toHaveBeenCalledWith({ screen: 'alert-detail', alertId: 'TR-4089' });
  });

  it('does not claim safety when the engine is idle', () => {
    setTelemetry(makeState({ heroStatus: 'idle' }));
    render(<Alerts navigate={vi.fn()} />);

    expect(screen.queryByText(/looks safe/i)).toBeNull();
    expect(screen.getByText(/No alerts right now/)).toBeTruthy();
  });
});

describe('Alert detail', () => {
  it('renders real signals and copies a CEF payload', async () => {
    setTelemetry(makeState({ isDemoMode: true }));
    render(<AlertDetail alertId="TR-4089" navigate={vi.fn()} />);

    expect(screen.getByRole('heading', { level: 1, name: 'Alert detail' })).toBeTruthy();
    expect(screen.getByText('Pattern match (XGBoost)')).toBeTruthy();
    expect(screen.getByText('Unusual behavior check (UEBA)')).toBeTruthy();
    expect(screen.getAllByText('94%').length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole('button', { name: 'Send to security tools' }));
    expect(await screen.findByText('CEF export copied to your clipboard.')).toBeTruthy();
  });

  it('gates Mark as safe and Block source outside Demo Mode', () => {
    setTelemetry(makeState({ alerts: [CANONICAL_ALERTS[0]] }));
    render(<AlertDetail alertId="TR-4089" navigate={vi.fn()} />);

    expect(screen.getByRole('heading', { level: 1, name: 'Alert detail' })).toBeTruthy();
    expect(screen.getAllByText('Not connected to your network yet').length).toBeGreaterThan(0);
  });

  it('shows a friendly not-found state for an unknown alert', () => {
    setTelemetry(makeState({ isDemoMode: true }));
    render(<AlertDetail alertId="missing-id" navigate={vi.fn()} />);

    expect(screen.getByRole('heading', { level: 1, name: 'Alert not found' })).toBeTruthy();
  });
});

describe('Model Health', () => {
  it('derives accuracy, disguised-attack, and latency values dynamically', () => {
    setTelemetry(makeState());
    render(<ModelHealth />);

    expect(screen.getByRole('heading', { level: 1, name: 'Engine health' })).toBeTruthy();
    expect(screen.getAllByText('98.0%').length).toBeGreaterThan(0);
    expect(screen.getAllByText('98.2%').length).toBeGreaterThan(0);
    expect(screen.getByText('unsw_nb15')).toBeTruthy();
    expect(screen.getByText('94.7%')).toBeTruthy();
  });

  it('renders a plain error instead of inventing numbers when files fail', () => {
    setTelemetry(makeState());
    setBenchmarks(benchmarkData, false, 'Approved benchmark files could not be loaded.');
    render(<ModelHealth />);

    expect(screen.getByText('Benchmark data unavailable')).toBeTruthy();
  });
});

describe('Connect & export', () => {
  it('explains that no payload exists yet and gates endpoint actions when disconnected', () => {
    setTelemetry(makeState({ connection: 'loading' }));
    render(<Connect />);

    expect(
      screen.getByRole('heading', { level: 1, name: 'Connect & export' })
    ).toBeTruthy();
    expect(screen.getByText(/No scored alert yet/)).toBeTruthy();
    expect(screen.getAllByText('Not connected to your network yet').length).toBeGreaterThan(0);
  });

  it('switches the export payload between JSON and CEF', () => {
    setTelemetry(makeState({ isDemoMode: true }));
    render(<Connect />);

    expect(screen.getByText(/"incident_id": "SN-TR-4089"/)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'CEF' }));
    expect(screen.getByText(/CEF:0\|Sentinel AI/)).toBeTruthy();
  });
});
