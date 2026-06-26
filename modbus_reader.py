# OmniData v10.0 — modbus_reader.py — Sensor reading via Modbus RTU
import struct, time, gc
import config_store, modbus_master
try:
    import uasyncio as asyncio
except ImportError:
    import asyncio

def _crc16(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc

def _build_request(slave_id, func, reg, count):
    frame = struct.pack(">BBHH", slave_id, func, reg, count)
    crc = _crc16(frame)
    frame += struct.pack("<H", crc)
    return frame

def _read_registers(uart, slave_id, reg, count, timeout_ms=500):
    if not uart:
        return None
    while uart.any():
        uart.read(uart.any())
    req = _build_request(slave_id, 0x03, reg, count)
    uart.write(req)
    time.sleep_ms(50)

    expected = 5 + count * 2
    start = time.ticks_ms()
    buf = b""
    while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
        if uart.any():
            buf += uart.read(uart.any())
            if len(buf) >= expected:
                break
        time.sleep_ms(10)

    if len(buf) < expected:
        return None
    payload = buf[:expected - 2]
    crc_recv = struct.unpack("<H", buf[expected - 2:expected])[0]
    if _crc16(payload) != crc_recv:
        return None
    byte_count = buf[2]
    data = buf[3:3 + byte_count]
    return data

async def _read_registers_async(uart, slave_id, reg, count, timeout_ms=500):
    """Non-blocking version: yields to asyncio while waiting for RS-485 response."""
    if not uart:
        return None
    while uart.any():
        uart.read(uart.any())
    req = _build_request(slave_id, 0x03, reg, count)
    uart.write(req)
    await asyncio.sleep_ms(50)

    expected = 5 + count * 2
    start = time.ticks_ms()
    buf = b""
    while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
        if uart.any():
            buf += uart.read(uart.any())
            if len(buf) >= expected:
                break
        await asyncio.sleep_ms(5)

    if len(buf) < expected:
        return None
    payload = buf[:expected - 2]
    crc_recv = struct.unpack("<H", buf[expected - 2:expected])[0]
    if _crc16(payload) != crc_recv:
        return None
    byte_count = buf[2]
    data = buf[3:3 + byte_count]
    return data

def _write_single_register(uart, slave_id, reg, value, timeout_ms=500):
    """FC 0x06 — Write Single Register. Returns True on success."""
    if not uart:
        return False
    while uart.any():
        uart.read(uart.any())
    frame = struct.pack(">BBHH", slave_id, 0x06, reg, value)
    crc = _crc16(frame)
    frame += struct.pack("<H", crc)
    uart.write(frame)
    time.sleep_ms(50)
    # Expect echo of the request (8 bytes)
    start = time.ticks_ms()
    buf = b""
    while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
        if uart.any():
            buf += uart.read(uart.any())
            if len(buf) >= 8:
                break
        time.sleep_ms(10)
    return len(buf) >= 8

def save_pressure_params(uart, slave_id):
    """Send SAVE command to pressure sensor (reg 0x000F = 0x0000).
    Required after any config change (ID, baudrate, etc.) per datasheet."""
    ok = _write_single_register(uart, slave_id, 0x000F, 0x0000, timeout_ms=1000)
    if ok:
        print("Pressure sensor ID={}: params SAVED to EEPROM".format(slave_id))
    else:
        print("Pressure sensor ID={}: SAVE failed".format(slave_id))
    time.sleep_ms(500)  # Give sensor time to write flash
    return ok


def _float32_dcba(data, offset=0):
    """DCBA byte order: wire=[D,C,B,A] -> rearrange to [A,B,C,D] for big-endian float."""
    if len(data) < offset + 4:
        return None
    b = bytes([data[offset + 3], data[offset + 2], data[offset + 1], data[offset]])
    return struct.unpack(">f", b)[0]

def _float32_abcd(data, offset=0):
    """Big-endian float (ABCD) — used by pressure sensors."""
    if len(data) < offset + 4:
        return None
    return struct.unpack(">f", data[offset:offset + 4])[0]

def _clamp(val, lo, hi):
    """Clamp value to physical limits."""
    if val < lo:
        return lo
    if val > hi:
        return hi
    return val

# ── DO solubility table (mg/L at 100% saturation, sea level) ──
# Source: USGS, standard atmosphere
_DO_SAT_TABLE = {
    0: 14.62, 1: 14.23, 2: 13.84, 3: 13.48, 4: 13.13,
    5: 12.80, 6: 12.48, 7: 12.17, 8: 11.87, 9: 11.59,
    10: 11.33, 11: 11.08, 12: 10.83, 13: 10.60, 14: 10.37,
    15: 10.15, 16: 9.95, 17: 9.74, 18: 9.54, 19: 9.35,
    20: 9.09, 21: 8.91, 22: 8.74, 23: 8.58, 24: 8.42,
    25: 8.26, 26: 8.11, 27: 7.97, 28: 7.83, 29: 7.69,
    30: 7.56, 31: 7.43, 32: 7.31, 33: 7.18, 34: 7.07,
    35: 6.95, 36: 6.84, 37: 6.73, 38: 6.62, 39: 6.52,
    40: 6.41,
}

def _do_at_saturation(temp_c):
    """Return DO (mg/L) at 100% saturation for given temperature (linear interpolation)."""
    t = _clamp(temp_c, 0, 40)
    t_low = int(t)
    t_high = min(t_low + 1, 40)
    frac = t - t_low
    do_low = _DO_SAT_TABLE.get(t_low, 9.09)
    do_high = _DO_SAT_TABLE.get(t_high, 9.09)
    return do_low + (do_high - do_low) * frac

def _get_device_cal(slave_id):
    """Get per-device calibration factors from config_store."""
    cal = config_store.get_section("calibration")
    key = "dev_{}".format(slave_id)
    return cal.get(key, {"k": 1.0, "b": 0.0})

def _set_device_cal(slave_id, k, b=0.0):
    """Save per-device calibration factors to config_store (persistent flash)."""
    cal = config_store.get_section("calibration")
    key = "dev_{}".format(slave_id)
    cal[key] = {"k": round(k, 6), "b": round(b, 6)}
    config_store.set_section("calibration", cal)

def _process_oxygen(data, slave_id, correction=None, label=None):
    """Pure data processing for DO sensor — no I/O."""
    temp = _float32_dcba(data, 0)
    sat_raw = _float32_dcba(data, 4)
    if sat_raw is not None and sat_raw < 2.0:
        sat_raw = sat_raw * 100.0
    do_raw = _float32_dcba(data, 8)
    if temp is None or sat_raw is None or do_raw is None:
        return {"status": "error", "message": "parse error"}

    dev_cal = _get_device_cal(slave_id)
    k = dev_cal.get("k", 1.0)
    b = dev_cal.get("b", 0.0)

    sat_corrected = _clamp(sat_raw * k + b, 0.0, 100.0)
    temp_clamped = _clamp(temp, -40.0, 60.0)
    do_max = _do_at_saturation(temp_clamped)
    do_mg_l = _clamp((sat_corrected / 100.0) * do_max, 0.0, 20.0)

    result = {}
    if label is not None:
        result["sensor"] = label
    result["status"] = "ok"
    result["temperature"] = round(temp_clamped, 2)
    result["saturation"] = round(sat_corrected, 2)
    result["do_mg_l"] = round(do_mg_l, 3)
    result["do_raw"] = round(do_raw, 3)
    result["sat_raw"] = round(sat_raw, 2)
    result["cal_k"] = round(k, 6)

    sal = 0.0
    if correction:
        sal = correction.get("salinity_ppt", 0.0)
    if sal > 0:
        sal_factor = 1.0 - 0.009 * sal
        do_mg_l = _clamp(do_mg_l * sal_factor, 0.0, 20.0)
        result["do_mg_l"] = round(do_mg_l, 3)
        result["salinity_ppt"] = round(sal, 1)
        result["salinity_factor"] = round(sal_factor, 4)
    return result

def read_oxygen(uart, slave_id, correction=None, label=None):
    """Read DO sensor (blocking). Used by webserver for on-demand reads."""
    data = _read_registers(uart, slave_id, 0x2000, 6)
    if not data:
        return {"status": "error", "message": "no response"}
    return _process_oxygen(data, slave_id, correction, label)

async def read_oxygen_async(uart, slave_id, correction=None, label=None):
    """Non-blocking DO sensor read. Use from main loop / asyncio context."""
    data = await _read_registers_async(uart, slave_id, 0x2000, 6)
    if not data:
        return {"status": "error", "message": "no response"}
    return _process_oxygen(data, slave_id, correction, label)

def _process_pressure(data, slave_id, correction=None, label=None):
    """Pure data processing for pressure sensor — no I/O."""
    pressure = _float32_abcd(data, 0)
    if pressure is None:
        return {"status": "error", "message": "parse error"}

    factor = 1.0
    offset = 0.0
    if correction:
        factor = correction.get("pressure_factor", 1.0)
        offset = correction.get("pressure_offset", 0.0)

    p_bar = _clamp(pressure * factor + offset, 0.0, 10.0)

    result = {}
    if label is not None:
        result["sensor"] = label
    result["status"] = "ok"
    result["pressure_raw"] = round(pressure, 4)
    result["pressure_bar"] = round(p_bar, 4)
    result["pressure_psi"] = round(_clamp(p_bar * 14.5038, 0.0, 145.0), 2)
    result["pressure_cmh2o"] = round(_clamp(p_bar * 1019.716, 0.0, 10197.0), 1)
    return result

def read_pressure(uart, slave_id, correction=None, label=None):
    """Read pressure sensor (blocking). Used by webserver for on-demand reads."""
    data = _read_registers(uart, slave_id, 0x0016, 2)
    if not data:
        return {"status": "error", "message": "no response"}
    return _process_pressure(data, slave_id, correction, label)

async def read_pressure_async(uart, slave_id, correction=None, label=None):
    """Non-blocking pressure sensor read. Use from main loop / asyncio context."""
    data = await _read_registers_async(uart, slave_id, 0x0016, 2)
    if not data:
        return {"status": "error", "message": "no response"}
    return _process_pressure(data, slave_id, correction, label)

def read_all():
    """Read all configured devices, respecting per-device intervals."""
    uart = modbus_master.get_uart()
    if not uart:
        return {}
    devices = config_store.get_section("modbus").get("devices", [])
    correction = config_store.get_section("correction")
    gap_ms = config_store.get_section("modbus").get("read_gap_ms", 50)

    readings = {}
    for dev in devices:
        if not dev.get("enabled", True):
            continue
        name = dev.get("name", "sensor_{}".format(dev["id"]))
        dtype = dev.get("type", "dissolved_oxygen")
        sid = dev["id"]

        label = "{}-{}".format(name, sid)
        if dtype == "dissolved_oxygen":
            readings[name] = read_oxygen(uart, sid, correction, label=label)
        elif dtype == "pressure":
            readings[name] = read_pressure(uart, sid, correction, label=label)
        else:
            readings[name] = {"status": "error", "message": "unknown type: " + dtype}

        if gap_ms > 0:
            time.sleep_ms(gap_ms)
    gc.collect()
    return readings

async def read_all_async():
    """Non-blocking read_all — yields to asyncio during every I/O wait.
    Use this from the main loop instead of read_all()."""
    uart = modbus_master.get_uart()
    if not uart:
        return {}
    devices = config_store.get_section("modbus").get("devices", [])
    correction = config_store.get_section("correction")
    gap_ms = config_store.get_section("modbus").get("read_gap_ms", 50)

    readings = {}
    for dev in devices:
        if not dev.get("enabled", True):
            continue
        name = dev.get("name", "sensor_{}".format(dev["id"]))
        dtype = dev.get("type", "dissolved_oxygen")
        sid = dev["id"]
        label = "{}-{}".format(name, sid)

        if dtype == "dissolved_oxygen":
            readings[name] = await read_oxygen_async(uart, sid, correction, label=label)
        elif dtype == "pressure":
            readings[name] = await read_pressure_async(uart, sid, correction, label=label)
        else:
            readings[name] = {"status": "error", "message": "unknown type: " + dtype}

        if gap_ms > 0:
            await asyncio.sleep_ms(gap_ms)

    gc.collect()
    return readings

def read_device(dev, uart=None, correction=None):
    """Read a single device."""
    if not uart:
        uart = modbus_master.get_uart()
    if not uart:
        return {"status": "error", "message": "no uart"}
    if not correction:
        correction = config_store.get_section("correction")
    dtype = dev.get("type", "dissolved_oxygen")
    sid = dev["id"]
    name = dev.get("name", "sensor_{}".format(sid))
    label = "{}-{}".format(name, sid)
    if dtype == "dissolved_oxygen":
        return read_oxygen(uart, sid, correction, label=label)
    elif dtype == "pressure":
        return read_pressure(uart, sid, correction, label=label)
    return {"status": "error", "message": "unknown type"}


def init_device_ids(timeout_ms=200):
    """On boot: verify each configured device responds at its ID.
    If not, try factory defaults (1-3) and re-assign the configured ID.
    Uses short timeouts to avoid blocking autonomous boot for too long."""
    uart = modbus_master.get_uart()
    if not uart:
        print("init_device_ids: no uart")
        return
    devices = config_store.get_section("modbus").get("devices", [])
    if not devices:
        return

    print("Initializing device IDs...")
    for dev in devices:
        sid = dev["id"]
        dtype = dev.get("type", "dissolved_oxygen")
        name = dev.get("name", "sensor_{}".format(sid))

        if dtype == "dissolved_oxygen":
            data = _read_registers(uart, sid, 0x2000, 2, timeout_ms=timeout_ms)
        else:
            data = _read_registers(uart, sid, 0x0016, 2, timeout_ms=timeout_ms)

        if data:
            print("  {} (ID={}) OK".format(name, sid))
            continue

        print("  {} (ID={}) no response, scanning factory defaults...".format(name, sid))
        found_at = None
        for factory_id in [1, 2, 3]:
            if factory_id == sid:
                continue
            if dtype == "dissolved_oxygen":
                data = _read_registers(uart, factory_id, 0x2000, 2, timeout_ms=timeout_ms)
            else:
                data = _read_registers(uart, factory_id, 0x0016, 2, timeout_ms=timeout_ms)
            if data:
                found_at = factory_id
                break
            time.sleep_ms(30)

        if found_at is not None:
            print("  {} found at factory ID={}, reassigning to ID={}...".format(name, found_at, sid))
            ok = change_slave_id(uart, found_at, sid, dtype)
            if ok:
                print("  {} ID reassigned OK (save included for pressure)".format(name))
            else:
                print("  {} ID reassign FAILED".format(name))
            time.sleep_ms(250)
        else:
            print("  {} NOT FOUND at any factory default".format(name))

def scan_bus(start=1, end=32):
    """Scan Modbus bus for responding devices."""
    uart = modbus_master.get_uart()
    if not uart:
        return []
    found = []
    for sid in range(start, end + 1):
        data = _read_registers(uart, sid, 0x2000, 2, timeout_ms=300)
        if data:
            found.append({"id": sid, "type": "dissolved_oxygen"})
            continue
        data = _read_registers(uart, sid, 0x0016, 2, timeout_ms=300)
        if data:
            found.append({"id": sid, "type": "pressure"})
        time.sleep_ms(50)
    gc.collect()
    return found

def read_oxygen_kb(uart, slave_id):
    """Read K/B calibration from ESP32 flash (not from sensor registers)."""
    dev_cal = _get_device_cal(slave_id)
    return {"k": dev_cal.get("k", 1.0), "b": dev_cal.get("b", 0.0)}

def write_oxygen_kb(uart, slave_id, k, b=0.0):
    """Write K/B calibration to ESP32 flash (persistent across power cycles)."""
    if k < 0.5 or k > 2.0:
        return False
    _set_device_cal(slave_id, k, b)
    return True

def read_oxygen_kb_sensor(uart, slave_id):
    """Read K/B from sensor registers 0x2200 (for diagnostics)."""
    data = _read_registers(uart, slave_id, 0x2200, 4)
    if not data:
        return None
    k = _float32_dcba(data, 0)
    b = _float32_dcba(data, 4)
    return {"k": round(k, 6) if k else 0, "b": round(b, 6) if b else 0}

def write_oxygen_kb_sensor(uart, slave_id, k, b=0.0):
    """Write K/B to sensor registers 0x2200 (may not persist on all sensors)."""
    if not uart:
        return False
    k_bytes = struct.pack(">f", k)
    b_bytes = struct.pack(">f", b)
    k_dcba = bytes([k_bytes[3], k_bytes[2], k_bytes[1], k_bytes[0]])
    b_dcba = bytes([b_bytes[3], b_bytes[2], b_bytes[1], b_bytes[0]])

    frame = struct.pack(">BBHHB", slave_id, 0x10, 0x2200, 4, 8) + k_dcba + b_dcba
    crc = _crc16(frame)
    frame += struct.pack("<H", crc)

    while uart.any():
        uart.read(uart.any())
    uart.write(frame)
    time.sleep_ms(300)
    # Verify by reading back
    verify = read_oxygen_kb_sensor(uart, slave_id)
    if verify:
        print("O2 sensor ID={}: K={} B={} written, readback K={} B={}".format(
            slave_id, round(k, 4), round(b, 4), verify["k"], verify["b"]))
    else:
        print("O2 sensor ID={}: K/B write - no readback".format(slave_id))
    return True

def change_slave_id(uart, current_id, new_id, sensor_type="dissolved_oxygen"):
    """Change Modbus slave ID. Tries multiple write methods for compatibility.
    Note: Many sensors only store ID in RAM — use init_device_ids() on boot to re-apply."""
    if not uart:
        return False
    while uart.any():
        uart.read(uart.any())

    if sensor_type == "pressure":
        # FC 0x06 (Write Single Register) to reg 0x0000
        frame = struct.pack(">BBHH", current_id, 0x06, 0x0000, new_id)
        crc = _crc16(frame)
        frame += struct.pack("<H", crc)
        uart.write(frame)
        time.sleep_ms(500)
        # Verify new ID responds
        resp_data = _read_registers(uart, new_id, 0x0016, 2, timeout_ms=500)
        if resp_data is not None:
            # CRITICAL: Send SAVE command to persist in EEPROM (datasheet reg 0x000F)
            save_pressure_params(uart, new_id)
            return True
        return False
    else:
        # 0x0000 removed: on several O2 probes this is a factory-reset register;
        # writing any value resets the sensor to slave ID 0.
        id_regs = [0x3000, 0x07D0, 0x1000]
        candidates = [current_id] if current_id != 0 else [1, 2, 3, 0]

        # Diagnóstico: encontrar el registro y formato de almacenamiento del slave ID.
        # Algunos sensores usan el byte alto del registro (val = id << 8, e.g. ID3 -> 768 = 0x0300).
        diag_regs = [0x3000, 0x07D0, 0x1000, 0x0002, 0x1E00, 0x2000]
        src_label = str(current_id) if current_id != 0 else "broadcast(0)"
        print("O2 diag: leyendo registros de ID en slave {}...".format(src_label))
        id_reg_match = None
        id_reg_shifted = False  # True si ID se almacena en el byte alto (val = id << 8)
        for dreg in diag_regs:
            while uart.any():
                uart.read(uart.any())
            ddata = _read_registers(uart, current_id, dreg, 2, timeout_ms=500)
            if ddata and len(ddata) >= 2:
                val = struct.unpack(">H", ddata[:2])[0]
                direct  = (current_id != 0 and val == current_id)
                shifted = (current_id != 0 and (val >> 8) == current_id and (val & 0xFF) == 0)
                if direct:
                    hit = " <-- ID reg!"
                elif shifted:
                    hit = " <-- ID reg! (byte alto, val=id<<8)"
                else:
                    hit = ""
                print("  reg=0x{:04X} -> {}{}".format(dreg, val, hit))
                if (direct or shifted) and id_reg_match is None:
                    id_reg_match = dreg
                    id_reg_shifted = shifted
            else:
                print("  reg=0x{:04X} -> sin respuesta".format(dreg))
        if id_reg_match is not None:
            print("O2 diag: ID en 0x{:04X}{}".format(
                id_reg_match, " (byte alto)" if id_reg_shifted else ""))
            id_regs = [id_reg_match] + [r for r in id_regs if r != id_reg_match]

        for try_id in candidates:
            # Para IDs normales: verificar que el sensor responde ahí antes de intentar cambio
            if try_id != 0:
                probe = _read_registers(uart, try_id, 0x2000, 2, timeout_ms=300)
                if probe is None:
                    print("O2 src={}: no responde, saltando".format(try_id))
                    continue

            wait = 1000 if try_id != 0 else 1800

            for reg in id_regs:
                # Si el registro almacena el ID en el byte alto, escribir new_id << 8
                write_val = (new_id << 8) if (reg == id_reg_match and id_reg_shifted) else new_id
                while uart.any():
                    uart.read(uart.any())

                # FC 0x06
                frame = struct.pack(">BBHH", try_id, 0x06, reg, write_val)
                crc = _crc16(frame)
                frame += struct.pack("<H", crc)
                uart.write(frame)
                time.sleep_ms(wait)
                while uart.any():
                    uart.read(uart.any())
                # Verificar en new_id con múltiples registros
                for vreg in [0x2000, 0x0016, 0x1000]:
                    resp_data = _read_registers(uart, new_id, vreg, 2, timeout_ms=600)
                    if resp_data is not None:
                        print("O2 ID {} -> {} FC06 reg=0x{:04X} vreg=0x{:04X} src={}".format(current_id, new_id, reg, vreg, try_id))
                        return True

                # FC 0x10
                while uart.any():
                    uart.read(uart.any())
                data = struct.pack(">H", write_val)
                frame = struct.pack(">BBHHB", try_id, 0x10, reg, 1, 2) + data
                crc = _crc16(frame)
                frame += struct.pack("<H", crc)
                uart.write(frame)
                time.sleep_ms(wait)
                while uart.any():
                    uart.read(uart.any())
                for vreg in [0x2000, 0x0016, 0x1000]:
                    resp_data = _read_registers(uart, new_id, vreg, 2, timeout_ms=600)
                    if resp_data is not None:
                        print("O2 ID {} -> {} FC10 reg=0x{:04X} vreg=0x{:04X} src={}".format(current_id, new_id, reg, vreg, try_id))
                        return True

                print("O2 src={} reg=0x{:04X} FAILED".format(try_id, reg))

        # Escaneo final: el comando broadcast pudo haberse ejecutado sin respuesta verificable
        if current_id == 0:
            print("O2 escaneo final post-broadcast...")
            for sid in range(1, 33):
                while uart.any():
                    uart.read(uart.any())
                resp = _read_registers(uart, sid, 0x2000, 2, timeout_ms=200)
                if resp is not None:
                    print("O2 sensor encontrado en ID={} tras broadcast".format(sid))
                    if sid == new_id:
                        return True
                    break

        print("O2 sensor ID change {} -> {} FAILED all methods/registers".format(current_id, new_id))
        return False

def read_sensor_sn(uart, slave_id):
    """Read sensor serial number from register 0x1000."""
    data = _read_registers(uart, slave_id, 0x1000, 8)
    if not data:
        return None
    try:
        sn = data.decode("ascii").strip("\x00").strip()
        return sn if sn else None
    except:
        return None

def read_slave_id_pressure(uart, slave_id):
    """Read current slave address from pressure sensor register 0x0000."""
    data = _read_registers(uart, slave_id, 0x0000, 1)
    if not data or len(data) < 2:
        return None
    addr = struct.unpack(">H", data[:2])[0]
    return addr
