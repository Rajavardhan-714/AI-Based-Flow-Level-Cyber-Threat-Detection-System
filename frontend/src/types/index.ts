import type React from 'react';

/**
 * Three-tier severity level across Sentinel AI.
 * Order: threat > suspicious > safe.
 */
export type Severity = 'safe' | 'suspicious' | 'threat';

/**
 * Status hero state follows the worst active alert or telemetry connection state.
 * 'idle'         — engine reachable, no flows scored yet (or none recently).
 * 'disconnected' — engine unreachable, degraded, or thresholds unavailable.
 */
export type HeroStatus = 'safe' | 'suspicious' | 'threat' | 'disconnected' | 'loading' | 'idle';

/**
 * Discriminates the three disconnected sub-states so the hero can show an
 * accurate headline and the top bar can show the right engine status chip.
 */
export type DisconnectedReason =
  | 'unreachable'            // /health returned a network error or non-HTTP response
  | 'degraded'               // /health returned HTTP 503 with a valid HealthResponse body
  | 'thresholds_unavailable'; // thresholds loaded but decision_threshold / suspicious_lower_bound missing/invalid

/**
 * Top-bar connection indicator state.
 */
export type ConnectionState = 'loading' | 'connected' | 'disconnected';

/**
 * Button visual variants matching DESIGN.md.
 */
export type ButtonVariant = 'primary' | 'secondary' | 'destructive-outline';

/**
 * Data model for a single row in the TrafficTable.
 */
export interface TrafficRowData {
  id: string;
  time: string;
  timeIso: string;
  sourceDevice: string;
  destination: string;
  protocol: string;
  plainMeaning: string;
  severity: Severity;
  glossaryTitle?: string;
  glossaryContent?: React.ReactNode;
}

/**
 * Generic 2D coordinate for SVG chart series.
 */
export interface DataPoint {
  x: number;
  y: number;
}

// ---------------------------------------------------------------------------
// Backend API types (Task 13-03-01)
// ---------------------------------------------------------------------------

/**
 * Shape of GET /health response.
 * status 'degraded' is returned with HTTP 503 and a valid body (plan P1-3).
 */
export interface EngineHealth {
  status: 'healthy' | 'unhealthy' | 'degraded';
  model_readiness: boolean;
  models_loaded: Record<string, boolean>;
  uptime_seconds: number;
  timestamp: string;
}

/**
 * Threshold calibration loaded from threshold_calibration.json.
 * decision_threshold and suspicious_lower_bound MUST be finite numbers;
 * if either is missing/invalid the engine enters thresholds_unavailable.
 */
export interface ThresholdConfig {
  decision_threshold: number;
  suspicious_lower_bound: number;
  model_version?: string;
  calibration_date?: string;
  generated_at?: string;
}

/**
 * A single flow record sent to POST /predict (matches src/service/schemas.py FlowInputRecord).
 * features holds the 77 CIC-IDS2017 canonical feature values.
 */
export interface FlowInputRecord {
  flow_id?: string;
  src_ip?: string;
  dst_ip?: string;
  src_port?: number;
  dst_port?: number;
  protocol?: number;
  timestamp?: number;
  duration?: number;
  features?: Record<string, number>;
}

/**
 * Single-flow scoring result from POST /predict
 * (matches src/service/schemas.py PredictionResponse).
 */
export interface PredictionResponse {
  flow_id: string;
  src_ip: string;
  dst_ip: string;
  src_port: number;
  dst_port: number;
  protocol: number;
  timestamp: number;
  duration: number;
  xgb_prob: number;
  ueba_risk: number;
  fused_risk: number;
  is_threat: boolean;
  latency_ms: number;
}

/**
 * Batch scoring result from POST /predict with a flows array.
 * max_length = 1000 (src/service/routes.py:143).
 */
export interface BatchPredictResponse {
  predictions: PredictionResponse[];
  count: number;
  batch_latency_ms: number;
}

/**
 * Enriched flow row held in app state after scoring.
 * clientReceivedMs is performance.now() at receipt time for clock-skew
 * tolerance (plan P3-1).
 */
export interface FlowRecord {
  flow_id: string;
  timestamp: number;
  clientReceivedMs: number;
  src_ip: string;
  src_port: number;
  dst_ip: string;
  dst_port: number;
  protocol: number;
  duration: number;
  fused_risk: number;
  xgb_prob: number;
  ueba_risk: number;
  is_threat: boolean;
  latency_ms: number;
  severity?: Severity;
  plainMeaning: string;
  /** true when this row originates from the sample fixture (replay/demo). */
  isSample?: boolean;
}

export const CANONICAL_LABEL_CATEGORIES = [
  'Benign',
  'DoS_DDoS',
  'Recon_Probe',
  'Brute_Force',
  'Exploit_Infiltration',
  'Botnet',
  'Web_Attack',
  'Other_Attack',
] as const;

export type LabelCategory = (typeof CANONICAL_LABEL_CATEGORIES)[number];

export interface CaptureStatus {
  captured: number;
  labeled: number;
  unlabeled: number;
  eligible: number;
  eligible_labeled: number;
  per_category: Record<LabelCategory, number>;
  excluded: {
    demo: number;
    replay: number;
  };
}

export interface LabelVerdict {
  label_binary: 0 | 1;
  label_multiclass: LabelCategory;
  label_raw: string;
  labeled_at: string;
  label_source: 'operator';
  operator_note?: string | null;
}

export interface LabelApplyResult {
  applied: number;
  applied_flow_ids: string[];
  unknown_flow_ids: string[];
  label: LabelVerdict;
}

/**
 * Aggregated alert grouping one or more threat/suspicious flows.
 * evicted_alert_count tracks alerts silently dropped by the cap
 * so "N older alerts not shown" can be displayed (plan P1-2).
 */
export interface Alert {
  alert_id: string;
  src_ip: string;
  status: 'Ongoing' | 'Ended';
  severity: 'suspicious' | 'threat';
  flow_count: number;
  destination_ips: string[];
  destination_count: number;
  first_seen_server_ts: number;
  last_seen_server_ts: number;
  last_seen_client_ms: number;
  peak_fused_risk: number;
  flows: FlowRecord[];
}

// ---------------------------------------------------------------------------
// Telemetry Reducer & Context Types (Task 13-03-04)
// ---------------------------------------------------------------------------

export interface TelemetryState {
  connection: ConnectionState;
  disconnectedReason: DisconnectedReason | null;
  health: EngineHealth | null;
  clockOffsetMs: number;
  thresholds: ThresholdConfig | null;
  thresholdError: string | null;
  flows: FlowRecord[]; // Capped at 500
  alerts: Alert[];     // Capped at 100
  evicted_alert_count: number;
  p95LatencyMs: number | null;
  recentLatencies: number[]; // Rolling buffer of up to 50 samples
  lastFlowReceivedClientMs: number | null;
  lastLiveFlowReceivedClientMs: number | null;
  isDemoMode: boolean;
  isReplaying: boolean;
  heroStatus: HeroStatus;
  heroHeadline: string;
  heroSubline: string;
  alertVerdicts?: Record<string, LabelVerdict>;
  captureStatus?: CaptureStatus | null;
  captureStatusError?: string | null;
}

export type TelemetryAction =
  | { type: 'SET_HEALTH'; payload: { health: EngineHealth; nowMs: number } }
  | { type: 'SET_CONNECTION'; payload: { connection: ConnectionState; reason?: DisconnectedReason | null; nowMs: number } }
  | { type: 'SET_THRESHOLDS'; payload: { thresholds?: ThresholdConfig | null; error?: string | null; nowMs: number } }
  | { type: 'INGEST_FLOW_BATCH'; payload: { flows: FlowRecord[]; nowMs: number; isWarmup?: boolean } }
  | { type: 'SWEEP_ALERTS'; payload: { nowMs: number } }
  | { type: 'TOGGLE_DEMO_MODE'; payload: { isDemoMode: boolean; nowMs?: number } }
  | { type: 'SET_REPLAY_ACTIVE'; payload: { isReplaying: boolean } }
  | { type: 'SET_ALERT_VERDICT'; payload: { alertId: string; verdict: LabelVerdict } }
  | { type: 'SET_CAPTURE_STATUS'; payload: { status: CaptureStatus | null; error?: string | null } };

export interface TelemetryContextValue {
  state: TelemetryState;
  ingestFlows: (flows: FlowRecord[], isWarmup?: boolean) => void;
  retryConnection: () => void;
  toggleDemoMode: (on: boolean) => void;
  triggerDevReplay: () => Promise<void>;
  /** Dev-only: score N threat-fixture clones through POST /predict; returns the count scored. */
  sendThreatFlows: (count: number) => Promise<number>;
  refreshCaptureStatus?: () => Promise<CaptureStatus | null>;
  submitAlertVerdict?: (
    alertId: string,
    flowIds: string[],
    category: LabelCategory,
    operatorNote?: string
  ) => Promise<LabelApplyResult>;
}


