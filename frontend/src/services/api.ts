/**
 * HTTP ApiSource Service (Task 13-03-03)
 *
 * Implements HTTP client methods for Sentinel AI detection backend:
 *   - fetchHealth: GET /health with 2.5s timeout. Parses 200 (healthy) and 503 (degraded)
 *     with strict HealthResponse validation. Any other status/error throws (unreachable).
 *   - postPredictBatch: POST /predict with 1000 flow limit enforcement.
 *   - fetchBenchmarkSummary: loads benchmark JSON from public /data/.
 */

import type {
  BatchPredictResponse,
  CaptureStatus,
  EngineHealth,
  FlowInputRecord,
  LabelApplyResult,
  LabelCategory,
} from '../types';

export class ApiValidationError extends Error {
  public readonly status = 422;
  public readonly loc?: string;
  public readonly detailMsg?: string;

  constructor(message: string, loc?: string, detailMsg?: string) {
    super(message);
    this.name = 'ApiValidationError';
    this.loc = loc;
    this.detailMsg = detailMsg;
  }
}

/**
 * Validates that an unknown object has the complete, valid EngineHealth shape.
 */
export function validateEngineHealth(obj: unknown): EngineHealth | null {
  if (!obj || typeof obj !== 'object') {
    return null;
  }
  const candidate = obj as Record<string, unknown>;

  const validStatuses = ['healthy', 'unhealthy', 'degraded'];
  if (
    typeof candidate.status !== 'string' ||
    !validStatuses.includes(candidate.status)
  ) {
    return null;
  }

  if (typeof candidate.model_readiness !== 'boolean') {
    return null;
  }

  if (
    !candidate.models_loaded ||
    typeof candidate.models_loaded !== 'object' ||
    Array.isArray(candidate.models_loaded)
  ) {
    return null;
  }

  // Validate models_loaded dictionary contains booleans
  for (const val of Object.values(candidate.models_loaded as Record<string, unknown>)) {
    if (typeof val !== 'boolean') {
      return null;
    }
  }

  if (
    typeof candidate.uptime_seconds !== 'number' ||
    !Number.isFinite(candidate.uptime_seconds)
  ) {
    return null;
  }

  if (
    typeof candidate.timestamp !== 'string' ||
    candidate.timestamp.trim() === ''
  ) {
    return null;
  }

  return {
    status: candidate.status as 'healthy' | 'unhealthy' | 'degraded',
    model_readiness: candidate.model_readiness,
    models_loaded: candidate.models_loaded as Record<string, boolean>,
    uptime_seconds: candidate.uptime_seconds,
    timestamp: candidate.timestamp,
  };
}

/**
 * Fetches engine health probe from GET /health.
 * Timeout: 2.5s (2500ms) enforced via AbortController and combined with callerSignal.
 *
 * Behavior:
 *   - HTTP 200: validates and returns EngineHealth (healthy).
 *   - HTTP 503: inspects JSON body.detail. If it has a valid HealthResponse shape,
 *     returns it as degraded EngineHealth.
 *   - Any other HTTP status (e.g. 404, 500), unparseable body, timeout, or network
 *     error throws an error (indicating unreachable).
 */
export async function fetchHealth(
  callerSignal?: AbortSignal,
  baseUrl = ''
): Promise<EngineHealth> {
  const controller = new AbortController();
  const timeoutMs = 2500;
  let didTimeout = false;

  const timerId = setTimeout(() => {
    didTimeout = true;
    controller.abort(new Error(`Timeout: /health exceeded ${timeoutMs}ms`));
  }, timeoutMs);

  let onCallerAbort: (() => void) | null = null;
  if (callerSignal) {
    if (callerSignal.aborted) {
      clearTimeout(timerId);
      controller.abort(callerSignal.reason);
    } else {
      onCallerAbort = () => {
        clearTimeout(timerId);
        controller.abort(callerSignal.reason);
      };
      callerSignal.addEventListener('abort', onCallerAbort, { once: true });
    }
  }

  try {
    const url = `${baseUrl}/health`;
    const response = await fetch(url, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });

    // Case 1: HTTP 200 OK
    if (response.status === 200) {
      const body = await response.json();
      const validated = validateEngineHealth(body);
      if (!validated) {
        throw new Error('GET /health returned HTTP 200 but body failed schema validation');
      }
      return validated;
    }

    // Case 2: HTTP 503 Service Unavailable (possible degraded state)
    if (response.status === 503) {
      let body: unknown;
      try {
        body = await response.json();
      } catch {
        throw new Error('GET /health returned HTTP 503 with non-JSON or unparseable body');
      }

      // FastAPI HTTPException formats detail in body.detail
      const detail =
        body && typeof body === 'object' && 'detail' in body
          ? (body as { detail: unknown }).detail
          : body;

      const validated = validateEngineHealth(detail);
      if (validated) {
        return validated;
      }
      throw new Error(
        'GET /health returned HTTP 503 but body.detail does not match HealthResponse shape'
      );
    }

    // Case 3: Other non-OK status (404, 500, etc.)
    throw new Error(
      `GET /health returned unexpected HTTP status ${response.status}: ${response.statusText}`
    );
  } catch (err: any) {
    if (didTimeout) {
      throw new Error(`Timeout: GET /health exceeded ${timeoutMs}ms`);
    }
    throw err;
  } finally {
    clearTimeout(timerId);
    if (callerSignal && onCallerAbort) {
      callerSignal.removeEventListener('abort', onCallerAbort);
    }
  }
}

/**
 * Scores a batch of flow input records via POST /predict.
 * Limits batch size to 1000 per schemas.py BatchPredictRequest constraint.
 */
export async function postPredictBatch(
  flows: FlowInputRecord[],
  callerSignal?: AbortSignal,
  baseUrl = ''
): Promise<BatchPredictResponse> {
  if (flows.length === 0) {
    throw new Error('Cannot send empty flows batch: at least 1 flow record required');
  }

  if (flows.length > 1000) {
    throw new Error(
      `Batch size ${flows.length} exceeds maximum allowed limit of 1000 flows (schemas.py constraint)`
    );
  }

  const url = `${baseUrl}/predict`;
  const response = await fetch(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify({ flows }),
    signal: callerSignal,
  });

  if (response.status === 422) {
    let readable = 'Validation error';
    let locStr: string | undefined;
    let detailMsg: string | undefined;
    try {
      const errBody = await response.json();
      if (errBody && Array.isArray(errBody.detail) && errBody.detail.length > 0) {
        const first = errBody.detail[0];
        locStr = Array.isArray(first.loc) ? first.loc.join('.') : undefined;
        detailMsg = typeof first.msg === 'string' ? first.msg : undefined;
        if (locStr && detailMsg) {
          readable = `${locStr}: ${detailMsg}`;
        } else if (detailMsg) {
          readable = detailMsg;
        }
      }
    } catch {
      // Fallback if error body is unparseable
    }
    throw new ApiValidationError(readable, locStr, detailMsg);
  }

  if (!response.ok) {
    throw new Error(
      `POST /predict failed with HTTP ${response.status}: ${response.statusText}`
    );
  }

  const result = await response.json();
  if (!result || typeof result !== 'object' || !Array.isArray(result.predictions)) {
    throw new Error('POST /predict returned invalid BatchPredictResponse shape');
  }

  return result as BatchPredictResponse;
}

/**
 * Loads approved benchmark summary JSON from public /data/{name}.json.
 */
export async function fetchBenchmarkSummary(
  name: string,
  callerSignal?: AbortSignal
): Promise<any> {
  const response = await fetch(`/data/${name}.json`, {
    signal: callerSignal,
  });
  if (!response.ok) {
    throw new Error(`Failed to load benchmark ${name}: HTTP ${response.status}`);
  }
  return response.json();
}

function extractApiErrorDetail(body: unknown, fallback: string): string {
  if (!body || typeof body !== 'object') return fallback;
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: unknown; loc?: unknown };
    if (typeof first?.msg === 'string') return first.msg;
  }
  if (detail && typeof detail === 'object' && 'message' in detail) {
    const msg = (detail as { message?: unknown }).message;
    if (typeof msg === 'string' && msg.trim()) return msg;
  }
  return fallback;
}

const OPERATOR_TOKEN_STORAGE_KEY = 'ids.operator_token';
let inMemoryOperatorToken: string | null = null;

export function setOperatorToken(token: string | null): void {
  const normalized = token && token.trim() ? token.trim() : null;
  inMemoryOperatorToken = normalized;
  try {
    if (typeof sessionStorage !== 'undefined') {
      if (normalized) {
        sessionStorage.setItem(OPERATOR_TOKEN_STORAGE_KEY, normalized);
      } else {
        sessionStorage.removeItem(OPERATOR_TOKEN_STORAGE_KEY);
      }
    }
  } catch {
    // Ignore storage access errors in restricted browser contexts
  }
}

export function getOperatorToken(): string | null {
  if (inMemoryOperatorToken) return inMemoryOperatorToken;
  try {
    if (typeof sessionStorage !== 'undefined') {
      const stored = sessionStorage.getItem(OPERATOR_TOKEN_STORAGE_KEY);
      if (stored && stored.trim()) return stored.trim();
    }
  } catch {
    // Ignore storage access errors
  }
  return null;
}

export function getOperatorHeaders(): Record<string, string> {
  const token = getOperatorToken();
  return token ? { 'X-Operator-Token': token } : {};
}

export interface CollectorConfig {
  configured: boolean;
  destination_url: string | null;
  format: 'json' | 'cef';
  secret_preview: string;
  secret_rotated_at: string | null;
  updated_by: string | null;
  blocked_count: number;
}

export interface CollectorTestResult {
  ok: boolean;
  status: 'configured' | 'unconfigured' | 'reachable' | 'unreachable' | 'error' | 'blocked';
  destination_url?: string | null;
  format?: 'json' | 'cef';
  status_code?: number | null;
  detail?: string;
  operator_id?: string;
}

export interface SecretRotateResult {
  status: 'rotated';
  secret_preview: string;
  rotated_at: string;
  operator_id: string;
}

export interface BlockSourceResult {
  status: 'blocked';
  src_ip: string;
  alert_id: string | null;
  blocked_at: string;
  operator_id: string;
  reason: string;
}

/**
 * Fetches aggregate capture and operator-labeling counts from GET /capture/stats.
 */
export async function fetchCaptureStats(
  callerSignal?: AbortSignal,
  baseUrl = ''
): Promise<CaptureStatus> {
  const response = await fetch(`${baseUrl}/capture/stats`, {
    method: 'GET',
    headers: {
      Accept: 'application/json',
      ...getOperatorHeaders(),
    },
    signal: callerSignal,
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}: ${response.statusText}`;
    try {
      detail = extractApiErrorDetail(await response.json(), detail);
    } catch {
      // Ignore unparseable body
    }
    throw new Error(detail);
  }

  return (await response.json()) as CaptureStatus;
}

/**
 * Submits an alert-level operator verdict for all contributing flow_ids to POST /capture/labels.
 */
export async function postAlertLabels(
  payload: {
    flow_ids: string[];
    label_binary: 0 | 1;
    label_multiclass: LabelCategory;
    operator_note?: string;
  },
  callerSignal?: AbortSignal,
  baseUrl = ''
): Promise<LabelApplyResult> {
  const response = await fetch(`${baseUrl}/capture/labels`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      ...getOperatorHeaders(),
    },
    body: JSON.stringify(payload),
    signal: callerSignal,
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}: ${response.statusText}`;
    try {
      detail = extractApiErrorDetail(await response.json(), detail);
    } catch {
      // Ignore unparseable body
    }
    throw new Error(detail);
  }

  return (await response.json()) as LabelApplyResult;
}

async function postOperatorAction<T>(
  path: string,
  body?: unknown,
  callerSignal?: AbortSignal,
  baseUrl = ''
): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      ...getOperatorHeaders(),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: callerSignal,
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}: ${response.statusText}`;
    try {
      detail = extractApiErrorDetail(await response.json(), detail);
    } catch {
      // Ignore unparseable body
    }
    throw new Error(detail);
  }

  return (await response.json()) as T;
}

export function configureCollector(
  payload: { destination_url: string; format?: 'json' | 'cef' },
  callerSignal?: AbortSignal,
  baseUrl = ''
): Promise<CollectorConfig> {
  return postOperatorAction<CollectorConfig>('/actions/collector', payload, callerSignal, baseUrl);
}

export function testCollectorConnection(
  callerSignal?: AbortSignal,
  baseUrl = ''
): Promise<CollectorTestResult> {
  return postOperatorAction<CollectorTestResult>('/actions/collector/test', undefined, callerSignal, baseUrl);
}

export function rotateCollectorSecret(
  callerSignal?: AbortSignal,
  baseUrl = ''
): Promise<SecretRotateResult> {
  return postOperatorAction<SecretRotateResult>(
    '/actions/collector/rotate-secret',
    undefined,
    callerSignal,
    baseUrl
  );
}

export function blockSourceIp(
  payload: { src_ip: string; alert_id?: string; reason?: string },
  callerSignal?: AbortSignal,
  baseUrl = ''
): Promise<BlockSourceResult> {
  return postOperatorAction<BlockSourceResult>('/actions/block-source', payload, callerSignal, baseUrl);
}

