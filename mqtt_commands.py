# OmniData v10.0 — mqtt_commands.py — Remote control via MQTT command topics
import json, gc, time
import config_store

_response_topic = None
_mqtt = None
_device_id = None

def init(mqtt_client, device_id, prefix):
    """Subscribe to command topic and set up handler."""
    global _response_topic, _mqtt, _device_id
    _mqtt = mqtt_client
    _device_id = device_id
    cmd_topic = "{}/{}/command".format(prefix, device_id)
    _response_topic = "{}/{}/command/response".format(prefix, device_id)
    mqtt_client.subscribe(cmd_topic, _on_command)
    print("MQTT commands: subscribed to", cmd_topic)

def _respond(action, data):
    """Publish response to command/response topic."""
    if _mqtt and _response_topic:
        data["action"] = action
        try:
            _mqtt.publish(_response_topic, json.dumps(data))
        except Exception as e:
            print("Cmd response err:", e)

def _on_command(topic, msg):
    """Dispatch incoming MQTT commands."""
    try:
        if isinstance(msg, bytes):
            msg = msg.decode("utf-8")
        cmd = json.loads(msg)
    except Exception as e:
        print("Cmd parse err:", e)
        return

    action = cmd.get("action", "")
    print("MQTT cmd:", action)

    if action == "set_cal_k":
        _handle_set_cal_k(cmd)
    elif action == "set_correction":
        _handle_set_correction(cmd)
    elif action == "set_read_interval":
        _handle_set_read_interval(cmd)
    elif action == "set_publish_interval":
        _handle_set_publish_interval(cmd)
    elif action == "get_config":
        _handle_get_config(cmd)
    elif action == "reboot":
        _handle_reboot(cmd)
    else:
        _respond(action, {"result": "error", "message": "unknown action"})

    gc.collect()


def _handle_set_cal_k(cmd):
    """Set calibration K factor for a sensor. Validates 0.5-2.0."""
    slave_id = cmd.get("slave_id")
    k = cmd.get("k")
    if slave_id is None or k is None:
        _respond("set_cal_k", {"result": "error", "message": "missing slave_id or k"})
        return
    try:
        k = float(k)
    except (ValueError, TypeError):
        _respond("set_cal_k", {"result": "error", "message": "k must be a number"})
        return
    if k < 0.5 or k > 2.0:
        _respond("set_cal_k", {"result": "error", "message": "k out of range (0.5-2.0)"})
        return
    b = cmd.get("b", 0.0)
    try:
        b = float(b)
    except (ValueError, TypeError):
        b = 0.0
    cal = config_store.get_section("calibration")
    key = "dev_{}".format(int(slave_id))
    cal[key] = {"k": round(k, 6), "b": round(b, 6)}
    config_store.set_section("calibration", cal)
    _respond("set_cal_k", {"result": "ok", "slave_id": int(slave_id), "k": round(k, 6), "b": round(b, 6)})


def _handle_set_correction(cmd):
    """Set correction parameters (salinity, pressure factor/offset)."""
    corr = config_store.get_section("correction")
    changed = False
    if "salinity_ppt" in cmd:
        val = float(cmd["salinity_ppt"])
        if val < 0 or val > 50:
            _respond("set_correction", {"result": "error", "message": "salinity_ppt out of range (0-50)"})
            return
        corr["salinity_ppt"] = round(val, 1)
        changed = True
    if "pressure_factor" in cmd:
        val = float(cmd["pressure_factor"])
        if val < 0.5 or val > 2.0:
            _respond("set_correction", {"result": "error", "message": "pressure_factor out of range (0.5-2.0)"})
            return
        corr["pressure_factor"] = round(val, 6)
        changed = True
    if "pressure_offset" in cmd:
        val = float(cmd["pressure_offset"])
        if val < -10.0 or val > 10.0:
            _respond("set_correction", {"result": "error", "message": "pressure_offset out of range (-10 to 10)"})
            return
        corr["pressure_offset"] = round(val, 6)
        changed = True
    if changed:
        config_store.set_section("correction", corr)
        _respond("set_correction", {"result": "ok", "correction": corr})
    else:
        _respond("set_correction", {"result": "error", "message": "no valid fields provided"})


def _handle_set_read_interval(cmd):
    """Set per-device Modbus read interval in ms."""
    name = cmd.get("name")
    interval_ms = cmd.get("interval_ms")
    if name is None or interval_ms is None:
        _respond("set_read_interval", {"result": "error", "message": "missing name or interval_ms"})
        return
    try:
        interval_ms = int(interval_ms)
    except (ValueError, TypeError):
        _respond("set_read_interval", {"result": "error", "message": "interval_ms must be integer"})
        return
    if interval_ms < 100 or interval_ms > 60000:
        _respond("set_read_interval", {"result": "error", "message": "interval_ms out of range (100-60000)"})
        return
    modbus = config_store.get_section("modbus")
    devices = modbus.get("devices", [])
    found = False
    for dev in devices:
        if dev.get("name") == name:
            dev["read_interval_ms"] = interval_ms
            found = True
            break
    if not found:
        _respond("set_read_interval", {"result": "error", "message": "device not found: " + str(name)})
        return
    modbus["devices"] = devices
    config_store.set_section("modbus", modbus)
    _respond("set_read_interval", {"result": "ok", "name": name, "interval_ms": interval_ms})


def _handle_set_publish_interval(cmd):
    """Set MQTT publish interval (status) in seconds."""
    interval = cmd.get("interval")
    if interval is None:
        _respond("set_publish_interval", {"result": "error", "message": "missing interval"})
        return
    try:
        interval = int(interval)
    except (ValueError, TypeError):
        _respond("set_publish_interval", {"result": "error", "message": "interval must be integer"})
        return
    if interval < 1 or interval > 3600:
        _respond("set_publish_interval", {"result": "error", "message": "interval out of range (1-3600s)"})
        return
    mqtt_cfg = config_store.get_section("mqtt")
    mqtt_cfg["publish_interval"] = interval
    config_store.set_section("mqtt", mqtt_cfg)
    _respond("set_publish_interval", {"result": "ok", "interval": interval})


def _handle_get_config(cmd):
    """Return current configuration."""
    cfg = config_store.load()
    safe = {}
    for k in ["correction", "calibration", "modbus", "mqtt"]:
        safe[k] = cfg.get(k, {})
    # Redact MQTT password
    if "password" in safe.get("mqtt", {}):
        safe["mqtt"]["password"] = "***"
    _respond("get_config", {"result": "ok", "config": safe})


def _handle_reboot(cmd):
    """Reboot ESP32 after a short delay."""
    _respond("reboot", {"result": "ok", "message": "rebooting in 2s"})
    import machine
    time.sleep(2)
    machine.reset()
