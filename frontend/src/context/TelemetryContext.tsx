/**
 * Telemetry Context Provider (Task 13-03-04)
 *
 * Wires together:
 *   - Pure telemetryReducer (zero side-effects, time passed explicitly)
 *   - HealthPoller (5 s health poll, 3-miss disconnect, manual retry)
 *   - loadThresholds (fail-closed; dispatches SET_THRESHOLDS on mount)
 *   - Alert sweeper (5 s setInterval dispatching SWEEP_ALERTS)
 *   - 100 ms micro-batch buffer (accumulates ingestFlows calls, flushes once)
 *   - Dev replay (triggerDevReplay; production no-op)
 *   - Demo Mode (VITE_DEMO_MODE env var or toggleDemoMode callback; NEVER auto-activates)
 *
 * Cleanup on unmount: poller.destroy(), clearInterval(sweep), clearTimeout(batch timer).
 */

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useReducer,
  useRef,
} from 'react';

import type {
  CaptureStatus,
  FlowRecord,
  LabelApplyResult,
  LabelCategory,
  TelemetryContextValue,
} from '../types';
import { fetchCaptureStats, postAlertLabels, postPredictBatch } from '../services/api';
import { HealthPoller } from '../services/healthPoller';
import type { HealthPollerState } from '../services/healthPoller';
import { createStreamClient, type StreamClient } from '../services/streamClient';
import { loadThresholds, ThresholdLoadError } from '../services/thresholds';
import { DEMO_BANNER_TEXT } from '../services/formatters';
import { runReplay, loadSampleFlowsFixture } from '../dev/replay';
import { buildThreatBatch, loadThreatFixtureFlows } from '../dev/threats';
import {
  createInitialTelemetryState,
  telemetryReducer,
} from './telemetryReducer';

// ---------------------------------------------------------------------------
// Context setup
// ---------------------------------------------------------------------------

const TelemetryContext = createContext<TelemetryContextValue | null>(null);

// ---------------------------------------------------------------------------
// Provider
// ---------------------------------------------------------------------------

export const TelemetryProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  // Initial Demo Mode from env var (never auto-activates from connection state)
  const initialDemoMode = import.meta.env.VITE_DEMO_MODE === 'true';

  const [state, dispatch] = useReducer(
    telemetryReducer,
    { isDemoMode: initialDemoMode },
    createInitialTelemetryState
  );

  // Refs for cleanup
  const pollerRef = useRef<HealthPoller | null>(null);
  const sweepIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const batchBufferRef = useRef<FlowRecord[]>([]);
  const batchTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Flush the micro-batch buffer — dispatches INGEST_FLOW_BATCH once
  const flushBatch = useCallback((isWarmup: boolean) => {
    batchTimerRef.current = null;
    const flows = batchBufferRef.current;
    batchBufferRef.current = [];
    if (flows.length === 0) return;
    dispatch({
      type: 'INGEST_FLOW_BATCH',
      payload: { flows, nowMs: Date.now(), isWarmup },
    });
  }, []);

  // Public ingestFlows — adds to micro-batch buffer and schedules a 100ms flush
  const ingestFlows = useCallback(
    (flows: FlowRecord[], isWarmup = false) => {
      batchBufferRef.current.push(...flows);
      if (batchTimerRef.current === null) {
        batchTimerRef.current = setTimeout(() => flushBatch(isWarmup), 100);
      }
    },
    [flushBatch]
  );

  // ---------------------------------------------------------------------------
  // Mount: load thresholds + start health poller + alert sweeper
  // ---------------------------------------------------------------------------
  useEffect(() => {
    let alive = true;

    // 1. Load thresholds (fail-closed)
    loadThresholds()
      .then((thresholds) => {
        if (!alive) return;
        dispatch({
          type: 'SET_THRESHOLDS',
          payload: { thresholds, error: null, nowMs: Date.now() },
        });
      })
      .catch((err: unknown) => {
        if (!alive) return;
        const msg =
          err instanceof ThresholdLoadError
            ? err.message
            : 'Failed to load threshold calibration';
        dispatch({
          type: 'SET_THRESHOLDS',
          payload: { thresholds: null, error: msg, nowMs: Date.now() },
        });
      });

    // 2. Create and start HealthPoller
    const poller = new HealthPoller({
      onStateChange: (pollerState: HealthPollerState) => {
        if (!alive) return;
        const nowMs = Date.now();
        if (pollerState.health !== null) {
          dispatch({
            type: 'SET_HEALTH',
            payload: { health: pollerState.health, nowMs },
          });
        } else {
          dispatch({
            type: 'SET_CONNECTION',
            payload: {
              connection: pollerState.connection,
              reason: pollerState.disconnectedReason ?? undefined,
              nowMs,
            },
          });
        }
      },
    });
    pollerRef.current = poller;
    poller.start();

    // 3. Alert sweeper every 5 s
    sweepIntervalRef.current = setInterval(() => {
      dispatch({ type: 'SWEEP_ALERTS', payload: { nowMs: Date.now() } });
    }, 5000);

    // 4. Optional live WebSocket push client (graceful fallback to polling)
    let streamClient: StreamClient | null = null;
    if (typeof WebSocket !== 'undefined' && import.meta.env.MODE !== 'test') {
      streamClient = createStreamClient({
        onFlows: (flows) => {
          if (alive) ingestFlows(flows, false);
        },
      });
      streamClient.start();
    }

    return () => {
      alive = false;
      poller.destroy();
      pollerRef.current = null;
      if (streamClient) {
        streamClient.stop();
        streamClient = null;
      }

      if (sweepIntervalRef.current !== null) {
        clearInterval(sweepIntervalRef.current);
        sweepIntervalRef.current = null;
      }

      if (batchTimerRef.current !== null) {
        clearTimeout(batchTimerRef.current);
        batchTimerRef.current = null;
      }
    };
  }, []); // runs once on mount

  // ---------------------------------------------------------------------------
  // Callbacks
  // ---------------------------------------------------------------------------

  const retryConnection = useCallback(() => {
    if (pollerRef.current) {
      void pollerRef.current.retryConnection();
    }
    if (state.thresholds === null || state.disconnectedReason === 'thresholds_unavailable') {
      loadThresholds()
        .then((thresholds) => {
          dispatch({
            type: 'SET_THRESHOLDS',
            payload: { thresholds, error: null, nowMs: Date.now() },
          });
        })
        .catch((err: Error) => {
          dispatch({
            type: 'SET_THRESHOLDS',
            payload: { thresholds: null, error: err.message, nowMs: Date.now() },
          });
        });
    }
  }, [state.thresholds, state.disconnectedReason]);

  const toggleDemoMode = useCallback((on: boolean) => {
    dispatch({ type: 'TOGGLE_DEMO_MODE', payload: { isDemoMode: on, nowMs: Date.now() } });
  }, []);

  const triggerDevReplay = useCallback(async () => {
    // Production: no-op
    if (import.meta.env.PROD) return;

    dispatch({ type: 'SET_REPLAY_ACTIVE', payload: { isReplaying: true } });
    try {
      const fixtureFlows = await loadSampleFlowsFixture();
      // State is captured via closure — use the ref/reducer's current thresholds
      // by passing them from state at call time (safe: thresholds are read-only once loaded)
      const records = await runReplay({
        flows: fixtureFlows,
        thresholds: state.thresholds,
        postBatchFn: postPredictBatch,
        nowSeconds: Date.now() / 1000,
      });
      ingestFlows(records, false);
    } finally {
      dispatch({ type: 'SET_REPLAY_ACTIVE', payload: { isReplaying: false } });
    }
  }, [state.thresholds, ingestFlows]);

  /**
   * Dev-only: score `count` clones of the approved threat fixture through
   * POST /predict. Returns the number of flows scored. Production no-op.
   */
  const sendThreatFlows = useCallback(
    async (count: number): Promise<number> => {
      if (import.meta.env.PROD) return 0;

      const threatFlows = await loadThreatFixtureFlows();
      const batch = buildThreatBatch(threatFlows, count);

      dispatch({ type: 'SET_REPLAY_ACTIVE', payload: { isReplaying: true } });
      try {
        const records = await runReplay({
          flows: batch,
          thresholds: state.thresholds,
          postBatchFn: postPredictBatch,
          nowSeconds: Date.now() / 1000,
        });
        ingestFlows(records, false);
        return records.length;
      } finally {
        dispatch({ type: 'SET_REPLAY_ACTIVE', payload: { isReplaying: false } });
      }
    },
    [state.thresholds, ingestFlows]
  );

  const refreshCaptureStatus = useCallback(async (): Promise<CaptureStatus | null> => {
    try {
      const status = await fetchCaptureStats();
      dispatch({ type: 'SET_CAPTURE_STATUS', payload: { status } });
      return status;
    } catch (err: unknown) {
      const detail = err instanceof Error ? err.message : 'Capture status unavailable';
      dispatch({ type: 'SET_CAPTURE_STATUS', payload: { status: null, error: detail } });
      return null;
    }
  }, []);

  const submitAlertVerdict = useCallback(
    async (
      alertId: string,
      flowIds: string[],
      category: LabelCategory,
      operatorNote?: string
    ): Promise<LabelApplyResult> => {
      const label_binary: 0 | 1 = category === 'Benign' ? 0 : 1;
      const result = await postAlertLabels({
        flow_ids: flowIds,
        label_binary,
        label_multiclass: category,
        ...(operatorNote ? { operator_note: operatorNote } : {}),
      });
      dispatch({
        type: 'SET_ALERT_VERDICT',
        payload: { alertId, verdict: result.label },
      });
      await refreshCaptureStatus();
      return result;
    },
    [refreshCaptureStatus]
  );

  // ---------------------------------------------------------------------------
  // Context value
  // ---------------------------------------------------------------------------
  const value = useMemo<TelemetryContextValue>(
    () => ({
      state,
      ingestFlows,
      retryConnection,
      toggleDemoMode,
      triggerDevReplay,
      sendThreatFlows,
      refreshCaptureStatus,
      submitAlertVerdict,
    }),
    [
      state,
      ingestFlows,
      retryConnection,
      toggleDemoMode,
      triggerDevReplay,
      sendThreatFlows,
      refreshCaptureStatus,
      submitAlertVerdict,
    ]
  );

  return (
    <TelemetryContext.Provider value={value}>
      {state.isDemoMode && (
        <div
          role="status"
          aria-live="polite"
          data-testid="demo-mode-banner"
          style={{
            position: 'sticky',
            top: 0,
            zIndex: 9999,
            backgroundColor: '#f59e0b',
            color: '#1c1917',
            textAlign: 'center',
            padding: '6px 16px',
            fontWeight: 600,
            fontSize: '0.875rem',
          }}
        >
          {DEMO_BANNER_TEXT}
        </div>
      )}
      {children}
    </TelemetryContext.Provider>
  );
};

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

export function useTelemetry(): TelemetryContextValue {
  const ctx = useContext(TelemetryContext);
  if (ctx === null) {
    throw new Error('useTelemetry must be used within a TelemetryProvider');
  }
  return ctx;
}
