# OmniData v10.0 — mem_monitor.py — RAM watchdog with auto-reboot
import gc, time, json

_CRITICAL_THRESHOLD = 15000   # 15KB - reboot if free heap stays below this after GC
_WARNING_THRESHOLD = 30000    # 30KB - aggressive GC
_CRASH_FILE = "crashlog.json"
_MAX_CRASHES = 20
_last_check = 0
_CHECK_INTERVAL_MS = 5000

def check(now_ms):
    """Call from main loop. Returns True if OK, False should not happen (reboot occurs)."""
    global _last_check
    if time.ticks_diff(now_ms, _last_check) < _CHECK_INTERVAL_MS:
        return True
    _last_check = now_ms

    free = gc.mem_free()

    if free < _WARNING_THRESHOLD:
        gc.collect()
        free = gc.mem_free()

    if free < _CRITICAL_THRESHOLD:
        # Last resort: aggressive GC
        gc.collect()
        gc.collect()
        free = gc.mem_free()

        if free < _CRITICAL_THRESHOLD:
            # Log and reboot
            _log_crash("OOM reboot: heap={}".format(free))
            print("[MEM] CRITICAL: heap={}, rebooting...".format(free))
            time.sleep_ms(500)
            import machine
            machine.reset()

    return True

def _log_crash(reason):
    """Append crash entry to crashlog.json."""
    try:
        entry = {
            "reason": reason,
            "uptime_s": time.time(),
            "time": time.time()
        }
        crashes = []
        try:
            with open(_CRASH_FILE, "r") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    crashes = data.get("crashes", [])
                elif isinstance(data, list):
                    crashes = data
        except (OSError, ValueError):
            pass

        crashes.append(entry)
        if len(crashes) > _MAX_CRASHES:
            crashes = crashes[-_MAX_CRASHES:]

        with open(_CRASH_FILE, "w") as f:
            json.dump({"crashes": crashes, "count": len(crashes)}, f)
    except Exception as e:
        print("[MEM] Crash log write err:", e)
