/**
 * Honest action gating.
 *
 * Sentinel AI has no endpoint for Mark as safe, Block source, Isolate host,
 * Approve, Test Connection, or Reset API Secret. Those controls must never
 * pretend to work. Outside Demo Mode they render disabled with a plain reason.
 * In Demo Mode they are enabled only to demonstrate the flow and must report
 * the sample-data notice instead of mutating any real state.
 */

export const NOT_CONNECTED_REASON = 'Not connected to your network yet';

export const SAMPLE_ACTION_NOTE =
  'Sample data: this action is not connected to your network.';

/**
 * Returns the disabled reason for an endpoint-less action.
 * `undefined` means the control may be enabled (Demo Mode only).
 */
export function gateReason(isDemoMode: boolean): string | undefined {
  return isDemoMode ? undefined : NOT_CONNECTED_REASON;
}
