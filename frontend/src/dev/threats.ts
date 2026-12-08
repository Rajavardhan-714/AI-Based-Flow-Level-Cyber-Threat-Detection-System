/**
 * Threat Traffic Generator (dev-only)
 *
 * Builds a batch of uniquely-identified threat flows for POST /predict from the
 * approved fixture. "Threat" is taken from the fixture provenance's recorded
 * `expected_class`, never guessed at runtime.
 *
 * Safety rules kept intact:
 *   - Every clone keeps its `flow-sample-` prefix, so the service downgrades it
 *     to `demo` and it can never become training truth.
 *   - Each clone gets a fresh flow_id suffix, so repeated sends never collapse
 *     onto one row (and the capture store still records every send).
 *   - Timestamps are staggered two seconds apart and end at "now".
 */

import type { FlowInputRecord } from '../types';
import { loadSampleFlowsFixture } from './replay';

export const MAX_THREAT_BATCH = 100;
export const THREAT_TIMESTAMP_SPACING_SECONDS = 2;

export interface ProvenanceRow {
  flow_id: string;
  expected_class: string;
}

export interface ProvenanceDocument {
  rows?: ProvenanceRow[];
}

/** Clamps a requested send count into the supported 1–100 range. */
export function clampThreatCount(count: number): number {
  if (!Number.isFinite(count)) return 1;
  return Math.min(MAX_THREAT_BATCH, Math.max(1, Math.trunc(count)));
}

/**
 * Returns the fixture flows whose provenance `expected_class` is `Threat`,
 * preserving fixture order.
 */
export function selectThreatFlows(
  flows: FlowInputRecord[],
  rows: ProvenanceRow[]
): FlowInputRecord[] {
  const threatIds = new Set(
    rows.filter((row) => row.expected_class === 'Threat').map((row) => row.flow_id)
  );
  return flows.filter(
    (flow) => flow.flow_id !== undefined && threatIds.has(flow.flow_id)
  );
}

export interface ThreatBatchOptions {
  nowSeconds?: number;
  /** Unique tag so repeated sends never collide on flow_id. */
  runTag?: string;
}

/**
 * Cycles the threat fixtures to exactly `count` clones with unique flow ids,
 * staggered timestamps ending at `nowSeconds`.
 */
export function buildThreatBatch(
  threatFlows: FlowInputRecord[],
  count: number,
  options: ThreatBatchOptions = {}
): FlowInputRecord[] {
  if (threatFlows.length === 0) {
    throw new Error('The approved fixture contains no threat flows to send.');
  }

  const total = clampThreatCount(count);
  const nowSeconds = options.nowSeconds ?? Date.now() / 1000;
  const runTag = options.runTag ?? `${Date.now()}`;

  return Array.from({ length: total }, (_, index) => {
    const base = threatFlows[index % threatFlows.length];
    const baseId = base.flow_id ?? 'flow-sample-threat';
    return {
      ...base,
      flow_id: `${baseId}-t${runTag}-${index + 1}`,
      timestamp: nowSeconds - (total - 1 - index) * THREAT_TIMESTAMP_SPACING_SECONDS,
    };
  });
}

/** Lazily loads the provenance rows recorded alongside the approved fixture. */
export async function loadThreatProvenanceRows(): Promise<ProvenanceRow[]> {
  const provenanceModule = await import('./fixtures/sample_flows_provenance.json');
  const document = (provenanceModule.default ?? provenanceModule) as ProvenanceDocument;
  return Array.isArray(document.rows) ? document.rows : [];
}

/** Lazily loads only the threat-classified flows from the approved fixture. */
export async function loadThreatFixtureFlows(): Promise<FlowInputRecord[]> {
  const [flows, rows] = await Promise.all([
    loadSampleFlowsFixture(),
    loadThreatProvenanceRows(),
  ]);
  return selectThreatFlows(flows, rows);
}
