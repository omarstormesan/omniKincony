# OmniData — simulador visual

Backend mock que sirve la UI real (`../index.html`) con datos de sensores
animados (senoide + ruido) y endpoints REST idénticos al firmware.

## Uso

```bash
cd sim
pip install -r requirements.txt
python mock_server.py
```

Abre http://127.0.0.1:8080:
- `admin` / `Omni2026` → acceso completo (todas las pestañas).
- `tecnico` / `Calib2026` → solo pestaña **Calibración**. Los demás endpoints devuelven 403.

## Qué emula

- `/api/login`, `/api/status` (heap oscilante, uptime real)
- `/api/sensors` — 3 sensores precargados (2 O₂ + 1 presión) con datos vivos
- `/api/digital_io` — 2 inputs con toggle temporal, 2 relays toggleables
- `/api/config/*` — persiste en `sim/state.json`
- `/api/modbus/{scan,detect,change_id}`
- Calibración O₂ (K/B manual, auto-calibración, reset) y presión (zero)
- Crash log

## Qué NO emula

- Timing real del SoC, fragmentación de heap, WDT hardware
- Fallos de UART / RS-485 / Ethernet
- Persistencia en flash (usa JSON local)

Para validar el firmware real usa Wokwi o placa física.
