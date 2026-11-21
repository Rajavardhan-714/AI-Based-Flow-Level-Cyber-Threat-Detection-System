import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { HealthPoller } from './healthPoller';
import type { EngineHealth } from '../types';

describe('HealthPoller Service', () => {
  const healthyEngine: EngineHealth = {
    status: 'healthy',
    model_readiness: true,
    models_loaded: { xgb: true, ueba: true },
    uptime_seconds: 100,
    timestamp: '2026-11-16T08:00:00Z',
  };

  const degradedEngine: EngineHealth = {
    status: 'degraded',
    model_readiness: false,
    models_loaded: { xgb: true, ueba: false },
    uptime_seconds: 50,
    timestamp: '2026-11-16T08:00:00Z',
  };

  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it('rule: first-poll failure = disconnected at once', async () => {
    const fetchHealthFn = vi.fn().mockRejectedValue(new Error('Network offline'));
    const stateChanges: any[] = [];

    const poller = new HealthPoller({
      fetchHealthFn,
      onStateChange: (state) => stateChanges.push(state),
    });

    poller.start();
    // Allow initial poll promise to resolve
    await vi.advanceTimersByTimeAsync(0);

    const state = poller.getState();
    // Must immediately be disconnected with unreachable (no 15s wait)
    expect(state.connection).toBe('disconnected');
    expect(state.disconnectedReason).toBe('unreachable');
    expect(stateChanges.length).toBe(1);
    expect(stateChanges[0].connection).toBe('disconnected');

    poller.destroy();
  });

  it('rule: 3 consecutive misses transition connected to disconnected', async () => {
    let callCount = 0;
    const fetchHealthFn = vi.fn().mockImplementation(async () => {
      callCount++;
      if (callCount === 1) {
        return healthyEngine;
      }
      throw new Error('Connection dropped');
    });

    const poller = new HealthPoller({
      pollIntervalMs: 5000,
      fetchHealthFn,
    });

    poller.start();
    await vi.advanceTimersByTimeAsync(0); // Poll 1 (success)
    expect(poller.getState().connection).toBe('connected');

    // Poll 2 (miss 1): still connected
    await vi.advanceTimersByTimeAsync(5000);
    expect(poller.getState().connection).toBe('connected');

    // Poll 3 (miss 2): still connected
    await vi.advanceTimersByTimeAsync(5000);
    expect(poller.getState().connection).toBe('connected');

    // Poll 4 (miss 3): transitions to disconnected!
    await vi.advanceTimersByTimeAsync(5000);
    expect(poller.getState().connection).toBe('disconnected');
    expect(poller.getState().disconnectedReason).toBe('unreachable');

    poller.destroy();
  });

  it('rule: recovery on first success', async () => {
    let callCount = 0;
    const fetchHealthFn = vi.fn().mockImplementation(async () => {
      callCount++;
      if (callCount === 1) {
        throw new Error('Initial network error');
      }
      return healthyEngine;
    });

    const poller = new HealthPoller({
      pollIntervalMs: 5000,
      fetchHealthFn,
    });

    poller.start();
    await vi.advanceTimersByTimeAsync(0);
    expect(poller.getState().connection).toBe('disconnected');

    // Next scheduled poll succeeds: immediate recovery to connected
    await vi.advanceTimersByTimeAsync(5000);
    expect(poller.getState().connection).toBe('connected');
    expect(poller.getState().disconnectedReason).toBeNull();
    expect(poller.getState().health?.status).toBe('healthy');

    poller.destroy();
  });

  it('rule: retry aborts the in-flight poll', async () => {
    let callCount = 0;
    let firstSignal: AbortSignal | undefined;
    const fetchHealthFn = vi.fn().mockImplementation((signal?: AbortSignal) => {
      callCount++;
      if (callCount === 1) {
        firstSignal = signal;
        // Hang first poll indefinitely until aborted
        return new Promise((_, reject) => {
          signal?.addEventListener('abort', () => reject(new Error('Aborted by retry')));
        });
      }
      // Second poll (initiated by retryConnection) resolves
      return Promise.resolve(healthyEngine);
    });

    const poller = new HealthPoller({
      fetchHealthFn,
    });

    poller.start();
    // Allow start() to dispatch the first in-flight poll
    await vi.advanceTimersByTimeAsync(10);
    expect(firstSignal).toBeDefined();
    expect(firstSignal?.aborted).toBe(false);

    // Call manual retry: must abort previous in-flight request
    const retryPromise = poller.retryConnection();
    expect(firstSignal?.aborted).toBe(true);

    await retryPromise;
    expect(poller.getState().connection).toBe('connected');

    poller.destroy();
  });

  it('rule: aborted in-flight poll via retryConnection is not counted as a failure', async () => {
    let callCount = 0;
    const stateTransitions: string[] = [];
    const fetchHealthFn = vi.fn().mockImplementation((signal?: AbortSignal) => {
      callCount++;
      if (callCount === 1) {
        return Promise.resolve(healthyEngine);
      }
      if (callCount === 2 || callCount === 3) {
        // 2 failures while connected
        return Promise.reject(new Error('Intermittent error'));
      }
      if (callCount === 4) {
        // Hang poll 4 until aborted by retry
        return new Promise((_, reject) => {
          signal?.addEventListener('abort', () => reject(new Error('Aborted by retry')));
        });
      }
      // Retry poll (call 5) resolves
      return Promise.resolve(healthyEngine);
    });

    const poller = new HealthPoller({
      pollIntervalMs: 5000,
      fetchHealthFn,
      onStateChange: (s) => stateTransitions.push(`${s.connection}:${s.disconnectedReason}`),
    });

    poller.start();
    await vi.advanceTimersByTimeAsync(0);
    expect(poller.getState().connection).toBe('connected');

    // Poll 2 fails (failure 1)
    await vi.advanceTimersByTimeAsync(5000);
    // Poll 3 fails (failure 2)
    await vi.advanceTimersByTimeAsync(5000);
    expect(poller.getState().connection).toBe('connected');

    // Poll 4 starts at 15000ms and hangs
    await vi.advanceTimersByTimeAsync(5000);

    // Call retryConnection while poll 4 is hanging
    const retryPromise = poller.retryConnection();
    await retryPromise;

    // During the abort of poll 4, it must NOT have transitioned to disconnected:unreachable
    expect(stateTransitions).not.toContain('disconnected:unreachable');
    expect(poller.getState().connection).toBe('connected');

    poller.destroy();
  });

  it('rule: aborted in-flight poll via retryConnection is not counted as a failure and does not trigger disconnected transition', async () => {
    let callCount = 0;
    const stateTransitions: string[] = [];
    const fetchHealthFn = vi.fn().mockImplementation((signal?: AbortSignal) => {
      callCount++;
      if (callCount === 1) {
        // Initial poll hangs until aborted by retry
        return new Promise((_, reject) => {
          signal?.addEventListener('abort', () => reject(new Error('Aborted by retry')));
        });
      }
      return new Promise(() => {}); // retry hangs for now
    });

    const poller = new HealthPoller({
      fetchHealthFn,
      onStateChange: (s) => stateTransitions.push(`${s.connection}:${s.disconnectedReason}`),
    });

    poller.start();
    await vi.advanceTimersByTimeAsync(10);
    expect(poller.getState().connection).toBe('loading');

    // Call retry while initial poll is hanging
    void poller.retryConnection();
    await vi.advanceTimersByTimeAsync(0);

    // An aborted poll must NOT count as failure or transition to disconnected:unreachable
    expect(stateTransitions).not.toContain('disconnected:unreachable');

    poller.destroy();
  });

  it('rule: retry reloads thresholds when they failed', async () => {
    const loadThresholdsFn = vi.fn().mockResolvedValue({ decision_threshold: 0.45 });
    const fetchHealthFn = vi.fn().mockResolvedValue(healthyEngine);

    const poller = new HealthPoller({
      fetchHealthFn,
      loadThresholdsFn,
      initialDisconnectedReason: 'thresholds_unavailable',
    });

    // Before retry, reason is thresholds_unavailable
    expect(poller.getState().disconnectedReason).toBe('thresholds_unavailable');

    // Trigger retryConnection
    await poller.retryConnection();

    // Verify thresholds were reloaded BEFORE or during the retry sequence
    expect(loadThresholdsFn).toHaveBeenCalledTimes(1);
    expect(fetchHealthFn).toHaveBeenCalled();
    expect(poller.getState().connection).toBe('connected');

    poller.destroy();
  });

  it('rule: no polls after unmount', async () => {
    const fetchHealthFn = vi.fn().mockResolvedValue(healthyEngine);

    const poller = new HealthPoller({
      pollIntervalMs: 5000,
      fetchHealthFn,
    });

    poller.start();
    await vi.advanceTimersByTimeAsync(0);
    expect(fetchHealthFn).toHaveBeenCalledTimes(1);

    // Destroy poller (simulating component unmount)
    poller.destroy();

    // Advance by several poll cycles
    await vi.advanceTimersByTimeAsync(20000);

    // Must never poll again
    expect(fetchHealthFn).toHaveBeenCalledTimes(1);
  });

  it('rule: degraded health probe moves to disconnected with reason degraded', async () => {
    const fetchHealthFn = vi.fn().mockResolvedValue(degradedEngine);

    const poller = new HealthPoller({
      fetchHealthFn,
    });

    poller.start();
    await vi.advanceTimersByTimeAsync(0);

    expect(poller.getState().connection).toBe('disconnected');
    expect(poller.getState().disconnectedReason).toBe('degraded');

    poller.destroy();
  });

  it('rule: idle traffic is never a failure (/health returns healthy with no flows ingested for 10 minutes)', async () => {
    const fetchHealthFn = vi.fn().mockResolvedValue(healthyEngine);

    const poller = new HealthPoller({
      pollIntervalMs: 5000,
      fetchHealthFn,
    });

    poller.start();
    // Initial poll
    await vi.advanceTimersByTimeAsync(0);
    expect(poller.getState().connection).toBe('connected');
    expect(poller.getState().disconnectedReason).toBeNull();

    // Advance 10 minutes (600,000 ms = 120 polling cycles at 5s intervals)
    // No flows are ingested; health checks continuously succeed
    for (let i = 0; i < 120; i++) {
      await vi.advanceTimersByTimeAsync(5000);
      expect(poller.getState().connection).toBe('connected');
      expect(poller.getState().disconnectedReason).toBeNull();
    }

    expect(fetchHealthFn).toHaveBeenCalledTimes(121);
    expect(poller.getState().connection).toBe('connected');
    expect(poller.getState().disconnectedReason).toBeNull();

    poller.destroy();
  });
});
