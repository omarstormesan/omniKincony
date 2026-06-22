## hotfix20
- Fix: delta thresholds too small (noise kept stress mode permanent)
- DO threshold: 0.005→0.05, temp: 0.1→0.3, sat: 0.1→0.5, pressure: 0.005→0.02
- Add mode logging every 10s: [PUB] sensor mode=PASSIVE/STRESS interval=Xms

# CHANGELOG hotfix19

## v10.0 hotfix19 — MQTT Non-Blocking Reconnection

### Bug Fix
- **CRITICAL**: MQTT broker disconnection no longer blocks the web server
  - Root cause: `socket.connect()` in umqtt had no timeout, blocking 30-60s
  - `umqtt/robust.py` had infinite retry loop that froze the asyncio event loop
  - Web server shares the same asyncio loop, so it became unreachable

### Changes
- `lib/umqtt/simple.py`: Added `socket_timeout` parameter (default 3s) 
  - Socket timeout set BEFORE `connect()` call
  - Stale sockets closed before reconnection attempt
- `lib/umqtt/robust.py`: Limited retries to 1 (max 2 attempts = 6s worst case)
  - Raises exception instead of looping forever
- `mqtt_client.py`: Rewritten for safety
  - `_SOCKET_TIMEOUT = 3` — max 3s block per connect attempt
  - `_reconnecting` guard prevents concurrent reconnect attempts
  - `_mark_disconnected()` always closes socket cleanly
  - Uses `MQTTClient` directly (not robust) for predictable timing
- `main.py`: 
  - MQTT reconnect every 30s, blocks at most 3s
  - `await asyncio.sleep_ms(20)` ensures web server always gets CPU time
  - Hierarchical topic structure: `{cliente}/{centro}/{proveedor}/{sistema}/{ID}/{sensor}`
