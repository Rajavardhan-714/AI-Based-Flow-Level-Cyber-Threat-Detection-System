import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { EngineHealth, TelemetryContextValue, TelemetryState } from '../types';
import { createInitialTelemetryState } from '../context/telemetryReducer';
import { CANONICAL_ALERTS } from '../demo/canonical';
import { setOperatorToken } from '../services/api';
import { AlertDetail } from './AlertDetail';
import { Connect } from './Connect';

const mocks = vi.hoisted(() => ({
  telemetry: { current: null as unknown },
}));

vi.mock('../context/TelemetryContext', () => ({
  useTelemetry: () => mocks.telemetry.current,
}));

const health: EngineHealth = {
  status: 'healthy',
  model_readiness: true,
  models_loaded: { xgboost: true, ueba: true, dann: true },
  uptime_seconds: 3600,
  timestamp: '2026-11-09T03:14:00Z',
};

function makeTelemetry(overrides: Partial<TelemetryState>): TelemetryContextValue {
  const base = createInitialTelemetryState();
  return {
    state: {
      ...base,
      health,
      ...overrides,
    },
    ingestFlows: vi.fn(),
    retryConnection: vi.fn(),
    toggleDemoMode: vi.fn(),
    triggerDevReplay: vi.fn().mockResolvedValue(undefined),
    sendThreatFlows: vi.fn().mockResolvedValue(0),
    refreshCaptureStatus: vi.fn().mockResolvedValue(undefined),
  };
}

describe('Phase 25 live operator action wiring', () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    setOperatorToken(null);
  });

  afterEach(() => {
    cleanup();
    setOperatorToken(null);
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it('calls live collector endpoints with X-Operator-Token on Connect when connected', async () => {
    setOperatorToken('secret-token-123');
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      const headers = (init?.headers ?? {}) as Record<string, string>;
      expect(headers['X-Operator-Token']).toBe('secret-token-123');

      if (url.endsWith('/actions/collector')) {
        const body = JSON.parse(String(init?.body ?? '{}'));
        expect(body.destination_url).toBe('https://siem.example.internal/ingest');
        expect(body).not.toHaveProperty('collector_url');
        return new Response(
          JSON.stringify({
            configured: true,
            destination_url: 'https://siem.example.internal/ingest',
            format: 'json',
            secret_preview: '****1234',
            secret_rotated_at: null,
            updated_by: 'ops-1',
            blocked_count: 0,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      if (url.endsWith('/actions/collector/test')) {
        return new Response(
          JSON.stringify({
            ok: true,
            status: 'reachable',
            destination_url: 'https://siem.example.internal/ingest',
            format: 'json',
            status_code: 200,
            detail: 'Collector responded with HTTP 200.',
            operator_id: 'ops-1',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      if (url.endsWith('/actions/collector/rotate-secret')) {
        return new Response(
          JSON.stringify({
            status: 'rotated',
            secret_preview: '****9999',
            rotated_at: '2026-12-10T15:00:00Z',
            operator_id: 'ops-1',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      return new Response('{}', { status: 404 });
    });
    globalThis.fetch = fetchMock as typeof fetch;

    mocks.telemetry.current = makeTelemetry({
      connection: 'connected',
      isDemoMode: false,
      alerts: CANONICAL_ALERTS,
    });

    render(<Connect />);

    fireEvent.click(screen.getByRole('button', { name: 'Configure' }));
    fireEvent.change(screen.getByLabelText('Collector URL'), {
      target: { value: 'https://siem.example.internal/ingest' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save collector' }));

    await waitFor(() => {
      expect(
        screen.getByText('Collector configured (JSON): https://siem.example.internal/ingest.')
      ).toBeTruthy();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Test' }));
    await waitFor(() => {
      expect(
        screen.getByText('Collector test succeeded (200): Collector responded with HTTP 200.')
      ).toBeTruthy();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Reset' }));
    await waitFor(() => {
      expect(screen.getByText('API secret rotated (****9999) by ops-1.')).toBeTruthy();
    });
  });

  it('calls POST /actions/block-source on AlertDetail when connected', async () => {
    setOperatorToken('ops-token-abc');
    const targetAlert = CANONICAL_ALERTS[0];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      const headers = (init?.headers ?? {}) as Record<string, string>;
      expect(url).toMatch(/\/actions\/block-source$/);
      expect(headers['X-Operator-Token']).toBe('ops-token-abc');
      const body = JSON.parse(String(init?.body ?? '{}'));
      expect(body.src_ip).toBe(targetAlert.src_ip);
      expect(body).not.toHaveProperty('source_ip');
      expect(body.alert_id).toBe(targetAlert.alert_id);

      return new Response(
        JSON.stringify({
          status: 'blocked',
          src_ip: targetAlert.src_ip,
          alert_id: targetAlert.alert_id,
          blocked_at: '2026-12-10T15:00:00Z',
          operator_id: 'ops-1',
          reason: body.reason,
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    });
    globalThis.fetch = fetchMock as typeof fetch;

    mocks.telemetry.current = makeTelemetry({
      connection: 'connected',
      isDemoMode: false,
      alerts: CANONICAL_ALERTS,
    });

    render(<AlertDetail alertId={targetAlert.alert_id} navigate={vi.fn()} />);

    fireEvent.click(screen.getByRole('button', { name: 'Block source' }));

    await waitFor(() => {
      expect(
        screen.getByText(
          `Block recorded for ${targetAlert.src_ip} at 2026-12-10T15:00:00Z by ops-1.`
        )
      ).toBeTruthy();
    });
  });

  it('keeps actions disabled with disconnected reason when not connected and not in demo mode', () => {
    mocks.telemetry.current = makeTelemetry({
      connection: 'loading',
      isDemoMode: false,
      alerts: CANONICAL_ALERTS,
    });

    render(<Connect />);
    expect(screen.getAllByText('Not connected to your network yet').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole('button', { name: 'Configure' }).hasAttribute('disabled')).toBe(true);
    expect(screen.getByRole('button', { name: 'Test' }).hasAttribute('disabled')).toBe(true);
    expect(screen.getByRole('button', { name: 'Reset' }).hasAttribute('disabled')).toBe(true);
  });
});
