/**
 * Pure Telemetry Reducer & Hero Derivation Authority (Task 13-03-04)
 *
 * Implements 100% pure state management:
 *   - Zero side-effects, zero Date.now() or Math.random() (time is passed explicitly as nowMs)
 *   - Strict fail-closed hero status derivation matching DESIGN.md and REQUIREMENTS.md
 *   - Bounded in-memory collections: max 500 flows, max 100 alerts, max 50 recent latencies
 *   - Evicted alert tracking surfacing '(${evicted_alert_count} older alert(s) not shown)'
 */

import type {
  ConnectionState,
  DisconnectedReason,
  HeroStatus,
  TelemetryAction,
  TelemetryState,
} from '../types';
import { correlateFlows, evictAlerts, sweepExpiredAlerts } from '../services/alertCorrelation';
import { computeP95 } from '../services/formatters';

export const IDLE_HEADLINE = 'Ready and waiting for traffic';
export const SAFE_HEADLINE = 'Your network looks safe';
export const DISCONNECTED_HEADLINE = "Can't reach the detection engine";
export const DEGRADED_HEADLINE = 'Detection engine degraded';
export const THRESHOLDS_UNAVAILABLE_HEADLINE = 'Classification thresholds unavailable';

export function createInitialTelemetryState(options?: {
  isDemoMode?: boolean;
  nowMs?: number;
}): TelemetryState {
  const isDemo = options?.isDemoMode ?? false;
  return {
    connection: 'loading',
    disconnectedReason: null,
    health: null,
    clockOffsetMs: 0,
    thresholds: null,
    thresholdError: null,
    flows: [],
    alerts: [],
    evicted_alert_count: 0,
    p95LatencyMs: null,
    recentLatencies: [],
    lastFlowReceivedClientMs: null,
    lastLiveFlowReceivedClientMs: null,
    isDemoMode: isDemo,
    isReplaying: false,
    heroStatus: 'loading',
    heroHeadline: 'Connecting to detection engine...',
    heroSubline: 'Establishing telemetry link with Sentinel AI microservice.',
    alertVerdicts: {},
    captureStatus: null,
    captureStatusError: null,
  };
}

/**
 * Derives heroStatus, headline, and subline from current telemetry state.
 * Strictly adheres to fail-closed hierarchy and DESIGN.md reasons table.
 */
export function deriveHeroStatus(
  state: Omit<TelemetryState, 'heroStatus' | 'heroHeadline' | 'heroSubline'>,
  nowMs: number
): {
  heroStatus: HeroStatus;
  heroHeadline: string;
  heroSubline: string;
  disconnectedReason: DisconnectedReason | null;
} {
  let heroStatus: HeroStatus = 'loading';
  let heroHeadline = 'Connecting to detection engine...';
  let heroSubline = 'Establishing telemetry link with Sentinel AI microservice.';
  let disconnectedReason = state.disconnectedReason;

  // 1. Loading
  if (state.connection === 'loading') {
    return {
      heroStatus: 'loading',
      heroHeadline,
      heroSubline,
      disconnectedReason: null,
    };
  }

  // 2. Fail-Closed Threshold Invariant: null thresholds or thresholdError forces disconnected
  if (state.thresholdError !== null || state.thresholds === null) {
    heroStatus = 'disconnected';
    disconnectedReason = 'thresholds_unavailable';
    heroHeadline = THRESHOLDS_UNAVAILABLE_HEADLINE;
    heroSubline =
      'Threshold calibration data is missing or corrupted. Ingestion paused until configuration is restored.';
  }
  // 3. Degraded Engine Health (503 response or model_readiness === false)
  else if (
    state.health !== null &&
    (!state.health.model_readiness || state.health.status !== 'healthy')
  ) {
    heroStatus = 'disconnected';
    disconnectedReason = 'degraded';
    heroHeadline = DEGRADED_HEADLINE;
    heroSubline = 'The engine is reachable but ML models are not ready to score traffic.';
  }
  // 4. Disconnected connection state (unreachable / network timeout)
  else if (state.connection === 'disconnected') {
    heroStatus = 'disconnected';
    if (disconnectedReason === 'degraded') {
      heroHeadline = DEGRADED_HEADLINE;
      heroSubline = 'The engine is reachable but ML models are not ready to score traffic.';
    } else if (disconnectedReason === 'thresholds_unavailable') {
      heroHeadline = THRESHOLDS_UNAVAILABLE_HEADLINE;
      heroSubline =
        'Threshold calibration data is missing or corrupted. Ingestion paused until configuration is restored.';
    } else {
      disconnectedReason = 'unreachable';
      heroHeadline = DISCONNECTED_HEADLINE;
      heroSubline = 'Check that the service is running, then try again.';
    }
  }
  // 5. Active alerts take precedence over safe/idle
  else {
    const ongoingAlerts = state.alerts.filter((a) => a.status === 'Ongoing');
    const threatAlerts = ongoingAlerts.filter((a) => a.severity === 'threat');
    const suspiciousAlerts = ongoingAlerts.filter((a) => a.severity === 'suspicious');

    if (threatAlerts.length > 0) {
      heroStatus = 'threat';
      heroHeadline = 'Active threats detected';
      heroSubline = `${threatAlerts.length} threat alert${
        threatAlerts.length > 1 ? 's' : ''
      } requiring immediate attention.`;
    } else if (suspiciousAlerts.length > 0) {
      heroStatus = 'suspicious';
      heroHeadline = 'Suspicious activity detected';
      heroSubline = `${suspiciousAlerts.length} suspicious alert${
        suspiciousAlerts.length > 1 ? 's' : ''
      } under observation.`;
    }
    // 6. Inactivity / No traffic received / Simulated only
    else if (state.lastLiveFlowReceivedClientMs !== null) {
      const elapsedMinutes = Math.floor((nowMs - state.lastLiveFlowReceivedClientMs) / 60_000);
      if (elapsedMinutes >= 5) {
        heroStatus = 'idle';
        heroHeadline = IDLE_HEADLINE;
        heroSubline = `The detection engine is running. No live traffic seen in the last ${elapsedMinutes} minutes.`;
      } else if (state.health?.status === 'healthy' && state.health.model_readiness) {
        heroStatus = 'safe';
        heroHeadline = SAFE_HEADLINE;
        heroSubline = 'Traffic is flowing normally with no threats detected.';
      } else {
        heroStatus = 'idle';
        heroHeadline = IDLE_HEADLINE;
        heroSubline = 'The detection engine is running. No live traffic has been sent to it yet.';
      }
    } else {
      heroStatus = 'idle';
      heroHeadline = IDLE_HEADLINE;
      if (state.lastFlowReceivedClientMs !== null) {
        heroSubline = 'Replay finished: simulated data only.';
      } else {
        heroSubline = 'The detection engine is running. No live traffic has been sent to it yet.';
      }
    }
  }

  // Append evicted alert annotation if older alerts were dropped
  if (state.evicted_alert_count > 0 && heroSubline) {
    heroSubline += ` (${state.evicted_alert_count} older alert${
      state.evicted_alert_count > 1 ? 's' : ''
    } not shown)`;
  }

  return {
    heroStatus,
    heroHeadline,
    heroSubline,
    disconnectedReason,
  };
}

/**
 * Pure Telemetry Reducer
 */
export function telemetryReducer(state: TelemetryState, action: TelemetryAction): TelemetryState {
  switch (action.type) {
    case 'SET_HEALTH': {
      const { health, nowMs } = action.payload;
      const isDegraded = health.status === 'degraded' || !health.model_readiness;
      const nextConnection: ConnectionState = isDegraded ? 'disconnected' : 'connected';
      const nextReason: DisconnectedReason | null = isDegraded ? 'degraded' : null;

      const intermediate = {
        ...state,
        health,
        connection: nextConnection,
        disconnectedReason: nextReason,
      };

      const derived = deriveHeroStatus(intermediate, nowMs);
      return {
        ...intermediate,
        heroStatus: derived.heroStatus,
        heroHeadline: derived.heroHeadline,
        heroSubline: derived.heroSubline,
        disconnectedReason: derived.disconnectedReason,
      };
    }

    case 'SET_CONNECTION': {
      const { connection, reason, nowMs } = action.payload;
      const nextReason =
        reason !== undefined
          ? reason
          : connection === 'disconnected'
          ? 'unreachable'
          : null;

      const intermediate = {
        ...state,
        connection,
        disconnectedReason: nextReason,
      };

      const derived = deriveHeroStatus(intermediate, nowMs);
      return {
        ...intermediate,
        heroStatus: derived.heroStatus,
        heroHeadline: derived.heroHeadline,
        heroSubline: derived.heroSubline,
        disconnectedReason: derived.disconnectedReason,
      };
    }

    case 'SET_THRESHOLDS': {
      const { thresholds, error, nowMs } = action.payload;
      const thresholdError = error ?? null;
      const nextThresholds = thresholds ?? null;
      const isUnavailable = thresholdError !== null || nextThresholds === null;

      const intermediate = {
        ...state,
        thresholds: nextThresholds,
        thresholdError,
        disconnectedReason: isUnavailable
          ? ('thresholds_unavailable' as DisconnectedReason)
          : state.disconnectedReason === 'thresholds_unavailable'
          ? null
          : state.disconnectedReason,
      };

      const derived = deriveHeroStatus(intermediate, nowMs);
      return {
        ...intermediate,
        heroStatus: derived.heroStatus,
        heroHeadline: derived.heroHeadline,
        heroSubline: derived.heroSubline,
        disconnectedReason: derived.disconnectedReason,
      };
    }

    case 'INGEST_FLOW_BATCH': {
      const { flows: newFlows, nowMs, isWarmup = false } = action.payload;

      // A (flow_id, timestamp) pair already in the buffer is an echo (e.g. the
      // /predict response and the pushed stream frame for the same record) or a
      // refresh of the same point in time; keep the first copy so alerts and
      // counters never count one flow twice. A later timestamp is a real update.
      const seenFlowKeys = new Set(
        state.flows.map((flow) => `${flow.flow_id}:${flow.timestamp}`)
      );
      const freshFlows = newFlows.filter((flow) => {
        const key = `${flow.flow_id}:${flow.timestamp}`;
        if (seenFlowKeys.has(key)) return false;
        seenFlowKeys.add(key);
        return true;
      });

      // If empty batch received, do NOT update lastFlowReceivedClientMs (Review 2 P3-4)
      const nextLastFlowMs =
        freshFlows.length > 0 ? nowMs : state.lastFlowReceivedClientMs;

      const hasLiveFlows = freshFlows.some((f) => !f.isSample);
      const nextLastLiveFlowMs = hasLiveFlows
        ? nowMs
        : state.lastLiveFlowReceivedClientMs;

      // Bound flows buffer at 500
      const cappedFlows = [...freshFlows, ...state.flows].slice(0, 500);

      // Latency rolling buffer of 50 samples (warm-up batch excluded)
      let recentLatencies = state.recentLatencies;
      if (!isWarmup && freshFlows.length > 0) {
        const validNewLatencies = freshFlows
          .map((f) => f.latency_ms)
          .filter((l) => typeof l === 'number' && Number.isFinite(l) && l >= 0);
        recentLatencies = [...state.recentLatencies, ...validNewLatencies].slice(-50);
      }
      const p95LatencyMs = computeP95(recentLatencies);

      // Alert correlation & cap eviction (max 100 alerts)
      const correlatedAlerts = correlateFlows(
        state.alerts,
        freshFlows,
        state.thresholds,
        state.clockOffsetMs,
        nowMs
      );

      const { alerts: cappedAlerts, evictedCount } = evictAlerts(correlatedAlerts, 100);
      const totalEvicted = state.evicted_alert_count + evictedCount;

      const intermediate = {
        ...state,
        flows: cappedFlows,
        alerts: cappedAlerts,
        evicted_alert_count: totalEvicted,
        recentLatencies,
        p95LatencyMs,
        lastFlowReceivedClientMs: nextLastFlowMs,
        lastLiveFlowReceivedClientMs: nextLastLiveFlowMs,
      };

      const derived = deriveHeroStatus(intermediate, nowMs);
      return {
        ...intermediate,
        heroStatus: derived.heroStatus,
        heroHeadline: derived.heroHeadline,
        heroSubline: derived.heroSubline,
        disconnectedReason: derived.disconnectedReason,
      };
    }

    case 'SWEEP_ALERTS': {
      const { nowMs } = action.payload;
      const sweptAlerts = sweepExpiredAlerts(state.alerts, nowMs);

      const intermediate = {
        ...state,
        alerts: sweptAlerts,
      };

      const derived = deriveHeroStatus(intermediate, nowMs);
      return {
        ...intermediate,
        heroStatus: derived.heroStatus,
        heroHeadline: derived.heroHeadline,
        heroSubline: derived.heroSubline,
        disconnectedReason: derived.disconnectedReason,
      };
    }

    case 'TOGGLE_DEMO_MODE': {
      const isDemoMode = action.payload.isDemoMode;
      if (!isDemoMode) {
        // Clear all synthetic/sample flows and any alerts associated with them
        const liveFlows = state.flows.filter((f) => !f.isSample);
        const liveAlerts = state.alerts.filter((a) => !a.flows.some((f) => f.isSample));
        const nowMs = action.payload.nowMs ?? state.lastLiveFlowReceivedClientMs ?? 0;
        const intermediate = {
          ...state,
          isDemoMode: false,
          flows: liveFlows,
          alerts: liveAlerts,
          evicted_alert_count: liveAlerts.length === 0 ? 0 : state.evicted_alert_count,
          lastFlowReceivedClientMs: state.lastLiveFlowReceivedClientMs,
        };
        const derived = deriveHeroStatus(intermediate, nowMs);
        return {
          ...intermediate,
          heroStatus: derived.heroStatus,
          heroHeadline: derived.heroHeadline,
          heroSubline: derived.heroSubline,
          disconnectedReason: derived.disconnectedReason,
        };
      }
      return {
        ...state,
        isDemoMode: true,
      };
    }

    case 'SET_REPLAY_ACTIVE': {
      return {
        ...state,
        isReplaying: action.payload.isReplaying,
      };
    }

    case 'SET_ALERT_VERDICT': {
      return {
        ...state,
        alertVerdicts: {
          ...(state.alertVerdicts ?? {}),
          [action.payload.alertId]: action.payload.verdict,
        },
      };
    }

    case 'SET_CAPTURE_STATUS': {
      return {
        ...state,
        captureStatus: action.payload.status,
        captureStatusError: action.payload.error ?? null,
      };
    }

    default:
      return state;
  }
}

