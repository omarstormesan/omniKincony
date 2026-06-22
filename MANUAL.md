# OmniData v10.0 — Manual de Usuario

**Placa:** KC868-A2 v2.5 · **Firmware:** v10.0 hotfix20 · **Acceso:** `http://<IP>/`

---

## Acceso a la interfaz

### URL de acceso

| Escenario | URL |
|---|---|
| Ethernet conectado (DHCP) | `http://<IP asignada por router>/` |
| Ethernet estático | `http://192.168.10.77/` (default) |
| WiFi AP (sin Ethernet) | `http://192.168.4.20/` |

### Login

- **Usuario:** `admin`
- **Contraseña:** `Omni2026`

La sesión dura 8 horas y se almacena en el navegador. Al cerrar la pestaña se cierra la sesión.

---

## Barra superior

Siempre visible en la parte superior de la pantalla. Muestra el estado en tiempo real, actualizado cada **10 segundos**.

| Indicador | Significado |
|---|---|
| `ETH: <IP>` (verde) | Ethernet activo con IP asignada |
| `ETH: --` (rojo) | Sin enlace Ethernet |
| `MQTT: OK` (verde) | Conectado al broker |
| `MQTT: OFF` (rojo) | Sin conexión MQTT |
| `RAM: <KB>` | Heap libre del ESP32 (normal > 60 KB) |
| **Salir** | Cierra la sesión |

---

## Tab: Estado

Vista principal. Se actualiza automáticamente cada **10 segundos**.

### Sensores

Muestra una tarjeta por cada sensor configurado en Modbus.

**Sensor de Oxígeno Disuelto (DO):**

| Campo | Descripción |
|---|---|
| DO | Oxígeno disuelto en mg/L (con factor K aplicado) |
| Temp | Temperatura del agua en °C |
| Sat | Saturación de oxígeno en % (con factor K aplicado) |

**Sensor de Presión:**

| Campo | Descripción |
|---|---|
| Presión | Presión en bar |
| PSI | Presión en PSI |
| cm H₂O | Presión en centímetros de columna de agua |

Si el sensor no responde aparece el mensaje de error en rojo.

### Información del dispositivo

| Campo | Descripción |
|---|---|
| Device ID | Identificador único del dispositivo (usado en los tópicos MQTT) |
| Versión | Versión del firmware |
| Uptime | Tiempo encendido desde el último arranque |

---

## Tab: Red

### Ethernet

Configuración de la interfaz LAN. Los cambios requieren **reiniciar el dispositivo**.

| Campo | Descripción |
|---|---|
| Modo DHCP | El router asigna la IP automáticamente |
| Modo IP Fija | IP, Máscara, Gateway y DNS se configuran manualmente |

**Modo DHCP (recomendado en redes con router):** activar el toggle, guardar y reiniciar.

**IP Fija:** desactivar el toggle, completar los cuatro campos y guardar.

> Valores por defecto (IP fija): IP `192.168.10.77`, Máscara `255.255.255.0`, GW `192.168.10.1`, DNS `192.168.10.1`.

### Access Point WiFi

El dispositivo levanta un AP simultáneo al Ethernet para acceso de emergencia.

| Campo | Descripción |
|---|---|
| Habilitado | Activa/desactiva el AP |
| SSID | Nombre de la red WiFi (vacío = `OmniData-XXXXXX` con últimos 6 dígitos MAC) |
| Contraseña | Clave del AP (default: `omni1234`) |
| IP del AP | IP del dispositivo en la red del AP (default: `192.168.4.20`) |

---

## Tab: MQTT

### Broker MQTT

| Campo | Descripción |
|---|---|
| Habilitado | Activa/desactiva la publicación MQTT |
| Servidor | IP o hostname del broker (ej: `192.168.10.50`) |
| Puerto | Puerto TCP del broker (default: `1883`) |
| Usuario / Contraseña | Credenciales si el broker requiere autenticación (dejar vacío si no) |

### Jerarquía de tópicos

Los datos se publican siguiendo el esquema:

```
{cliente}/{centro}/{proveedor}/{sistema}/{ID}/{sensor}
```

| Campo | Ejemplo |
|---|---|
| Cliente | `mowi` |
| Centro | `hueihue` |
| Proveedor | `omnifish` |
| Sistema | `omnidata` |
| ID | `OMNI-9279CC` (Device ID) |
| Sensor | nombre del sensor configurado (ej: `OD`, `presion`) |

**Ejemplo completo:** `mowi/hueihue/omnifish/omnidata/OMNI-9279CC/OD`

El tópico de estado del dispositivo es: `{prefijo}/{ID}/status` (publicado cada 60 s con `retain=true`).

### Intervalos de publicación (modo dual)

El firmware publica en dos modos según si los valores cambian:

| Modo | Cuándo aplica | Intervalo default |
|---|---|---|
| **Pasivo** | Lecturas estables (sin cambios significativos) | 5000 ms |
| **Estrés** | Cambio detectado en algún sensor | 500 ms |

El modo Estrés se mantiene **5 segundos** después del último cambio, luego vuelve a Pasivo.

**Umbrales de cambio** (por debajo de estos valores = sin cambio):

| Sensor | Variable | Umbral |
|---|---|---|
| DO | `do_mg_l` | 0.05 mg/L |
| DO | `temperature` | 0.3 °C |
| DO | `saturation` | 0.5 % |
| Presión | `pressure_bar` | 0.02 bar |

### Identificador del dispositivo

El Device ID se usa como parte del tópico MQTT y como identificador en la red.

- **Guardar:** escribe el ID que se ingresó manualmente.
- **Auto-generar:** genera automáticamente `OMNI-XXXXXX` usando los últimos 6 dígitos de la MAC del ESP32.

---

## Tab: Modbus

### Escaneo de Bus

Detecta todos los dispositivos presentes en el bus RS-485.

1. Clic en **Escanear Bus** — el escaneo recorre IDs del 0 al 32, demora ~20 segundos.
2. El resultado muestra los IDs encontrados y su tipo detectado (DO o Presión).

> El escaneo es solo de lectura, no modifica ningún dispositivo.

### Dispositivos configurados

Lista los sensores que el firmware lee periódicamente.

| Columna | Descripción |
|---|---|
| Nombre | Nombre del sensor (aparece en el tópico MQTT y en la tab Estado) |
| ID | ID Modbus del sensor |
| Tipo | DO (oxígeno disuelto) o Presión |
| Intervalo | Frecuencia de lectura Modbus |
| Estado | Activo / Off |
| × | Elimina el dispositivo de la configuración |

**Agregar dispositivo:**

1. Ingresar Nombre, ID Modbus, Tipo e Intervalo de lectura (mínimo 100 ms).
2. Clic en **Agregar** — el cambio se guarda automáticamente en flash.

> El firmware lee el sensor a la frecuencia del Intervalo. La publicación MQTT es independiente y usa los intervalos Pasivo/Estrés.

### Cambiar ID Modbus

Cambia el ID Modbus de un sensor directamente desde el firmware, sin necesidad de software externo.

| Campo | Descripción |
|---|---|
| ID Actual | ID con el que responde el sensor actualmente (0 = broadcast) |
| ID Nuevo | ID destino (rango 1–247) |
| Tipo Sensor | Seleccionar el tipo correcto antes de cambiar |

**Precaución:** algunos sensores de O₂ no persisten el ID tras un corte de energía. Si eso ocurre, configura el mismo ID en el sensor y en el firmware; el firmware intentará reasignarlo automáticamente en cada arranque.

### Leer Número de Serie (SN)

Ingresa el ID Modbus del sensor y clic en **Leer** para obtener el número de serie almacenado en el registro 0x1000.

---

## Tab: Calibración

### Calibración O₂

El factor K corrige la saturación medida por el sensor. Se almacena en el ESP32 (flash) y es persistente entre reinicios.

**Procedimiento de auto-calibración en aire (recomendado):**

1. Sacar el sensor del agua y dejarlo en el aire libre unos minutos (debe llegar a ~100% saturación en aire).
2. Ingresar el **ID del sensor** y el número de **Muestras** (default 30, duración ~15 s).
3. Clic en **Auto-Calibrar**.
4. El firmware toma las muestras, calcula el promedio de saturación raw y deriva K = 100 / sat_promedio.
5. El resultado muestra el K calculado y cuántas muestras se tomaron.

> Rango válido de K: **0.5 – 2.0**. Si el resultado está fuera de rango, verificar que el sensor esté limpio y en aire limpio.

**Calibración manual (K/B):**

- **Leer K/B:** carga los valores actuales almacenados en el ESP32 para el ID indicado.
- **Escribir K/B:** guarda los valores de K y B editados manualmente.
  - K = factor multiplicativo sobre la saturación (default 1.0)
  - B = offset aditivo (default 0.0, raramente necesario)
- **Reset K=1:** restaura K=1.0 y B=0.0 (sin corrección).

### Calibración Presión

**Calibrar Zero (offset):**

Usar cuando el sensor marca un valor distinto de 0 sin presión aplicada.

1. Asegurarse que el sensor esté sin presión (al aire o en agua sin carga).
2. Clic en **Leer Actual** para ver la lectura actual en cm H₂O.
3. Clic en **Calibrar Zero** — el firmware calcula el offset como `-presion_raw` y lo guarda en la sección `correction`.

**Calcular Factor K:**

Usar cuando se conoce la presión real y se quiere ajustar la escala.

1. Clic en **Leer Actual** para tomar la lectura actual.
2. Clic en **Calcular Factor K** — aparece un diálogo pidiendo la presión real conocida (en cm H₂O).
3. El firmware calcula K = presión\_real / presión\_medida y lo carga en el campo Factor Presión.
4. Clic en **Guardar Correcciones** para persistir.

### Correcciones

Correcciones globales que se aplican a todas las lecturas.

| Campo | Descripción | Efecto |
|---|---|---|
| Salinidad (ppt) | Salinidad del agua | Reduce el DO mg/L por efecto salino (factor = 1 - 0.009 × sal) |
| Factor Presión | Multiplicador de escala | `pressure_bar = raw × factor` |
| Offset Presión | Desplazamiento aditivo | `pressure_bar = raw × factor + offset` |

> Las correcciones se guardan en flash y se aplican en tiempo real a todas las lecturas siguientes.

---

## Tab: Sistema

### Watchdog

Tiempos de vigilancia del firmware. Si se superan, el dispositivo se reinicia automáticamente.

| Campo | Descripción | Default |
|---|---|---|
| ETH Timeout (s) | Segundos sin IP Ethernet antes de reiniciar | 60 s |
| MQTT Timeout (s) | Segundos sin conexión MQTT antes de reconectar | 120 s |
| WDT Timeout (s) | Watchdog de hardware del ESP32 | 120 s |

> El firmware alimenta el WDT de hardware cada 10 segundos. Si el loop principal se cuelga más de 120 s, el hardware resetea el ESP32 automáticamente.

### Digital I/O

Muestra el estado de las entradas y salidas digitales de la placa KC868-A2.

| Tipo | Descripción |
|---|---|
| Entradas (DI1, DI2) | Solo lectura — muestran ON/OFF |
| Salidas/Relés (Relay1, Relay2) | Botón ON/OFF para controlar cada relé |

### Crash Log

Registro de los últimos errores del sistema (reinicios por memoria baja u otros fallos).

- Muestra hasta 20 entradas con el motivo y el uptime al momento del fallo.
- **Limpiar:** elimina el archivo `crashlog.json` del ESP32.

> Un crash de tipo `OOM reboot: heap=XXXX` indica que el heap libre cayó por debajo de 15 KB. Reducir la cantidad de sensores configurados o aumentar los intervalos de lectura.

---

## Referencia rápida de la API REST

Todos los endpoints requieren header `Authorization: Bearer <token>`, excepto `/api/login`.

| Método | Endpoint | Descripción |
|---|---|---|
| POST | `/api/login` | Autenticación, devuelve token |
| GET | `/api/status` | Estado general del dispositivo |
| GET | `/api/config` | Configuración completa |
| GET | `/api/sensors` | Lectura actual de todos los sensores |
| GET | `/api/digital_io` | Estado de entradas y salidas digitales |
| POST | `/api/digital_io/set` | Controlar una salida digital |
| POST | `/api/config/network` | Guardar config de red |
| POST | `/api/config/mqtt` | Guardar config MQTT |
| POST | `/api/config/modbus` | Guardar dispositivos Modbus |
| POST | `/api/config/ap` | Guardar config AP WiFi |
| POST | `/api/config/correction` | Guardar correcciones |
| GET | `/api/modbus/scan` | Escanear bus RS-485 (IDs 0–32) |
| POST | `/api/modbus/change_id` | Cambiar ID Modbus de un sensor |
| GET | `/api/calibrate/oxygen/kb` | Leer K/B del sensor O₂ |
| POST | `/api/calibrate/oxygen/kb` | Escribir K/B en flash |
| POST | `/api/calibrate/oxygen/reset` | Reset K=1, B=0 |
| POST | `/api/calibrate/oxygen/auto` | Auto-calibración en aire |
| POST | `/api/calibrate/pressure/zero` | Calibrar zero de presión |
| GET | `/api/sensor/sn` | Leer número de serie del sensor |
| GET | `/api/crash_log` | Obtener crash log |
| POST | `/api/crash_log/clear` | Limpiar crash log |

---

## Payload MQTT — Estructura de los mensajes

**Sensor O₂ (dissolved_oxygen):**
```json
{
  "status": "ok",
  "temperature": 18.5,
  "saturation": 97.3,
  "do_mg_l": 9.28,
  "do_raw": 9.01,
  "sat_raw": 95.1,
  "cal_k": 1.0231
}
```

**Sensor de Presión:**
```json
{
  "status": "ok",
  "pressure_raw": 0.4812,
  "pressure_bar": 0.4812,
  "pressure_psi": 6.98,
  "pressure_cmh2o": 490.7
}
```

**Estado del dispositivo** (tópico `{prefijo}/{ID}/status`, retain=true, cada 60 s):
```json
{
  "device_id": "OMNI-9279CC",
  "version": "v10.0 hotfix19",
  "board": "v27-A2",
  "ip": "192.168.10.77",
  "uptime": 3742,
  "heap_free": 68432,
  "mqtt": true,
  "passive_interval_ms": 5000,
  "stress_interval_ms": 500
}
```

---

## Comandos MQTT remotos

El dispositivo escucha en el tópico `{prefijo}/{ID}/command`. Las respuestas llegan en `{prefijo}/{ID}/command/response`.

**Formato general:**
```json
{"action": "<accion>", ...parámetros}
```

| Acción | Parámetros | Descripción |
|---|---|---|
| `set_cal_k` | `slave_id`, `k` (0.5–2.0), `b` (opcional) | Actualizar K/B de un sensor O₂ |
| `set_correction` | `salinity_ppt`, `pressure_factor`, `pressure_offset` | Actualizar correcciones |
| `set_read_interval` | `name` (nombre sensor), `interval_ms` (100–60000) | Cambiar intervalo de lectura Modbus |
| `set_publish_interval` | `interval` (1–3600 s) | Cambiar intervalo de publicación de estado |
| `get_config` | — | Obtener configuración actual (contraseña MQTT redactada) |
| `reboot` | — | Reiniciar el dispositivo (con delay de 2 s) |

---

## Solución de problemas

| Síntoma | Causa probable | Solución |
|---|---|---|
| Sensor muestra "no response" en rojo | Sensor desconectado o ID incorrecto | Verificar cableado RS-485 y el ID configurado con un escaneo de bus |
| MQTT: OFF en la barra superior | Broker inaccesible o credenciales incorrectas | Verificar IP del broker, puerto y credenciales en la tab MQTT |
| Modo ESTRÉS permanente | Ruido eléctrico en el sensor | Los umbrales de delta evitan esto; verificar que el firmware sea hotfix20 o superior |
| RAM baja (< 40 KB) | Demasiados sensores o módulos cargados | Reducir el número de dispositivos Modbus o aumentar intervalos |
| Crash log con `OOM reboot` | Heap agotado | Ver nota anterior sobre RAM baja |
| UI no carga (pantalla en blanco) | `index.html` no está en el ESP32 | Subir `index.html` desde `deploy/` a la raíz del ESP32 |
| No se puede acceder por Ethernet | IP desconocida tras DHCP | Conectar al AP `OmniData-XXXXXX` (pass: `omni1234`) y acceder a `http://192.168.4.20/` |
