import { describe, it, expect } from 'vitest';
import { compareSeverity, worstSeverity } from './severitySort';
import type { Severity } from '../types';

describe('severitySort utility', () => {
  it('sorts descending as Threat -> Suspicious -> Safe', () => {
    const input: Severity[] = ['safe', 'threat', 'suspicious', 'safe', 'threat'];
    const sorted = [...input].sort((a, b) => compareSeverity(a, b, 'desc'));
    expect(sorted).toEqual(['threat', 'threat', 'suspicious', 'safe', 'safe']);
  });

  it('sorts ascending as Safe -> Suspicious -> Threat', () => {
    const input: Severity[] = ['safe', 'threat', 'suspicious'];
    const sorted = [...input].sort((a, b) => compareSeverity(a, b, 'asc'));
    expect(sorted).toEqual(['safe', 'suspicious', 'threat']);
  });

  it('determines worst severity correctly', () => {
    expect(worstSeverity([])).toBeNull();
    expect(worstSeverity(['safe', 'safe'])).toBe('safe');
    expect(worstSeverity(['safe', 'suspicious'])).toBe('suspicious');
    expect(worstSeverity(['safe', 'threat', 'suspicious'])).toBe('threat');
  });
});

