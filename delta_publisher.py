# OmniData v10.0 — delta_publisher.py — Dual-mode MQTT: Passive vs Stressed
import json, time, gc
import network_manager, config, config_store

_last_values = {}
_last_pub = {}           # name -> ticks_ms of last publish
_last_device_read = {}   # name -> ticks_ms
_stressed = {}           # name -> ticks_ms when stress started
_STRESS_HOLD_MS = 5000   # stay in stress mode for 5s after last change
_last_mode_log = 0       # throttle mode logging

# Thresholds must be ABOVE sensor noise floor to avoid permanent stress mode
_DELTA_THRESHOLD = {
    "dissolved_oxygen": {"do_mg_l": 0.05, "temperature": 0.3, "saturation": 0.5},
    "pressure": {"pressure_bar": 0.02},
}

def publish_status(mqtt, device_id, prefix):
    """Publish board status to MQTT."""
    try:
        mqtt_cfg = config_store.get_section("mqtt")
        status = {
            "device_id": device_id,
            "version": config.VERSION,
            "board": config.BOARD,
            "ip": network_manager.eth_ip() or network_manager.sta_ip() or "",
            "ap_ip": network_manager.ap_ip() if network_manager.ap_active() else "",
            "uptime": time.time(),
            "heap_free": gc.mem_free(),
            "mqtt": True,
            "passive_interval_ms": mqtt_cfg.get("passive_interval_ms", 2000),
            "stress_interval_ms": mqtt_cfg.get("stress_interval_ms", 500),
        }
        topic = "{}/{}/status".format(prefix, device_id)
        mqtt.publish(topic, json.dumps(status), retain=True)
    except Exception as e:
        print("Status pub err:", e)

def get_devices_due(now_ms):
    """Return list of devices that need reading based on per-device interval."""
    global _last_device_read
    devices = config_store.get_section("modbus").get("devices", [])
    due = []
    for dev in devices:
        if not dev.get("enabled", True):
            continue
        name = dev.get("name", "sensor_{}".format(dev["id"]))
        if "read_interval_ms" in dev:
            interval_ms = int(dev["read_interval_ms"])
        else:
            interval_ms = int(dev.get("read_interval", 10) * 1000)
        if interval_ms < 100:
            interval_ms = 100
        last = _last_device_read.get(name, 0)
        if last == 0 or time.ticks_diff(now_ms, last) >= interval_ms:
            due.append(dev)
            _last_device_read[name] = now_ms
    return due

def publish_readings(readings, mqtt, device_id, prefix, force_interval_ms=None):
    """Dual-mode publishing: passive (slow) when stable, stressed (fast) on change."""
    global _last_mode_log
    now_ms = time.ticks_ms()
    mqtt_cfg = config_store.get_section("mqtt")
    passive_ms = mqtt_cfg.get("passive_interval_ms", 2000)
    stress_ms = mqtt_cfg.get("stress_interval_ms", 500)

    cage_id = str(mqtt_cfg.get("mqtt_cage", ""))

    for name, data in readings.items():
        if data.get("status") != "ok":
            continue
        if cage_id:
            topic = "{}/{}/{}/{}".format(prefix, device_id, cage_id, name)
            new_data = {"cage": cage_id}
            for k, v in data.items():
                new_data[k] = v
            data = new_data
        else:
            topic = "{}/{}/{}".format(prefix, device_id, name)

        # Detect significant change (above noise floor)
        changed = False
        if name not in _last_values:
            changed = True
        else:
            prev = _last_values[name]
            sensor_type = _detect_type(data)
            thresholds = _DELTA_THRESHOLD.get(sensor_type, {})
            for field, thresh in thresholds.items():
                old_val = prev.get(field)
                new_val = data.get(field)
                if old_val is not None and new_val is not None:
                    if abs(new_val - old_val) >= thresh:
                        changed = True
                        break

        # Update stress state
        if changed:
            _stressed[name] = now_ms

        # Determine current interval for this sensor
        stress_start = _stressed.get(name, 0)
        if stress_start and time.ticks_diff(now_ms, stress_start) < _STRESS_HOLD_MS:
            current_interval = stress_ms
            mode = "STRESS"
        else:
            current_interval = passive_ms
            mode = "PASSIVE"
            if name in _stressed:
                del _stressed[name]

        # Log mode every 10s for diagnostics
        if time.ticks_diff(now_ms, _last_mode_log) >= 10000:
            _last_mode_log = now_ms
            print("[PUB] {} mode={} interval={}ms".format(name, mode, current_interval))

        # Check if enough time has passed since last publish
        last_pub = _last_pub.get(name, 0)
        if last_pub == 0 or time.ticks_diff(now_ms, last_pub) >= current_interval:
            payload = json.dumps(data)
            mqtt.publish(topic, payload)
            _last_values[name] = dict(data)
            _last_pub[name] = now_ms

def _detect_type(data):
    if "do_mg_l" in data:
        return "dissolved_oxygen"
    if "pressure_bar" in data:
        return "pressure"
    return "unknown"

# Backward compat
def publish(readings, mqtt, device_id, prefix):
    publish_readings(readings, mqtt, device_id, prefix)
