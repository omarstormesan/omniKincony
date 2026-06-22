# OmniData v10.0 — config_store.py — JSON persistent config
import json, os, gc

_CFG_FILE = "device_config.json"
_cache = None

_DEFAULTS = {
    "network": {"dhcp": True, "ip": "192.168.10.77", "subnet": "255.255.255.0", "gateway": "192.168.10.1", "dns": "192.168.10.1"},
    "ap": {"enabled": True, "ssid": "", "password": "omni1234", "ip": "192.168.4.20"},
    "mqtt": {
        "enabled": True, "broker": "", "port": 1883, "user": "", "password": "",
        "topic_prefix": "omnidata", "publish_interval_ms": 10000,
        "passive_interval_ms": 2000, "stress_interval_ms": 500
    },
    "modbus": {"baudrate": 9600, "timeout_ms": 500, "read_gap_ms": 200, "devices": []},
    "correction": {"salinity_ppt": 0.0, "pressure_factor": 1.0, "pressure_offset": 0.0, "pressure_min": 0.0, "pressure_max": 6.0},
    "watchdog": {"eth_timeout": 60, "mqtt_timeout": 120, "wdt_timeout": 120},
    "calibration": {},
    "device_id": "",
    "tx_id": "",
}

# Device schema: {"id": int, "name": str, "type": str, "enabled": bool, "read_interval": int}

def _deep_merge(base, over):
    r = {}
    for k, v in base.items():
        if k in over:
            r[k] = _deep_merge(v, over[k]) if isinstance(v, dict) and isinstance(over[k], dict) else over[k]
        else:
            r[k] = v
    for k in over:
        if k not in base:
            r[k] = over[k]
    return r

def load():
    global _cache
    if _cache is not None:
        return _cache
    try:
        with open(_CFG_FILE, "r") as f:
            data = json.load(f)
        cfg = _deep_merge(_DEFAULTS, data)
    except (OSError, ValueError):
        cfg = _deep_merge(_DEFAULTS, {})
    _cache = cfg
    gc.collect()
    return cfg

def save(cfg):
    global _cache
    _cache = cfg
    tmp = _CFG_FILE + ".tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(cfg, f)
        try:
            os.remove(_CFG_FILE)
        except OSError:
            pass
        os.rename(tmp, _CFG_FILE)
    except Exception as e:
        print("Config save err:", e)
        try:
            os.remove(tmp)
        except OSError:
            pass
    gc.collect()

def invalidate_cache():
    global _cache
    _cache = None

def get_section(section):
    return load().get(section, {})

def set_section(section, data):
    global _cache
    _cache = None
    cfg = load()
    if section in cfg and isinstance(cfg[section], dict):
        cfg[section].update(data)
    else:
        cfg[section] = data
    save(cfg)
    return cfg[section]

def get_value(key, default=None):
    return load().get(key, default)

def set_value(key, value):
    global _cache
    _cache = None
    cfg = load()
    cfg[key] = value
    save(cfg)
