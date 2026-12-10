/**
 * WebSocket /stream?mode=push Client (Phase 24 — STREAM-UI-02)
 *
 * Subscribes to autonomous flow_batch push frames and heartbeats with
 * exponential-backoff reconnect, falling back cleanly to HealthPoller when
 * WebSocket is unavailable or disconnected.
 */

import type { FlowRecord, PredictionResponse } from '../types';
import { formatPlainMeaning } from './formatters';

export type StreamSocketStatus = 'connecting' | 'open' | 'closed';

export interface StreamClientOptions {
  url?: string;
  onFlows: (flows: FlowRecord[]) => void;
  onHeartbeat?: (ts: string, correlationId: string) => void;
  onStatusChange?: (status: StreamSocketStatus) => void;
  baseReconnectMs?: number;
  maxReconnectMs?: number;
  webSocketFactory?: (url: string) => WebSocket;
}

export interface StreamClient {
  start: () => void;
  stop: () => void;
}

export function defaultStreamUrl(): string {
  if (typeof window === 'undefined' || !window.location) {
    return 'ws://localhost:8000/stream?mode=push&heartbeat_s=15';
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}/stream?mode=push&heartbeat_s=15`;
}

export function toFlowRecords(
  predictions: PredictionResponse[],
  nowMs: number
): FlowRecord[] {
  return predictions.map((p) => ({
    flow_id: p.flow_id,
    timestamp: p.timestamp,
    clientReceivedMs: nowMs,
    src_ip: p.src_ip,
    src_port: p.src_port,
    dst_ip: p.dst_ip,
    dst_port: p.dst_port,
    protocol: p.protocol,
    duration: p.duration,
    fused_risk: p.fused_risk,
    xgb_prob: p.xgb_prob,
    ueba_risk: p.ueba_risk,
    is_threat: p.is_threat,
    latency_ms: p.latency_ms,
    plainMeaning: formatPlainMeaning({
      protocol: p.protocol,
      dst_port: p.dst_port,
    }),
    isSample: false,
  }));
}

export function createStreamClient(options: StreamClientOptions): StreamClient {
  const {
    url = defaultStreamUrl(),
    onFlows,
    onHeartbeat,
    onStatusChange,
    baseReconnectMs = 1000,
    maxReconnectMs = 15000,
    webSocketFactory = (target) => new WebSocket(target),
  } = options;

  let socket: WebSocket | null = null;
  let stopped = false;
  let attempt = 0;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

  const clearTimer = () => {
    if (reconnectTimer !== null) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
  };

  const scheduleReconnect = () => {
    if (stopped) return;
    clearTimer();
    const delay = Math.min(maxReconnectMs, baseReconnectMs * 2 ** attempt);
    attempt += 1;
    reconnectTimer = setTimeout(() => {
      connect();
    }, delay);
  };

  const connect = () => {
    if (stopped) return;
    onStatusChange?.('connecting');
    try {
      socket = webSocketFactory(url);
    } catch {
      onStatusChange?.('closed');
      scheduleReconnect();
      return;
    }

    socket.onopen = () => {
      attempt = 0;
      onStatusChange?.('open');
    };

    socket.onmessage = (event: MessageEvent) => {
      try {
        const msg = JSON.parse(String(event.data));
        if (!msg || typeof msg !== 'object') return;
        if (msg.type === 'heartbeat') {
          onHeartbeat?.(String(msg.ts ?? ''), String(msg.correlation_id ?? ''));
          return;
        }
        if (msg.type === 'flow_batch' && Array.isArray(msg.flows)) {
          const records = toFlowRecords(msg.flows as PredictionResponse[], Date.now());
          if (records.length > 0) {
            onFlows(records);
          }
        }
      } catch {
        // Ignore malformed frames cleanly
      }
    };

    socket.onerror = () => {
      onStatusChange?.('closed');
    };

    socket.onclose = () => {
      onStatusChange?.('closed');
      scheduleReconnect();
    };
  };

  return {
    start: () => {
      stopped = false;
      connect();
    },
    stop: () => {
      stopped = true;
      clearTimer();
      if (socket) {
        try {
          socket.close();
        } catch {
          // Ignore close errors
        }
        socket = null;
      }
    },
  };
}
