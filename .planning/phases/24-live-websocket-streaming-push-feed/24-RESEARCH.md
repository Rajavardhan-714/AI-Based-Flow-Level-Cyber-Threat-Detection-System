# Phase 24 Research: Live WebSocket Streaming & Push Feed

**Phase:** 24 — Live WebSocket Streaming & Push Feed (milestone v1.6)
**Requirements:** STREAM-UI-01, STREAM-UI-02
**Researched:** 2026-12-08

---

## Findings

1. **Backward Compatibility on `/stream` (`src/service/routes.py:250-446`):** Existing `/stream` clients expect `[p.to_dict(), ...]` (or CEF/ECS) when sending flow frames. Opt-in `?mode=push&heartbeat_s=15` enables autonomous push + heartbeats + correlation IDs without breaking any Phase 12/14 `/stream` tests.
2. **In-Process `StreamBroadcaster` (`src/service/stream_bus.py`):** Uses bounded `asyncio.Queue` per subscriber (`maxsize=128`) attached to `app.state.stream_bus` so `/predict` publishes scored flows non-blockingly to connected push subscribers.
3. **Frontend Client (`frontend/src/services/streamClient.ts`):** Connects to `/stream?mode=push`, maps `flow_batch` payloads to `FlowRecord[]` via `ingestFlows()`, handles `heartbeat` frames, reconnects with bounded exponential backoff, and falls back to `HealthPoller` when disconnected.
