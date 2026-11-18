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
  EngineHealth,
  FlowInputRecord,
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

