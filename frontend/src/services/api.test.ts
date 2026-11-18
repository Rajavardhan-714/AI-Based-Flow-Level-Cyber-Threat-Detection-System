import { describe, it, expect, vi, afterEach } from 'vitest';
import { ApiValidationError, fetchHealth, postPredictBatch, fetchBenchmarkSummary } from './api';
import type { EngineHealth, FlowInputRecord } from '../types';

describe('HTTP ApiSource Service', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  // -------------------------------------------------------------------------
  // fetchHealth tests
  // -------------------------------------------------------------------------
  it('rule: 200 with valid healthy body returns EngineHealth healthy', async () => {
    const mockHealth: EngineHealth = {
      status: 'healthy',
      model_readiness: true,
      models_loaded: { xgb: true, ueba: true },
      uptime_seconds: 120.5,
      timestamp: '2026-11-16T08:00:00Z',
    };

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        status: 200,
        ok: true,
        json: async () => mockHealth,
      })
    );

    const result = await fetchHealth();
    expect(result.status).toBe('healthy');
    expect(result.model_readiness).toBe(true);
    expect(result.uptime_seconds).toBe(120.5);
  });

  it('rule: 503 with a valid degraded body = degraded', async () => {
    const degradedHealth: EngineHealth = {
      status: 'degraded',
      model_readiness: false,
      models_loaded: { xgb: true, ueba: false },
      uptime_seconds: 45.2,
      timestamp: '2026-11-16T08:00:00Z',
    };

    // FastAPI returns {"detail": HealthResponse} on 503 HTTPException
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        status: 503,
        ok: false,
        statusText: 'Service Unavailable',
        json: async () => ({ detail: degradedHealth }),
      })
    );

    const result = await fetchHealth();
    expect(result.status).toBe('degraded');
    expect(result.model_readiness).toBe(false);
    expect(result.models_loaded.ueba).toBe(false);
  });

  it('rule: 503 with garbage = unreachable', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        status: 503,
        ok: false,
        statusText: 'Service Unavailable',
        json: async () => ({ detail: 'Inference pipeline not initialized.' }), // plain string, not HealthResponse
      })
    );

    await expect(fetchHealth()).rejects.toThrow();

    // Also test completely unparseable body
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        status: 503,
        ok: false,
        statusText: 'Service Unavailable',
        json: async () => {
          throw new Error('Unexpected token');
        },
      })
    );

    await expect(fetchHealth()).rejects.toThrow();
  });

  it('rule: 404/500 = unreachable', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        status: 404,
        ok: false,
        statusText: 'Not Found',
      })
    );
    await expect(fetchHealth()).rejects.toThrow(/404/);

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        status: 500,
        ok: false,
        statusText: 'Internal Server Error',
      })
    );
    await expect(fetchHealth()).rejects.toThrow(/500/);
  });

  it('rule: network error = unreachable', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockRejectedValue(new Error('Network connection failed'))
    );
    await expect(fetchHealth()).rejects.toThrow('Network connection failed');
  });

  it('rule: timeout = unreachable', async () => {
    vi.useFakeTimers();

    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((_url, options) => {
        return new Promise((_, reject) => {
          if (options?.signal) {
            options.signal.addEventListener('abort', () => {
              reject(new Error('Timeout: GET /health exceeded 2500ms'));
            });
          }
        });
      })
    );

    const assertion = expect(fetchHealth()).rejects.toThrow(/Timeout:.*exceeded 2500ms/);
    await vi.advanceTimersByTimeAsync(2501);
    await assertion;
  });

  // -------------------------------------------------------------------------
  // postPredictBatch tests
  // -------------------------------------------------------------------------
  it('rule: postPredictBatch rejects batches larger than 1000 before sending', async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal('fetch', fetchSpy);

    const overLimit: FlowInputRecord[] = Array.from({ length: 1001 }, (_, i) => ({
      flow_id: `f-${i}`,
      src_ip: '198.51.100.1',
    }));

    await expect(postPredictBatch(overLimit)).rejects.toThrow(
      /exceeds maximum allowed limit of 1000 flows/
    );
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('rule: postPredictBatch rejects empty flows array before sending without network call', async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal('fetch', fetchSpy);

    await expect(postPredictBatch([])).rejects.toThrow(
      /Cannot send empty flows batch/
    );
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('rule: postPredictBatch on HTTP 422 throws ApiValidationError with joined loc and msg', async () => {
    const pydanticErrorBody = {
      detail: [
        {
          type: 'int_parsing',
          loc: ['body', 'BatchPredictRequest', 'flows', 0, 'src_port'],
          msg: 'Input should be a valid integer, unable to parse string as an integer',
          input: 'not_an_int_value',
        },
        {
          type: 'value_error',
          loc: ['body', 'FlowInputRecord'],
          msg: "Payload with 'flows' key must be processed as a batch request.",
          input: { flows: [] },
        },
      ],
    };

    const fetchSpy = vi.fn().mockResolvedValue({
      ok: false,
      status: 422,
      statusText: 'Unprocessable Entity',
      json: async () => pydanticErrorBody,
    });
    vi.stubGlobal('fetch', fetchSpy);

    const input: FlowInputRecord[] = [{ flow_id: 'test-1', src_port: 0 }];

    let thrown: unknown;
    try {
      await postPredictBatch(input);
    } catch (err) {
      thrown = err;
    }

    expect(thrown).toBeInstanceOf(ApiValidationError);
    const valErr = thrown as ApiValidationError;
    expect(valErr.status).toBe(422);
    expect(valErr.message).toBe(
      'body.BatchPredictRequest.flows.0.src_port: Input should be a valid integer, unable to parse string as an integer'
    );
    // UI-facing text must never contain raw FastAPI/Pydantic error objects or [object Object]
    expect(valErr.message).not.toContain('[object Object]');
    expect(valErr.message).not.toContain('"type": "int_parsing"');
  });

  it('rule: fetchBenchmarkSummary loads benchmark JSON', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({ benchmark_name: 'test' }),
      })
    );

    const result = await fetchBenchmarkSummary('test_benchmark');
    expect(result.benchmark_name).toBe('test');
  });
});

