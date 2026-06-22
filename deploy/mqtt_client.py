# OmniData v10.0 hotfix19 — mqtt_client.py — Non-blocking MQTT with short timeout
# FIX: socket.connect() timeout set to 3s to prevent blocking web server
import gc, time
import network_manager

_client = None
_spool = []
_MAX_SPOOL = 240
_last_io = 0
_PING_INTERVAL = 20
_SOCKET_TIMEOUT = 3  # seconds — max time socket.connect() can block
_reconnecting = False

def connect(cfg):
    """Connect to MQTT broker with short socket timeout.
    Returns True on success, False on failure. Never blocks > 3s."""
    global _client, _last_io, _reconnecting
    if _reconnecting:
        return False
    _reconnecting = True
    gc.collect()
    try:
        mqtt_cfg = cfg.get("mqtt", cfg)
        broker = mqtt_cfg.get("broker", "")
        if not broker:
            return False
        port = mqtt_cfg.get("port", 1883)
        user = mqtt_cfg.get("user", "") or None
        password = mqtt_cfg.get("password", "") or None
        client_id = network_manager.get_device_id()

        # Close old client cleanly
        if _client:
            try:
                _client.disconnect()
            except:
                pass
            if _client.sock:
                try:
                    _client.sock.close()
                except:
                    pass
            _client = None

        from lib.umqtt.simple import MQTTClient
        _client = MQTTClient(client_id, broker, port=port, user=user,
                             password=password, keepalive=60,
                             socket_timeout=_SOCKET_TIMEOUT)
        _client.connect()
        # After successful connect, set timeout for ongoing ops
        if _client.sock:
            _client.sock.settimeout(_SOCKET_TIMEOUT)
        _last_io = time.time()
        _flush_spool()
        print("[MQTT] connected to", broker)
        return True
    except Exception as e:
        print("[MQTT] connect err:", e)
        if _client and _client.sock:
            try:
                _client.sock.close()
            except:
                pass
        _client = None
        return False
    finally:
        _reconnecting = False
        gc.collect()

def disconnect():
    global _client, _last_io
    if _client:
        try:
            _client.disconnect()
        except:
            pass
        if _client.sock:
            try:
                _client.sock.close()
            except:
                pass
        _client = None
    _last_io = 0

def is_connected():
    return _client is not None

def publish(topic, payload, retain=False):
    global _client, _last_io
    if _client:
        try:
            _client.publish(topic, payload, retain=retain)
            _last_io = time.time()
            return True
        except Exception as e:
            print("[MQTT] publish err:", e)
            _mark_disconnected()
    if len(_spool) < _MAX_SPOOL:
        _spool.append((topic, payload, retain))
    return False

def check_msg():
    global _client, _last_io
    if _client:
        try:
            res = _client.check_msg()
            if res is not None:
                _last_io = time.time()
            return res
        except Exception as e:
            print("[MQTT] check_msg err:", e)
            _mark_disconnected()
    return None

def service(now=None):
    """Service MQTT: check messages, flush spool, ping. Non-blocking."""
    global _client, _last_io
    if not _client:
        return False
    if now is None:
        now = time.time()
    try:
        _client.check_msg()
    except:
        _mark_disconnected()
        return False
    if _spool:
        _flush_spool()
        if not _client:
            return False
    if _last_io == 0:
        _last_io = now
    if (now - _last_io) >= _PING_INTERVAL:
        try:
            _client.ping()
            _last_io = now
        except:
            _mark_disconnected()
            return False
    return True

def subscribe(topic, callback):
    global _last_io
    if _client:
        _client.set_callback(callback)
        _client.subscribe(topic)
        _last_io = time.time()

def _mark_disconnected():
    """Mark as disconnected, close socket cleanly."""
    global _client
    if _client:
        if _client.sock:
            try:
                _client.sock.close()
            except:
                pass
        _client = None

def _flush_spool():
    global _spool, _client, _last_io
    if not _client or not _spool:
        return
    flushed = 0
    while _spool and flushed < 20:
        t, p, r = _spool.pop(0)
        try:
            _client.publish(t, p, retain=r)
            flushed += 1
            _last_io = time.time()
        except:
            _mark_disconnected()
            _spool.insert(0, (t, p, r))
            break
    if flushed:
        print("[MQTT] spool flushed:", flushed)
