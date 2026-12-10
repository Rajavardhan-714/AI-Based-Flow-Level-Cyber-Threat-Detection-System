import { afterEach, describe, expect, it, vi } from 'vitest';
import { createStreamClient } from './streamClient';

class FakeWebSocket {
  public onopen: (() => void) | null = null;
  public onmessage: ((ev: MessageEvent) => void) | null = null;
  public onerror: (() => void) | null = null;
  public onclose: (() => void) | null = null;
  public closed = false;

  constructor(public readonly url: string) {}

  close() {
    this.closed = true;
  }
}

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe('streamClient (STREAM-UI-02)', () => {
  it('parses flow_batch frames into FlowRecord[] and handles heartbeats', () => {
    const sockets: FakeWebSocket[] = [];
    const onFlows = vi.fn();
    const onHeartbeat = vi.fn();
    const onStatusChange = vi.fn();

    const client = createStreamClient({
      url: 'ws://localhost:8000/stream?mode=push&heartbeat_s=15',
      onFlows,
      onHeartbeat,
      onStatusChange,
      webSocketFactory: (u) => {
        const ws = new FakeWebSocket(u);
        sockets.push(ws);
        return ws as unknown as WebSocket;
      },
    });

    client.start();
    expect(sockets).toHaveLength(1);
    sockets[0].onopen?.();
    expect(onStatusChange).toHaveBeenCalledWith('open');

    sockets[0].onmessage?.({
      data: JSON.stringify({
        type: 'heartbeat',
        ts: '2026-12-08T12:00:00Z',
        correlation_id: 'hb-1',
      }),
    } as MessageEvent);
    expect(onHeartbeat).toHaveBeenCalledWith('2026-12-08T12:00:00Z', 'hb-1');

    sockets[0].onmessage?.({
      data: JSON.stringify({
        type: 'flow_batch',
        correlation_id: 'corr-1',
        flows: [
          {
            flow_id: 'ws-live-1',
            src_ip: '10.0.0.1',
            dst_ip: '10.0.0.2',
            src_port: 50000,
            dst_port: 443,
            protocol: 6,
            timestamp: 1700000000,
            duration: 1.0,
            xgb_prob: 0.9,
            ueba_risk: 0.8,
            fused_risk: 0.92,
            is_threat: true,
            latency_ms: 0.5,
          },
        ],
      }),
    } as MessageEvent);

    expect(onFlows).toHaveBeenCalledTimes(1);
    const records = onFlows.mock.calls[0][0];
    expect(records[0].flow_id).toBe('ws-live-1');
    expect(records[0].isSample).toBe(false);

    client.stop();
    expect(sockets[0].closed).toBe(true);
  });

  it('reconnects with exponential backoff when socket closes', () => {
    vi.useFakeTimers();
    const sockets: FakeWebSocket[] = [];
    const client = createStreamClient({
      url: 'ws://localhost:8000/stream?mode=push',
      onFlows: vi.fn(),
      baseReconnectMs: 500,
      maxReconnectMs: 4000,
      webSocketFactory: (u) => {
        const ws = new FakeWebSocket(u);
        sockets.push(ws);
        return ws as unknown as WebSocket;
      },
    });

    client.start();
    expect(sockets).toHaveLength(1);

    sockets[0].onclose?.();
    vi.advanceTimersByTime(499);
    expect(sockets).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(sockets).toHaveLength(2);

    sockets[1].onclose?.();
    vi.advanceTimersByTime(999);
    expect(sockets).toHaveLength(2);
    vi.advanceTimersByTime(1);
    expect(sockets).toHaveLength(3);

    client.stop();
  });
});
