# OmniData v10.0 — webserver.py — HTTP API + Captive portal redirect
import json, gc, time, uasyncio as asyncio
import config, config_store, auth, network_manager

_server = None
_handlers = {}

# ── Captive portal detection URLs ─────────────────────────
_CAPTIVE_URLS = (
    "/generate_204", "/gen_204", "/hotspot-detect.html",
    "/ncsi.txt", "/connecttest.txt", "/redirect",
    "/canonical.html", "/success.txt",
    "/kindle-wifi/wifistub.html",
)

def _register_routes():
    """Register all API routes."""
    # Public
    _handlers[("POST", "/api/login")] = _handle_login
    # Protected
    _handlers[("GET", "/api/status")] = _handle_status
    _handlers[("GET", "/api/config")] = _handle_get_config
    _handlers[("GET", "/api/sensors")] = _handle_get_sensors
    _handlers[("GET", "/api/digital_io")] = _handle_get_dio
    _handlers[("POST", "/api/digital_io/set")] = _handle_set_dio
    _handlers[("POST", "/api/config/network")] = _handle_save_network
    _handlers[("POST", "/api/config/mqtt")] = _handle_save_mqtt
    _handlers[("POST", "/api/config/modbus")] = _handle_save_modbus
    _handlers[("POST", "/api/config/ap")] = _handle_save_ap
    _handlers[("POST", "/api/config/watchdog")] = _handle_save_watchdog
    _handlers[("POST", "/api/config/correction")] = _handle_save_correction
    _handlers[("POST", "/api/config/device_id")] = _handle_save_device_id
    _handlers[("POST", "/api/config/device_id/generate")] = _handle_gen_device_id
    _handlers[("GET", "/api/modbus/scan")] = _handle_modbus_scan
    _handlers[("GET", "/api/modbus/detect")] = _handle_modbus_detect
    _handlers[("POST", "/api/modbus/change_id")] = _handle_modbus_change_id
    _handlers[("GET", "/api/calibrate/oxygen/kb")] = _handle_read_kb
    _handlers[("POST", "/api/calibrate/oxygen/kb")] = _handle_write_kb
    _handlers[("POST", "/api/calibrate/oxygen/reset")] = _handle_reset_kb
    _handlers[("POST", "/api/calibrate/oxygen/auto")] = _handle_cal_oxygen_auto
    _handlers[("POST", "/api/calibrate/pressure/zero")] = _handle_cal_pressure_zero
    _handlers[("GET", "/api/sensor/sn")] = _handle_read_sn
    _handlers[("GET", "/api/crash_log")] = _handle_crash_log
    _handlers[("POST", "/api/crash_log/clear")] = _handle_crash_log_clear

def _json_resp(writer, data, status=200):
    body = json.dumps(data)
    body_bytes = body.encode()
    writer.write("HTTP/1.1 {} OK\r\n".format(status).encode())
    writer.write(b"Content-Type: application/json\r\nAccess-Control-Allow-Origin: *\r\nConnection: close\r\n")
    writer.write("Content-Length: {}\r\n\r\n".format(len(body_bytes)).encode())
    writer.write(body_bytes)

def _redirect_resp(writer, url):
    body = '<html><body><a href="{}">Click here</a></body></html>'.format(url)
    body_bytes = body.encode()
    writer.write(b"HTTP/1.1 302 Found\r\n")
    writer.write("Location: {}\r\n".format(url).encode())
    writer.write(b"Connection: close\r\n")
    writer.write("Content-Length: {}\r\n\r\n".format(len(body_bytes)).encode())
    writer.write(body_bytes)

async def _html_resp(writer, html, status=200):
    body_bytes = html if isinstance(html, bytes) else html.encode()
    writer.write("HTTP/1.1 {} OK\r\n".format(status).encode())
    writer.write(b"Content-Type: text/html; charset=utf-8\r\nConnection: close\r\n")
    writer.write("Content-Length: {}\r\n\r\n".format(len(body_bytes)).encode())
    await writer.drain()
    off = 0
    while off < len(body_bytes):
        writer.write(body_bytes[off:off+2048])
        await writer.drain()
        off += 2048

def _json_loads(raw):
    if raw is None:
        return {}
    if isinstance(raw, bytes):
        raw = raw.decode()
    if not raw:
        return {}
    return json.loads(raw)

def _parse_request(reader):
    """Parse HTTP request, return (method, path, query_params, headers, body)."""
    line = yield from reader.readline()
    if not line:
        return None, None, {}, {}, b""
    line = line.decode().strip()
    parts = line.split(" ")
    if len(parts) < 2:
        return None, None, {}, {}, b""
    method = parts[0]
    full_path = parts[1]

    # Parse query string
    query = {}
    if "?" in full_path:
        path, qs = full_path.split("?", 1)
        for pair in qs.split("&"):
            if "=" in pair:
                k, v = pair.split("=", 1)
                query[k] = v
    else:
        path = full_path

    # Headers
    headers = {}
    content_length = 0
    while True:
        hl = yield from reader.readline()
        if not hl or hl == b"\r\n":
            break
        hl = hl.decode().strip()
        if ":" in hl:
            k, v = hl.split(":", 1)
            headers[k.strip().lower()] = v.strip()
            if k.strip().lower() == "content-length":
                content_length = int(v.strip())

    # Body
    body = b""
    if content_length > 0:
        body = yield from reader.readexactly(content_length)

    return method, path, query, headers, body

async def _handle_client(reader, writer):
    try:
        gen = _parse_request(reader)
        # Drive the generator
        method, path, query, headers, body = None, None, {}, {}, b""
        try:
            line = await reader.readline()
            if not line:
                return
            line = line.decode().strip()
            parts = line.split(" ")
            if len(parts) < 2:
                return
            method = parts[0]
            full_path = parts[1]

            query = {}
            if "?" in full_path:
                path, qs = full_path.split("?", 1)
                for pair in qs.split("&"):
                    if "=" in pair:
                        k, v = pair.split("=", 1)
                        query[k] = v
            else:
                path = full_path

            headers = {}
            content_length = 0
            while True:
                hl = await reader.readline()
                if not hl or hl == b"\r\n":
                    break
                hl = hl.decode().strip()
                if ":" in hl:
                    k, v = hl.split(":", 1)
                    headers[k.strip().lower()] = v.strip()
                    if k.strip().lower() == "content-length":
                        content_length = int(v.strip())

            body = b""
            if content_length > 0:
                body = await reader.readexactly(content_length)
        except Exception:
            return

        # CORS preflight
        if method == "OPTIONS":
            writer.write(b"HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\nAccess-Control-Allow-Methods: GET,POST,OPTIONS\r\nAccess-Control-Allow-Headers: Content-Type,Authorization\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            await writer.drain()
            return

        # Captive portal detection
        if path in _CAPTIVE_URLS:
            ap_ip = network_manager.ap_ip() or config.AP_IP
            _redirect_resp(writer, "http://{}/".format(ap_ip))
            await writer.drain()
            return

        # Serve index.html
        if path == "/" or path == "/index.html":
            try:
                import os
                fpath = "/index.html" if "index.html" in os.listdir("/") else "index.html"
                fsize = os.stat(fpath)[6]
                writer.write(b"HTTP/1.1 200 OK\r\n")
                writer.write(b"Content-Type: text/html; charset=utf-8\r\nConnection: close\r\n")
                writer.write("Content-Length: {}\r\n\r\n".format(fsize).encode())
                await writer.drain()
                with open(fpath, "rb") as f:
                    while True:
                        chunk = f.read(1024)
                        if not chunk:
                            break
                        writer.write(chunk)
                        await writer.drain()
                gc.collect()
            except Exception as e:
                print("index.html serve err:", e)
                await _html_resp(writer, "<h1>OmniData</h1><p>Error: {}</p>".format(e), 500)
            return

        # Login (no auth required)
        if path == "/api/login" and method == "POST":
            try:
                data = _json_loads(body)
                user = data.get("user", "")
                password = data.get("password", "")
                if not user or not password:
                    _json_resp(writer, {"status": "error", "message": "user and password required"}, 400)
                else:
                    token = auth.login(user, password)
                    if token:
                        _json_resp(writer, {"status": "ok", "token": token})
                    else:
                        print("[AUTH] login failed for user='{}'".format(user))
                        _json_resp(writer, {"status": "error", "message": "invalid credentials"}, 401)
            except Exception as e:
                print("[AUTH] login parse err:", e)
                _json_resp(writer, {"status": "error", "message": "bad request"}, 400)
            await writer.drain()
            return

        # Auth check for all other API routes
        if path.startswith("/api/"):
            token = headers.get("authorization", "").replace("Bearer ", "")
            if not auth.check(token):
                _json_resp(writer, {"status": "error", "message": "unauthorized"}, 401)
                await writer.drain()
                return

        # Route dispatch
        handler = _handlers.get((method, path))
        if handler:
            try:
                result = handler(writer, query, body)
                if result and hasattr(result, "send"):
                    await result
            except Exception as e:
                _json_resp(writer, {"status": "error", "message": str(e)}, 500)
        else:
            # Unknown path on AP -> redirect to portal
            ap_ip = network_manager.ap_ip()
            if ap_ip:
                _redirect_resp(writer, "http://{}/".format(ap_ip))
            else:
                _json_resp(writer, {"status": "error", "message": "not found"}, 404)

        await writer.drain()
    except Exception as e:
        print("HTTP err:", e)
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except:
            pass
        gc.collect()

# ── API Handlers ──────────────────────────────────────────

def _handle_login(w, q, b):
    pass  # handled inline above

def _handle_status(w, q, b):
    import modbus_master
    status = {
        "device_id": network_manager.get_device_id(),
        "version": config.VERSION,
        "board": config.BOARD,
        "board_label": config.BOARD_LABEL,
        "network": {
            "ip": network_manager.eth_ip() or network_manager.sta_ip() or "",
            "mac": network_manager.eth_mac(),
            "connected": network_manager.is_connected(),
        },
        "ap": {
            "active": network_manager.ap_active(),
            "ip": network_manager.ap_ip() or "",
        },
        "mqtt_connected": False,
        "uptime": time.time(),
        "heap_free": gc.mem_free(),
        "alive_ids": [],
    }
    # Check MQTT
    try:
        import mqtt_client
        status["mqtt_connected"] = mqtt_client.is_connected()
    except:
        pass
    _json_resp(w, status)

def _handle_get_config(w, q, b):
    cfg = config_store.load()
    cfg["tx_id"] = cfg.get("tx_id", "")
    _json_resp(w, cfg)

def _handle_get_sensors(w, q, b):
    try:
        import modbus_reader
        readings = modbus_reader.read_all()
        _json_resp(w, readings)
    except Exception as e:
        _json_resp(w, {"error": str(e)})

def _handle_get_dio(w, q, b):
    try:
        import dio
        _json_resp(w, dio.read_all())
    except Exception as e:
        _json_resp(w, {"error": str(e)})

def _handle_set_dio(w, q, b):
    try:
        import dio
        data = _json_loads(b)
        ok = dio.set_output(data["channel"], data["value"])
        _json_resp(w, {"status": "ok" if ok else "error"})
    except Exception as e:
        _json_resp(w, {"status": "error", "message": str(e)})

def _handle_save_network(w, q, b):
    data = _json_loads(b)
    config_store.set_section("network", data)
    _json_resp(w, {"status": "ok"})

def _handle_save_mqtt(w, q, b):
    data = _json_loads(b)
    cage = data.get("mqtt_cage")
    if cage is not None:
        try:
            cage = int(cage)
        except (TypeError, ValueError):
            cage = 0
        if not (101 <= cage <= 499):
            _json_resp(w, {"status": "error", "message": "cage_id debe ser un numero entre 101 y 499"})
            return
        data["mqtt_cage"] = cage
    config_store.set_section("mqtt", data)
    _json_resp(w, {"status": "ok"})

def _handle_save_modbus(w, q, b):
    data = _json_loads(b)
    for dev in data.get("devices", []):
        did = dev.get("id")
        try:
            did = int(did)
        except (TypeError, ValueError):
            did = 0
        if not (1 <= did <= 247):
            _json_resp(w, {"status": "error", "message": "ID inválido: {}. Rango 1-247.".format(dev.get("id"))})
            return
    config_store.set_section("modbus", data)
    _json_resp(w, {"status": "ok"})

def _handle_save_ap(w, q, b):
    data = _json_loads(b)
    config_store.set_section("ap", data)
    _json_resp(w, {"status": "ok"})

def _handle_save_watchdog(w, q, b):
    data = _json_loads(b)
    config_store.set_section("watchdog", data)
    _json_resp(w, {"status": "ok"})

def _handle_save_correction(w, q, b):
    data = _json_loads(b)
    config_store.set_section("correction", data)
    _json_resp(w, {"status": "ok"})

def _handle_save_device_id(w, q, b):
    data = _json_loads(b)
    did = data.get("device_id", "")
    config_store.set_value("device_id", did)
    _json_resp(w, {"status": "ok", "device_id": did})

def _handle_gen_device_id(w, q, b):
    did = "OMNI-" + network_manager.get_mac6()
    config_store.set_value("device_id", did)
    _json_resp(w, {"status": "ok", "device_id": did})

def _handle_modbus_scan(w, q, b):
    try:
        import modbus_reader
        devices = modbus_reader.scan_bus()
        _json_resp(w, {"devices": devices})
    except Exception as e:
        _json_resp(w, {"status": "error", "message": str(e)})

def _handle_modbus_detect(w, q, b):
    try:
        import modbus_reader
        devices = modbus_reader.scan_bus(1, 16)
        ids = [d["id"] for d in devices]
        _json_resp(w, {"mode": "detect", "ids": ids})
    except Exception as e:
        _json_resp(w, {"status": "error", "message": str(e)})

def _handle_modbus_change_id(w, q, b):
    try:
        import modbus_reader
        data = _json_loads(b)
        current_id = int(data["current_id"])
        new_id = int(data["new_id"])
        if not (0 <= current_id <= 247) or not (1 <= new_id <= 247):
            _json_resp(w, {"status": "error", "message": "ID fuera de rango (origen 0-247, destino 1-247)"})
            return
        devices = config_store.get_section("modbus").get("devices", [])
        for dev in devices:
            if dev.get("id") == new_id:
                _json_resp(w, {"status": "error", "message": "ID {} ya en uso por '{}'".format(new_id, dev.get("name", "?"))})
                return
        uart = __import__("modbus_master").get_uart()
        stype = data.get("sensor_type", "dissolved_oxygen")
        ok = modbus_reader.change_slave_id(uart, current_id, new_id, stype)
        _json_resp(w, {"status": "ok" if ok else "error", "message": "ok" if ok else "no response from new ID"})
    except Exception as e:
        _json_resp(w, {"status": "error", "message": str(e)})

def _handle_read_kb(w, q, b):
    try:
        import modbus_reader
        sid = int(q.get("id", 1))
        # Read K from ESP32 flash
        result = modbus_reader.read_oxygen_kb(None, sid)
        if result:
            # Also try to read sensor's internal K for diagnostics
            uart = __import__("modbus_master").get_uart()
            sensor_kb = modbus_reader.read_oxygen_kb_sensor(uart, sid)
            resp = dict(result, status="ok")
            if sensor_kb:
                resp["sensor_k"] = sensor_kb["k"]
                resp["sensor_b"] = sensor_kb["b"]
            _json_resp(w, resp)
        else:
            _json_resp(w, {"status": "ok", "k": 1.0, "b": 0.0})
    except Exception as e:
        _json_resp(w, {"status": "error", "message": str(e)})

def _handle_write_kb(w, q, b):
    try:
        import modbus_reader
        data = _json_loads(b)
        new_k = data["k"]
        new_b = data.get("b", 0.0)
        sid = data["id"]
        if new_k < 0.5 or new_k > 2.0:
            _json_resp(w, {"status": "error", "message": "K={} fuera de rango (0.5-2.0)".format(new_k)})
            return
        # Save to ESP32 flash (persistent!)
        ok = modbus_reader.write_oxygen_kb(None, sid, new_k, new_b)
        # Also reset sensor K to 1.0 so it doesn't double-apply
        uart = __import__("modbus_master").get_uart()
        modbus_reader.write_oxygen_kb_sensor(uart, sid, 1.0, 0.0)
        _json_resp(w, {"status": "ok" if ok else "error", "k": new_k, "b": new_b, "stored_in": "esp32_flash"})
    except Exception as e:
        _json_resp(w, {"status": "error", "message": str(e)})

def _handle_reset_kb(w, q, b):
    try:
        import modbus_reader
        data = _json_loads(b)
        sid = data["id"]
        # Reset in ESP32 flash
        modbus_reader.write_oxygen_kb(None, sid, 1.0, 0.0)
        # Also reset sensor registers
        uart = __import__("modbus_master").get_uart()
        modbus_reader.write_oxygen_kb_sensor(uart, sid, 1.0, 0.0)
        _json_resp(w, {"status": "ok", "k": 1.0, "b": 0.0})
    except Exception as e:
        _json_resp(w, {"status": "error", "message": str(e)})

async def _handle_cal_oxygen_auto(w, q, b):
    """Auto-calibration: reads raw saturation, calculates K, stores in ESP32 flash."""
    try:
        import modbus_reader
        data = _json_loads(b)
        uart = __import__("modbus_master").get_uart()
        sid = data["id"]
        samples_count = data.get("samples", 30)
        dry_run = data.get("dry_run", False)

        # First ensure sensor K is 1.0 so we read raw values
        modbus_reader.write_oxygen_kb_sensor(uart, sid, 1.0, 0.0)
        # Temporarily set ESP32 K to 1.0 for raw reading
        old_cal = modbus_reader._get_device_cal(sid)
        modbus_reader._set_device_cal(sid, 1.0, 0.0)
        await asyncio.sleep_ms(500)

        readings = []
        for i in range(samples_count):
            r = modbus_reader.read_oxygen(uart, sid)
            if r.get("status") == "ok" and r.get("sat_raw") is not None:
                readings.append(r["sat_raw"])
            await asyncio.sleep_ms(500)

        if len(readings) < 5:
            # Restore old K if dry run failed
            modbus_reader._set_device_cal(sid, old_cal.get("k", 1.0), old_cal.get("b", 0.0))
            _json_resp(w, {"status": "error", "message": "pocas muestras ({})".format(len(readings))})
            return

        avg_sat = sum(readings) / len(readings)
        if avg_sat <= 0:
            modbus_reader._set_device_cal(sid, old_cal.get("k", 1.0), old_cal.get("b", 0.0))
            _json_resp(w, {"status": "error", "message": "saturacion promedio = 0"})
            return

        new_k = 100.0 / avg_sat

        if new_k < 0.5 or new_k > 2.0:
            modbus_reader._set_device_cal(sid, old_cal.get("k", 1.0), old_cal.get("b", 0.0))
            _json_resp(w, {"status": "error", "message": "K={:.4f} fuera de rango (0.5-2.0), sat_avg={:.2f}".format(new_k, avg_sat)})
            return

        if not dry_run:
            # Save K in ESP32 flash (persistent!)
            modbus_reader._set_device_cal(sid, new_k, 0.0)
        else:
            # Restore old K
            modbus_reader._set_device_cal(sid, old_cal.get("k", 1.0), old_cal.get("b", 0.0))

        _json_resp(w, {
            "status": "ok",
            "dry_run": dry_run,
            "samples": len(readings),
            "average_sat_raw": round(avg_sat, 2),
            "new_k": round(new_k, 6),
            "saved": not dry_run,
            "stored_in": "esp32_flash",
        })
    except Exception as e:
        _json_resp(w, {"status": "error", "message": str(e)})

def _handle_cal_pressure_zero(w, q, b):
    try:
        import modbus_reader
        data = _json_loads(b)
        uart = __import__("modbus_master").get_uart()
        sid = data["id"]
        r = modbus_reader.read_pressure(uart, sid)
        if r.get("status") != "ok":
            _json_resp(w, {"status": "error", "message": "can't read pressure"})
            return
        offset = -r["pressure_raw"]
        corr = config_store.get_section("correction")
        corr["pressure_offset"] = round(offset, 6)
        config_store.set_section("correction", corr)
        _json_resp(w, {"status": "ok", "offset": round(offset, 6), "pressure_before": r["pressure_raw"]})
    except Exception as e:
        _json_resp(w, {"status": "error", "message": str(e)})

def _handle_read_sn(w, q, b):
    try:
        import modbus_reader
        uart = __import__("modbus_master").get_uart()
        sid = int(q.get("id", 1))
        sn = modbus_reader.read_sensor_sn(uart, sid)
        _json_resp(w, {"status": "ok", "sn": sn or ""})
    except Exception as e:
        _json_resp(w, {"status": "error", "message": str(e)})

def _handle_crash_log(w, q, b):
    try:
        with open("crash_log.json", "r") as f:
            data = json.load(f)
        _json_resp(w, {"crashes": data, "count": len(data)})
    except:
        _json_resp(w, {"crashes": [], "count": 0})

def _handle_crash_log_clear(w, q, b):
    try:
        import os
        os.remove("crash_log.json")
    except:
        pass
    _json_resp(w, {"status": "ok"})

# ── Server lifecycle ──────────────────────────────────────

async def start_async(port=80):
    """Start HTTP server with retry for port-in-use and keep a global reference alive."""
    global _server
    import asyncio
    _register_routes()
    _server = None
    for attempt in range(5):
        try:
            _server = await asyncio.start_server(_handle_client, "0.0.0.0", port)
            print("Web server on port", port)
            return _server
        except OSError as e:
            print("Web bind err (attempt {}): {}".format(attempt + 1, e))
            _server = None
            gc.collect()
            time.sleep(1)
    print("Web server FAILED after 5 attempts")
    return None

async def poll():
    """Placeholder — asyncio server handles connections automatically."""
    pass
