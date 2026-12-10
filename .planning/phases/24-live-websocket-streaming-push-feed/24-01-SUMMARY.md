---
phase: 24-live-websocket-streaming-push-feed
plan: 01
subsystem: service-websocket-push
tags: [websocket, stream-bus, heartbeat, correlation-id]
requires:
  - 23-bidirectional-alert-correlation
provides:
  - `StreamBroadcaster` (`src/service/stream_bus.py`)
  - `/stream?mode=push` heartbeats, `correlation_id`, and autonomous `flow_batch` push
requirements:
  - STREAM-UI-01
status: complete
completed: "2026-12-08"
---

# Phase 24 Plan 01: Backend WebSocket Push & Heartbeat Summary

Implemented `StreamBroadcaster` (`src/service/stream_bus.py`), wired `app.state.stream_bus` in `create_app()`, and added opt-in `/stream?mode=push` heartbeats, `correlation_id`s, and `/predict` → `/stream` autonomous push publishing while preserving legacy `/stream` behavior (`STREAM-UI-01`).

## Verification
- `.\.venv\Scripts\python.exe -m pytest tests/test_stream_push.py tests/test_capture_api.py tests/test_service_api.py -q -p no:cov`: **55 passed in 6.62s**
