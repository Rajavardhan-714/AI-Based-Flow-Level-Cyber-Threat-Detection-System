/**
 * Health Polling & Connection Lifecycle Authority (Task 13-03-03)
 *
 * Implements the 5s health polling state machine with:
 *   - 2.5s AbortController timeout combined with poll cycle
 *   - Immediate transition from 'loading' to 'disconnected' on first failure
 *   - 3 consecutive failures to transition from 'connected' to 'disconnected'
 *   - Recovery to 'connected' on first successful poll
 *   - Manual retryConnection() that aborts in-flight requests and reloads thresholds
 *     when disconnectedReason is 'thresholds_unavailable'
 *   - Clean teardown on unmount (zero leaks, zero post-destroy callbacks)
 */

import type {
  ConnectionState,
  DisconnectedReason,
  EngineHealth,
} from '../types';
import { fetchHealth } from './api';
import { computeClockOffsetMs } from './formatters';
import { loadThresholds } from './thresholds';

export interface HealthPollerState {
  connection: ConnectionState;
  disconnectedReason: DisconnectedReason | null;
  health: EngineHealth | null;
  clockOffsetMs: number;
}

export interface HealthPollerOptions {
  pollIntervalMs?: number;
  fetchHealthFn?: (signal?: AbortSignal) => Promise<EngineHealth>;
  loadThresholdsFn?: () => Promise<unknown>;
  onStateChange?: (state: HealthPollerState) => void;
  initialDisconnectedReason?: DisconnectedReason | null;
}

export class HealthPoller {
  private connection: ConnectionState = 'loading';
  private disconnectedReason: DisconnectedReason | null = null;
  private health: EngineHealth | null = null;
  private clockOffsetMs = 0;

  private isInitialPoll = true;
  private consecutiveFailures = 0;
  private isDestroyed = false;

  private pollIntervalMs: number;
  private fetchHealthFn: (signal?: AbortSignal) => Promise<EngineHealth>;
  private loadThresholdsFn: () => Promise<unknown>;
  private onStateChange?: (state: HealthPollerState) => void;

  private intervalId: ReturnType<typeof setInterval> | null = null;
  private activeAbortController: AbortController | null = null;

  constructor(options: HealthPollerOptions = {}) {
    this.pollIntervalMs = options.pollIntervalMs ?? 5000;
    this.fetchHealthFn = options.fetchHealthFn ?? fetchHealth;
    this.loadThresholdsFn = options.loadThresholdsFn ?? loadThresholds;
    this.onStateChange = options.onStateChange;
    this.disconnectedReason = options.initialDisconnectedReason ?? null;
  }

  public getState(): HealthPollerState {
    return {
      connection: this.connection,
      disconnectedReason: this.disconnectedReason,
      health: this.health,
      clockOffsetMs: this.clockOffsetMs,
    };
  }

  public start(): void {
    if (this.isDestroyed || this.intervalId !== null) {
      return;
    }
    // Run first poll immediately
    void this.poll();

    // Schedule periodic polling
    this.intervalId = setInterval(() => {
      void this.poll();
    }, this.pollIntervalMs);
  }

  public async poll(): Promise<void> {
    if (this.isDestroyed) {
      return;
    }

    // Abort any prior in-flight poll if still hanging
    if (this.activeAbortController) {
      this.activeAbortController.abort();
    }
    const controller = new AbortController();
    this.activeAbortController = controller;

    const startMs = Date.now();
    try {
      const health = await this.fetchHealthFn(controller.signal);
      if (this.isDestroyed) return;

      const roundTripMs = Date.now() - startMs;
      this.health = health;
      this.clockOffsetMs = computeClockOffsetMs(health.timestamp, roundTripMs, Date.now());
      this.consecutiveFailures = 0;
      this.isInitialPoll = false;

      if (health.status === 'degraded' || !health.model_readiness) {
        this.connection = 'disconnected';
        this.disconnectedReason = 'degraded';
      } else {
        // Recovery rule: first success returns directly to connected
        this.connection = 'connected';
        this.disconnectedReason = null;
      }

      this.notify();
    } catch (err) {
      if (this.isDestroyed || controller.signal.aborted) return;

      this.consecutiveFailures += 1;

      if (this.isInitialPoll) {
        // First poll failure moves directly from loading to disconnected (no 15s wait)
        this.connection = 'disconnected';
        this.disconnectedReason = 'unreachable';
        this.isInitialPoll = false;
        this.notify();
      } else if (this.connection === 'connected') {
        // 3 consecutive misses transition connected -> disconnected
        if (this.consecutiveFailures >= 3) {
          this.connection = 'disconnected';
          this.disconnectedReason = 'unreachable';
          this.notify();
        }
      }
    } finally {
      if (this.activeAbortController === controller) {
        this.activeAbortController = null;
      }
    }
  }

  public async retryConnection(): Promise<void> {
    if (this.isDestroyed) {
      return;
    }

    // Abort in-flight poll first
    if (this.activeAbortController) {
      this.activeAbortController.abort();
      this.activeAbortController = null;
    }

    // If thresholds failed to load, reload thresholds before polling /health
    if (this.disconnectedReason === 'thresholds_unavailable') {
      try {
        await this.loadThresholdsFn();
      } catch {
        // Thresholds still unavailable; remains disconnected
        this.connection = 'disconnected';
        this.disconnectedReason = 'thresholds_unavailable';
        this.notify();
        return;
      }
    }

    // Reset failure counter and trigger immediate poll
    this.consecutiveFailures = 0;
    await this.poll();
  }

  public destroy(): void {
    this.isDestroyed = true;
    if (this.intervalId !== null) {
      clearInterval(this.intervalId);
      this.intervalId = null;
    }
    if (this.activeAbortController !== null) {
      this.activeAbortController.abort();
      this.activeAbortController = null;
    }
  }

  private notify(): void {
    if (!this.isDestroyed && this.onStateChange) {
      this.onStateChange(this.getState());
    }
  }
}

