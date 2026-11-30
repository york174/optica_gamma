# -*- coding: utf-8 -*-
"""
Helper de WhatsApp: formateador de strings y despachador nativo con webbrowser.
Usa la API pública oficial de WhatsApp (https://api.whatsapp.com/send o https://wa.me).
Compatible con sqlite3.Row y diccionarios normales.
"""

import urllib.parse
import webbrowser
from datetime import datetime

from optiflow_pos.config import SOFTWARE_NAME, money, normalize_phone, fmt_dioptria, fmt_eje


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


def formatear_mensaje_boleta(boleta, receta=None):
    """
    Construye el texto de WhatsApp para una boleta emitida.
    Incluye saludo de cortesía, detalle del producto, monto y medidas si existen.
    """
    b = _to_dict(boleta)
    r = _to_dict(receta) if receta else {}

    nombre_completo = b.get("nombre_completo") or "Cliente"
    nombre = nombre_completo.split()[0].capitalize()

    fecha_raw = b.get("fecha_emision") or ""
    try:
        fecha = datetime.strptime(str(fecha_raw)[:19], "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
    except Exception:
        fecha = str(fecha_raw)

    producto = b.get("producto_servicio") or "Lentes y servicios ópticos"
    correlativo = b.get("numero_correlativo") or "B001"
    monto = money(b.get("total_pagar") or 0)
    metodo = b.get("metodo_pago") or "Efectivo"
    adelanto_val = b.get("adelanto")
    saldo_val = b.get("saldo")
    tipo_comp = b.get("tipo_comprobante") or ("ADELANTO" if (saldo_val and float(saldo_val) > 0) else "VENTA")
    total_orden_val = b.get("total_orden") or b.get("total_pagar", 0)

    try:
        from optiflow_pos.models.configuracion_model import obtener_configuracion
        cfg = obtener_configuracion()
        nombre_negocio = cfg.get("nombre_comercial") or SOFTWARE_NAME
    except Exception:
        nombre_negocio = SOFTWARE_NAME

    if tipo_comp == "ADELANTO":
        tipo_titulo = f"🧾 *BOLETA DE ADELANTO:* {correlativo}"
        monto_str = f"💰 *Adelanto cancelado hoy:* {monto}\n📦 *Total del trabajo:* {money(total_orden_val)}\n⏳ *Saldo pendiente por pagar:* {money(saldo_val)}"
    elif tipo_comp == "LIQUIDACION":
        tipo_titulo = f"🧾 *BOLETA FINAL (ENTREGA Y LIQUIDACIÓN):* {correlativo}"
        monto_str = f"💰 *Saldo cancelado hoy:* {monto}\n📦 *Total del trabajo:* {money(total_orden_val)}\n✅ *Estado:* ¡Totalmente cancelado y entregado!"
    else:
        tipo_titulo = f"🧾 *BOLETA ELECTRÓNICA:* {correlativo}"
        monto_str = f"💰 *Total cancelado:* {monto}"

    msg = (
        f"Hola *{nombre}* 👋\n\n"
        f"¡Gracias por tu compra y confianza en *{nombre_negocio}*! 👓✨\n\n"
        f"{tipo_titulo}\n"
        f"📦 *Detalle:* {producto}\n"
        f"{monto_str}\n"
        f"💳 *Método de pago:* {metodo}\n"
        f"📅 *Fecha:* {fecha}\n"
    )

    if r:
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

        msg += (
            f"\n📋 *TUS MEDIDAS REGISTRADAS:*\n"
            f"• *OD:* {od_str}\n"
            f"• *OI:* {oi_str}\n"
        )
        if r.get("dnp"):
            msg += f"• *DP:* {r['dnp']} mm\n"

    msg += "\n¡Que disfrutes tu nueva visión! Cualquier duda estamos a tu disposición. 😊"
    return msg


def generar_url_whatsapp(telefono, mensaje):
    """
    Construye la URL con la API pública oficial de WhatsApp.
    """
    phone = normalize_phone(telefono)
    if not phone:
        return None
    encoded_msg = urllib.parse.quote(mensaje, safe='')
    return f"https://api.whatsapp.com/send?phone={phone}&text={encoded_msg}"


def enviar_whatsapp(boleta, receta=None, telefono_override=None, mensaje_override=None):
    """
    Abre WhatsApp Web / App con el mensaje de la boleta.
    Retorna True si se abrió exitosamente, False si el teléfono no es válido.
    """
    b = _to_dict(boleta)
    r = _to_dict(receta) if receta else {}

    tel = telefono_override if telefono_override else b.get("telefono")
    phone = normalize_phone(tel)
    if not phone:
        return False

    msg = mensaje_override if mensaje_override else formatear_mensaje_boleta(b, r)
    url = generar_url_whatsapp(phone, msg)
    if url:
        webbrowser.open(url)
        return True
    return False
