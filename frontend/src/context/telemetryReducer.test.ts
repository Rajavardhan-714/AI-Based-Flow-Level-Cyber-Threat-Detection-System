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
      payload: { connection: 'disconnected', reason: 'unreachable', nowMs: 1_000_000 },
    });

    expect(disconnected.heroStatus).toBe('disconnected');
    expect(disconnected.disconnectedReason).toBe('unreachable');
    expect(disconnected.heroHeadline).toBe(DISCONNECTED_HEADLINE);
    expect(disconnected.heroSubline).toBe('Check that the service is running, then try again.');
  });

  it('rule: duplicate flow_id ingest is deduped (predict response echo vs pushed frame)', () => {
    const base = createConnectedBase();
    const flow = createSampleFlow('echo-1', 0.1, false);

    const sameBatch = telemetryReducer(base, {
      type: 'INGEST_FLOW_BATCH',
      payload: { flows: [flow, { ...flow }], nowMs: 1_000_000 },
    });
    expect(sameBatch.flows).toHaveLength(1);
    expect(sameBatch.recentLatencies).toHaveLength(1);

    const repeated = telemetryReducer(sameBatch, {
      type: 'INGEST_FLOW_BATCH',
      payload: { flows: [{ ...flow }], nowMs: 1_000_050 },
    });
    expect(repeated.flows).toHaveLength(1);
    expect(repeated.lastFlowReceivedClientMs).toBe(sameBatch.lastFlowReceivedClientMs);

    const updated = telemetryReducer(repeated, {
      type: 'INGEST_FLOW_BATCH',
      payload: { flows: [{ ...flow, timestamp: 200 }], nowMs: 1_000_100 },
    });
    expect(updated.flows).toHaveLength(2);
    expect(updated.lastFlowReceivedClientMs).toBe(1_000_100);
  });

  it('rule: SET_CONNECTION uses real nowMs to calculate idle elapsed minutes after reconnect', () => {
    const base = createConnectedBase();
    const t0 = 1_000_000;
    const withFlow = telemetryReducer(base, {
      type: 'INGEST_FLOW_BATCH',
      payload: {
        flows: [createSampleFlow('f1', 0.1, false)],
        nowMs: t0,
      },
    });

    // Disconnect at t0 + 10s
    const disconnected = telemetryReducer(withFlow, {
      type: 'SET_CONNECTION',
      payload: { connection: 'disconnected', reason: 'unreachable', nowMs: t0 + 10_000 },
    });
    expect(disconnected.heroStatus).toBe('disconnected');

    // 20 minutes later (t0 + 20*60_000), reconnect via SET_CONNECTION
    const reconnected = telemetryReducer(disconnected, {
      type: 'SET_CONNECTION',
      payload: { connection: 'connected', nowMs: t0 + 20 * 60_000 },
    });

    // Must be idle ("No live traffic seen in the last 20 minutes"), NEVER safe
    expect(reconnected.heroStatus).toBe('idle');
    expect(reconnected.heroSubline).toContain('No live traffic seen in the last 20 minutes');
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
    expect(staleFlowsState.heroSubline).toContain('No live traffic seen in the last 6 minutes');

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

  it('rule: simulated-only flows never reach safe (test live only, replay only, mixed, demo)', () => {
    const base = createConnectedBase();

    // 1. Live only: reaches safe
    const liveFlow: FlowRecord = {
      ...createSampleFlow('live-1', 0.1),
      isSample: false,
    };
    const stateLive = telemetryReducer(base, {
      type: 'INGEST_FLOW_BATCH',
      payload: { flows: [liveFlow], nowMs: 1_000_000 },
    });
    expect(stateLive.heroStatus).toBe('safe');
    expect(stateLive.heroHeadline).toBe(SAFE_HEADLINE);

    // 2. Replay only (isSample = true): never reaches safe, stays idle with replay finished copy
    const replayFlow: FlowRecord = {
      ...createSampleFlow('replay-1', 0.1),
      isSample: true,
    };
    const stateReplay = telemetryReducer(base, {
      type: 'INGEST_FLOW_BATCH',
      payload: { flows: [replayFlow], nowMs: 1_000_000 },
    });
    expect(stateReplay.heroStatus).toBe('idle');
    expect(stateReplay.heroHeadline).toBe(IDLE_HEADLINE);
    expect(stateReplay.heroSubline).toBe('Replay finished: simulated data only.');

    // 3. Demo mode with sample flow: never reaches safe
    const demoBase = telemetryReducer(base, {
      type: 'TOGGLE_DEMO_MODE',
      payload: { isDemoMode: true },
    });
    const stateDemo = telemetryReducer(demoBase, {
      type: 'INGEST_FLOW_BATCH',
      payload: { flows: [replayFlow], nowMs: 1_000_000 },
    });
    expect(stateDemo.heroStatus).toBe('idle');
    expect(stateDemo.heroSubline).toBe('Replay finished: simulated data only.');

    // 4. Mixed (simulated flow + live flow): reaches safe because live flow exists within 5m
    const stateMixed = telemetryReducer(stateReplay, {
      type: 'INGEST_FLOW_BATCH',
      payload: { flows: [liveFlow], nowMs: 1_000_000 },
    });
    expect(stateMixed.heroStatus).toBe('safe');
    expect(stateMixed.heroHeadline).toBe(SAFE_HEADLINE);
  });

  it('rule: turning Demo Mode off clears demo flows and alerts, leaving no synthetic data', () => {
    let state = createConnectedBase();
    // Ingest sample flow (threat) in Demo Mode
    state = telemetryReducer(state, {
      type: 'TOGGLE_DEMO_MODE',
      payload: { isDemoMode: true },
    });
    const demoFlow: FlowRecord = {
      ...createSampleFlow('demo-flow-1', 0.95, true),
      isSample: true,
    };
    state = telemetryReducer(state, {
      type: 'INGEST_FLOW_BATCH',
      payload: { flows: [demoFlow], nowMs: 1_000_000 },
    });

    expect(state.flows).toHaveLength(1);
    expect(state.alerts).toHaveLength(1);
    expect(state.heroStatus).toBe('threat');

    // Turn Demo Mode OFF
    state = telemetryReducer(state, {
      type: 'TOGGLE_DEMO_MODE',
      payload: { isDemoMode: false, nowMs: 1_000_001 },
    });

    expect(state.isDemoMode).toBe(false);
    expect(state.flows).toEqual([]);
    expect(state.alerts).toEqual([]);
    expect(state.lastFlowReceivedClientMs).toBeNull();
    expect(state.heroStatus).toBe('idle');
    expect(state.heroSubline).toBe('The detection engine is running. No live traffic has been sent to it yet.');
  });

  // ---------------------------------------------------------------------------
  // Idle Copy Invariants
  // ---------------------------------------------------------------------------
  it('rule: idle copy ("yet" vs "in the last N minutes")', () => {
    const base = createConnectedBase();
    // 0 flows ever -> "yet"
    expect(base.heroStatus).toBe('idle');
    expect(base.heroHeadline).toBe(IDLE_HEADLINE);
    expect(base.heroSubline).toBe('The detection engine is running. No live traffic has been sent to it yet.');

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
    expect(quietState.heroSubline).toBe('The detection engine is running. No live traffic seen in the last 7 minutes.');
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

