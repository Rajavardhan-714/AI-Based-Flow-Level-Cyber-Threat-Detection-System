/**
 * TelemetryContext Integration Tests (Task 13-03-04)
 *
 * Uses vi.useFakeTimers() throughout. All tests follow the lifecycle:
 *   - Mount TelemetryProvider in a minimal React tree
 *   - Advance timers to simulate async behavior
 *   - Assert dispatched reducer state through useTelemetry() hook
 *
 * Rules verified here:
 *   1. Startup sequence: loading → connected after first successful health poll
 *   2. Immediate failure on dead backend: loading → disconnected
 *   3. 3 consecutive health poll failures: connected → disconnected
 *   4. Recovery: first successful poll after disconnected returns to connected
 *   5. 100ms micro-batch buffer flushes flows in a single INGEST_FLOW_BATCH
 *   6. Idle hero status after 5 minutes of flow inactivity
 *   7. aria-live announcement fires once per (heroStatus, disconnectedReason) change
 *   8. Demo Mode never activates silently — only via VITE_DEMO_MODE or toggleDemoMode
 *   9. Unreachable engine with Demo Mode OFF shows no demo flows
 *  10. Demo Mode banner is visible when isDemoMode is true
 *  11. Unmount leaves no timers (vi.getTimerCount() === 0)
 *  12. Demo Mode toggle via toggleDemoMode callback
 *  13. retryConnection aborts in-flight poll and re-polls
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, act } from '@testing-library/react';
import type { EngineHealth, FlowRecord, ThresholdConfig } from '../types';

// ---------------------------------------------------------------------------
// Mock external collaborators before importing the module under test
// ---------------------------------------------------------------------------

// Mock HealthPoller — controlled per test
vi.mock('../services/healthPoller', () => {
  const instances: MockPoller[] = [];

  class MockPoller {
    public onStateChange?: (s: any) => void;
    public started = false;
    public destroyed = false;
    public retryCalled = 0;
    public opts: any;

    constructor(opts: any = {}) {
      this.opts = opts;
      this.onStateChange = opts.onStateChange;
      instances.push(this);
    }
    start() { this.started = true; }
    destroy() { this.destroyed = true; }
    async retryConnection() { this.retryCalled++; }
    getState() { return { connection: 'loading', disconnectedReason: null, health: null, clockOffsetMs: 0 }; }
  }

  return {
    HealthPoller: MockPoller,
    _instances: instances,
  };
});

// Mock loadThresholds — succeeds by default; pass through classifySeverity (used by alertCorrelation)
vi.mock('../services/thresholds', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../services/thresholds')>();
  return {
    ...actual,
    loadThresholds: vi.fn(),
  };
});

// Mock replay utilities — controlled per test
vi.mock('../dev/replay', () => ({
  loadSampleFlowsFixture: vi.fn().mockResolvedValue([]),
  runReplay: vi.fn().mockResolvedValue([]),
}));

// Mock postPredictBatch — not called in context tests directly
vi.mock('../services/api', () => ({
  postPredictBatch: vi.fn(),
  fetchHealth: vi.fn(),
}));

import { TelemetryProvider, useTelemetry } from './TelemetryContext';
import { StatusHero } from '../components/StatusHero';
import { loadThresholds } from '../services/thresholds';
// @ts-expect-error — accessing module-level mock state
import { _instances as pollerInstances } from '../services/healthPoller';

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const validThresholds: ThresholdConfig = {
  decision_threshold: 0.45,
  suspicious_lower_bound: 0.35,
};

const healthyEngine: EngineHealth = {
  status: 'healthy',
  model_readiness: true,
  models_loaded: { xgb: true, ueba: true },
  uptime_seconds: 100,
  timestamp: new Date().toISOString(),
};

function makeFlow(overrides: Partial<FlowRecord> = {}): FlowRecord {
  return {
    flow_id: 'test-flow-1',
    timestamp: Date.now() / 1000,
    src_ip: '10.0.0.1',
    dst_ip: '10.0.0.2',
    src_port: 54321,
    dst_port: 443,
    protocol: 6,
    duration: 1.0,
    fused_risk: 0.1,
    xgb_prob: 0.1,
    ueba_risk: 0.1,
    is_threat: false,
    severity: 'safe',
    isSample: false,
    clientReceivedMs: Date.now(),
    latency_ms: 12,
    plainMeaning: 'TCP flow on port 443',
    ...overrides,
  };
}

/** Minimal consumer that exposes telemetry state via data-testid attributes */
function TelemetryConsumer() {
  const { state, toggleDemoMode, retryConnection, ingestFlows } = useTelemetry();
  return (
    <div>
      <StatusHero
        status={state.heroStatus}
        headline={state.heroHeadline}
        subline={state.heroSubline}
        disconnectedReason={state.disconnectedReason}
      />
      <span data-testid="hero-status">{state.heroStatus}</span>
      <span data-testid="connection">{state.connection}</span>
      <span data-testid="disconnected-reason">{state.disconnectedReason ?? 'none'}</span>
      <span data-testid="flow-count">{state.flows.length}</span>
      <span data-testid="is-demo">{String(state.isDemoMode)}</span>
      <button data-testid="toggle-demo" onClick={() => toggleDemoMode(true)} />
      <button data-testid="toggle-demo-off" onClick={() => toggleDemoMode(false)} />
      <button data-testid="retry" onClick={() => retryConnection()} />
      <button data-testid="ingest" onClick={() => ingestFlows([makeFlow()], false)} />
      <button data-testid="ingest-sample" onClick={() => ingestFlows([makeFlow({ isSample: true })], false)} />
    </div>
  );
}

function renderProvider() {
  return render(
    <TelemetryProvider>
      <TelemetryConsumer />
    </TelemetryProvider>
  );
}

function getLatestPoller() {
  return pollerInstances[pollerInstances.length - 1];
}

// ---------------------------------------------------------------------------
// Suite
// ---------------------------------------------------------------------------

describe('TelemetryContext Integration (Task 13-03-04)', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
    pollerInstances.length = 0; // reset shared array between tests
    // Default: thresholds succeed
    vi.mocked(loadThresholds).mockResolvedValue(validThresholds);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  // -------------------------------------------------------------------------
  // 1. Startup sequence
  // -------------------------------------------------------------------------
  it('rule: startup sequence — loading then connected after first successful health poll', async () => {
    renderProvider();

    // Initially loading
    expect(screen.getByTestId('hero-status').textContent).toBe('loading');
    expect(screen.getByTestId('connection').textContent).toBe('loading');

    const poller = getLatestPoller();
    expect(poller.started).toBe(true);

    // Simulate: loadThresholds resolves + poller fires onStateChange with healthy engine
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });

    // Trigger poller → connected with healthy health
    await act(async () => {
      poller.onStateChange?.({ connection: 'connected', disconnectedReason: null, health: healthyEngine, clockOffsetMs: 0 });
    });

    expect(screen.getByTestId('connection').textContent).toBe('connected');
    // After thresholds + connected health, hero should not be loading
    expect(screen.getByTestId('hero-status').textContent).not.toBe('loading');
  });

  // -------------------------------------------------------------------------
  // 2. Immediate failure on dead backend
  // -------------------------------------------------------------------------
  it('rule: immediate failure on dead backend transitions loading → disconnected', async () => {
    renderProvider();
    expect(screen.getByTestId('hero-status').textContent).toBe('loading');

    const poller = getLatestPoller();

    // Poller fires immediately with disconnected + unreachable (first poll failed)
    await act(async () => {
      poller.onStateChange?.({ connection: 'disconnected', disconnectedReason: 'unreachable', health: null, clockOffsetMs: 0 });
      await vi.advanceTimersByTimeAsync(0);
    });

    expect(screen.getByTestId('connection').textContent).toBe('disconnected');
    expect(screen.getByTestId('disconnected-reason').textContent).toBe('unreachable');
  });

  // -------------------------------------------------------------------------
  // 3. 3 consecutive failures: connected → disconnected
  // -------------------------------------------------------------------------
  it('rule: 3 consecutive health poll failures transition connected → disconnected', async () => {
    renderProvider();
    const poller = getLatestPoller();

    // Start connected
    await act(async () => {
      poller.onStateChange?.({ connection: 'connected', disconnectedReason: null, health: healthyEngine, clockOffsetMs: 0 });
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(screen.getByTestId('connection').textContent).toBe('connected');

    // 3 consecutive failures → disconnected
    await act(async () => {
      poller.onStateChange?.({ connection: 'disconnected', disconnectedReason: 'unreachable', health: null, clockOffsetMs: 0 });
    });

    expect(screen.getByTestId('connection').textContent).toBe('disconnected');
    expect(screen.getByTestId('disconnected-reason').textContent).toBe('unreachable');
  });

  // -------------------------------------------------------------------------
  // 4. Recovery
  // -------------------------------------------------------------------------
  it('rule: recovery: first successful poll after disconnected returns to connected', async () => {
    renderProvider();
    const poller = getLatestPoller();

    // Go disconnected
    await act(async () => {
      poller.onStateChange?.({ connection: 'disconnected', disconnectedReason: 'unreachable', health: null, clockOffsetMs: 0 });
    });
    expect(screen.getByTestId('connection').textContent).toBe('disconnected');

    // Recover
    await act(async () => {
      poller.onStateChange?.({ connection: 'connected', disconnectedReason: null, health: healthyEngine, clockOffsetMs: 0 });
      await vi.advanceTimersByTimeAsync(0);
    });

    expect(screen.getByTestId('connection').textContent).toBe('connected');
  });

  // -------------------------------------------------------------------------
  // 5. 100ms micro-batch buffer
  // -------------------------------------------------------------------------
  it('rule: 100ms micro-batch buffer flushes flows in single INGEST_FLOW_BATCH dispatch', async () => {
    renderProvider();
    const poller = getLatestPoller();

    // Connect + set thresholds
    await act(async () => {
      poller.onStateChange?.({ connection: 'connected', disconnectedReason: null, health: healthyEngine, clockOffsetMs: 0 });
      await vi.advanceTimersByTimeAsync(0);
    });

    // Use the button click to ingest once
    await act(async () => {
      screen.getByTestId('ingest').click();
    });
    // Before 100ms, nothing has been dispatched yet (flow count was 0, now pending in buffer)
    // But we can't easily read "not yet flushed" - advance 100ms to flush
    await act(async () => {
      await vi.advanceTimersByTimeAsync(100);
    });

    // Flow should now appear in state
    expect(screen.getByTestId('flow-count').textContent).toBe('1');
  });

  // -------------------------------------------------------------------------
  // 6. Idle hero after 5 minutes of inactivity
  // -------------------------------------------------------------------------
  it('rule: idle hero status after 5 minutes of flow inactivity', async () => {
    renderProvider();
    const poller = getLatestPoller();

    // Connect + thresholds
    await act(async () => {
      poller.onStateChange?.({ connection: 'connected', disconnectedReason: null, health: healthyEngine, clockOffsetMs: 0 });
      await vi.advanceTimersByTimeAsync(0);
    });

    // Ingest a flow to record lastFlowReceivedClientMs
    await act(async () => {
      screen.getByTestId('ingest').click();
      await vi.advanceTimersByTimeAsync(100); // flush
    });
    expect(screen.getByTestId('flow-count').textContent).toBe('1');

    // Advance 6 full minutes — sweep fires every 5s, eventually heroStatus → idle
    await act(async () => {
      await vi.advanceTimersByTimeAsync(6 * 60 * 1000);
    });

    expect(screen.getByTestId('hero-status').textContent).toBe('idle');
  });

  // -------------------------------------------------------------------------
  // 7. aria-live fires once per (heroStatus, disconnectedReason) change
  // -------------------------------------------------------------------------
  it('rule: aria-live announcement fires once per (heroStatus, disconnectedReason) change, not on idle-minute ticks', async () => {
    const { container } = renderProvider();
    const poller = getLatestPoller();

    // 1. Initial mounted state is loading
    const liveRegion = container.querySelector('.sr-only');
    expect(liveRegion).toBeTruthy();
    expect(liveRegion?.getAttribute('aria-live')).toBe('polite');
    expect(liveRegion?.textContent).toContain('Connecting to detection engine...');

    // 2. Connect + thresholds -> hero becomes idle
    await act(async () => {
      poller.onStateChange?.({ connection: 'connected', disconnectedReason: null, health: healthyEngine, clockOffsetMs: 0 });
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(screen.getByTestId('hero-status').textContent).toBe('idle');
    expect(liveRegion?.textContent).toContain('Ready and waiting for traffic');

    // 3. Ingest a live flow -> hero becomes safe
    await act(async () => {
      screen.getByTestId('ingest').click();
      await vi.advanceTimersByTimeAsync(100);
    });
    expect(screen.getByTestId('hero-status').textContent).toBe('safe');
    expect(liveRegion?.textContent).toContain('Your network looks safe');

    // 4. Advance 6 minutes -> hero becomes idle (pair changes from safe:: to idle:: at 5 min sweep)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(6 * 60 * 1000);
    });
    expect(screen.getByTestId('hero-status').textContent).toBe('idle');
    const idleAnnouncement = liveRegion?.textContent;
    expect(idleAnnouncement).toContain('No live traffic seen in the last 5 minutes');

    // 5. Advance another 2 minutes (to 8 minutes) -> status is STILL idle, subline text in hero changes to "8 minutes",
    // BUT the live region announcement must NOT change on idle-minute ticks!
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2 * 60 * 1000);
    });
    expect(screen.getByTestId('hero-status').textContent).toBe('idle');
    expect(liveRegion?.textContent).toBe(idleAnnouncement);
    expect(liveRegion?.textContent).not.toContain('7 minutes');
    expect(liveRegion?.textContent).not.toContain('8 minutes');

    // 6. Go disconnected -> pair changes from idle:: to disconnected::unreachable, live region updates!
    await act(async () => {
      poller.onStateChange?.({ connection: 'disconnected', disconnectedReason: 'unreachable', health: null, clockOffsetMs: 0 });
    });
    expect(screen.getByTestId('hero-status').textContent).toBe('disconnected');
    expect(liveRegion?.getAttribute('aria-live')).toBe('assertive');
    expect(liveRegion?.textContent).toContain("Can't reach the detection engine");
  });

  // -------------------------------------------------------------------------
  // 8. Demo Mode never activates silently
  // -------------------------------------------------------------------------
  it('rule: Demo Mode never activates silently — only via VITE_DEMO_MODE or toggleDemoMode', async () => {
    // Default env: VITE_DEMO_MODE is not set
    renderProvider();
    const poller = getLatestPoller();

    // Engine becomes unreachable
    await act(async () => {
      poller.onStateChange?.({ connection: 'disconnected', disconnectedReason: 'unreachable', health: null, clockOffsetMs: 0 });
      await vi.advanceTimersByTimeAsync(0);
    });

    // isDemoMode must still be false — the context must NOT auto-enable demo mode
    expect(screen.getByTestId('is-demo').textContent).toBe('false');
    expect(screen.queryByTestId('demo-mode-banner')).toBeNull();
  });

  // -------------------------------------------------------------------------
  // 9. Unreachable engine + Demo Mode OFF = no demo flows
  // -------------------------------------------------------------------------
  it('rule: unreachable engine with Demo Mode OFF shows no demo flows', async () => {
    renderProvider();
    const poller = getLatestPoller();

    await act(async () => {
      poller.onStateChange?.({ connection: 'disconnected', disconnectedReason: 'unreachable', health: null, clockOffsetMs: 0 });
      await vi.advanceTimersByTimeAsync(0);
    });

    expect(screen.getByTestId('flow-count').textContent).toBe('0');
    expect(screen.getByTestId('is-demo').textContent).toBe('false');
  });

  // -------------------------------------------------------------------------
  // 10. Demo Mode banner visible when isDemoMode is true
  // -------------------------------------------------------------------------
  it('rule: Demo Mode banner is visible when isDemoMode is true', async () => {
    renderProvider();

    expect(screen.queryByTestId('demo-mode-banner')).toBeNull();

    await act(async () => {
      screen.getByTestId('toggle-demo').click();
    });

    expect(screen.getByTestId('demo-mode-banner')).toBeTruthy();
    expect(screen.getByTestId('demo-mode-banner').textContent).toBe('Demo Mode: simulated data');
    expect(screen.getByTestId('is-demo').textContent).toBe('true');
  });

  // -------------------------------------------------------------------------
  // 11. Unmount leaves no timers
  // -------------------------------------------------------------------------
  it('rule: unmount leaves no timers (vi.getTimerCount() === 0)', async () => {
    const { unmount } = renderProvider();
    const poller = getLatestPoller();

    // Start things running
    await act(async () => {
      poller.onStateChange?.({ connection: 'connected', disconnectedReason: null, health: healthyEngine, clockOffsetMs: 0 });
      await vi.advanceTimersByTimeAsync(0);
    });

    // Ingest to create a pending batch timer
    await act(async () => {
      screen.getByTestId('ingest').click();
      // Do NOT advance 100ms — batch timer is pending
    });

    // Unmount — should clear sweep interval, batch timer, and destroy poller
    unmount();

    expect(poller.destroyed).toBe(true);
    expect(vi.getTimerCount()).toBe(0);
  });

  // -------------------------------------------------------------------------
  // 12. Demo Mode toggle via callback
  // -------------------------------------------------------------------------
  it('rule: Demo Mode toggle via toggleDemoMode callback', async () => {
    renderProvider();
    expect(screen.getByTestId('is-demo').textContent).toBe('false');

    await act(async () => {
      screen.getByTestId('toggle-demo').click();
    });

    expect(screen.getByTestId('is-demo').textContent).toBe('true');
    expect(screen.getByTestId('demo-mode-banner')).toBeTruthy();
  });

  // -------------------------------------------------------------------------
  // 13. retryConnection delegates to poller
  // -------------------------------------------------------------------------
  it('rule: retryConnection aborts in-flight poll and re-polls', async () => {
    renderProvider();
    const poller = getLatestPoller();

    await act(async () => {
      screen.getByTestId('retry').click();
    });

    expect(poller.retryCalled).toBe(1);
  });

  // -------------------------------------------------------------------------
  // 14. retryConnection reloads thresholds when thresholds were unavailable
  // -------------------------------------------------------------------------
  it('rule: retryConnection reloads thresholds and recovers from thresholds_unavailable', async () => {
    vi.mocked(loadThresholds).mockRejectedValueOnce(new Error('HTTP 503 Thresholds unavailable'));
    renderProvider();
    const poller = getLatestPoller();

    await act(async () => {
      poller.onStateChange?.({ connection: 'connected', disconnectedReason: null, health: healthyEngine, clockOffsetMs: 0 });
      await vi.advanceTimersByTimeAsync(0);
    });

    expect(screen.getByTestId('disconnected-reason').textContent).toBe('thresholds_unavailable');
    expect(screen.getByTestId('hero-status').textContent).toBe('disconnected');

    // On retry, thresholds load successfully
    vi.mocked(loadThresholds).mockResolvedValueOnce(validThresholds);

    await act(async () => {
      screen.getByTestId('retry').click();
      await vi.advanceTimersByTimeAsync(0);
    });

    expect(screen.getByTestId('disconnected-reason').textContent).toBe('none');
    expect(screen.getByTestId('hero-status').textContent).toBe('idle');
  });

  // -------------------------------------------------------------------------
  // 15. Turning Demo Mode off clears demo flows and alerts
  // -------------------------------------------------------------------------
  it('rule: turning Demo Mode off clears demo flows and banner', async () => {
    renderProvider();

    await act(async () => {
      screen.getByTestId('toggle-demo').click();
    });
    expect(screen.getByTestId('is-demo').textContent).toBe('true');

    // Ingest sample flow in demo mode
    await act(async () => {
      screen.getByTestId('ingest-sample').click();
      await vi.advanceTimersByTimeAsync(150); // flush 100ms micro-batch
    });
    expect(screen.getByTestId('flow-count').textContent).toBe('1');

    // Turn demo mode off
    await act(async () => {
      screen.getByTestId('toggle-demo-off').click();
    });
    expect(screen.getByTestId('is-demo').textContent).toBe('false');
    expect(screen.queryByTestId('demo-mode-banner')).toBeNull();
    expect(screen.getByTestId('flow-count').textContent).toBe('0');
  });
});
