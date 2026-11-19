/**
 * Dev Replay Utility (Task 13-03-03)
 *
 * Implements deterministic dev fixture replay:
 *   - Shallow-clones fixture rows (never mutates the imported fixture)
 *   - Re-bases timestamps to current wall clock: nowSeconds - ((total - idx) * 2)
 *   - Splits into batches of at most 1000 flows (schemas.py limit)
 *   - Posts to postPredictBatch
 *   - Maps predictions to typed FlowRecords with isSample: true
 */

import type {
  FlowInputRecord,
  FlowRecord,
  ThresholdConfig,
} from '../types';
import { postPredictBatch } from '../services/api';
import { mapPredictionToFlowRecord } from '../services/formatters';

/**
 * Re-bases fixture timestamps to current wall clock by applying a single constant shift.
 * Shifts all flows so that the final flow lands at `nowSeconds`, preserving all
 * inter-flow relative gaps exactly.
 * Pure function: shallow-clones every record, never mutates input array or objects.
 */
export function rebaseFlowTimestamps(
  flows: FlowInputRecord[],
  nowSeconds: number = Date.now() / 1000
): FlowInputRecord[] {
  if (flows.length === 0) return [];
  const lastTs = flows[flows.length - 1].timestamp ?? nowSeconds;
  const shift = nowSeconds - lastTs;
  return flows.map((flow) => ({
    ...flow,
    timestamp: (flow.timestamp ?? 0) + shift,
  }));
}

/**
 * Splits flows into chunks of at most maxChunkSize (default 1000).
 * Rejects with error if maxChunkSize > 1000 per schemas.py limit.
 */
export function chunkFlows<T>(flows: T[], maxChunkSize = 1000): T[][] {
  if (maxChunkSize > 1000) {
    throw new Error(
      `Cannot create chunks larger than 1000 flows (schemas.py BatchPredictRequest limit: ${maxChunkSize})`
    );
  }
  const chunks: T[][] = [];
  for (let i = 0; i < flows.length; i += maxChunkSize) {
    chunks.push(flows.slice(i, i + maxChunkSize));
  }
  return chunks;
}

export interface ReplayOptions {
  flows: FlowInputRecord[];
  thresholds: ThresholdConfig | null;
  postBatchFn?: typeof postPredictBatch;
  nowSeconds?: number;
  signal?: AbortSignal;
}

/**
 * Runs replay for the provided flows:
 *   1. Re-bases timestamps
 *   2. Chunks flows into batches <= 1000
 *   3. Posts batches and maps predictions to FlowRecords with isSample = true
 */
export async function runReplay(options: ReplayOptions): Promise<FlowRecord[]> {
  const {
    flows,
    thresholds,
    postBatchFn = postPredictBatch,
    nowSeconds = Date.now() / 1000,
    signal,
  } = options;

  if (flows.length === 0) {
    return [];
  }

  // 1. Re-base timestamps without mutating input
  const rebased = rebaseFlowTimestamps(flows, nowSeconds);

  // 2. Chunk into batches <= 1000
  const batches = chunkFlows(rebased, 1000);

  const allRecords: FlowRecord[] = [];

  for (const batch of batches) {
    if (batch.length === 0) {
      continue;
    }
    const clientReceivedMs = Date.now();
    const batchResponse = await postBatchFn(batch, signal);

    // Map each prediction back to FlowRecord with isSample = true
    const mapped = batchResponse.predictions.map((pred, i) => {
      const input = batch[i] ?? {};
      return mapPredictionToFlowRecord(
        pred,
        input,
        thresholds,
        clientReceivedMs,
        /* isSample */ true
      );
    });

    allRecords.push(...mapped);
  }

  return allRecords;
}

/**
 * Lazily loads sample_flows.json fixture in DEV mode.
 */
export async function loadSampleFlowsFixture(): Promise<FlowInputRecord[]> {
  const fixtureModule = await import('./fixtures/sample_flows.json');
  const raw = (fixtureModule.default ?? fixtureModule) as FlowInputRecord[];
  return raw;
}

