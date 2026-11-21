import { describe, it, expect, vi } from 'vitest';
import {
  formatProtocol,
  formatPlainMeaning,
  formatRelativeTime,
  computeP95,
  formatP95Latency,
  formatEngineStatus,
  formatStreamChip,
  computeClockOffsetMs,
  mapPredictionToFlowRecord,
  formatPort,
  formatEncryptionChip,
  isLikelyEncrypted,
} from './formatters';
import type { EngineHealth, FlowInputRecord, PredictionResponse, ThresholdConfig } from '../types';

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

    it('rule: replay protocol shows "TCP (assumed)"', () => {
      expect(formatProtocol(6, true)).toBe('TCP (assumed)');
      expect(formatProtocol(17, true)).toBe('TCP (assumed)');
      expect(formatProtocol(1, true)).toBe('TCP (assumed)');
    });
  });

  // -------------------------------------------------------------------------
  // formatPort & Encryption Chip
  // -------------------------------------------------------------------------
  describe('formatPort and Encryption Chip rules', () => {
    it('rule: port 0 shows n/a', () => {
      expect(formatPort(0)).toBe('n/a');
      expect(formatPort(80)).toBe('80');
      expect(formatPort(443)).toBe('443');
      expect(formatPort(8080)).toBe('8080');
    });

    it('rule: the encryption chip rule: only when port is truly 443 and flow is not simulated', () => {
      // True live 443 flow -> chip shown
      expect(formatEncryptionChip(443, false)).toBe('Likely encrypted (based on port 443)');
      expect(isLikelyEncrypted(443, false)).toBe(true);

      // Replay / sample flow with port 443 -> hidden (null)
      expect(formatEncryptionChip(443, true)).toBeNull();
      expect(isLikelyEncrypted(443, true)).toBe(false);

      // Non-443 live flow -> hidden (null)
      expect(formatEncryptionChip(80, false)).toBeNull();
      expect(isLikelyEncrypted(80, false)).toBe(false);

      // Port 0 flow -> hidden (null)
      expect(formatEncryptionChip(0, false)).toBeNull();
      expect(isLikelyEncrypted(0, false)).toBe(false);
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

    it('rule: formatPlainMeaning uses "TCP (assumed)" for simulated flow when sampleMeaning is absent', () => {
      const replayFlow = {
        protocol: 6,
        dst_port: 443,
        isSample: true,
      };
      expect(formatPlainMeaning(replayFlow)).toBe('TCP (assumed) port 443 flow');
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

    it('rule: formatP95Latency returns calibration state with denominator 10 when valid samples are fewer than calibration count (10)', () => {
      const few = [12, 14, 15, 11, 10]; // 5 samples
      expect(formatP95Latency(few)).toBe('Calibrating (5/10)');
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
    it('rule: formatStreamChip returns Engine reachable only when connected AND health is healthy', () => {
      const healthyHealth: EngineHealth = {
        status: 'healthy',
        model_readiness: true,
        models_loaded: { xgb: true, ueba: true },
        uptime_seconds: 100,
        timestamp: '2026-11-09T08:00:00Z',
      };

      expect(formatStreamChip(healthyHealth, 'connected')).toEqual({
        label: 'Engine reachable',
        active: true,
      });

      // Degraded engine
      const degradedHealth: EngineHealth = {
        ...healthyHealth,
        status: 'degraded',
      };
      expect(formatStreamChip(degradedHealth, 'connected')).toEqual({
        label: 'Engine unreachable',
        active: false,
      });

      // Disconnected connection
      expect(formatStreamChip(healthyHealth, 'disconnected')).toEqual({
        label: 'Engine unreachable',
        active: false,
      });

      // Null health
      expect(formatStreamChip(null, 'connected')).toEqual({
        label: 'Engine unreachable',
        active: false,
      });
    });
  });

  // -------------------------------------------------------------------------
  // computeClockOffsetMs
  // -------------------------------------------------------------------------
  describe('computeClockOffsetMs', () => {
    it('rule: clock offset NaN = 0 and out-of-range values clamped', () => {
      const nowMs = 1_700_000_100_000;

      // 1. Invalid / unparseable timestamp -> rawOffset is NaN -> returns 0
      expect(computeClockOffsetMs('invalid-date', 0, nowMs)).toBe(0);

      // 2. Normal timestamp (5 seconds server delay, 200ms RTT)
      // serverMs = nowMs - 5000; rawOffset = nowMs - (nowMs - 5000) - 100 = 4900
      const validIso = new Date(nowMs - 5000).toISOString();
      expect(computeClockOffsetMs(validIso, 200, nowMs)).toBe(4900);

      // 3. Extreme future timestamp (> +300s): clamps to -300_000 ms
      const extremeFuture = new Date(nowMs + 400_000).toISOString();
      expect(computeClockOffsetMs(extremeFuture, 0, nowMs)).toBe(-300_000);

      // 4. Extreme past timestamp (> -300s): clamps to +300_000 ms
      const extremePast = new Date(nowMs - 400_000).toISOString();
      expect(computeClockOffsetMs(extremePast, 0, nowMs)).toBe(300_000);
    });
  });

  // -------------------------------------------------------------------------
  // mapPredictionToFlowRecord
  // -------------------------------------------------------------------------
  describe('mapPredictionToFlowRecord', () => {
    const basePred: PredictionResponse = {
      flow_id: 'pred-1',
      src_ip: '198.51.100.10',
      dst_ip: '198.51.100.200',
      src_port: 54321,
      dst_port: 443,
      protocol: 6,
      timestamp: 1_700_000_000,
      duration: 0.12,
      xgb_prob: 0.8,
      ueba_risk: 0.7,
      fused_risk: 0.75,
      is_threat: false,
      latency_ms: 12.3,
    };
    const baseInput: FlowInputRecord = {
      flow_id: 'pred-1',
      src_ip: '198.51.100.10',
      dst_ip: '198.51.100.200',
      src_port: 54321,
      dst_port: 443,
      protocol: 6,
    };

    it('rule: mapPredictionToFlowRecord leaves severity undefined when thresholds are null', () => {
      const record = mapPredictionToFlowRecord(basePred, baseInput, null, 1_700_000_000_100);
      expect(record.severity).toBeUndefined();
      expect(record.plainMeaning).toBe('TCP port 443 flow');
    });

    it('rule: mapPredictionToFlowRecord assigns threat, suspicious, or safe when thresholds are present', () => {
      const thresholds: ThresholdConfig = {
        decision_threshold: 0.45,
        suspicious_lower_bound: 0.35,
      };

      // Threat by exact fused_risk == decision_threshold (0.45)
      const threatExactRec = mapPredictionToFlowRecord(
        { ...basePred, fused_risk: 0.45, is_threat: false },
        baseInput,
        thresholds,
        1_000
      );
      expect(threatExactRec.severity).toBe('threat');

      // Threat by fused_risk > 0.45
      const threatRec = mapPredictionToFlowRecord(
        { ...basePred, fused_risk: 0.5 },
        baseInput,
        thresholds,
        1_000
      );
      expect(threatRec.severity).toBe('threat');

      // Threat by is_threat true
      const threatFlagRec = mapPredictionToFlowRecord(
        { ...basePred, fused_risk: 0.1, is_threat: true },
        baseInput,
        thresholds,
        1_000
      );
      expect(threatFlagRec.severity).toBe('threat');

      // Suspicious by exact fused_risk == suspicious_lower_bound (0.35)
      const suspExactRec = mapPredictionToFlowRecord(
        { ...basePred, fused_risk: 0.35, is_threat: false },
        baseInput,
        thresholds,
        1_000
      );
      expect(suspExactRec.severity).toBe('suspicious');

      // Suspicious
      const suspRec = mapPredictionToFlowRecord(
        { ...basePred, fused_risk: 0.4, is_threat: false },
        baseInput,
        thresholds,
        1_000
      );
      expect(suspRec.severity).toBe('suspicious');

      // Safe
      const safeRec = mapPredictionToFlowRecord(
        { ...basePred, fused_risk: 0.2, is_threat: false },
        baseInput,
        thresholds,
        1_000
      );
      expect(safeRec.severity).toBe('safe');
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
    computeClockOffsetMs('2026-11-16T08:00:00Z', 100, 1_700_000_000_000);
    mapPredictionToFlowRecord(
      {
        flow_id: '1',
        src_ip: '1.1.1.1',
        dst_ip: '2.2.2.2',
        src_port: 1,
        dst_port: 2,
        protocol: 6,
        timestamp: 1,
        duration: 1,
        xgb_prob: 0,
        ueba_risk: 0,
        fused_risk: 0,
        is_threat: false,
        latency_ms: 1,
      },
      {},
      null,
      1_700_000_000_000
    );

    expect(dateSpy).not.toHaveBeenCalled();
    expect(mathSpy).not.toHaveBeenCalled();

    dateSpy.mockRestore();
    mathSpy.mockRestore();
  });
});
