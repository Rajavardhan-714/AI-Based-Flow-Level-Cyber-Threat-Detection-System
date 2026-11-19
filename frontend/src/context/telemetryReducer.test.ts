import { describe, it, expect } from 'vitest';
import {
  telemetryReducer,
  createInitialTelemetryState,
  IDLE_HEADLINE,
  SAFE_HEADLINE,
  DISCONNECTED_HEADLINE,
  DEGRADED_HEADLINE,
  THRESHOLDS_UNAVAILABLE_HEADLINE,
} from './telemetryReducer';
import type {
  EngineHealth,
  FlowRecord,
  TelemetryState,
  ThresholdConfig,
} from '../types';

describe('Pure Telemetry Reducer & Hero Derivation (Task 13-03-04)', () => {
  const validThresholds: ThresholdConfig = {
    decision_threshold: 0.45,
    suspicious_lower_bound: 0.35,
  };

  const healthyEngine: EngineHealth = {
    status: 'healthy',
    model_readiness: true,
    models_loaded: { xgb: true, ueba: true, fusion: true },
    uptime_seconds: 3600,
    timestamp: '2026-11-19T10:00:00Z',
  };

  function createConnectedBase(nowMs = 1_000_000): TelemetryState {
    const s0 = createInitialTelemetryState();
    const s1 = telemetryReducer(s0, {
      type: 'SET_THRESHOLDS',
      payload: { thresholds: validThresholds, nowMs },
    });
    return telemetryReducer(s1, {
      type: 'SET_HEALTH',
      payload: { health: healthyEngine, nowMs },
    });
  }

  function createSampleFlow(id: string, fused_risk: number, is_threat = false): FlowRecord {
    return {
      flow_id: id,
      timestamp: 100,
      clientReceivedMs: 1_000_000,
      src_ip: '198.51.100.1',
      src_port: 1234,
      dst_ip: '203.0.113.1',
      dst_port: 443,
      protocol: 6,
      duration: 0.05,
      fused_risk,
      xgb_prob: fused_risk,
      ueba_risk: fused_risk,
      is_threat,
      latency_ms: 12.5,
      severity: is_threat || fused_risk >= 0.45 ? 'threat' : fused_risk >= 0.35 ? 'suspicious' : 'safe',
      plainMeaning: 'TCP port 443 flow',
    };
  }

  // ---------------------------------------------------------------------------
  // Hero State Transitions & Reasons
  // ---------------------------------------------------------------------------
  it('rule: initial state is loading with clean defaults', () => {
    const state = createInitialTelemetryState();
    expect(state.connection).toBe('loading');
    expect(state.heroStatus).toBe('loading');
    expect(state.heroHeadline).toBe('Connecting to detection engine...');
    expect(state.flows).toEqual([]);
    expect(state.alerts).toEqual([]);
    expect(state.evicted_alert_count).toBe(0);
  });

  it('rule: disconnected with reason unreachable when engine cannot be reached', () => {
    const state = createConnectedBase();
    const disconnected = telemetryReducer(state, {
      type: 'SET_CONNECTION',
      payload: { connection: 'disconnected', reason: 'unreachable' },
    });

    expect(disconnected.heroStatus).toBe('disconnected');
    expect(disconnected.disconnectedReason).toBe('unreachable');
    expect(disconnected.heroHeadline).toBe(DISCONNECTED_HEADLINE);
    expect(disconnected.heroSubline).toBe('Check that the service is running, then try again.');
  });

  it('rule: disconnected with reason degraded when model_readiness is false or status is degraded', () => {
    const state = createConnectedBase();
    const degradedHealth: EngineHealth = {
      ...healthyEngine,
      status: 'degraded',
      model_readiness: false,
    };

    const degraded = telemetryReducer(state, {
      type: 'SET_HEALTH',
      payload: { health: degradedHealth, nowMs: 1_000_000 },
    });

    expect(degraded.heroStatus).toBe('disconnected');
    expect(degraded.disconnectedReason).toBe('degraded');
    expect(degraded.heroHeadline).toBe(DEGRADED_HEADLINE);
    expect(degraded.heroSubline).toBe('The engine is reachable but ML models are not ready to score traffic.');
  });

  it('rule: fail closed if thresholds are null (reason thresholds_unavailable, never safe)', () => {
    const state = createConnectedBase();

    // Set thresholds error
    const withError = telemetryReducer(state, {
      type: 'SET_THRESHOLDS',
      payload: { error: 'Threshold file missing', nowMs: 1_000_000 },
    });

    expect(withError.heroStatus).toBe('disconnected');
    expect(withError.disconnectedReason).toBe('thresholds_unavailable');
    expect(withError.heroHeadline).toBe(THRESHOLDS_UNAVAILABLE_HEADLINE);
    expect(withError.heroSubline).toContain('Threshold calibration data is missing or corrupted');

    // Ingesting clean flows while thresholds are unavailable must NEVER allow safe status
    const ingested = telemetryReducer(withError, {
      type: 'INGEST_FLOW_BATCH',
      payload: {
        flows: [createSampleFlow('f1', 0.1)],
        nowMs: 1_000_100,
      },
    });

    expect(ingested.heroStatus).toBe('disconnected');
    expect(ingested.heroHeadline).toBe(THRESHOLDS_UNAVAILABLE_HEADLINE);
  });

  // ---------------------------------------------------------------------------
  // Safe Status Invariant & Triad of Conditions
  // ---------------------------------------------------------------------------
  it('rule: safe requires healthy AND recent flows AND no alerts (test each condition missing alone)', () => {
    const nowMs = 1_000_000;
    const base = createConnectedBase(nowMs);

    // Baseline: healthy, recent flow, zero alerts -> safe
    const safeState = telemetryReducer(base, {
      type: 'INGEST_FLOW_BATCH',
      payload: {
        flows: [createSampleFlow('safe-1', 0.15)],
        nowMs: nowMs + 1000,
      },
    });
    expect(safeState.heroStatus).toBe('safe');
    expect(safeState.heroHeadline).toBe(SAFE_HEADLINE);

    // Condition 1 missing alone: Unhealthy engine (degraded model readiness)
    const degradedEngineState = telemetryReducer(safeState, {
      type: 'SET_HEALTH',
      payload: {
        health: { ...healthyEngine, model_readiness: false },
        nowMs: nowMs + 2000,
      },
    });
    expect(degradedEngineState.heroStatus).not.toBe('safe');
    expect(degradedEngineState.heroStatus).toBe('disconnected');

    // Condition 2 missing alone: No recent flows (last flow was > 5 minutes ago)
    // safeState.lastFlowReceivedClientMs = nowMs + 1000, so elapsed is computed relative to that;
    // sweeping at nowMs + 1000 + 6*60_000 gives exactly 6 minutes elapsed past the last flow.
    const staleFlowsState = telemetryReducer(safeState, {
      type: 'SWEEP_ALERTS',
      payload: { nowMs: nowMs + 1000 + 6 * 60_000 }, // exactly 6 minutes after last flow
    });
    expect(staleFlowsState.heroStatus).not.toBe('safe');
    expect(staleFlowsState.heroStatus).toBe('idle');
    expect(staleFlowsState.heroHeadline).toBe(IDLE_HEADLINE);
    expect(staleFlowsState.heroSubline).toContain('No traffic seen in the last 6 minutes');

    // Condition 3 missing alone: Active alert exists (threat flow ingested)
    const alertState = telemetryReducer(base, {
      type: 'INGEST_FLOW_BATCH',
      payload: {
        flows: [createSampleFlow('threat-1', 0.95, true)],
        nowMs: nowMs + 3000,
      },
    });
    expect(alertState.heroStatus).not.toBe('safe');
    expect(alertState.heroStatus).toBe('threat');
    expect(alertState.heroHeadline).toBe('Active threats detected');
  });

  // ---------------------------------------------------------------------------
  // Idle Copy Invariants
  // ---------------------------------------------------------------------------
  it('rule: idle copy ("yet" vs "in the last N minutes")', () => {
    const base = createConnectedBase();
    // 0 flows ever -> "yet"
    expect(base.heroStatus).toBe('idle');
    expect(base.heroHeadline).toBe(IDLE_HEADLINE);
    expect(base.heroSubline).toBe('The detection engine is running. No traffic has been sent to it yet.');

    // Ingest flow at t = 100,000
    const withFlow = telemetryReducer(base, {
      type: 'INGEST_FLOW_BATCH',
      payload: {
        flows: [createSampleFlow('flow-1', 0.1)],
        nowMs: 100_000,
      },
    });
    expect(withFlow.heroStatus).toBe('safe');

    // Advance 7 minutes (t = 100,000 + 420,000 = 520,000)
    const quietState = telemetryReducer(withFlow, {
      type: 'SWEEP_ALERTS',
      payload: { nowMs: 520_000 },
    });
    expect(quietState.heroStatus).toBe('idle');
    expect(quietState.heroHeadline).toBe(IDLE_HEADLINE);
    expect(quietState.heroSubline).toBe('The detection engine is running. No traffic seen in the last 7 minutes.');
  });

  // ---------------------------------------------------------------------------
  // Evicted Count Annotation
  // ---------------------------------------------------------------------------
  it('rule: "N older alerts not shown" from evicted_alert_count', () => {
    let state = createConnectedBase();

    // Create 105 distinct Ongoing alerts to force eviction past 100 cap
    for (let i = 1; i <= 105; i++) {
      const flow = createSampleFlow(`f-${i}`, 0.40);
      flow.src_ip = `198.51.100.${i}`;
      state = telemetryReducer(state, {
        type: 'INGEST_FLOW_BATCH',
        payload: {
          flows: [flow],
          nowMs: 1_000_000 + i * 10,
        },
      });
    }

    expect(state.alerts.length).toBe(100);
    expect(state.evicted_alert_count).toBe(5);
    expect(state.heroSubline).toContain('(5 older alerts not shown)');
  });

  // ---------------------------------------------------------------------------
  // Sweeper Transitions
  // ---------------------------------------------------------------------------
  it('rule: sweeper moves Ongoing to Ended after 60s of silence', () => {
    const base = createConnectedBase(100_000);
    const withAlert = telemetryReducer(base, {
      type: 'INGEST_FLOW_BATCH',
      payload: {
        flows: [createSampleFlow('th-1', 0.9)],
        nowMs: 100_000,
      },
    });

    expect(withAlert.alerts[0].status).toBe('Ongoing');
    expect(withAlert.heroStatus).toBe('threat');

    // Sweep at +30s (not yet expired)
    const after30s = telemetryReducer(withAlert, {
      type: 'SWEEP_ALERTS',
      payload: { nowMs: 130_000 },
    });
    expect(after30s.alerts[0].status).toBe('Ongoing');
    expect(after30s.heroStatus).toBe('threat');

    // Sweep at +60s (expired -> Ended)
    const after60s = telemetryReducer(withAlert, {
      type: 'SWEEP_ALERTS',
      payload: { nowMs: 160_000 },
    });
    expect(after60s.alerts[0].status).toBe('Ended');
    // Once alert is Ended, hero becomes safe (flows still recent within 60s < 5m)
    expect(after60s.heroStatus).toBe('safe');
  });

  // ---------------------------------------------------------------------------
  // Latency Buffer & Warm-Up Exclusion
  // ---------------------------------------------------------------------------
  it('rule: rolling latency buffer capped at 50, warm-up batch excluded', () => {
    let state = createConnectedBase();

    // 1. Ingest warm-up batch
    state = telemetryReducer(state, {
      type: 'INGEST_FLOW_BATCH',
      payload: {
        flows: [createSampleFlow('w-1', 0.1), createSampleFlow('w-2', 0.1)],
        nowMs: 100_000,
        isWarmup: true,
      },
    });
    // Warm-up batch excluded from latency tracking
    expect(state.recentLatencies.length).toBe(0);
    expect(state.p95LatencyMs).toBeNull();

    // 2. Ingest 60 normal flow latencies
    const flows = Array.from({ length: 60 }, (_, i) => {
      const f = createSampleFlow(`norm-${i}`, 0.1);
      f.latency_ms = i + 1; // 1 to 60 ms
      return f;
    });

    state = telemetryReducer(state, {
      type: 'INGEST_FLOW_BATCH',
      payload: {
        flows,
        nowMs: 101_000,
        isWarmup: false,
      },
    });

    // Capped at 50 most recent (11 to 60 ms)
    expect(state.recentLatencies.length).toBe(50);
    expect(state.recentLatencies[0]).toBe(11);
    expect(state.recentLatencies[49]).toBe(60);
    expect(state.p95LatencyMs).toBeDefined();
  });

  // ---------------------------------------------------------------------------
  // Empty Batch Guard
  // ---------------------------------------------------------------------------
  it('rule: empty batch does not update lastFlowReceivedClientMs', () => {
    const base = createConnectedBase();
    expect(base.lastFlowReceivedClientMs).toBeNull();

    const afterEmpty = telemetryReducer(base, {
      type: 'INGEST_FLOW_BATCH',
      payload: {
        flows: [],
        nowMs: 500_000,
      },
    });

    expect(afterEmpty.lastFlowReceivedClientMs).toBeNull();
    expect(afterEmpty.heroStatus).toBe('idle');
  });
});

