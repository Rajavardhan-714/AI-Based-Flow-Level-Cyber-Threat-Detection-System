import type { Severity } from '../types';

const SEVERITY_WEIGHT: Record<Severity, number> = {
  threat: 3,
  suspicious: 2,
  safe: 1,
};

/**
 * Compare two severities.
 * Default 'desc' puts threat first (Threat -> Suspicious -> Safe).
 */
export function compareSeverity(a: Severity, b: Severity, order: 'desc' | 'asc' = 'desc'): number {
  const diff = SEVERITY_WEIGHT[a] - SEVERITY_WEIGHT[b];
  return order === 'desc' ? -diff : diff;
}

/**
 * Returns the worst severity from a collection.
 * Threat > Suspicious > Safe. Returns null for empty arrays.
 */
export function worstSeverity(severities: Severity[]): Severity | null {
  if (severities.length === 0) return null;
  if (severities.includes('threat')) return 'threat';
  if (severities.includes('suspicious')) return 'suspicious';
  return 'safe';
}

