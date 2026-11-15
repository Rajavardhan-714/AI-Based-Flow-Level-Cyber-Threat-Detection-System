import { describe, it, expect, vi } from 'vitest';
import {
  formatProtocol,
  formatPlainMeaning,
  formatRelativeTime,
  computeP95,
  formatP95Latency,
  formatEngineStatus,
  formatStreamChip,
} from './formatters';
import type { EngineHealth } from '../types';

describe('Derived State & Formatters Service', () => {
  // -------------------------------------------------------------------------
  // formatProtocol
  // -------------------------------------------------------------------------
  describe('formatProtocol', () => {
    it('rule: formatProtocol maps 6 to TCP, 17 to UDP, 1 to ICMP, and schemas.py integer representation', () => {
      // schemas.py defines `protocol: int = Field(default=6, ge=0, le=255)`
      expect(formatProtocol(6)).toBe('TCP');
      expect(formatProtocol(17)).toBe('UDP');
      expect(formatProtocol(1)).toBe('ICMP');
    });

    it('rule: formatProtocol maps unknown protocol numbers to IP {number}', () => {
      expect(formatProtocol(47)).toBe('IP 47'); // GRE
      expect(formatProtocol(50)).toBe('IP 50'); // ESP
      expect(formatProtocol(0)).toBe('IP 0');
    });
  });

  // -------------------------------------------------------------------------
  // formatPlainMeaning
  // -------------------------------------------------------------------------
  describe('formatPlainMeaning', () => {
    it('rule: formatPlainMeaning only outputs derived facts, never attack types, hostnames, or encryption claims', () => {
      const meaning = formatPlainMeaning({ protocol: 6, dst_port: 443 });
      expect(meaning).toBe('TCP port 443 flow');
      // Verifying strict negative constraints:
      expect(meaning).not.toMatch(/https/i);
      expect(meaning).not.toMatch(/secure|encrypted|tls|ssl/i);
      expect(meaning).not.toMatch(/attack|dos|flood|scan|anomaly|threat/i);
      expect(meaning).not.toMatch(/\.com|\.org|localhost/i);
    });

    it('rule: formatPlainMeaning outputs {Protocol} flow for ICMP (protocol 1) and port 0', () => {
      expect(formatPlainMeaning({ protocol: 1, dst_port: 0 })).toBe('ICMP flow');
      expect(formatPlainMeaning({ protocol: 6, dst_port: 0 })).toBe('TCP flow');
      expect(formatPlainMeaning({ protocol: 17, dst_port: 0 })).toBe('UDP flow');
    });

    it('rule: formatPlainMeaning preserves sampleMeaning when isSample is true', () => {
      const sample = {
        protocol: 6,
        dst_port: 80,
        isSample: true,
        sampleMeaning: 'HTTP web traffic simulation',
      };
      expect(formatPlainMeaning(sample)).toBe('HTTP web traffic simulation');
    });
  });

  // -------------------------------------------------------------------------
  // formatRelativeTime
  // -------------------------------------------------------------------------
  describe('formatRelativeTime', () => {
    it('rule: formatRelativeTime handles < 5s ago, seconds ago, and minutes ago with client clock offset', () => {
      const nowMs = 1_700_000_100_000;
      const offsetMs = 0;

      // 2 seconds ago -> "< 5s ago"
      expect(formatRelativeTime(1_700_000_098, offsetMs, nowMs)).toBe('< 5s ago');

      // 10 seconds ago -> "10s ago"
      expect(formatRelativeTime(1_700_000_090, offsetMs, nowMs)).toBe('10s ago');

      // 120 seconds ago -> "2m ago"
      expect(formatRelativeTime(1_700_000_100 - 120, offsetMs, nowMs)).toBe('2m ago');
    });

    it('rule: formatRelativeTime applies clientClockOffsetMs correctly without negative elapsed times', () => {
      const nowMs = 1_700_000_100_000;
      // Server clock is 5000ms ahead of client
      const offsetMs = -5000;
      // Server reported event at 1_700_000_102, but with -5000ms offset it corresponds to 1_700_000_097 client ms
      // Elapsed is 3s -> "< 5s ago"
      expect(formatRelativeTime(1_700_000_102, offsetMs, nowMs)).toBe('< 5s ago');

      // Future event clamps elapsed to 0 -> "< 5s ago"
      expect(formatRelativeTime(1_700_000_200, 0, nowMs)).toBe('< 5s ago');
    });
  });

  // -------------------------------------------------------------------------
  // formatP95Latency
  // -------------------------------------------------------------------------
  describe('formatP95Latency & computeP95', () => {
    it('rule: formatP95Latency returns null on empty array or all-filtered array', () => {
      expect(formatP95Latency([])).toBeNull();
      expect(formatP95Latency([NaN, -1, -100])).toBeNull();
    });

    it('rule: formatP95Latency returns calibration state when valid samples are fewer than calibration count (10)', () => {
      const few = [12, 14, 15, 11, 10]; // 5 samples
      expect(formatP95Latency(few)).toBe('Calibrating (5/100)');

      // Overload check with null latency
      expect(formatP95Latency(null, 5)).toBe('Calibrating (5/100)');
    });

    it('rule: formatP95Latency filters NaN and negative values', () => {
      // 10 valid positive numbers + 3 invalid
      const mixed = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, NaN, -5, -99];
      expect(formatP95Latency(mixed)).toBe('100 ms');
    });

    it('rule: computeP95 calculates correct p95 on a known list of 20 elements', () => {
      // 20 items: 1..20. 0.95 * 20 = 19. 0-indexed index = 19 - 1 = 18. Value at sorted[18] is 19.
      const latencies = Array.from({ length: 20 }, (_, i) => i + 1);
      const p95 = computeP95(latencies);
      expect(p95).toBe(19);
      expect(formatP95Latency(latencies)).toBe('19 ms');
    });
  });

  // -------------------------------------------------------------------------
  // formatEngineStatus
  // -------------------------------------------------------------------------
  describe('formatEngineStatus', () => {
    it('rule: formatEngineStatus covers every (connection, reason) combination in DESIGN.md table', () => {
      // 1. Loading
      expect(formatEngineStatus('loading')).toBe('Engine: Loading');
      expect(formatEngineStatus('loading', null)).toBe('Engine: Loading');

      // 2. Connected
      expect(formatEngineStatus('connected')).toBe('Engine: Connected');
      expect(formatEngineStatus('connected', null)).toBe('Engine: Connected');

      // 3. Disconnected + thresholds_unavailable -> "Engine: Connected" (Top Bar Truth Rule)
      expect(formatEngineStatus('disconnected', 'thresholds_unavailable')).toBe('Engine: Connected');

      // 4. Disconnected + degraded -> "Engine: Degraded"
      expect(formatEngineStatus('disconnected', 'degraded')).toBe('Engine: Degraded');

      // 5. Disconnected + unreachable -> "Engine: Disconnected"
      expect(formatEngineStatus('disconnected', 'unreachable')).toBe('Engine: Disconnected');
      expect(formatEngineStatus('disconnected', null)).toBe('Engine: Disconnected');
      expect(formatEngineStatus('disconnected', undefined)).toBe('Engine: Disconnected');
    });
  });

  // -------------------------------------------------------------------------
  // formatStreamChip
  // -------------------------------------------------------------------------
  describe('formatStreamChip', () => {
    it('rule: formatStreamChip returns Active only when connected AND health is healthy', () => {
      const healthyHealth: EngineHealth = {
        status: 'healthy',
        model_readiness: true,
        models_loaded: { xgb: true, ueba: true },
        uptime_seconds: 100,
        timestamp: '2026-11-09T08:00:00Z',
      };

      expect(formatStreamChip(healthyHealth, 'connected')).toEqual({
        label: 'Live Alert Stream: Active',
        active: true,
      });

      // Degraded engine
      const degradedHealth: EngineHealth = {
        ...healthyHealth,
        status: 'degraded',
      };
      expect(formatStreamChip(degradedHealth, 'connected')).toEqual({
        label: 'Live Alert Stream: Inactive',
        active: false,
      });

      // Disconnected connection
      expect(formatStreamChip(healthyHealth, 'disconnected')).toEqual({
        label: 'Live Alert Stream: Inactive',
        active: false,
      });

      // Null health
      expect(formatStreamChip(null, 'connected')).toEqual({
        label: 'Live Alert Stream: Inactive',
        active: false,
      });
    });
  });

  // -------------------------------------------------------------------------
  // Purity check (no Date.now() or Math.random())
  // -------------------------------------------------------------------------
  it('rule: no function reads Date.now() or Math.random() (time is always an argument)', () => {
    const dateSpy = vi.spyOn(Date, 'now');
    const mathSpy = vi.spyOn(Math, 'random');

    formatProtocol(6);
    formatPlainMeaning({ protocol: 6, dst_port: 443 });
    formatRelativeTime(1000, 0, 2000);
    computeP95([1, 2, 3]);
    formatP95Latency([1, 2, 3]);
    formatEngineStatus('connected');
    formatStreamChip(null, 'disconnected');

    expect(dateSpy).not.toHaveBeenCalled();
    expect(mathSpy).not.toHaveBeenCalled();

    dateSpy.mockRestore();
    mathSpy.mockRestore();
  });
});
