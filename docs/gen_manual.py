# -*- coding: utf-8 -*-
"""Genera omnidata-manual-usuario.docx como plantilla profesional."""

from docx import Document
from docx.shared import Pt, Cm, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import copy, os

OUT = r"C:\OmniAgent\vault\03-Documentation\omnidata-manual-usuario.docx"

# ── Colores corporativos ──────────────────────────────────────────────────────
C_AZUL      = RGBColor(0x1A, 0x3A, 0x6B)   # azul oscuro — encabezados tabla
C_AZUL_CLARO= RGBColor(0xD6, 0xE4, 0xF7)   # azul muy claro — filas pares
C_GRIS      = RGBColor(0xF2, 0xF2, 0xF2)   # gris claro — code blocks
C_BLANCO    = RGBColor(0xFF, 0xFF, 0xFF)
C_TEXTO     = RGBColor(0x22, 0x22, 0x22)

# ── Helpers ───────────────────────────────────────────────────────────────────

def _set_cell_bg(cell, color: RGBColor):
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd  = OxmlElement("w:shd")
    hex_color = "{:02X}{:02X}{:02X}".format(color[0], color[1], color[2])
    shd.set(qn("w:val"),   "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"),  hex_color)
    # Remove existing shd if any
    for old in tcPr.findall(qn("w:shd")):
        tcPr.remove(old)
    tcPr.append(shd)

def _add_page_number(paragraph):
    """Inserta campo PAGE en el párrafo dado."""
    run = paragraph.add_run()
    for tag, text in [("w:fldChar", None), ("w:instrText", " PAGE "), ("w:fldChar", None)]:
        el = OxmlElement(tag)
        if tag == "w:fldChar":
            el.set(qn("w:fldCharType"), "begin" if text is None and not run._r.findall(qn("w:instrText")) else "end")
            # Simplify: build manually
        run._r.append(el)
    # Rebuild properly
    run._r.clear()
    fc1 = OxmlElement("w:fldChar"); fc1.set(qn("w:fldCharType"), "begin"); run._r.append(fc1)
    it  = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = " PAGE "; run._r.append(it)
    fc2 = OxmlElement("w:fldChar"); fc2.set(qn("w:fldCharType"), "end"); run._r.append(fc2)

def _add_numpages(paragraph):
    run = paragraph.add_run()
    fc1 = OxmlElement("w:fldChar"); fc1.set(qn("w:fldCharType"), "begin"); run._r.append(fc1)
    it  = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = " NUMPAGES "; run._r.append(it)
    fc2 = OxmlElement("w:fldChar"); fc2.set(qn("w:fldCharType"), "end"); run._r.append(fc2)

def _hr(doc, color="AAAAAA", width=6):
    """Línea horizontal."""
    p   = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr()
    pb  = OxmlElement("w:pBdr")
    bot = OxmlElement("w:bottom")
    bot.set(qn("w:val"),   "single")
    bot.set(qn("w:sz"),    str(width))
    bot.set(qn("w:space"), "1")
    bot.set(qn("w:color"), color)
    pb.append(bot)
    pPr.append(pb)
    return p

def _code_para(doc, text):
    """Párrafo con estilo de bloque de código."""
    p = doc.add_paragraph()
    p.paragraph_format.left_indent  = Cm(0.5)
    p.paragraph_format.right_indent = Cm(0.5)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after  = Pt(4)
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"),   "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"),  "F2F2F2")
    pPr.append(shd)
    run = p.add_run(text)
    run.font.name  = "Courier New"
    run.font.size  = Pt(8.5)
    run.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)
    return p

def _note(doc, text):
    """Párrafo de nota/aviso con borde izquierdo."""
    p = doc.add_paragraph()
    p.paragraph_format.left_indent  = Cm(0.8)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after  = Pt(6)
    pPr = p._p.get_or_add_pPr()
    pb  = OxmlElement("w:pBdr")
    lft = OxmlElement("w:left")
    lft.set(qn("w:val"),   "single"); lft.set(qn("w:sz"), "12")
    lft.set(qn("w:space"), "6");      lft.set(qn("w:color"), "1A3A6B")
    pb.append(lft); pPr.append(pb)
    run = p.add_run(text)
    run.font.size  = Pt(9)
    run.font.italic = True
    run.font.color.rgb = RGBColor(0x44, 0x44, 0x44)
    return p

def _styled_table(doc, headers, rows):
    """Tabla con encabezado azul oscuro y filas alternadas."""
    cols = len(headers)
    tbl  = doc.add_table(rows=1 + len(rows), cols=cols)
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.LEFT

    # Encabezado
    hdr_row = tbl.rows[0]
    for i, h in enumerate(headers):
        cell = hdr_row.cells[i]
        _set_cell_bg(cell, C_AZUL)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(h)
        run.bold = True
        run.font.color.rgb = C_BLANCO
        run.font.size = Pt(9)

    # Filas de datos
    for ri, row_data in enumerate(rows):
        row = tbl.rows[ri + 1]
        bg  = C_AZUL_CLARO if ri % 2 == 1 else C_BLANCO
        for ci, val in enumerate(row_data):
            cell = row.cells[ci]
            _set_cell_bg(cell, bg)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            if val.startswith("`") and val.endswith("`"):
                run = p.add_run(val[1:-1])
                run.font.name = "Courier New"
                run.font.size = Pt(8.5)
            else:
                run = p.add_run(val)
                run.font.size = Pt(9)
    doc.add_paragraph()
    return tbl


# ── Documento ─────────────────────────────────────────────────────────────────

doc = Document()

# Márgenes
sec = doc.sections[0]
sec.page_height        = Cm(29.7)
sec.page_width         = Cm(21.0)
sec.left_margin        = Cm(2.5)
sec.right_margin       = Cm(2.5)
sec.top_margin         = Cm(2.5)
sec.bottom_margin      = Cm(2.0)
sec.header_distance    = Cm(1.2)
sec.footer_distance    = Cm(1.0)
sec.different_first_page_header_footer = True  # portada sin encabezado/pie

# Estilos de párrafo
normal = doc.styles["Normal"]
normal.font.name = "Calibri"
normal.font.size = Pt(10)

for lvl, size, bold, color in [
    ("Heading 1", 14, True,  C_AZUL),
    ("Heading 2", 11, True,  C_AZUL),
    ("Heading 3", 10, True,  C_TEXTO),
]:
    st = doc.styles[lvl]
    st.font.name  = "Calibri"
    st.font.size  = Pt(size)
    st.font.bold  = bold
    st.font.color.rgb = color
    pf = st.paragraph_format
    pf.space_before = Pt(12 if lvl == "Heading 1" else 8)
    pf.space_after  = Pt(4)


# ── PORTADA ───────────────────────────────────────────────────────────────────

# Placeholder logo superior
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Cm(1)
run = p.add_run("[ LOGOTIPO EMPRESA — insertar imagen aquí ]")
run.font.size = Pt(10); run.font.italic = True
run.font.color.rgb = RGBColor(0xAA, 0xAA, 0xAA)

# Placeholder logo cliente
p2 = doc.add_paragraph()
p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
run2 = p2.add_run("[ LOGOTIPO CLIENTE — insertar imagen aquí ]")
run2.font.size = Pt(10); run2.font.italic = True
run2.font.color.rgb = RGBColor(0xAA, 0xAA, 0xAA)

doc.add_paragraph()
doc.add_paragraph()

_hr(doc, "1A3A6B", 12)

# Título principal
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = p.add_run("OmniData v10.0")
run.font.name = "Calibri"; run.font.size = Pt(32); run.font.bold = True
run.font.color.rgb = C_AZUL

# Subtítulo
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = p.add_run("Manual de Usuario")
run.font.name = "Calibri"; run.font.size = Pt(20)
run.font.color.rgb = RGBColor(0x44, 0x44, 0x44)

_hr(doc, "1A3A6B", 12)

doc.add_paragraph()

# Metadata tabla portada
meta = doc.add_table(rows=4, cols=2)
meta.alignment = WD_TABLE_ALIGNMENT.CENTER
for r, (k, v) in enumerate([
    ("Placa",             "KC868-A2 v2.5"),
    ("Firmware",          "v10.0 hotfix19"),
    ("Versión documento", "1.0"),
    ("Fecha",             "Junio 2026"),
]):
    meta.rows[r].cells[0].paragraphs[0].add_run(k).bold = True
    meta.rows[r].cells[0].paragraphs[0].runs[0].font.size = Pt(10)
    meta.rows[r].cells[1].paragraphs[0].add_run(v).font.size = Pt(10)

doc.add_paragraph()
doc.add_paragraph()
doc.add_paragraph()

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = p.add_run("[ Nombre del proyecto / Centro / Cliente ]")
run.font.size = Pt(11); run.font.italic = True
run.font.color.rgb = RGBColor(0x88, 0x88, 0x88)

doc.add_page_break()


# ── ENCABEZADO (páginas 2+) ───────────────────────────────────────────────────
header = sec.header
header.is_linked_to_previous = False
hp = header.paragraphs[0]
hp.clear()
hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT

run_logo = hp.add_run("[ LOGO ] ")
run_logo.font.size = Pt(9); run_logo.font.italic = True
run_logo.font.color.rgb = RGBColor(0xAA, 0xAA, 0xAA)

run_title = hp.add_run("OmniData v10.0 — Manual de Usuario")
run_title.font.size = Pt(9)
run_title.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

pPr = hp._p.get_or_add_pPr()
pb  = OxmlElement("w:pBdr")
bot = OxmlElement("w:bottom")
bot.set(qn("w:val"), "single"); bot.set(qn("w:sz"), "6")
bot.set(qn("w:space"), "1");    bot.set(qn("w:color"), "1A3A6B")
pb.append(bot); pPr.append(pb)


# ── PIE DE PÁGINA (páginas 2+) ────────────────────────────────────────────────
footer = sec.footer
footer.is_linked_to_previous = False
fp = footer.paragraphs[0]
fp.clear()
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER

pPr = fp._p.get_or_add_pPr()
pb  = OxmlElement("w:pBdr")
top = OxmlElement("w:top")
top.set(qn("w:val"), "single"); top.set(qn("w:sz"), "6")
top.set(qn("w:space"), "1");    top.set(qn("w:color"), "1A3A6B")
pb.append(top); pPr.append(pb)

r_conf = fp.add_run("Confidencial — OmniData v10.0        Pág. ")
r_conf.font.size = Pt(8); r_conf.font.color.rgb = RGBColor(0x88, 0x88, 0x88)
_add_page_number(fp)
r_of = fp.add_run(" de ")
r_of.font.size = Pt(8); r_of.font.color.rgb = RGBColor(0x88, 0x88, 0x88)
_add_numpages(fp)


# ── CONTENIDO ─────────────────────────────────────────────────────────────────

# ── 1. ACCESO A LA INTERFAZ ───────────────────────────────────────────────────
doc.add_heading("1. Acceso a la interfaz", 1)

doc.add_heading("1.1 URL de acceso", 2)
_styled_table(doc,
    ["Escenario", "URL"],
    [
        ["Ethernet DHCP",  "`http://<IP asignada por router>/`"],
        ["Ethernet IP fija", "`http://192.168.10.77/`  (default)"],
        ["WiFi AP (sin Ethernet)", "`http://192.168.4.20/`"],
    ]
)

doc.add_heading("1.2 Login", 2)
_styled_table(doc,
    ["Campo", "Valor"],
    [
        ["Usuario",    "`admin`"],
        ["Contraseña", "`Omni2026`"],
    ]
)
_note(doc, "La sesión dura 8 horas y se almacena en el navegador. Al cerrar la pestaña se cierra la sesión.")


# ── 2. BARRA SUPERIOR ─────────────────────────────────────────────────────────
doc.add_heading("2. Barra superior", 1)
doc.add_paragraph("Siempre visible en la parte superior. Se actualiza cada 10 segundos.")
_styled_table(doc,
    ["Indicador", "Significado"],
    [
        ["`ETH: <IP>` (verde)", "Ethernet activo con IP asignada"],
        ["`ETH: --` (rojo)",    "Sin enlace Ethernet"],
        ["`MQTT: OK` (verde)",  "Conectado al broker"],
        ["`MQTT: OFF` (rojo)",  "Sin conexión MQTT"],
        ["`RAM: <KB>`",         "Heap libre del ESP32 (normal > 60 KB)"],
        ["Botón Salir",         "Cierra la sesión"],
    ]
)


# ── 3. TAB: ESTADO ────────────────────────────────────────────────────────────
doc.add_heading("3. Tab: Estado", 1)
doc.add_paragraph("Vista principal. Se actualiza automáticamente cada 10 segundos.")

doc.add_heading("3.1 Sensor de Oxígeno Disuelto (DO)", 2)
_styled_table(doc,
    ["Campo", "Descripción"],
    [
        ["DO",   "Oxígeno disuelto en mg/L (con factor K aplicado)"],
        ["Temp", "Temperatura del agua en °C"],
        ["Sat",  "Saturación de oxígeno en % (con factor K aplicado)"],
    ]
)

doc.add_heading("3.2 Sensor de Presión", 2)
_styled_table(doc,
    ["Campo", "Descripción"],
    [
        ["Presión", "Presión en bar"],
        ["PSI",     "Presión en PSI"],
        ["cm H₂O",  "Presión en centímetros de columna de agua"],
    ]
)
_note(doc, "Si el sensor no responde, aparece el mensaje de error en rojo.")

doc.add_heading("3.3 Información del dispositivo", 2)
_styled_table(doc,
    ["Campo", "Descripción"],
    [
        ["Device ID", "Identificador único (usado en los tópicos MQTT)"],
        ["Versión",   "Versión del firmware instalado"],
        ["Uptime",    "Tiempo encendido desde el último arranque"],
    ]
)


# ── 4. TAB: RED ───────────────────────────────────────────────────────────────
doc.add_heading("4. Tab: Red", 1)

doc.add_heading("4.1 Ethernet", 2)
doc.add_paragraph("Los cambios de red requieren reiniciar el dispositivo.")
_styled_table(doc,
    ["Campo", "Descripción"],
    [
        ["Modo DHCP",    "El router asigna la IP automáticamente"],
        ["Modo IP Fija", "IP, Máscara, Gateway y DNS se configuran manualmente"],
    ]
)
_note(doc, "Valores por defecto (IP fija): IP 192.168.10.77, Máscara 255.255.255.0, GW 192.168.10.1, DNS 192.168.10.1.")

doc.add_heading("4.2 Access Point WiFi", 2)
doc.add_paragraph("El dispositivo levanta un AP simultáneo al Ethernet para acceso de configuración.")
_styled_table(doc,
    ["Campo", "Descripción"],
    [
        ["Habilitado", "Activa o desactiva el AP"],
        ["SSID",       "Nombre de la red WiFi (vacío = OmniData-XXXXXX con últimos 6 dígitos MAC)"],
        ["Contraseña", "Clave del AP (default: omni1234)"],
        ["IP del AP",  "IP del dispositivo en la red AP (default: 192.168.4.20)"],
    ]
)


# ── 5. TAB: MQTT ──────────────────────────────────────────────────────────────
doc.add_heading("5. Tab: MQTT", 1)

doc.add_heading("5.1 Broker MQTT", 2)
_styled_table(doc,
    ["Campo", "Descripción"],
    [
        ["Habilitado",        "Activa o desactiva la publicación MQTT"],
        ["Servidor",          "IP o hostname del broker (ej: 192.168.10.50)"],
        ["Puerto",            "Puerto TCP del broker (default: 1883)"],
        ["Usuario/Contraseña","Credenciales si el broker requiere autenticación (dejar vacío si no)"],
        ["ID Jaula (cage_id)","Número de jaula 101–499. Si se deja vacío, no se incluye en el tópico."],
    ]
)

doc.add_heading("5.2 Jerarquía de tópicos", 2)
doc.add_paragraph("Los datos se publican siguiendo el esquema:")
_code_para(doc, "{cliente}/{centro}/{proveedor}/{sistema}/{ID}/{sensor}")
doc.add_paragraph("Si se configura un ID de jaula (cage_id), se inserta entre el ID del dispositivo y el sensor:")
_code_para(doc, "{cliente}/{centro}/{proveedor}/{sistema}/{ID}/{cage_id}/{sensor}")
_styled_table(doc,
    ["Caso", "Ejemplo"],
    [
        ["Sin jaula", "mowi/hueihue/omnifish/omnidata/OMNI-9279CC/OD"],
        ["Con jaula (cage 201)", "mowi/hueihue/omnifish/omnidata/OMNI-9279CC/201/OD"],
    ]
)
_note(doc, "El tópico de estado del dispositivo es: {prefijo}/{ID}/status (publicado cada 60 s con retain=true).")
_note(doc, "Cuando hay cage_id configurado, el payload incluye además el campo \"cage\": <id>.")

doc.add_heading("5.3 Intervalos de publicación (modo dual)", 2)
_styled_table(doc,
    ["Modo", "Cuándo aplica", "Intervalo default"],
    [
        ["Pasivo", "Lecturas estables (sin cambios significativos)", "5000 ms"],
        ["Estrés", "Cambio detectado en algún sensor", "500 ms"],
    ]
)
_note(doc, "El modo Estrés se mantiene 5 segundos después del último cambio, luego vuelve a Pasivo.")

doc.add_heading("5.4 Umbrales de cambio", 2)
_styled_table(doc,
    ["Sensor", "Variable", "Umbral"],
    [
        ["DO",      "do_mg_l",      "0.05 mg/L"],
        ["DO",      "temperature",  "0.3 °C"],
        ["DO",      "saturation",   "0.5 %"],
        ["Presión", "pressure_bar", "0.02 bar"],
    ]
)

doc.add_heading("5.5 Identificador del dispositivo", 2)
_styled_table(doc,
    ["Acción", "Descripción"],
    [
        ["Guardar",       "Escribe el ID ingresado manualmente en flash"],
        ["Auto-generar",  "Genera OMNI-XXXXXX usando los últimos 6 dígitos de la MAC del ESP32"],
    ]
)


# ── 6. TAB: MODBUS ────────────────────────────────────────────────────────────
doc.add_heading("6. Tab: Modbus", 1)

doc.add_heading("6.1 Escaneo de Bus", 2)
doc.add_paragraph(
    "Detecta todos los dispositivos presentes en el bus RS-485. "
    "Recorre IDs del 1 al 32, demora aproximadamente 20 segundos. Solo lectura."
)

doc.add_heading("6.2 Dispositivos configurados", 2)
doc.add_paragraph(
    "Lista los sensores que el firmware lee periódicamente. Para agregar un sensor: "
    "ingresar Nombre, ID Modbus (rango 1–247), Tipo e Intervalo de lectura (mínimo 100 ms) "
    "y clic en Agregar."
)
_note(doc, "El firmware lee el sensor a la frecuencia del Intervalo. La publicación MQTT es independiente y usa los intervalos Pasivo/Estrés.")

doc.add_heading("6.3 Cambiar ID Modbus", 2)
doc.add_paragraph("Cambia el ID Modbus de un sensor directamente desde el firmware.")
_styled_table(doc,
    ["Campo", "Descripción"],
    [
        ["ID Actual",   "ID con el que responde el sensor actualmente"],
        ["ID Nuevo",    "ID destino (rango 1–247)"],
        ["Tipo Sensor", "Seleccionar el tipo correcto antes de cambiar"],
    ]
)
_note(doc, "El firmware rechaza el cambio si el ID destino ya está en uso por otro sensor configurado.")
_note(doc, "Algunos sensores de O₂ no persisten el ID tras un corte de energía. El firmware intentará reasignarlo automáticamente en cada arranque.")

doc.add_heading("6.4 Leer Número de Serie (SN)", 2)
doc.add_paragraph(
    "Ingresa el ID Modbus del sensor y clic en Leer para obtener el número de serie del registro 0x1000."
)


# ── 7. TAB: CALIBRACIÓN ───────────────────────────────────────────────────────
doc.add_heading("7. Tab: Calibración", 1)

doc.add_heading("7.1 Calibración O₂", 2)

doc.add_heading("Auto-calibración en aire (recomendado)", 3)
steps = [
    "Sacar el sensor del agua y dejarlo en el aire libre unos minutos (~100 % saturación).",
    "Ingresar el ID del sensor y el número de Muestras (default 30, duración ~15 s).",
    "Clic en Auto-Calibrar.",
    "El firmware toma las muestras, calcula K = 100 / sat_promedio y lo guarda en flash.",
]
for i, s in enumerate(steps, 1):
    p = doc.add_paragraph(style="List Number")
    p.add_run(s).font.size = Pt(10)
_note(doc, "Rango válido de K: 0.5 – 2.0.")

doc.add_heading("Calibración manual (K/B)", 3)
_styled_table(doc,
    ["Acción", "Descripción"],
    [
        ["Leer K/B",   "Carga los valores actuales almacenados en el ESP32"],
        ["Escribir K/B", "Guarda K y B manualmente"],
        ["Reset K=1",  "Restaura K = 1.0 y B = 0.0"],
    ]
)

doc.add_heading("7.2 Calibración Presión", 2)
_styled_table(doc,
    ["Acción", "Descripción"],
    [
        ["Calibrar Zero",    "Usar cuando el sensor marca distinto de 0 sin presión. Ejecutar con el sensor al aire."],
        ["Calcular Factor K","Clic en Leer Actual, luego ingresar la presión real en cm H₂O para calcular el factor automáticamente."],
    ]
)

doc.add_heading("7.3 Correcciones", 2)
_styled_table(doc,
    ["Campo", "Efecto"],
    [
        ["Salinidad (ppt)",  "Reduce DO mg/L por efecto salino  (factor = 1 − 0.009 × sal)"],
        ["Factor Presión",   "pressure_bar = raw × factor"],
        ["Offset Presión",   "pressure_bar = raw × factor + offset"],
    ]
)


# ── 8. TAB: SISTEMA ───────────────────────────────────────────────────────────
doc.add_heading("8. Tab: Sistema", 1)

doc.add_heading("8.1 Watchdog", 2)
_styled_table(doc,
    ["Campo", "Default"],
    [
        ["ETH Timeout",   "60 s"],
        ["MQTT Timeout",  "120 s"],
        ["WDT Hardware",  "120 s"],
    ]
)
_note(doc, "El firmware alimenta el WDT de hardware cada 10 s. Si el loop se cuelga más de 120 s, el ESP32 se resetea automáticamente.")

doc.add_heading("8.2 Digital I/O", 2)
_styled_table(doc,
    ["Interfaz", "Descripción"],
    [
        ["Entradas (DI1, DI2)",      "Solo lectura — muestran ON/OFF"],
        ["Salidas (Relay1, Relay2)", "Botón para activar/desactivar cada relé"],
    ]
)

doc.add_heading("8.3 Crash Log", 2)
doc.add_paragraph(
    "Registro de los últimos errores del sistema. "
    "Un mensaje OOM reboot: heap=XXXX indica que el heap cayó por debajo de 15 KB."
)
_note(doc, "Si aparecen OOM frecuentes: reducir la cantidad de sensores configurados o aumentar los intervalos de lectura.")


# ── 9. PAYLOAD MQTT ───────────────────────────────────────────────────────────
doc.add_heading("9. Payload MQTT — Estructura", 1)

doc.add_heading("Sensor DO", 2)
_code_para(doc, '{"status":"ok","temperature":18.5,"saturation":97.3,"do_mg_l":9.28,"do_raw":9.01,"sat_raw":95.1,"cal_k":1.0231}')

doc.add_heading("Sensor DO con cage_id", 2)
_code_para(doc, '{"cage":201,"status":"ok","temperature":18.5,"saturation":97.3,"do_mg_l":9.28,"do_raw":9.01,"sat_raw":95.1,"cal_k":1.0231}')

doc.add_heading("Sensor de Presión", 2)
_code_para(doc, '{"status":"ok","pressure_raw":0.4812,"pressure_bar":0.4812,"pressure_psi":6.98,"pressure_cmh2o":490.7}')

doc.add_heading("Estado del dispositivo (retain=true, cada 60 s)", 2)
_code_para(doc, '{"device_id":"OMNI-9279CC","version":"v10.0 hotfix19","ip":"192.168.10.77","uptime":3742,"heap_free":68432,"mqtt":true}')


# ── 10. COMANDOS MQTT REMOTOS ─────────────────────────────────────────────────
doc.add_heading("10. Comandos MQTT remotos", 1)
doc.add_paragraph("Tópico de entrada: {prefijo}/{ID}/command")
doc.add_paragraph("Respuesta: {prefijo}/{ID}/command/response")
_styled_table(doc,
    ["Acción", "Parámetros", "Descripción"],
    [
        ["set_cal_k",          "slave_id, k (0.5–2.0), b",                    "Actualizar K/B de un sensor O₂"],
        ["set_correction",     "salinity_ppt, pressure_factor, pressure_offset","Actualizar correcciones"],
        ["set_read_interval",  "name, interval_ms (100–60000)",               "Cambiar intervalo de lectura Modbus"],
        ["get_config",         "—",                                           "Obtener configuración actual"],
        ["reboot",             "—",                                           "Reiniciar el dispositivo"],
    ]
)


# ── Guardar ───────────────────────────────────────────────────────────────────
os.makedirs(os.path.dirname(OUT), exist_ok=True)
doc.save(OUT)
print("OK:", OUT)
