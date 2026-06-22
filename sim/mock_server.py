"""
OmniData mock backend — sirve index.html y emula los endpoints /api/* del firmware.
Credenciales: admin / Omni2026 (de config.py).
Arranque: uvicorn mock_server:app --port 8080 --reload
"""
from __future__ import annotations

import json
import math
import os
import random
import secrets
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

ROOT = Path(__file__).resolve().parent.parent
INDEX_HTML = ROOT / "index.html"
STATE_FILE = Path(__file__).resolve().parent / "state.json"

AUTH_USERS: dict[str, dict[str, str]] = {
    "admin":   {"pass": "Omni2026",  "role": "admin"},
    "tecnico": {"pass": "Calib2026", "role": "tecnico"},
}
AUTH_TOKEN_HOURS = 8

ROLE_TECH_ALLOWED = {
    "/api/whoami",
    "/api/status",
    "/api/sensors",
    "/api/modbus/scan",
    "/api/sensor/sn",
    "/api/calibrate/oxygen/kb",
    "/api/calibrate/oxygen/reset",
    "/api/calibrate/oxygen/auto",
    "/api/calibrate/pressure/zero",
}

BOOT_TIME = time.time()
_tokens: dict[str, tuple[float, str]] = {}

# ── Estado inicial (sobrescribe algunos defaults para demo con datos vivos) ──
DEFAULT_STATE: dict[str, Any] = {
    "network": {
        "dhcp": True, "ip": "192.168.10.77", "subnet": "255.255.255.0",
        "gateway": "192.168.10.1", "dns": "192.168.10.1",
    },
    "ap": {"enabled": True, "ssid": "", "password": "omni1234", "ip": "192.168.4.1"},
    "mqtt": {
        "enabled": True, "broker": "127.0.0.1", "port": 1883, "user": "", "password": "",
        "topic_prefix": "omnidata", "publish_interval_ms": 10000,
        "passive_interval_ms": 2000, "stress_interval_ms": 500,
    },
    "modbus": {
        "baudrate": 9600, "timeout_ms": 500, "read_gap_ms": 200,
        "devices": [
            {"id": 1, "name": "DO_tanque_1", "type": "dissolved_oxygen", "enabled": True, "read_interval": 1000},
            {"id": 2, "name": "DO_tanque_2", "type": "dissolved_oxygen", "enabled": True, "read_interval": 1000},
            {"id": 3, "name": "presion_linea", "type": "pressure", "enabled": True, "read_interval": 1000},
        ],
    },
    "correction": {
        "salinity_ppt": 0.0, "pressure_factor": 1.0, "pressure_offset": 0.0,
        "pressure_min": 0.0, "pressure_max": 6.0,
    },
    "watchdog": {"eth_timeout": 60, "mqtt_timeout": 120, "wdt_timeout": 120},
    "calibration": {},
    "device_id": "OMNI-SIM001",
    "tx_id": "",
}

_dio_outputs = {"Relay1": 0, "Relay2": 0}
_dio_inputs = {"DI1": 0, "DI2": 0}
_cal_kb: dict[int, dict[str, float]] = {}  # sid -> {"k": float, "b": float}
_crash_log: list[dict] = []


def load_state() -> dict[str, Any]:
    if STATE_FILE.exists():
        try:
            with STATE_FILE.open("r", encoding="utf-8") as f:
                data = json.load(f)
            merged = json.loads(json.dumps(DEFAULT_STATE))
            for k, v in data.items():
                if isinstance(v, dict) and isinstance(merged.get(k), dict):
                    merged[k].update(v)
                else:
                    merged[k] = v
            return merged
        except (OSError, ValueError):
            pass
    return json.loads(json.dumps(DEFAULT_STATE))


def save_state(state: dict[str, Any]) -> None:
    with STATE_FILE.open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


STATE = load_state()


# ── Simuladores de sensores ──────────────────────────────────────────────
def sim_oxygen(sid: int, now: float) -> dict[str, Any]:
    cal = _cal_kb.get(sid, {"k": 1.0, "b": 0.0})
    base_temp = 22.0 + 2.0 * math.sin(now / 30 + sid)
    temp = base_temp + random.uniform(-0.05, 0.05)
    sat_raw = 85 + 10 * math.sin(now / 15 + sid * 0.7) + random.uniform(-0.8, 0.8)
    sat_raw = max(0.0, min(200.0, sat_raw))
    sat_corr = sat_raw * cal["k"] + cal["b"]
    sat_corr = max(0.0, min(200.0, sat_corr))

    do_sat_table = {
        0: 14.62, 5: 12.77, 10: 11.29, 15: 10.08, 20: 9.09,
        25: 8.26, 30: 7.56, 35: 6.95, 40: 6.41,
    }
    t_low = int(temp // 5) * 5
    t_high = t_low + 5
    do_low = do_sat_table.get(t_low, 9.09)
    do_high = do_sat_table.get(t_high, 9.09)
    frac = (temp - t_low) / 5 if t_high != t_low else 0
    do_max = do_low + (do_high - do_low) * frac
    do_mg_l = (sat_corr / 100.0) * do_max

    return {
        "status": "ok",
        "temperature": round(temp, 2),
        "saturation": round(sat_corr, 2),
        "do_mg_l": round(do_mg_l, 3),
        "sat_raw": round(sat_raw, 2),
        "sat_before_k": round(sat_raw, 2),
    }


def sim_pressure(sid: int, now: float) -> dict[str, Any]:
    corr = STATE["correction"]
    factor = corr.get("pressure_factor", 1.0)
    offset = corr.get("pressure_offset", 0.0)
    base = 1.2 + 0.3 * math.sin(now / 20 + sid * 1.3) + random.uniform(-0.01, 0.01)
    p_bar = base * factor + offset
    p_bar = max(0.0, min(6.0, p_bar))
    return {
        "status": "ok",
        "pressure_raw": round(base, 4),
        "pressure_bar": round(p_bar, 4),
        "pressure_psi": round(p_bar * 14.5038, 2),
        "pressure_cmh2o": round(p_bar * 1019.716, 1),
    }


# ── FastAPI ──────────────────────────────────────────────────────────────
app = FastAPI(title="OmniData Mock", docs_url=None, redoc_url=None)


def check_auth(request: Request) -> str:
    """Valida token y devuelve el rol. Además aplica ACL por ruta si el rol es 'tecnico'."""
    token = request.headers.get("authorization", "").replace("Bearer ", "")
    entry = _tokens.get(token)
    if not entry or time.time() > entry[0]:
        _tokens.pop(token, None)
        raise HTTPException(status_code=401, detail={"status": "error", "message": "unauthorized"})
    role = entry[1]
    if role == "tecnico" and request.url.path not in ROLE_TECH_ALLOWED:
        raise HTTPException(status_code=403, detail={"status": "error", "message": "forbidden for role 'tecnico'"})
    return role


# Script inyectado al HTML para aplicar visibilidad de pestañas según rol.
_ROLE_INJECT = """
<script>
(function(){
  function applyRole(role){
    var tabs=document.querySelectorAll('nav.tabs a');
    if(role==='tecnico'){
      var cal=null;
      for(var i=0;i<tabs.length;i++){
        var t=tabs[i].getAttribute('data-tab');
        if(t==='calibracion'){cal=tabs[i];}
        else{tabs[i].style.display='none';}
      }
      if(cal){cal.click();}
      var logoutBtn=document.querySelector('[onclick*="doLogout"]');
      if(logoutBtn){var b=document.createElement('span');b.textContent=' (tecnico)';b.style.cssText='color:var(--muted);font-size:.7rem;margin-right:.5rem';logoutBtn.parentNode.insertBefore(b,logoutBtn);}
    }
  }
  function fetchRole(){
    var token=sessionStorage.getItem('omni_token');
    if(!token)return;
    fetch('/api/whoami',{headers:{'Authorization':'Bearer '+token}})
      .then(function(r){return r.ok?r.json():null;})
      .then(function(d){if(d&&d.role){sessionStorage.setItem('omni_role',d.role);applyRole(d.role);}})
      .catch(function(){});
  }
  // hook showApp() para reaplicar tras login
  var iv=setInterval(function(){
    if(typeof window.showApp==='function'&&!window.__roleHooked){
      window.__roleHooked=true;
      var orig=window.showApp;
      window.showApp=function(){orig.apply(this,arguments);fetchRole();};
      clearInterval(iv);
    }
  },50);
  if(document.readyState==='loading'){document.addEventListener('DOMContentLoaded',fetchRole);}
  else{fetchRole();}
})();
</script>
"""


def _render_index() -> str:
    html = INDEX_HTML.read_text(encoding="utf-8")
    return html.replace("</body>", _ROLE_INJECT + "</body>", 1)


@app.get("/", response_class=HTMLResponse)
async def root() -> HTMLResponse:
    return HTMLResponse(_render_index())


@app.get("/index.html", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    return HTMLResponse(_render_index())


# ── Auth ─────────────────────────────────────────────────────────────────
@app.post("/api/login")
async def login(payload: dict) -> dict:
    user = payload.get("user", "")
    password = payload.get("password", "")
    u = AUTH_USERS.get(user)
    if u and password == u["pass"]:
        token = secrets.token_hex(16)
        _tokens[token] = (time.time() + AUTH_TOKEN_HOURS * 3600, u["role"])
        return {"status": "ok", "token": token, "role": u["role"]}
    raise HTTPException(status_code=401, detail={"status": "error", "message": "invalid credentials"})


@app.get("/api/whoami")
async def whoami(request: Request) -> dict:
    role = check_auth(request)
    return {"status": "ok", "role": role}


# ── Status / Config ──────────────────────────────────────────────────────
@app.get("/api/status")
async def status(request: Request) -> dict:
    check_auth(request)
    heap = int(100_000 + 30_000 * math.sin(time.time() / 7) + random.randint(-5_000, 5_000))
    return {
        "device_id": STATE.get("device_id", "OMNI-SIM001"),
        "version": "v10.0 hotfix19 (SIM)",
        "board": "v27-A2",
        "board_label": "KC868-A2 v2.5 (simulado)",
        "network": {"ip": "127.0.0.1", "mac": "AA:BB:CC:DD:EE:FF", "connected": True},
        "ap": {"active": STATE["ap"].get("enabled", True), "ip": STATE["ap"].get("ip", "")},
        "mqtt_connected": True,
        "uptime": time.time() - BOOT_TIME,
        "heap_free": heap,
        "alive_ids": [d["id"] for d in STATE["modbus"].get("devices", []) if d.get("enabled")],
    }


@app.get("/api/config")
async def get_config(request: Request) -> dict:
    check_auth(request)
    return STATE


@app.get("/api/sensors")
async def get_sensors(request: Request) -> dict:
    check_auth(request)
    now = time.time()
    out: dict[str, Any] = {}
    for dev in STATE["modbus"].get("devices", []):
        if not dev.get("enabled", True):
            continue
        name = dev.get("name", f"sensor_{dev['id']}")
        if dev.get("type") == "dissolved_oxygen":
            out[name] = sim_oxygen(dev["id"], now)
        elif dev.get("type") == "pressure":
            out[name] = sim_pressure(dev["id"], now)
        else:
            out[name] = {"status": "error", "message": f"unknown type {dev.get('type')}"}
    return out


@app.get("/api/digital_io")
async def get_dio(request: Request) -> dict:
    check_auth(request)
    _dio_inputs["DI1"] = int(time.time()) % 12 < 6
    _dio_inputs["DI2"] = int(time.time()) % 8 < 4
    return {"inputs": {k: int(v) for k, v in _dio_inputs.items()},
            "outputs": dict(_dio_outputs), "analog": {}}


@app.post("/api/digital_io/set")
async def set_dio(request: Request, payload: dict) -> dict:
    check_auth(request)
    ch = str(payload.get("channel", ""))
    val = int(payload.get("value", 0))
    if ch in _dio_outputs:
        _dio_outputs[ch] = val
        return {"status": "ok"}
    return {"status": "error", "message": f"unknown channel {ch}"}


# ── Saves de secciones (todos el mismo patrón) ───────────────────────────
def _save_section(section: str, data: dict) -> None:
    if section in STATE and isinstance(STATE[section], dict):
        STATE[section].update(data)
    else:
        STATE[section] = data
    save_state(STATE)


@app.post("/api/config/network")
async def save_network(request: Request, payload: dict) -> dict:
    check_auth(request); _save_section("network", payload); return {"status": "ok"}


@app.post("/api/config/mqtt")
async def save_mqtt(request: Request, payload: dict) -> dict:
    check_auth(request); _save_section("mqtt", payload); return {"status": "ok"}


@app.post("/api/config/modbus")
async def save_modbus(request: Request, payload: dict) -> dict:
    check_auth(request); _save_section("modbus", payload); return {"status": "ok"}


@app.post("/api/config/ap")
async def save_ap(request: Request, payload: dict) -> dict:
    check_auth(request); _save_section("ap", payload); return {"status": "ok"}


@app.post("/api/config/watchdog")
async def save_watchdog(request: Request, payload: dict) -> dict:
    check_auth(request); _save_section("watchdog", payload); return {"status": "ok"}


@app.post("/api/config/correction")
async def save_correction(request: Request, payload: dict) -> dict:
    check_auth(request); _save_section("correction", payload); return {"status": "ok"}


@app.post("/api/config/device_id")
async def save_device_id(request: Request, payload: dict) -> dict:
    check_auth(request)
    did = payload.get("device_id", "")
    STATE["device_id"] = did
    save_state(STATE)
    return {"status": "ok", "device_id": did}


@app.post("/api/config/device_id/generate")
async def gen_device_id(request: Request) -> dict:
    check_auth(request)
    mac6 = "".join(f"{random.randint(0, 255):02X}" for _ in range(3))
    did = "OMNI-" + mac6
    STATE["device_id"] = did
    save_state(STATE)
    return {"status": "ok", "device_id": did}


# ── Modbus ───────────────────────────────────────────────────────────────
@app.get("/api/modbus/scan")
async def modbus_scan(request: Request) -> dict:
    check_auth(request)
    devices = []
    for d in STATE["modbus"].get("devices", []):
        devices.append({"id": d["id"], "type": d.get("type", "unknown"),
                        "name": d.get("name", ""), "responding": True})
    return {"devices": devices}


@app.get("/api/modbus/detect")
async def modbus_detect(request: Request) -> dict:
    check_auth(request)
    ids = [d["id"] for d in STATE["modbus"].get("devices", []) if d.get("enabled")]
    return {"mode": "detect", "ids": ids}


@app.post("/api/modbus/change_id")
async def modbus_change_id(request: Request, payload: dict) -> dict:
    check_auth(request)
    current = int(payload.get("current_id", 0))
    new = int(payload.get("new_id", 0))
    if not (0 <= current <= 247) or not (1 <= new <= 247):
        return {"status": "error", "message": "ID fuera de rango (origen 0-247, destino 1-247)"}
    for d in STATE["modbus"]["devices"]:
        if d["id"] == current:
            d["id"] = new
            save_state(STATE)
            return {"status": "ok", "message": f"id {current} -> {new}"}
    return {"status": "error", "message": f"id {current} no encontrado"}


# ── Calibración ──────────────────────────────────────────────────────────
@app.get("/api/calibrate/oxygen/kb")
async def read_kb(request: Request, id: int = 1) -> dict:
    check_auth(request)
    cal = _cal_kb.get(id, {"k": 1.0, "b": 0.0})
    return {"status": "ok", "k": cal["k"], "b": cal["b"], "sensor_k": cal["k"], "sensor_b": cal["b"]}


@app.post("/api/calibrate/oxygen/kb")
async def write_kb(request: Request, payload: dict) -> dict:
    check_auth(request)
    k = float(payload.get("k", 1.0))
    b = float(payload.get("b", 0.0))
    sid = int(payload.get("id", 1))
    if k < 0.5 or k > 2.0:
        return {"status": "error", "message": f"K={k} fuera de rango (0.5-2.0)"}
    _cal_kb[sid] = {"k": k, "b": b}
    return {"status": "ok", "k": k, "b": b, "stored_in": "esp32_flash"}


@app.post("/api/calibrate/oxygen/reset")
async def reset_kb(request: Request, payload: dict) -> dict:
    check_auth(request)
    sid = int(payload.get("id", 1))
    _cal_kb[sid] = {"k": 1.0, "b": 0.0}
    return {"status": "ok", "k": 1.0, "b": 0.0}


@app.post("/api/calibrate/oxygen/auto")
async def cal_oxygen_auto(request: Request, payload: dict) -> dict:
    check_auth(request)
    sid = int(payload.get("id", 1))
    samples = int(payload.get("samples", 30))
    dry_run = bool(payload.get("dry_run", False))
    now = time.time()
    readings = [sim_oxygen(sid, now + i * 0.1)["sat_raw"] for i in range(samples)]
    avg = sum(readings) / len(readings) if readings else 0
    if avg <= 0:
        return {"status": "error", "message": "sat avg 0"}
    new_k = 100.0 / avg
    if not (0.5 <= new_k <= 2.0):
        return {"status": "error", "message": f"K={new_k:.4f} fuera de rango"}
    if not dry_run:
        _cal_kb[sid] = {"k": new_k, "b": 0.0}
    return {
        "status": "ok", "dry_run": dry_run, "samples": len(readings),
        "average_sat_raw": round(avg, 2), "average_sat": round(avg, 2),
        "new_k": round(new_k, 6), "saved": not dry_run, "stored_in": "esp32_flash",
    }


@app.post("/api/calibrate/pressure/zero")
async def cal_pressure_zero(request: Request, payload: dict) -> dict:
    check_auth(request)
    sid = int(payload.get("id", 1))
    r = sim_pressure(sid, time.time())
    offset = -r["pressure_raw"]
    STATE["correction"]["pressure_offset"] = round(offset, 6)
    save_state(STATE)
    return {"status": "ok", "offset": round(offset, 6), "pressure_before": r["pressure_raw"]}


@app.get("/api/sensor/sn")
async def read_sn(request: Request, id: int = 1) -> dict:
    check_auth(request)
    return {"status": "ok", "sn": f"SN-SIM-{id:04d}-{int(BOOT_TIME) % 10000}"}


# ── Crash log ────────────────────────────────────────────────────────────
@app.get("/api/crash_log")
async def crash_log(request: Request) -> dict:
    check_auth(request)
    return {"crashes": _crash_log, "count": len(_crash_log)}


@app.post("/api/crash_log/clear")
async def crash_log_clear(request: Request) -> dict:
    check_auth(request)
    _crash_log.clear()
    return {"status": "ok"}


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"status": "error", "message": str(exc.detail)}
    return JSONResponse(detail, status_code=exc.status_code)


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", "8080"))
    print(f"[MOCK] OmniData simulator — http://127.0.0.1:{port}")
    for u, meta in AUTH_USERS.items():
        print(f"[MOCK] Login: {u} / {meta['pass']}  (role={meta['role']})")
    uvicorn.run("mock_server:app", host="127.0.0.1", port=port, reload=False)
