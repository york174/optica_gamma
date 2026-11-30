# -*- coding: utf-8 -*-
"""
ticket_helper.py – Helper para Impresión Térmica (Ticketera 80mm / 58mm).
Genera formato optimizado con CSS @media print y dispara la impresión.
Lee dinámicamente la configuración del negocio (nombre, RUC, logo, etc.)
desde el modelo de configuración.
Compatible con sqlite3.Row y diccionarios normales.
"""

import base64
import os
import subprocess
import tempfile
import textwrap
import webbrowser
from datetime import datetime
from pathlib import Path

from optiflow_pos.config import BASE_DIR, SOFTWARE_NAME, money, fmt_dioptria, fmt_eje
from optiflow_pos.models.configuracion_model import obtener_configuracion


def _to_dict(obj):
    """Convierte de forma segura sqlite3.Row o dict a un diccionario estándar."""
    if obj is None:
        return {}
    if isinstance(obj, dict):
        return dict(obj)
    try:
        return {k: obj[k] for k in obj.keys()}
    except Exception:
        return {}


def _formatear_fecha(fecha_str):
    """Convierte fecha YYYY-MM-DD HH:MM:SS a formato legible."""
    try:
        return datetime.strptime(str(fecha_str)[:19], "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
    except Exception:
        return str(fecha_str or "")


def _resolver_ruta_logo(ruta_logo):
    """
    Resuelve la ruta del archivo de logo, soportando rutas relativas a BASE_DIR
    o absolutas. Retorna Path o None si no existe.
    """
    if not ruta_logo:
        return None
    p = Path(ruta_logo)
    if not p.is_absolute():
        p = BASE_DIR / p
    if p.is_file():
        return p
    return None


def _logo_a_base64(ruta_path):
    """Convierte el archivo de imagen en data URI base64."""
    try:
        ext = ruta_path.suffix.lower().replace(".", "")
        mime = "image/png" if ext == "png" else "image/jpeg"
        with open(ruta_path, "rb") as f:
            encoded = base64.b64encode(f.read()).decode("utf-8")
        return f"data:{mime};base64,{encoded}"
    except Exception:
        return None


def obtener_impresoras_sistema():
    """
    Obtiene la lista de impresoras instaladas en el sistema operativo.
    Utiliza win32print si está presente, PowerShell como fallback en Windows,
    o una lista descriptiva por defecto.
    """
    impresoras = []

    # 1. Probar con win32print (si pywin32 está instalado)
    try:
        import win32print
        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        for p in win32print.EnumPrinters(flags):
            if p and len(p) > 2 and p[2]:
                impresoras.append(p[2])
    except Exception:
        pass

    # 2. Probar con PowerShell en Windows
    if not impresoras and os.name == "nt":
        try:
            cmd = ["powershell", "-NoProfile", "-Command",
                   "Get-CimInstance Win32_Printer | Select-Object -ExpandProperty Name"]
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=3, creationflags=creationflags)
            if res.returncode == 0:
                for line in res.stdout.strip().splitlines():
                    name = line.strip()
                    if name and name not in impresoras:
                        impresoras.append(name)
        except Exception:
            pass

    # 3. Fallback predeterminado
    if not impresoras:
        impresoras = [
            "Ticketera Térmica (Predeterminada del Sistema)",
            "Microsoft Print to PDF",
            "POS-80 / POS-58 Generic Printer",
        ]

    return impresoras


def generar_html_ticket(boleta, receta=None, ancho_mm=None, config=None):
    """
    Genera el código HTML con estilos @media print limpios para ticketera térmica.
    Lee dinámicamente la configuración del negocio si no se pasa explícitamente.
    """
    if config is None:
        config = obtener_configuracion()

    b = _to_dict(boleta)
    r = _to_dict(receta) if receta else {}

    # Configuración del negocio
    nombre_comercial = config.get("nombre_comercial") or SOFTWARE_NAME
    razon_social = config.get("razon_social") or ""
    ruc = config.get("ruc") or ""
    direccion = config.get("direccion") or ""
    telefono_negocio = config.get("telefono") or ""
    whatsapp_negocio = config.get("whatsapp") or ""
    mensaje_pie = config.get("mensaje_pie") or "¡Gracias por su preferencia!"
    condiciones_garantia = config.get("condiciones_garantia") or ""
    mostrar_receta = bool(config.get("mostrar_receta", 1))
    cortar_papel = bool(config.get("cortar_papel", 1))

    # Ancho de papel
    if ancho_mm is None:
        ancho_cfg = str(config.get("ancho_papel", "80mm"))
        ancho_mm = 58 if "58" in ancho_cfg else 80

    fecha = _formatear_fecha(b.get("fecha_emision", ""))
    cliente = b.get("nombre_completo", "Cliente General")
    dni = b.get("documento_id", "Sin DNI")
    telefono_cliente = b.get("telefono", "")
    correlativo = b.get("numero_correlativo", "B001-000000")
    producto = b.get("producto_servicio", "Lentes y servicios ópticos")
    total = money(b.get("total_pagar", 0))
    metodo = b.get("metodo_pago", "Efectivo")
    adelanto_val = b.get("adelanto")
    saldo_val = b.get("saldo")
    recibido_val = b.get("monto_recibido")
    vuelto_val = b.get("vuelto")
    tipo_comp = b.get("tipo_comprobante") or ("ADELANTO" if (saldo_val and float(saldo_val) > 0) else "VENTA")
    total_orden_val = b.get("total_orden") or b.get("total_pagar", 0)

    titulo_comprobante = "BOLETA ELECTRÓNICA"
    if tipo_comp == "ADELANTO":
        titulo_comprobante = "BOLETA ELECTRÓNICA (ADELANTO)"
    elif tipo_comp == "LIQUIDACION":
        titulo_comprobante = "BOLETA ELECTRÓNICA (ENTREGA Y LIQUIDACIÓN)"

    adelanto_html = ""
    if tipo_comp == "ADELANTO":
        adelanto_html = f"""
        <div class="row"><span>Total del pedido:</span><span>{money(total_orden_val)}</span></div>
        <div class="row bold"><span>ADELANTO COBRADO HOY:</span><span>{total}</span></div>
        <div class="row bold" style="color:#b91c1c;"><span>SALDO PENDIENTE (AL RECOGER):</span><span>{money(saldo_val)}</span></div>
        <div class="row" style="font-size:10px; color:#475569;"><span>ESTADO:</span><span>PENDIENTE DE ENTREGA</span></div>
        """
    elif tipo_comp == "LIQUIDACION":
        adelanto_html = f"""
        <div class="row"><span>Total del pedido:</span><span>{money(total_orden_val)}</span></div>
        <div class="row"><span>Adelanto previo:</span><span>{money(adelanto_val)}</span></div>
        <div class="row bold"><span>SALDO CANCELADO HOY:</span><span>{total}</span></div>
        <div class="row bold" style="color:#15803d;"><span>ESTADO:</span><span>TOTALMENTE CANCELADO Y ENTREGADO</span></div>
        """
    elif saldo_val is not None and float(saldo_val) == 0:
        adelanto_html = '<div class="row" style="color:#15803d; font-weight:bold;"><span>ESTADO:</span><span>CANCELADO (PAGADO)</span></div>'

    cobro_html = ""
    if metodo == "Efectivo" and recibido_val is not None and float(recibido_val) > 0 and vuelto_val is not None and float(vuelto_val) > 0:
        cobro_html = f"""
        <div class="row"><span>Paga con / Recibido:</span><span>{money(recibido_val)}</span></div>
        <div class="row bold" style="color:#15803d;"><span>Vuelto entregado:</span><span>{money(vuelto_val)}</span></div>
        """

    # Logo en base64
    logo_html = ""
    ruta_logo = _resolver_ruta_logo(config.get("ruta_logo", ""))
    if ruta_logo:
        logo_data = _logo_a_base64(ruta_logo)
        if logo_data:
            logo_html = f'<div class="logo-box"><img src="{logo_data}" alt="Logo" class="logo-img"></div>'

    # Bloque de medidas oftálmicas si está habilitado y hay receta
    medidas_html = ""
    if mostrar_receta and r:
        od_parts = [
            f"Esf: {fmt_dioptria(r.get('od_esfera'))}" if r.get('od_esfera') is not None else "",
            f"Cil: {fmt_dioptria(r.get('od_cilindro'))}" if r.get('od_cilindro') is not None else "",
            f"Eje: {fmt_eje(r.get('od_eje'))}" if r.get('od_eje') is not None else "",
            f"Add: {fmt_dioptria(r.get('od_adicion'))}" if r.get('od_adicion') is not None else "",
        ]
        oi_parts = [
            f"Esf: {fmt_dioptria(r.get('oi_esfera'))}" if r.get('oi_esfera') is not None else "",
            f"Cil: {fmt_dioptria(r.get('oi_cilindro'))}" if r.get('oi_cilindro') is not None else "",
            f"Eje: {fmt_eje(r.get('oi_eje'))}" if r.get('oi_eje') is not None else "",
            f"Add: {fmt_dioptria(r.get('oi_adicion'))}" if r.get('oi_adicion') is not None else "",
        ]
        od_str = " ".join([p for p in od_parts if p]) or "Plano"
        oi_str = " ".join([p for p in oi_parts if p]) or "Plano"
        dp_str = f"DP: {r.get('dnp')}" if r.get("dnp") else ""

        medidas_html = f"""
        <div class="divider"></div>
        <div class="sec-title">MEDIDAS OFTÁLMICAS (RX):</div>
        <div class="rx-row"><strong>OD:</strong> {od_str}</div>
        <div class="rx-row"><strong>OI:</strong> {oi_str}</div>
        {f'<div class="rx-row"><strong>{dp_str}</strong></div>' if dp_str else ''}
        """

    # Estilos CSS optimizados para 80mm / 58mm
    ancho_css = f"{ancho_mm}mm"
    ancho_contenido = f"{ancho_mm - 4}mm"

    # Encabezado del negocio
    datos_negocio = []
    if razon_social:
        datos_negocio.append(f'<div class="subtitle">{razon_social}</div>')
    if ruc:
        datos_negocio.append(f'<div>R.U.C. {ruc}</div>')
    if direccion:
        datos_negocio.append(f'<div>{direccion}</div>')
    if telefono_negocio:
        datos_negocio.append(f'<div>Tel: {telefono_negocio}</div>')
    if whatsapp_negocio:
        datos_negocio.append(f'<div>WhatsApp: {whatsapp_negocio}</div>')
    bloque_negocio_html = "\n    ".join(datos_negocio)

    # Bloque de corte de papel
    corte_html = ""
    if cortar_papel:
        corte_html = """
        <div class="cut-indicator">
          <span>✂ - - - - - - - - - - - - - - - - - -</span>
          <div style="font-size: 8px; color: #555; margin-top: 2px;">[ CORTE DE PAPEL ]</div>
        </div>
        """

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <title>Boleta {correlativo}</title>
  <style>
    @page {{
      size: {ancho_css} auto;
      margin: 0;
    }}
    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      font-family: 'Courier New', Courier, monospace;
      color: #000;
    }}
    body {{
      width: {ancho_contenido};
      margin: 2mm auto;
      padding: 2mm 1mm;
      font-size: {11 if ancho_mm <= 58 else 12}px;
      line-height: 1.25;
      background: #fff;
    }}
    .center {{ text-align: center; }}
    .bold {{ font-weight: bold; }}
    .header {{ text-align: center; margin-bottom: 6px; }}
    .logo-box {{ text-align: center; margin-bottom: 6px; }}
    .logo-img {{ max-width: 65%; max-height: 60px; filter: grayscale(100%); object-fit: contain; }}
    .title {{ font-size: {14 if ancho_mm <= 58 else 16}px; font-weight: bold; margin-bottom: 2px; text-transform: uppercase; }}
    .subtitle {{ font-size: 11px; margin-bottom: 2px; }}
    .divider {{
      border-top: 1px dashed #000;
      margin: 5px 0;
    }}
    .row {{
      display: flex;
      justify-content: space-between;
      margin-bottom: 2px;
    }}
    .sec-title {{
      font-size: 11px;
      font-weight: bold;
      margin: 3px 0 2px 0;
    }}
    .rx-row {{
      font-size: 11px;
      margin-bottom: 1px;
    }}
    .total-row {{
      font-size: {13 if ancho_mm <= 58 else 14}px;
      font-weight: bold;
      display: flex;
      justify-content: space-between;
      margin: 4px 0;
    }}
    .footer {{
      text-align: center;
      margin-top: 8px;
      font-size: 10px;
    }}
    .footer-msg {{
      font-weight: bold;
      margin-bottom: 4px;
    }}
    .footer-warranty {{
      font-size: 9px;
      color: #222;
      line-height: 1.2;
    }}
    .cut-indicator {{
      text-align: center;
      margin-top: 12px;
      font-size: 9px;
      color: #444;
    }}
    .no-print-bar {{
      text-align: center;
      padding: 8px;
      background: #f1f5f9;
      margin-bottom: 10px;
      font-family: sans-serif;
    }}
    .btn {{
      padding: 6px 14px;
      font-size: 13px;
      font-weight: bold;
      background: #0284c7;
      color: #fff;
      border: none;
      border-radius: 4px;
      cursor: pointer;
    }}
    @media print {{
      .no-print-bar {{ display: none !important; }}
      body {{ margin: 0; padding: 1mm; }}
    }}
  </style>
</head>
<body>

  <div class="no-print-bar">
    <button class="btn" onclick="window.print()">🖨️ Imprimir Ticket</button>
  </div>

  <div class="header">
    {logo_html}
    <div class="title">{nombre_comercial}</div>
    {bloque_negocio_html}
    <div class="divider"></div>
    <div class="bold">{titulo_comprobante}</div>
    <div class="bold">{correlativo}</div>
    <div>Fecha: {fecha}</div>
  </div>

  <div class="divider"></div>

  <div><strong>CLIENTE:</strong> {cliente}</div>
  <div><strong>DNI / DOC:</strong> {dni}</div>
  {f'<div><strong>TELÉFONO:</strong> {telefono_cliente}</div>' if telefono_cliente else ''}

  {medidas_html}

  <div class="divider"></div>

  <div class="row bold">
    <span>DESCRIPCIÓN</span>
    <span>IMPORTE</span>
  </div>
  <div class="row">
    <span>{producto}</span>
    <span>{total}</span>
  </div>

  <div class="divider"></div>

  <div class="total-row">
    <span>TOTAL A PAGAR:</span>
    <span>{total}</span>
  </div>
  {adelanto_html}
  <div class="row">
    <span>Método de Pago:</span>
    <span>{metodo}</span>
  </div>
  {cobro_html}

  <div class="divider"></div>

  <div class="footer">
    <div class="footer-msg">{mensaje_pie}</div>
    {f'<div class="footer-warranty">{condiciones_garantia}</div>' if condiciones_garantia else ''}
  </div>

  {corte_html}

  <script>
    window.onload = function() {{
      setTimeout(function() {{ window.print(); }}, 300);
    }};
  </script>
</body>
</html>
"""
    return html


def imprimir_ticket_termico(boleta, receta=None, ancho_mm=None, config=None):
    """
    Escribe el HTML del ticket en un archivo temporal y lo abre en el navegador
    predeterminado, disparando inmediatamente el diálogo de impresión térmica.
    """
    if config is None:
        config = obtener_configuracion()

    b = _to_dict(boleta)
    html_content = generar_html_ticket(b, receta, ancho_mm=ancho_mm, config=config)
    temp_dir = tempfile.gettempdir()
    correlativo = b.get('numero_correlativo', 'boleta').replace('/', '_').replace('\\', '_')
    file_path = os.path.join(temp_dir, f"ticket_{correlativo}.html")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    webbrowser.open(f"file://{os.path.abspath(file_path)}")
    return file_path


def obtener_texto_ticket(boleta, receta=None, ancho_mm=None, config=None):
    """
    Retorna el ticket formateado en texto plano monoespaciado (ancho 42 col para 80mm,
    32 col para 58mm), ideal para previsualización en pantalla o puertos COM directos.
    """
    if config is None:
        config = obtener_configuracion()

    if ancho_mm is None:
        ancho_cfg = str(config.get("ancho_papel", "80mm"))
        ancho_mm = 58 if "58" in ancho_cfg else 80

    cols = 32 if ancho_mm <= 58 else 42
    desc_w = 18 if ancho_mm <= 58 else 26
    imp_w = cols - desc_w

    b = _to_dict(boleta)
    r = _to_dict(receta) if receta else {}

    nombre_comercial = config.get("nombre_comercial") or SOFTWARE_NAME
    razon_social = config.get("razon_social") or ""
    ruc = config.get("ruc") or ""
    direccion = config.get("direccion") or ""
    telefono_negocio = config.get("telefono") or ""
    whatsapp_negocio = config.get("whatsapp") or ""
    mensaje_pie = config.get("mensaje_pie") or "¡Gracias por su preferencia!"
    condiciones = config.get("condiciones_garantia") or ""
    mostrar_receta = bool(config.get("mostrar_receta", 1))
    cortar_papel = bool(config.get("cortar_papel", 1))

    fecha = _formatear_fecha(b.get("fecha_emision", ""))
    cliente = b.get("nombre_completo", "Cliente General")
    dni = b.get("documento_id", "Sin DNI")
    correlativo = b.get("numero_correlativo", "B001-000000")
    producto = b.get("producto_servicio", "Lentes y servicios ópticos")
    total = money(b.get("total_pagar", 0))
    metodo = b.get("metodo_pago", "Efectivo")
    adelanto_val = b.get("adelanto")
    saldo_val = b.get("saldo")
    recibido_val = b.get("monto_recibido")
    vuelto_val = b.get("vuelto")
    tipo_comp = b.get("tipo_comprobante") or ("ADELANTO" if (saldo_val and float(saldo_val) > 0) else "VENTA")
    total_orden_val = b.get("total_orden") or b.get("total_pagar", 0)

    sep = "=" * cols
    dsep = "-" * cols

    titulo_ticket = "BOLETA ELECTRÓNICA"
    if tipo_comp == "ADELANTO":
        titulo_ticket = "BOLETA DE ADELANTO"
    elif tipo_comp == "LIQUIDACION":
        titulo_ticket = "BOLETA DE ENTREGA / SALDO"

    lineas = []
    # Logo o cabecera
    if config.get("ruta_logo"):
        lineas.append("[ LOGO DEL NEGOCIO ]".center(cols))

    lineas.append(nombre_comercial.center(cols))
    if razon_social:
        lineas.append(razon_social[:cols].center(cols))
    if ruc:
        lineas.append(f"R.U.C. {ruc}".center(cols))
    if direccion:
        for d_line in textwrap.wrap(direccion, width=cols):
            lineas.append(d_line.center(cols))
    if telefono_negocio:
        lineas.append(f"Tel: {telefono_negocio}".center(cols))
    if whatsapp_negocio:
        lineas.append(f"WhatsApp: {whatsapp_negocio}".center(cols))

    lineas.append(sep)
    lineas.append(titulo_ticket.center(cols))
    lineas.append(correlativo.center(cols))
    lineas.append(f"Fecha: {fecha}".center(cols))
    lineas.append(dsep)

    lineas.append(f"CLIENTE: {cliente[:cols - 9]}")
    lineas.append(f"DOC/DNI: {dni}")
    if b.get("telefono"):
        lineas.append(f"TEL:     {b['telefono']}")

    if mostrar_receta and r:
        lineas.append(dsep)
        lineas.append("MEDIDAS OFTÁLMICAS (RX):")
        od = f"OD: Esf {fmt_dioptria(r.get('od_esfera'))} Cil {fmt_dioptria(r.get('od_cilindro'))} Eje {fmt_eje(r.get('od_eje'))} Add {fmt_dioptria(r.get('od_adicion'))}"
        oi = f"OI: Esf {fmt_dioptria(r.get('oi_esfera'))} Cil {fmt_dioptria(r.get('oi_cilindro'))} Eje {fmt_eje(r.get('oi_eje'))} Add {fmt_dioptria(r.get('oi_adicion'))}"
        lineas.append(od[:cols])
        lineas.append(oi[:cols])
        if r.get("dnp"):
            lineas.append(f"DP: {r['dnp']}")

    lineas.append(dsep)
    lineas.append(f"{'DESCRIPCIÓN':<{desc_w}}{'IMPORTE':>{imp_w}}")
    lineas.append(f"{producto[:desc_w - 1]:<{desc_w}}{total:>{imp_w}}")
    lineas.append(sep)

    lineas.append(f"{'TOTAL COBRADO HOY:':<{desc_w}}{total:>{imp_w}}")
    if tipo_comp == "ADELANTO":
        lineas.append(f"{'Total trabajo:':<{desc_w}}{money(total_orden_val):>{imp_w}}")
        lineas.append(f"{'Adelanto pagado:':<{desc_w}}{total:>{imp_w}}")
        lineas.append(f"{'SALDO PENDIENTE:':<{desc_w}}{money(saldo_val):>{imp_w}}")
        lineas.append(f"{'ESTADO:':<{desc_w}}{'PENDIENTE ENTREGA':>{imp_w}}")
    elif tipo_comp == "LIQUIDACION":
        lineas.append(f"{'Total trabajo:':<{desc_w}}{money(total_orden_val):>{imp_w}}")
        lineas.append(f"{'Adelanto previo:':<{desc_w}}{money(adelanto_val):>{imp_w}}")
        lineas.append(f"{'Saldo cancelado:':<{desc_w}}{total:>{imp_w}}")
        lineas.append(f"{'ESTADO:':<{desc_w}}{'TOTAL CANCELADO':>{imp_w}}")
    elif saldo_val is not None and float(saldo_val) == 0:
        lineas.append(f"{'ESTADO:':<{desc_w}}{'PAGADO TOTAL':>{imp_w}}")
    lineas.append(f"{'Método de pago:':<{desc_w}}{metodo:>{imp_w}}")
    if metodo == "Efectivo" and recibido_val and vuelto_val and float(vuelto_val) > 0:
        lineas.append(f"{'Paga con / Recibido:':<{desc_w}}{money(recibido_val):>{imp_w}}")
        lineas.append(f"{'Vuelto entregado:':<{desc_w}}{money(vuelto_val):>{imp_w}}")
    lineas.append(dsep)

    if mensaje_pie:
        for msg_line in textwrap.wrap(mensaje_pie, width=cols):
            lineas.append(msg_line.center(cols))

    if condiciones:
        lineas.append(dsep)
        for cond_line in textwrap.wrap(condiciones, width=cols):
            lineas.append(cond_line.center(cols))

    if cortar_papel:
        lineas.append(dsep)
        lineas.append("✂ - - - - - - - - - - - - - - -".center(cols))
        lineas.append("[ CORTE DE PAPEL ]".center(cols))

    return "\n".join(lineas)


def imprimir_ticket_prueba(config=None, ancho_mm=None):
    """
    Genera un ticket de prueba completo con medidas oftálmicas y datos simulados,
    y dispara el proceso de impresión para validar conexión y diseño con la ticketera.
    """
    if config is None:
        config = obtener_configuracion()

    boleta_prueba = {
        "numero_correlativo": "PRUEBA-0001",
        "fecha_emision": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "nombre_completo": "Paciente de Prueba (Simulador)",
        "documento_id": "76543210",
        "telefono": "987654321",
        "producto_servicio": "Lentes Multifocales + Antirreflejo",
        "total_pagar": 350.00,
        "metodo_pago": "Efectivo",
    }

    receta_prueba = {
        "od_esfera": -1.50,
        "od_cilindro": -0.75,
        "od_eje": 90,
        "od_adicion": 1.50,
        "oi_esfera": -1.25,
        "oi_cilindro": -0.50,
        "oi_eje": 85,
        "oi_adicion": 1.50,
        "dnp": "63 mm",
        "observaciones": "Lentes con tratamiento Blue Defense.",
    }

    return imprimir_ticket_termico(boleta_prueba, receta_prueba, ancho_mm=ancho_mm, config=config)
