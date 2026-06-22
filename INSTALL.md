# OmniData v10.0 — Guía de instalación

Placa: **KC868-A2 v2.5** · MCU: **ESP32 WROOM-32E** · Firmware: **MicroPython**

---

## Requisitos previos

- PC con Windows 10/11
- Cable USB-C o Micro-USB al ESP32 (según tu placa)
- Python 3.x instalado en el PC ([python.org](https://www.python.org/downloads/))
- Conexión a internet para descargar firmware y herramientas

---

## Paso 1 — Instalar Thonny

1. Descarga Thonny desde [thonny.org](https://thonny.org)
2. Ejecuta el instalador y sigue los pasos por defecto
3. Al abrir Thonny por primera vez:
   - Menú **Herramientas → Opciones → Intérprete**
   - Selecciona **MicroPython (ESP32)**
   - Puerto: déjalo en "Detectar automáticamente" por ahora

---

## Paso 2 — Descargar el firmware MicroPython para ESP32

1. Ve a [micropython.org/download/ESP32_GENERIC](https://micropython.org/download/ESP32_GENERIC/)
2. Descarga la versión estable más reciente (archivo `.bin`, p. ej. `ESP32_GENERIC-20241129-v1.24.1.bin`)
3. Guarda el `.bin` en una carpeta accesible (p. ej. `C:\firmware\`)

---

## Paso 3 — Flashear MicroPython al ESP32

### Opción A — Desde Thonny (más fácil)

1. Conecta el ESP32 al PC por USB
2. Abre Thonny → **Herramientas → Opciones → Intérprete**
3. Haz clic en **"Instalar o actualizar MicroPython"**
4. Selecciona el puerto COM del ESP32
5. En "Firmware", selecciona el archivo `.bin` descargado
6. Marca **"Borrar todo el flash antes de instalar"**
7. Haz clic en **Instalar** y espera (~30 segundos)

### Opción B — Con esptool (línea de comandos)

```bash
pip install esptool

# Borrar flash
esptool.py --chip esp32 --port COM3 erase_flash

# Flashear firmware (ajusta el nombre del .bin y el puerto COM)
esptool.py --chip esp32 --port COM3 --baud 460800 write_flash -z 0x1000 ESP32_GENERIC-20241129-v1.24.1.bin
```

> Reemplaza `COM3` por el puerto real. Lo encuentras en **Administrador de dispositivos → Puertos (COM y LPT)**.

---

## Paso 4 — Verificar la instalación

1. En Thonny, selecciona el puerto COM correcto (**Herramientas → Opciones → Intérprete**)
2. Haz clic en **Stop/Restart** (ícono rojo) — deberías ver el prompt `>>>` en la consola
3. Escribe `import sys; print(sys.version)` y presiona Enter
4. Debe responder algo como `3.4.0; MicroPython v1.24.1 on 2024-11-29`

---

## Paso 5 — Subir los archivos del firmware OmniData

### Orden de subida (importante)

Sube los archivos en este orden para evitar errores de importación al arrancar:

**1. Librería umqtt (carpeta `lib/`)**

En Thonny, botón derecho sobre el ESP32 en el panel de archivos → **Nueva carpeta** → `lib`  
Dentro de `lib`, crea otra carpeta `umqtt`.  
Sube los tres archivos:

| Archivo local | Destino en ESP32 |
|---|---|
| `lib/umqtt/__init__.py` | `/lib/umqtt/__init__.py` |
| `lib/umqtt/simple.py` | `/lib/umqtt/simple.py` |
| `lib/umqtt/robust.py` | `/lib/umqtt/robust.py` |

**2. Módulos del sistema**

| Archivo local | Destino en ESP32 |
|---|---|
| `config.py` | `/config.py` |
| `config_store.py` | `/config_store.py` |
| `auth.py` | `/auth.py` |
| `network_manager.py` | `/network_manager.py` |
| `modbus_master.py` | `/modbus_master.py` |
| `modbus_reader.py` | `/modbus_reader.py` |
| `mqtt_client.py` | `/mqtt_client.py` |
| `mqtt_commands.py` | `/mqtt_commands.py` |
| `delta_publisher.py` | `/delta_publisher.py` |
| `dio.py` | `/dio.py` |
| `dns_server.py` | `/dns_server.py` |
| `mem_monitor.py` | `/mem_monitor.py` |
| `webserver.py` | `/webserver.py` |

**3. Interfaz web**

| Archivo local | Destino en ESP32 |
|---|---|
| `index.html` | `/index.html` |

**4. Archivos de arranque (subir al final)**

| Archivo local | Destino en ESP32 |
|---|---|
| `boot.py` | `/boot.py` |
| `main.py` | `/main.py` |

> `main.py` siempre al último — el ESP32 lo ejecuta automáticamente al encender.

### Cómo subir cada archivo en Thonny

1. En el panel izquierdo (archivos locales), navega a la carpeta `txv2/`
2. Haz clic derecho sobre el archivo → **"Subir a /"**
3. Confirma la sobrescritura si ya existe

---

## Paso 6 — Primer arranque

1. Desconecta y reconecta el ESP32 (o presiona el botón RESET de la placa)
2. En Thonny, abre la consola serial — deberías ver:

```
OmniData v10.0 booting...
[NET] Ethernet init...
[NET] IP: 192.168.10.77
[WEB] Server started on port 80
[MQTT] Connecting...
```

3. Desde un navegador en la misma red, abre `http://192.168.10.77`
4. Inicia sesión con:
   - **Usuario:** `admin`
   - **Contraseña:** `Omni2026`

---

## Paso 7 — Configuración inicial desde la UI

1. **Tab Red** — configura IP estática o activa DHCP según tu red
2. **Tab Modbus** — agrega los sensores (ID Modbus, tipo, nombre)
3. **Tab MQTT** — configura broker, usuario y contraseña
4. **Tab Calibración** — calibra O₂ y presión si es necesario

---

## Resolución de problemas

| Síntoma | Causa probable | Solución |
|---|---|---|
| Thonny no detecta el ESP32 | Driver USB no instalado | Instala el driver CP210x o CH340 según el chip USB de tu placa |
| `esptool` no encuentra el puerto | ESP32 en modo normal | Mantén presionado el botón **BOOT** al conectar el USB |
| Error `OSError: [Errno 2]` al importar | Falta un archivo | Verifica que todos los `.py` están en la raíz del ESP32 |
| La UI no carga en el navegador | IP incorrecta o red diferente | Conecta al AP WiFi `OmniData-XXXXXX` (pass: `omni1234`) y accede a `http://192.168.4.1` |
| Pantalla en blanco en la UI | `index.html` no subido | Sube `index.html` a la raíz del ESP32 |
| Watchdog reset en bucle | Heap muy bajo | Reduce el número de devices configurados o aumenta el intervalo de lectura |

---

## Red de emergencia (AP WiFi)

Si el Ethernet no está disponible o la IP es desconocida, el dispositivo levanta un **punto de acceso WiFi** automáticamente:

- **SSID:** `OmniData-XXXXXX` (los últimos 6 dígitos son la MAC)
- **Contraseña:** `omni1234`
- **URL:** `http://192.168.4.1`

---

## Versiones de referencia

| Componente | Versión |
|---|---|
| Firmware OmniData | v10.0 hotfix19b |
| MicroPython recomendado | v1.24.x (ESP32_GENERIC) |
| Thonny | 4.x |
| esptool | 4.x |
| Placa | KC868-A2 v2.5 (v27-A2) |
