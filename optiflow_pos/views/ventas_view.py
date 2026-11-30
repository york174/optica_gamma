# -*- coding: utf-8 -*-
"""
ventas_view.py – Panel operativo del trabajador.
Buscador de pacientes, registro de recetas, módulo de venta/boletas,
emisión de boleta digital, confirmación de WhatsApp e impresión térmica (80mm/58mm).
Incluye el MainShell (RBAC sidebar) que coordina Dashboard + Operativo.
"""

import sqlite3
import tkinter as tk
from tkinter import ttk

from optiflow_pos.config import (
    BG, CARD, BORDER, TEXT, MUTED, EMERALD, EMERALD_DARK, OCEAN,
    SLATE, SLATE_LIGHT, SOFTWARE_NAME,
    f, money, fmt_dioptria, fmt_eje, parse_float, parse_int,
)
from optiflow_pos.models.paciente_model import (
    buscar_pacientes, obtener_paciente, crear_paciente, actualizar_paciente,
    agregar_receta, listar_recetas, obtener_receta, obtener_ultima_receta,
)
from optiflow_pos.models.venta_model import (
    agregar_boleta, obtener_boleta, listar_boletas,
    liquidar_saldo_boleta, obtener_ordenes_pendientes,
)
from optiflow_pos.utils.whatsapp_helper import (
    enviar_whatsapp, formatear_mensaje_boleta,
)
from optiflow_pos.utils.ticket_helper import (
    imprimir_ticket_termico, obtener_texto_ticket,
)
from optiflow_pos.views.login_view import (
    RoundedButton, ModalDialog, center_window, brand_widget,
    labeled_entry, make_tree,
)


# ───────────────────────────── DIÁLOGO NUEVO PACIENTE ─────────────────────────────

class PatientDialog(tk.Toplevel):
    """Ventana modal para registrar un nuevo paciente."""

    def __init__(self, parent, conn, on_saved):
        super().__init__(parent)
        self.conn, self.on_saved = conn, on_saved
        self.title(f"Nuevo paciente · {SOFTWARE_NAME}")
        self.configure(bg=CARD, padx=34, pady=28)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        tk.Label(self, text="Registrar paciente", bg=CARD, fg=TEXT, font=f(15, "bold")).pack(anchor="w", pady=(0, 16))
        self.v_name, self.v_doc, self.v_tel = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.v_age, self.v_occupation = tk.StringVar(), tk.StringVar()
        for label, var in (("NOMBRE COMPLETO", self.v_name), ("DOCUMENTO (DNI / CE)", self.v_doc),
                           ("TELÉFONO / WHATSAPP", self.v_tel), ("EDAD", self.v_age),
                           ("OCUPACIÓN", self.v_occupation)):
            box, ent = labeled_entry(self, label, 38, var)
            box.pack(fill="x", pady=6)
            if var is self.v_name:
                ent.focus_set()
        RoundedButton(self, "Guardar paciente", self.save, width=260, height=46, parent_bg=CARD
                      ).pack(pady=(18, 0))
        self.bind("<Return>", lambda e: self.save())
        center_window(self)
        self.grab_set()

    def save(self):
        name, doc, tel = self.v_name.get().strip(), self.v_doc.get().strip(), self.v_tel.get().strip()
        if not name or not doc:
            ModalDialog(self, "Datos incompletos", "El nombre y el documento son obligatorios.", "warn")
            return
        try:
            age = parse_int(self.v_age.get(), "Edad", 0, 120)
        except ValueError as exc:
            ModalDialog(self, "Edad inválida", str(exc), "warn")
            return
        try:
            pid = crear_paciente(self.conn, name, doc, tel, age, self.v_occupation.get())
        except sqlite3.IntegrityError:
            ModalDialog(self, "Documento duplicado", "Ya existe un paciente con ese documento.", "error")
            return
        self.destroy()
        self.on_saved(pid)


class EditPatientDialog(tk.Toplevel):
    """Ventana modal para editar datos personales del paciente."""

    def __init__(self, parent, conn, paciente, on_saved):
        super().__init__(parent)
        self.conn, self.paciente, self.on_saved = conn, paciente, on_saved
        self.title(f"Editar paciente · {paciente['nombre_completo']}")
        self.configure(bg=CARD, padx=34, pady=28)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())

        tk.Label(self, text="Actualizar datos del paciente", bg=CARD, fg=TEXT, font=f(15, "bold")).pack(anchor="w", pady=(0, 16))
        self.v_name = tk.StringVar(value=paciente["nombre_completo"])
        self.v_doc = tk.StringVar(value=paciente["documento_id"])
        self.v_tel = tk.StringVar(value=paciente["telefono"] or "")
        self.v_age = tk.StringVar(value=str(paciente["edad"] or ""))
        self.v_occupation = tk.StringVar(value=paciente["ocupacion"] or "")

        for label, var in (("NOMBRE COMPLETO", self.v_name), ("DOCUMENTO (DNI / CE)", self.v_doc),
                           ("TELÉFONO / WHATSAPP", self.v_tel), ("EDAD", self.v_age),
                           ("OCUPACIÓN", self.v_occupation)):
            box, ent = labeled_entry(self, label, 38, var)
            box.pack(fill="x", pady=6)

        RoundedButton(self, "💾 Guardar cambios", self.save, width=260, height=46, parent_bg=CARD
                      ).pack(pady=(18, 0))
        self.bind("<Return>", lambda e: self.save())
        center_window(self)
        self.grab_set()

    def save(self):
        name, doc, tel = self.v_name.get().strip(), self.v_doc.get().strip(), self.v_tel.get().strip()
        if not name or not doc:
            ModalDialog(self, "Datos incompletos", "El nombre y el documento son obligatorios.", "warn")
            return
        try:
            age = parse_int(self.v_age.get(), "Edad", 0, 120)
        except ValueError as exc:
            ModalDialog(self, "Edad inválida", str(exc), "warn")
            return
        try:
            actualizar_paciente(self.conn, self.paciente["id"], name, doc, tel, age, self.v_occupation.get())
        except sqlite3.IntegrityError:
            ModalDialog(self, "Documento duplicado", "Ya existe otro paciente con ese documento.", "error")
            return
        self.destroy()
        self.on_saved()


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


# ───────────────────────────── DIÁLOGO CONFIRMACIÓN WHATSAPP ─────────────────────────────

class WhatsAppDialog(tk.Toplevel):
    """
    Modal para ingresar/confirmar el número celular y personalizar
    el mensaje de cortesía antes de abrir WhatsApp.
    """

    def __init__(self, parent, boleta, receta=None):
        super().__init__(parent)
        self.boleta = _to_dict(boleta)
        self.receta = _to_dict(receta) if receta else None
        self.title(f"Enviar por WhatsApp · {self.boleta.get('numero_correlativo', '')}")
        self.configure(bg=CARD, padx=28, pady=24)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())

        tk.Label(self, text="💬 Enviar Boleta por WhatsApp", bg=CARD, fg=TEXT, font=f(15, "bold")).pack(anchor="w", pady=(0, 12))

        # Teléfono
        self.v_tel = tk.StringVar(value=self.boleta.get("telefono") or "")
        box_tel, ent_tel = labeled_entry(self, "NÚMERO CELULAR (EJ: 987654321 Ó 51987654321)", 36, self.v_tel)
        box_tel.pack(fill="x", pady=(0, 10))
        ent_tel.focus_set()

        # Mensaje de cortesía
        tk.Label(self, text="MENSAJE DE CORTESÍA:", bg=CARD, fg=MUTED, font=f(9, "bold")).pack(anchor="w", pady=(4, 2))
        self.txt_msg = tk.Text(self, height=9, width=54, font=f(10), relief="flat", bg="#f8fafc",
                               highlightbackground=BORDER, highlightthickness=1, padx=8, pady=8)
        self.txt_msg.pack(fill="both", expand=True, pady=(0, 16))

        # Texto predeterminado
        msg_default = formatear_mensaje_boleta(boleta, receta)
        self.txt_msg.insert("1.0", msg_default)

        # Botones
        btns = tk.Frame(self, bg=CARD)
        btns.pack(fill="x")
        RoundedButton(btns, "🟢 Abrir WhatsApp Web / App", self.send_wa, width=250, height=44,
                      bg=EMERALD, hover=EMERALD_DARK, parent_bg=CARD).pack(side="left", padx=(0, 10))
        RoundedButton(btns, "Cancelar", self.destroy, width=110, height=44,
                      bg=SLATE_LIGHT, hover=SLATE, parent_bg=CARD).pack(side="left")

        center_window(self)
        self.grab_set()

    def send_wa(self):
        tel = self.v_tel.get().strip()
        msg = self.txt_msg.get("1.0", "end").strip()
        if not tel:
            ModalDialog(self, "Teléfono requerido", "Ingresa un número celular para enviar el mensaje.", "warn")
            return
        if not enviar_whatsapp(self.boleta, self.receta, telefono_override=tel, mensaje_override=msg):
            ModalDialog(self, "Teléfono inválido", "El formato del número no parece válido para WhatsApp.", "error")
            return
        self.destroy()


# ───────────────────────────── DIÁLOGO BOLETA / TICKET TÉRMICO ─────────────────────────────

class BoletaPreviewDialog(tk.Toplevel):
    """
    Ventana modal de previsualización de la Boleta Digital e Impresión Térmica.
    """

    def __init__(self, parent, boleta, receta=None):
        super().__init__(parent)
        self.parent = parent
        self.boleta = _to_dict(boleta)
        self.receta = _to_dict(receta) if receta else None
        self.title(f"Boleta Digital · {self.boleta.get('numero_correlativo', '')}")
        self.configure(bg=BG, padx=24, pady=20)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())

        top_bar = tk.Frame(self, bg=BG)
        top_bar.pack(fill="x", pady=(0, 10))
        tk.Label(top_bar, text="🧾 Boleta Digital / Formato Ticketera", bg=BG, fg=TEXT, font=f(15, "bold")).pack(side="left")

        # Ticket monoespaciado en contenedor blanco
        ticket_box = tk.Frame(self, bg="white", highlightbackground=BORDER, highlightthickness=1, padx=14, pady=12)
        ticket_box.pack(fill="both", expand=True)

        txt_ticket = tk.Text(ticket_box, width=44, height=21, font=("Courier New", 10), bg="white", fg="black", bd=0, relief="flat")
        txt_ticket.pack(side="left", fill="both")
        txt_ticket.insert("1.0", obtener_texto_ticket(boleta, receta))
        txt_ticket.config(state="disabled")

        # Botones de Acción
        btn_bar = tk.Frame(self, bg=BG)
        btn_bar.pack(fill="x", pady=(14, 0))

        RoundedButton(btn_bar, "🖨️ Imprimir Ticket (80mm)", self.print_80, width=220, height=44,
                      bg=SLATE_LIGHT, hover=SLATE, parent_bg=BG).pack(side="left", padx=(0, 8))
        RoundedButton(btn_bar, "🖨️ Ticket 58mm", self.print_58, width=140, height=44,
                      bg="#475569", hover=SLATE, parent_bg=BG).pack(side="left", padx=(0, 8))
        RoundedButton(btn_bar, "💬 WhatsApp", self.open_wa, width=130, height=44,
                      bg=EMERALD, hover=EMERALD_DARK, parent_bg=BG).pack(side="left", padx=(0, 8))
        RoundedButton(btn_bar, "Cerrar", self.destroy, width=90, height=44,
                      bg=BORDER, hover="#cbd5e1", parent_bg=BG, fg=TEXT).pack(side="left")

        center_window(self)
        self.grab_set()

    def print_80(self):
        imprimir_ticket_termico(self.boleta, self.receta, ancho_mm=80)

    def print_58(self):
        imprimir_ticket_termico(self.boleta, self.receta, ancho_mm=58)

    def open_wa(self):
        self.destroy()
        WhatsAppDialog(self.parent, self.boleta, self.receta)


# ───────────────────────────── DIÁLOGO LIQUIDACIÓN DE SALDO (ENTREGA) ─────────────────────────────

class LiquidarSaldoDialog(tk.Toplevel):
    """
    Ventana modal para cobrar el saldo pendiente al momento de entregar el trabajo al paciente.
    Emite una boleta oficial de liquidación por el saldo cancelado.
    """
    PAYMENT_METHODS = ["Efectivo", "Yape", "Plin", "Tarjeta"]

    def __init__(self, parent, conn, boleta, on_liquidated):
        super().__init__(parent)
        self.conn = conn
        self.boleta = _to_dict(boleta)
        self.on_liquidated = on_liquidated

        correlativo_orig = self.boleta.get("numero_correlativo", "")
        self.title(f"Cobrar Saldo y Entregar · {correlativo_orig}")
        self.configure(bg=CARD, padx=30, pady=24)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())

        saldo_pendiente = float(self.boleta.get("saldo") or 0)
        total_orden = float(self.boleta.get("total_orden") or self.boleta.get("total_pagar") or saldo_pendiente)
        adelanto = float(self.boleta.get("adelanto") or (total_orden - saldo_pendiente))
        paciente = self.boleta.get("nombre_completo") or "Cliente"
        prod = self.boleta.get("producto_servicio") or "Lentes"

        tk.Label(self, text="📦 Cobro de Saldo & Entrega de Lentes", bg=CARD, fg=TEXT, font=f(15, "bold")).pack(anchor="w", pady=(0, 10))

        # Cuadro de resumen del trabajo
        info_box = tk.Frame(self, bg="#f8fafc", highlightbackground=BORDER, highlightthickness=1, padx=14, pady=12)
        info_box.pack(fill="x", pady=(0, 14))

        tk.Label(info_box, text=f"Paciente: {paciente}", bg="#f8fafc", fg=TEXT, font=f(11, "bold"), anchor="w").pack(fill="x")
        tk.Label(info_box, text=f"Detalle: {prod}", bg="#f8fafc", fg=MUTED, font=f(10), anchor="w").pack(fill="x", pady=(2, 6))

        row_vals = tk.Frame(info_box, bg="#f8fafc")
        row_vals.pack(fill="x")
        tk.Label(row_vals, text=f"Total Trabajo: {money(total_orden)}", bg="#f8fafc", fg=MUTED, font=f(10)).pack(side="left", padx=(0, 16))
        tk.Label(row_vals, text=f"Adelanto Pagado: {money(adelanto)}", bg="#f8fafc", fg=MUTED, font=f(10)).pack(side="left")

        # Saldo Destacado a Cobrar
        saldo_box = tk.Frame(self, bg="#eff6ff", highlightbackground="#93c5fd", highlightthickness=1, padx=14, pady=10)
        saldo_box.pack(fill="x", pady=(0, 14))
        tk.Label(saldo_box, text="SALDO PENDIENTE A COBRAR HOY:", bg="#eff6ff", fg=OCEAN, font=f(10, "bold"), anchor="w").pack(fill="x")
        tk.Label(saldo_box, text=money(saldo_pendiente), bg="#eff6ff", fg="#1e3a8a", font=f(20, "bold"), anchor="w").pack(fill="x")

        # Método de pago y Cobro en mostrador
        row_pay = tk.Frame(self, bg=CARD)
        row_pay.pack(fill="x", pady=(0, 10))
        row_pay.columnconfigure(0, weight=1)
        row_pay.columnconfigure(1, weight=1)
        row_pay.columnconfigure(2, weight=1)

        # 1. Método
        box_m = tk.Frame(row_pay, bg=CARD)
        box_m.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(box_m, text="MÉTODO DE PAGO", bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
        self.v_method = tk.StringVar(value="Efectivo")
        self.cmb_method = ttk.Combobox(box_m, style="Big.TCombobox", textvariable=self.v_method,
                                       values=self.PAYMENT_METHODS, state="readonly")
        self.cmb_method.pack(fill="x", pady=(3, 0))

        # 2. Paga con
        box_rec = tk.Frame(row_pay, bg=CARD)
        box_rec.grid(row=0, column=1, sticky="nsew", padx=(4, 8))
        tk.Label(box_rec, text="PAGA CON / RECIBIDO (S/)", bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
        self.v_received = tk.StringVar()
        self.ent_received = ttk.Entry(box_rec, style="Big.TEntry", textvariable=self.v_received)
        self.ent_received.pack(fill="x", pady=(3, 0))

        # 3. Vuelto
        box_chg = tk.Frame(row_pay, bg=CARD)
        box_chg.grid(row=0, column=2, sticky="nsew", padx=(4, 0))
        tk.Label(box_chg, text="VUELTO (S/)", bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
        self.v_change = tk.StringVar(value="0.00")
        self.ent_change = ttk.Entry(box_chg, style="Big.TEntry", textvariable=self.v_change, state="readonly")
        self.ent_change.pack(fill="x", pady=(3, 0))

        self.lbl_vuelto_hint = tk.Label(self, text="Vuelto exacto a entregar", bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w")
        self.lbl_vuelto_hint.pack(fill="x", pady=(2, 14))

        self.saldo_pendiente = saldo_pendiente
        self.v_received.trace_add("write", lambda *args: self._calc_vuelto())
        self.v_method.trace_add("write", lambda *args: self._on_method_change())

        # Botones de acción
        btns = tk.Frame(self, bg=CARD)
        btns.pack(fill="x", pady=(4, 0))
        RoundedButton(btns, "✔ Cobrar Saldo y Emitir Boleta Final", self.confirm_payment, width=280, height=46,
                      bg=EMERALD, hover=EMERALD_DARK, parent_bg=CARD, font=f(11, "bold")).pack(side="left", padx=(0, 10))
        RoundedButton(btns, "Cancelar", self.destroy, width=100, height=46,
                      bg=SLATE_LIGHT, hover=SLATE, parent_bg=CARD).pack(side="left")

        center_window(self)
        self.grab_set()

    def _on_method_change(self):
        m = self.v_method.get()
        if m == "Efectivo":
            self.ent_received.configure(state="normal")
        else:
            self.ent_received.configure(state="disabled")
            self.v_received.set("")
        self._calc_vuelto()

    def _calc_vuelto(self):
        m = self.v_method.get()
        if m != "Efectivo":
            self.v_change.set("0.00")
            self.lbl_vuelto_hint.config(text=f"Pago exacto vía {m}", fg=MUTED)
            return
        rec_txt = self.v_received.get().strip().replace(",", ".")
        if not rec_txt:
            self.v_change.set("0.00")
            self.lbl_vuelto_hint.config(text="Ingresa el monto recibido en efectivo", fg=MUTED)
            return
        try:
            recibido = float(rec_txt)
        except ValueError:
            self.v_change.set("0.00")
            return
        if recibido >= self.saldo_pendiente:
            vuelto = round(recibido - self.saldo_pendiente, 2)
            self.v_change.set(f"{vuelto:.2f}")
            if vuelto > 0:
                self.lbl_vuelto_hint.config(text=f"💵 Vuelto a entregar: {money(vuelto)}", fg=EMERALD_DARK)
            else:
                self.lbl_vuelto_hint.config(text="✅ Pago exacto sin vuelto", fg=EMERALD_DARK)
        else:
            falta = round(self.saldo_pendiente - recibido, 2)
            self.v_change.set("0.00")
            self.lbl_vuelto_hint.config(text=f"⚠️ Faltan S/ {falta:.2f} para cubrir el saldo", fg="#e11d48")

    def confirm_payment(self):
        metodo = self.v_method.get()
        rec_txt = self.v_received.get().strip().replace(",", ".")
        if metodo == "Efectivo" and rec_txt:
            try:
                recibido = float(rec_txt)
            except ValueError:
                ModalDialog(self, "Monto inválido", "El monto recibido debe ser numérico.", "warn")
                return
            if recibido < self.saldo_pendiente:
                ModalDialog(self, "Monto insuficiente",
                            f"El monto recibido ({money(recibido)}) no cubre el saldo ({money(self.saldo_pendiente)}).",
                            "warn")
                return
            vuelto = max(0.0, round(recibido - self.saldo_pendiente, 2))
        else:
            recibido = self.saldo_pendiente
            vuelto = 0.0

        try:
            new_bid = liquidar_saldo_boleta(self.conn, self.boleta["id"], metodo, recibido, vuelto)
        except Exception as exc:
            ModalDialog(self, "Error al liquidar", str(exc), "error")
            return

        self.destroy()
        self.on_liquidated(new_bid)


# ───────────────────────────── PÁGINA OPERATIVA ─────────────────────────────

class OperativePage(tk.Frame):
    """Panel operativo del trabajador: buscador de pacientes, recetas, cobro e impresión."""

    PAYMENT_METHODS = ["Efectivo", "Yape", "Plin", "Tarjeta"]

    def __init__(self, parent, app):
        super().__init__(parent, bg=BG, padx=32, pady=28)
        self.app = app
        self.conn = app.conn
        self.pid = None
        self.last_boleta_id = None
        self._manual_advance = False
        self._updating_calc = False

        tk.Label(self, text="Pacientes y Ventas", bg=BG, fg=TEXT, font=f(22, "bold"), anchor="w").pack(fill="x")
        tk.Label(self, text="Busca un paciente para registrar ventas, medidas oftálmicas y emitir boletas térmicas.",
                 bg=BG, fg=MUTED, font=f(11), anchor="w").pack(fill="x", pady=(2, 18))

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=2, minsize=340)
        body.columnconfigure(1, weight=5)
        body.rowconfigure(0, weight=1)
        self._build_left(body)
        self._build_right(body)

    # ── Panel izquierdo: búsqueda
    def _build_left(self, body):
        left = tk.Frame(body, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 18))
        self.v_search = tk.StringVar()
        box, self.ent_search = labeled_entry(left, "BUSCAR POR ID, NOMBRE O DOCUMENTO", 24, self.v_search, bg=BG)
        box.pack(fill="x")
        self.ent_search.bind("<KeyRelease>", lambda e: self.load_patients())
        RoundedButton(left, "＋ Nuevo paciente", self.new_patient, width=330, height=42, radius=21,
                      bg=OCEAN, hover="#0284c7", parent_bg=BG).pack(anchor="w", pady=12)
        wrap, self.tree_pac = make_tree(left, [
            ("id", "ID", 50, "center"), ("nombre", "Paciente", 190, "w"), ("doc", "Documento", 90, "w")], height=14)
        wrap.pack(fill="both", expand=True)
        self.tree_pac.bind("<<TreeviewSelect>>", self.on_select_patient)

    # ── Panel derecho: ficha + pestañas
    def _build_right(self, body):
        right = tk.Frame(body, bg=BG)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)

        head = tk.Frame(right, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=24, pady=16)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 14))

        head_info = tk.Frame(head, bg=CARD)
        head_info.pack(side="left", fill="both", expand=True)
        self.lbl_name = tk.Label(head_info, text="Selecciona un paciente", bg=CARD, fg=TEXT, font=f(15, "bold"), anchor="w")
        self.lbl_name.pack(fill="x")
        self.lbl_info = tk.Label(head_info, text="Aquí verás su documento y teléfono.", bg=CARD, fg=MUTED,
                                 font=f(10), anchor="w")
        self.lbl_info.pack(fill="x", pady=(2, 0))

        # Botón para actualizar ficha de datos del paciente
        self.btn_edit_pac = RoundedButton(head, "✏️ Editar ficha", self.edit_patient, width=130, height=36,
                                          bg=SLATE_LIGHT, hover=SLATE, parent_bg=CARD, font=f(9, "bold"))
        self.btn_edit_pac.pack(side="right")

        nb = ttk.Notebook(right)
        nb.grid(row=1, column=0, sticky="nsew")
        self.tab_sale = tk.Frame(nb, bg=CARD, padx=22, pady=18)
        self.tab_rec = tk.Frame(nb, bg=CARD, padx=22, pady=18)
        self.tab_hist = tk.Frame(nb, bg=CARD, padx=22, pady=18)
        
        # Pestañas en orden operativo
        nb.add(self.tab_sale, text="🧾 Registrar Venta")
        nb.add(self.tab_rec, text="👓 Medidas (OD / OI)")
        nb.add(self.tab_hist, text="📋 Historial")

        sale_canvas = tk.Canvas(self.tab_sale, bg=CARD, bd=0, highlightthickness=0)
        sale_scrollbar = ttk.Scrollbar(self.tab_sale, orient="vertical", command=sale_canvas.yview)
        sale_canvas.configure(yscrollcommand=sale_scrollbar.set)
        sale_scrollbar.pack(side="right", fill="y")
        sale_canvas.pack(side="left", fill="both", expand=True)
        self.sale_content = tk.Frame(sale_canvas, bg=CARD)
        sale_window = sale_canvas.create_window((0, 0), window=self.sale_content, anchor="nw")
        self.sale_content.bind(
            "<Configure>",
            lambda event: sale_canvas.configure(scrollregion=sale_canvas.bbox("all")),
        )
        sale_canvas.bind(
            "<Configure>",
            lambda event: sale_canvas.itemconfigure(sale_window, width=event.width),
        )

        self._build_sale()
        self._build_receta()
        self._build_history()

    def _build_sale(self):
        t = self.sale_content
        tk.Label(t, text="Registrar Venta & Emisión de Boleta", bg=CARD, fg=TEXT, font=f(14, "bold"), anchor="w").pack(fill="x")
        tk.Label(t, text="Ingresa el detalle de la venta. Se acumulará automáticamente en el historial del paciente.",
                 bg=CARD, fg=MUTED, font=f(10), anchor="w").pack(fill="x", pady=(2, 12))

        # Banner de alerta si el paciente tiene saldos pendientes de entrega
        self.banner_pending = tk.Frame(t, bg="#fffbeb", highlightbackground="#f59e0b", highlightthickness=1, padx=14, pady=10)
        self.lbl_pending_msg = tk.Label(self.banner_pending, text="", bg="#fffbeb", fg="#92400e", font=f(10, "bold"), anchor="w")
        self.lbl_pending_msg.pack(side="left", fill="x", expand=True)
        self.btn_pending_pay = RoundedButton(self.banner_pending, "💰 Cobrar Saldo y Entregar", self.cobrar_saldo_banner,
                                             width=210, height=36, bg="#d97706", hover="#b45309", parent_bg="#fffbeb", font=f(9, "bold"))
        self.btn_pending_pay.pack(side="right")

        # Producto / Servicio
        self.v_prod = tk.StringVar(value="Montura + Lunas")
        self.box_prod, self.ent_prod = labeled_entry(t, "PRODUCTO O SERVICIO *", 48, self.v_prod)
        self.box_prod.pack(fill="x", pady=(0, 10))

        # ── Variables reactivas de la venta y cobro
        self.v_amount = tk.StringVar()
        self.v_advance = tk.StringVar()
        self.v_balance = tk.StringVar(value="0.00")
        self.v_method = tk.StringVar(value=self.PAYMENT_METHODS[0])
        self.v_received = tk.StringVar()
        self.v_change = tk.StringVar(value="0.00")

        # ── Fila 1 (Importes de la venta): MONTO TOTAL, ADELANTO, SALDO PENDIENTE
        row1 = tk.Frame(t, bg=CARD)
        row1.pack(fill="x", pady=(0, 10))
        row1.columnconfigure(0, weight=1)
        row1.columnconfigure(1, weight=1)
        row1.columnconfigure(2, weight=1)

        # 1. Monto Total (editable)
        box_tot = tk.Frame(row1, bg=CARD)
        box_tot.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(box_tot, text="MONTO TOTAL (S/) *", bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
        self.ent_amount = ttk.Entry(box_tot, style="Big.TEntry", textvariable=self.v_amount)
        self.ent_amount.pack(fill="x", pady=(3, 0))

        # 2. Adelanto / A cuenta (editable, por defecto igual al total)
        box_adv = tk.Frame(row1, bg=CARD)
        box_adv.grid(row=0, column=1, sticky="nsew", padx=(4, 8))
        tk.Label(box_adv, text="ADELANTO / A CUENTA (S/)", bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
        self.ent_advance = ttk.Entry(box_adv, style="Big.TEntry", textvariable=self.v_advance)
        self.ent_advance.pack(fill="x", pady=(3, 0))

        # 3. Saldo Pendiente (Solo lectura / Label destacado, Total - Adelanto)
        box_bal = tk.Frame(row1, bg=CARD)
        box_bal.grid(row=0, column=2, sticky="nsew", padx=(4, 0))
        tk.Label(box_bal, text="SALDO PENDIENTE (S/)", bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
        self.ent_balance = ttk.Entry(box_bal, style="Big.TEntry", textvariable=self.v_balance, state="readonly")
        self.ent_balance.pack(fill="x", pady=(3, 0))
        self.lbl_saldo_status = tk.Label(box_bal, text="✅ Al día / Sin saldo", bg=CARD, fg=EMERALD_DARK, font=f(8, "bold"), anchor="w")
        self.lbl_saldo_status.pack(fill="x", pady=(2, 0))

        # ── Fila 2 (Cobro en mostrador y vuelto): MÉTODO DE PAGO, PAGA CON / RECIBIDO, VUELTO
        row2 = tk.Frame(t, bg=CARD)
        row2.pack(fill="x", pady=(0, 12))
        row2.columnconfigure(0, weight=1)
        row2.columnconfigure(1, weight=1)
        row2.columnconfigure(2, weight=1)

        # 1. Método de Pago (CTkOptionMenu / Combobox: Efectivo, Yape, Plin, Tarjeta)
        box_met = tk.Frame(row2, bg=CARD)
        box_met.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(box_met, text="MÉTODO DE PAGO", bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
        self.cmb_method = ttk.Combobox(box_met, style="Big.TCombobox", textvariable=self.v_method,
                                       values=self.PAYMENT_METHODS, state="readonly")
        self.cmb_method.pack(fill="x", pady=(3, 0))

        # 2. Paga Con / Recibido (editable, activo para Efectivo)
        box_rec = tk.Frame(row2, bg=CARD)
        box_rec.grid(row=0, column=1, sticky="nsew", padx=(4, 8))
        tk.Label(box_rec, text="PAGA CON / RECIBIDO (S/)", bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
        self.ent_received = ttk.Entry(box_rec, style="Big.TEntry", textvariable=self.v_received)
        self.ent_received.pack(fill="x", pady=(3, 0))
        self.lbl_received_hint = tk.Label(box_rec, text="Efectivo entregado por cliente", bg=CARD, fg=MUTED, font=f(8), anchor="w")
        self.lbl_received_hint.pack(fill="x", pady=(2, 0))

        # 3. Vuelto (Solo lectura / Label destacado, Recibido - Adelanto)
        box_chg = tk.Frame(row2, bg=CARD)
        box_chg.grid(row=0, column=2, sticky="nsew", padx=(4, 0))
        tk.Label(box_chg, text="VUELTO (S/)", bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
        self.ent_change = ttk.Entry(box_chg, style="Big.TEntry", textvariable=self.v_change, state="readonly")
        self.ent_change.pack(fill="x", pady=(3, 0))
        self.lbl_vuelto_hint = tk.Label(box_chg, text="Vuelto exacto a entregar", bg=CARD, fg=MUTED, font=f(8, "bold"), anchor="w")
        self.lbl_vuelto_hint.pack(fill="x", pady=(2, 0))

        # ── Trazas y eventos automáticos de cálculo
        self.ent_advance.bind("<Key>", self._on_advance_keypress)
        self.v_amount.trace_add("write", lambda *args: self._on_total_change())
        self.v_advance.trace_add("write", lambda *args: self._on_advance_change())
        self.v_method.trace_add("write", lambda *args: self._on_method_change())
        self.v_received.trace_add("write", lambda *args: self._recalculate())

        # Botón Guardar Venta
        RoundedButton(t, "✔ Guardar Venta y Generar Boleta", self.save_sale, width=320, height=48, radius=24,
                      bg=EMERALD, hover=EMERALD_DARK, parent_bg=CARD, font=f(11, "bold")).pack(anchor="w", pady=(4, 10))

        self.lbl_last = tk.Label(t, text="Aún no se ha registrado ninguna boleta en esta sesión.",
                                 bg=CARD, fg=MUTED, font=f(10), anchor="w")
        self.lbl_last.pack(fill="x", pady=(2, 14))

        # Botones de Acción Rápida para la última boleta
        action_bar = tk.Frame(t, bg=CARD)
        action_bar.pack(fill="x", pady=(4, 0))

        RoundedButton(action_bar, "🖨️ Imprimir Ticket (80mm)", self.print_last_ticket, width=220, height=44, radius=22,
                      bg=SLATE_LIGHT, hover=SLATE, parent_bg=CARD, font=f(10, "bold")).pack(side="left", padx=(0, 10))

        RoundedButton(action_bar, "💬 Enviar por WhatsApp", self.send_last_boleta, width=220, height=44, radius=22,
                      bg=EMERALD, hover=EMERALD_DARK, parent_bg=CARD, font=f(10, "bold")).pack(side="left", padx=(0, 10))

        RoundedButton(action_bar, "🧾 Ver Boleta Digital", self.preview_last_boleta, width=180, height=44, radius=22,
                      bg=OCEAN, hover="#0284c7", parent_bg=CARD, font=f(10, "bold")).pack(side="left")

    def _on_advance_keypress(self, event=None):
        """Marca edición manual cuando el usuario ingresa un adelanto personalizado."""
        if event and event.keysym in ("Tab", "Return", "Escape", "Left", "Right", "Up", "Down"):
            return
        self._manual_advance = True

    def _on_total_change(self):
        """Sincroniza el adelanto con el total por defecto si no ha sido personalizado."""
        if self._updating_calc:
            return
        if not self._manual_advance:
            self._updating_calc = True
            self.v_advance.set(self.v_amount.get().strip())
            self._updating_calc = False
        self._recalculate()

    def _on_advance_change(self):
        """Detecta modificaciones en el adelanto para actualizar saldo y vuelto."""
        if self._updating_calc:
            return
        adv_val = self.v_advance.get().strip()
        tot_val = self.v_amount.get().strip()
        if not adv_val or adv_val == tot_val:
            self._manual_advance = False
        else:
            self._manual_advance = True
        self._recalculate()

    def _on_method_change(self):
        """Activa o desactiva el campo de recibido según el método de pago."""
        metodo = self.v_method.get()
        if metodo == "Efectivo":
            self.ent_received.configure(state="normal")
            self.lbl_received_hint.configure(text="Efectivo entregado por cliente", fg=MUTED)
        else:
            self.ent_received.configure(state="disabled")
            self.lbl_received_hint.configure(text=f"Cobro electrónico vía {metodo}", fg=OCEAN)
            self._updating_calc = True
            self.v_received.set("")
            self._updating_calc = False
        self._recalculate()

    def _safe_val(self, txt):
        """Convierte texto a float de manera tolerante y segura."""
        if not txt:
            return 0.0
        try:
            return float(str(txt).strip().replace(",", "."))
        except ValueError:
            return 0.0

    def _recalculate(self):
        """Recalcula en tiempo real Saldo Pendiente y Vuelto."""
        if self._updating_calc:
            return

        total = self._safe_val(self.v_amount.get())
        adv_txt = self.v_advance.get().strip()
        adelanto = self._safe_val(adv_txt) if adv_txt else total

        # Fila 1: Saldo Pendiente = Total - Adelanto
        saldo = max(0.0, round(total - adelanto, 2))
        self.v_balance.set(f"{saldo:.2f}")

        if total <= 0:
            self.lbl_saldo_status.config(text="Ingresa el monto total", fg=MUTED)
        elif adelanto > total:
            self.lbl_saldo_status.config(text="⚠️ El adelanto excede el total", fg="#e11d48")
        elif saldo > 0:
            self.lbl_saldo_status.config(text=f"⚠️ Saldo por cobrar: {money(saldo)}", fg="#e11d48")
        else:
            self.lbl_saldo_status.config(text="✅ Al día / Sin saldo", fg=EMERALD_DARK)

        # Fila 2: Vuelto = Recibido - Adelanto
        metodo = self.v_method.get()
        if metodo != "Efectivo":
            self.v_change.set("0.00")
            self.lbl_vuelto_hint.config(text=f"Pago exacto vía {metodo}", fg=MUTED)
        else:
            rec_txt = self.v_received.get().strip()
            monto_cobrar = adelanto if adelanto > 0 else total

            if not rec_txt:
                self.v_change.set("0.00")
                self.lbl_vuelto_hint.config(text="Ingresa el monto en efectivo", fg=MUTED)
            else:
                recibido = self._safe_val(rec_txt)
                if monto_cobrar <= 0:
                    self.v_change.set("0.00")
                    self.lbl_vuelto_hint.config(text="Vuelto: S/ 0.00", fg=MUTED)
                elif recibido >= monto_cobrar:
                    vuelto = round(recibido - monto_cobrar, 2)
                    self.v_change.set(f"{vuelto:.2f}")
                    if vuelto > 0:
                        self.lbl_vuelto_hint.config(text=f"💵 Vuelto a entregar: S/ {vuelto:.2f}", fg=EMERALD_DARK)
                    else:
                        self.lbl_vuelto_hint.config(text="✅ Pago exacto (sin vuelto)", fg=EMERALD_DARK)
                else:
                    falta = round(monto_cobrar - recibido, 2)
                    self.v_change.set("0.00")
                    self.lbl_vuelto_hint.config(text=f"⚠️ Faltan S/ {falta:.2f} para cubrir", fg="#e11d48")

    def _build_receta(self):
        canvas = tk.Canvas(self.tab_rec, bg=CARD, bd=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self.tab_rec, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self.rec_content = tk.Frame(canvas, bg=CARD)
        rec_window = canvas.create_window((0, 0), window=self.rec_content, anchor="nw")
        self.rec_content.bind(
            "<Configure>", lambda event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind(
            "<Configure>", lambda event: canvas.itemconfigure(rec_window, width=event.width))

        t = self.rec_content
        t.columnconfigure(0, weight=1)
        tk.Label(t, text="Ficha de Medidas Oftálmicas (Refracción)", bg=CARD, fg=TEXT,
                 font=f(13, "bold"), anchor="w").grid(row=0, column=0, columnspan=6, sticky="w", pady=(0, 12))

        self.rv = {k: tk.StringVar() for k in (
            "od_esfera", "od_cilindro", "od_eje", "od_dip", "od_av",
            "oi_esfera", "oi_cilindro", "oi_eje", "oi_dip", "oi_av")}
        heads = ["Esfera", "Cilindro", "Eje (0-180)", "D.I.P.", "A.V."]
        for col, heading in enumerate(heads, start=1):
            tk.Label(t, text=heading.upper(), bg=CARD, fg=MUTED, font=f(9, "bold")).grid(
                row=1, column=col, padx=6, sticky="w")
        for row, (eye, label) in enumerate((("od", "OD (derecho)"), ("oi", "OI (izquierdo)")), start=2):
            tk.Label(t, text=label, bg=CARD, fg=TEXT, font=f(10, "bold")).grid(
                row=row, column=0, sticky="w", pady=6, padx=(0, 8))
            for col, key in enumerate(("esfera", "cilindro", "eje", "dip", "av"), start=1):
                ttk.Entry(t, style="Big.TEntry", width=10, textvariable=self.rv[f"{eye}_{key}"]).grid(
                    row=row, column=col, padx=4, pady=6, sticky="ew")

        def add_check_group(title, options, row):
            tk.Label(t, text=title, bg=CARD, fg=MUTED, font=f(9, "bold")).grid(
                row=row, column=0, sticky="w", pady=(10, 2))
            variables = {}
            for col, option in enumerate(options, start=1):
                variable = tk.BooleanVar(value=False)
                variables[option] = variable
                tk.Checkbutton(t, text=option, variable=variable, bg=CARD, activebackground=CARD,
                               fg=TEXT, selectcolor="#e2e8f0").grid(
                    row=row + 1, column=col - 1, sticky="w", padx=(0, 8))
            return variables

        self.vision_vars = add_check_group("CERCA / LEJOS", ("Cerca", "Lejos"), 4)
        tk.Label(t, text="ADD", bg=CARD, fg=MUTED, font=f(9, "bold")).grid(
            row=6, column=0, sticky="w", pady=(10, 2))
        tk.Label(t, text="DETALLE", bg=CARD, fg=MUTED, font=f(9, "bold")).grid(
            row=6, column=1, columnspan=4, sticky="w", pady=(10, 2))
        self.rx_add = tk.StringVar()
        self.rx_detail = tk.StringVar()
        ttk.Entry(t, style="Big.TEntry", width=12, textvariable=self.rx_add).grid(
            row=7, column=0, sticky="ew", padx=(0, 8))
        ttk.Entry(t, style="Big.TEntry", textvariable=self.rx_detail).grid(
            row=7, column=1, columnspan=5, sticky="ew")

        self.diagnosis_vars = add_check_group(
            "DIAGNÓSTICO", ("Miopía", "Hipermetropía", "Astigmatismo", "Presbicia"), 8)
        tk.Label(t, text="OBSERVACIONES", bg=CARD, fg=MUTED, font=f(9, "bold")).grid(
            row=10, column=0, sticky="w", pady=(10, 3))
        self.txt_obs = tk.Text(t, height=3, width=62, font=f(10), relief="flat", bg="white",
                               highlightbackground=BORDER, highlightthickness=1, highlightcolor=OCEAN,
                               padx=8, pady=6)
        self.txt_obs.grid(row=11, column=0, columnspan=6, sticky="ew")

        self.lens_vars = add_check_group(
            "LENTES", ("Monofocal", "Bifocal", "Multifocal"), 12)
        self.material_vars = add_check_group(
            "MATERIAL", ("Resina", "Policarbonato", "Cristal"), 14)
        self.treatment_vars = add_check_group(
            "TRATAMIENTOS", ("UV 400", "Antireflex", "Filtro Azul", "Fotocromático", "Blue Defense"), 16)
        recipe_actions = tk.Frame(t, bg=CARD)
        recipe_actions.grid(row=18, column=0, columnspan=6, sticky="w", pady=(14, 4))
        RoundedButton(recipe_actions, "💾 Guardar receta", self.save_receta, width=220, height=44,
                      parent_bg=CARD).pack(side="left", padx=(0, 10))
        RoundedButton(recipe_actions, "📋 Ver historial de medidas", self.show_receta_history,
                      width=260, height=44, bg=SLATE_LIGHT, hover=SLATE, parent_bg=CARD
                      ).pack(side="left")

    def _build_history(self):
        t = self.tab_hist
        tk.Label(t, text="Historial de Ventas y Boletas Emitidas", bg=CARD, fg=TEXT, font=f(12, "bold"),
                 anchor="w").pack(fill="x", pady=(0, 6))
        wrap2, self.tree_bol = make_tree(t, [
            ("num", "Boleta", 90, "w"),
            ("prod", "Producto / Servicio", 140, "w"),
            ("met", "Método", 80, "w"),
            ("tot", "Total", 80, "e"),
            ("sal", "Saldo", 80, "e"),
            ("fec", "Fecha", 110, "w")], height=5)
        wrap2.pack(fill="x")

        # Barra de botones del historial de boletas
        h_btn_bar = tk.Frame(t, bg=CARD)
        h_btn_bar.pack(fill="x", pady=(8, 14))

        RoundedButton(h_btn_bar, "🖨️ Imprimir Ticket", self.print_selected_ticket, width=150, height=38,
                      bg=SLATE_LIGHT, hover=SLATE, parent_bg=CARD, font=f(9, "bold")).pack(side="left", padx=(0, 8))

        RoundedButton(h_btn_bar, "💬 WhatsApp", self.send_selected_boleta, width=130, height=38,
                      bg=EMERALD, hover=EMERALD_DARK, parent_bg=CARD, font=f(9, "bold")).pack(side="left", padx=(0, 8))

        RoundedButton(h_btn_bar, "🧾 Ver Boleta Digital", self.preview_selected_boleta, width=160, height=38,
                      bg=OCEAN, hover="#0284c7", parent_bg=CARD, font=f(9, "bold")).pack(side="left", padx=(0, 8))

        RoundedButton(h_btn_bar, "💰 Cobrar Saldo (Entrega)", self.liquidar_selected_saldo, width=190, height=38,
                      bg="#d97706", hover="#b45309", parent_bg=CARD, font=f(9, "bold")).pack(side="left")

        recipe_history_header = tk.Frame(t, bg=CARD)
        recipe_history_header.pack(fill="x", pady=(8, 6))
        tk.Label(recipe_history_header, text="Historial de Medidas Oftálmicas", bg=CARD, fg=TEXT,
                 font=f(12, "bold"), anchor="w").pack(side="left")
        RoundedButton(recipe_history_header, "👓 Ver medidas", self.view_selected_receta,
                      width=150, height=36, bg=SLATE_LIGHT, hover=SLATE, parent_bg=CARD,
                      font=f(9, "bold")).pack(side="right")
        wrap, self.tree_rec = make_tree(t, [
            ("fecha", "Fecha", 95, "w"),
            ("od", "OD  esf / cil / eje / add", 180, "w"),
            ("oi", "OI  esf / cil / eje / add", 180, "w"),
            ("dnp", "DIP / A.V.", 110, "center"),
            ("obs", "Observaciones", 140, "w")], height=4)
        wrap.pack(fill="x")
        self.tree_rec.bind("<Double-1>", lambda _event: self.view_selected_receta())

    # ── Métodos de datos y eventos
    def on_show(self):
        self.load_patients()
        if self.pid:
            self.load_history()

    def _refresh_dashboard(self):
        """Notifica al dashboard para que actualice sus datos tras una nueva venta."""
        try:
            shell = self.master.master  # OperativePage -> content -> MainShell
            if hasattr(shell, 'pages') and 'dash' in shell.pages:
                shell.pages['dash'].refresh()
        except Exception:
            pass

    def load_patients(self):
        try:
            children = self.tree_pac.get_children()
            if children:
                self.tree_pac.delete(*children)
            for i, p in enumerate(buscar_pacientes(self.conn, self.v_search.get())):
                self.tree_pac.insert("", "end", iid=str(p["id"]), tags=("odd",) if i % 2 else (),
                                     values=(p["id"], p["nombre_completo"], p["documento_id"]))
            if self.pid and self.tree_pac.exists(str(self.pid)):
                self.tree_pac.selection_set(str(self.pid))
        except Exception as e:
            print("Error cargando pacientes:", e)

    def on_select_patient(self, _event=None):
        sel = self.tree_pac.selection()
        if not sel:
            return
        self.pid = int(sel[0])
        p = obtener_paciente(self.conn, self.pid)
        self.lbl_name.config(text=p["nombre_completo"])
        self.lbl_info.config(text=f"ID: {p['id']}  ·  DNI/Doc: {p['documento_id']}  ·  "
                                  f"Tel: {p['telefono'] or 'sin registrar'}  ·  "
                                  f"Edad: {p['edad'] if p['edad'] is not None else '—'}  ·  "
                                  f"Ocupación: {p['ocupacion'] or '—'}")
        self.last_boleta_id = None
        self.lbl_last.config(text="Aún no se ha registrado ninguna boleta para este paciente en esta sesión.", fg=MUTED)
        self.v_amount.set("")
        self.v_advance.set("")
        self.v_balance.set("0.00")
        self.v_received.set("")
        self.v_change.set("0.00")
        self._manual_advance = False
        self._recalculate()
        self.load_history()
        self._check_pending_orders()

    def edit_patient(self):
        if not self._require_patient():
            return
        p = obtener_paciente(self.conn, self.pid)
        def on_saved():
            self.load_patients()
            self.on_select_patient()
        EditPatientDialog(self, self.conn, p, on_saved)

    def load_history(self):
        try:
            ch_rec = self.tree_rec.get_children()
            if ch_rec:
                self.tree_rec.delete(*ch_rec)
            ch_bol = self.tree_bol.get_children()
            if ch_bol:
                self.tree_bol.delete(*ch_bol)

            for i, r in enumerate(listar_recetas(self.conn, self.pid)):
                od = " / ".join([fmt_dioptria(r["od_esfera"]), fmt_dioptria(r["od_cilindro"]),
                                 fmt_eje(r["od_eje"]), fmt_dioptria(r["od_adicion"])])
                oi = " / ".join([fmt_dioptria(r["oi_esfera"]), fmt_dioptria(r["oi_cilindro"]),
                                 fmt_eje(r["oi_eje"]), fmt_dioptria(r["oi_adicion"])])
                dip_av = " · ".join(filter(None, (
                    f"DIP {r['od_dip'] or ''}/{r['oi_dip'] or ''}".strip(" /"),
                    f"A.V. {r['od_av'] or ''}/{r['oi_av'] or ''}".strip(" /"),
                    f"DNP {r['dnp']}" if r["dnp"] else "",
                )))
                details = []
                for label, key in (
                    ("Visión", "vision"), ("ADD", "adicion"), ("Detalle", "detalle"),
                    ("Diagnóstico", "diagnosticos"), ("Lentes", "lentes"),
                    ("Material", "material"), ("Tratamientos", "tratamientos"),
                    ("Observaciones", "observaciones"),
                ):
                    if r[key] not in (None, ""):
                        details.append(f"{label}: {r[key]}")
                self.tree_rec.insert("", "end", iid=str(r["id"]), tags=("odd",) if i % 2 else (), values=(
                    (r["fecha"] or "")[:10], od, oi, dip_av, " | ".join(details)))

            for i, b in enumerate(listar_boletas(self.conn, self.pid)):
                b_dict = dict(b)
                prod = b_dict.get("producto_servicio") or "Lentes / Consulta"
                saldo_val = b_dict.get("saldo", 0)
                saldo_txt = money(saldo_val) if saldo_val else "S/ 0.00"
                self.tree_bol.insert("", "end", iid=str(b["id"]), tags=("odd",) if i % 2 else (), values=(
                    b["numero_correlativo"], prod, b["metodo_pago"], money(b["total_pagar"]), saldo_txt, b["fecha_emision"][:16]))
        except Exception as e:
            print("Error cargando historial:", e)

    def view_selected_receta(self):
        if not self._require_patient():
            return
        selection = self.tree_rec.selection()
        if not selection:
            ModalDialog(self, "Selecciona una medida",
                        "Selecciona una fila del historial de medidas para ver todos sus datos.", "warn")
            return
        recipe = obtener_receta(self.conn, int(selection[0]))
        if recipe is None:
            ModalDialog(self, "Medida no encontrada",
                        "No se pudo encontrar la medida seleccionada. Actualiza el historial e inténtalo otra vez.",
                        "error")
            return

        patient = obtener_paciente(self.conn, self.pid)
        dialog = tk.Toplevel(self)
        dialog.title("Medidas oftálmicas")
        dialog.configure(bg=BG, padx=22, pady=18)
        dialog.transient(self.winfo_toplevel())
        header = tk.Frame(dialog, bg=SLATE, padx=20, pady=16)
        header.pack(fill="x")
        header_info = tk.Frame(header, bg=SLATE)
        header_info.pack(side="left", fill="x", expand=True)
        tk.Label(header_info, text="DETALLE DE MEDIDAS OFTÁLMICAS", bg=SLATE,
                 fg="#7dd3fc", font=f(9, "bold"), anchor="w").pack(fill="x")
        tk.Label(header_info, text=patient["nombre_completo"], bg=SLATE, fg="white",
                 font=f(17, "bold"), anchor="w").pack(fill="x", pady=(3, 2))
        patient_info = (
            f"DNI: {patient['documento_id']}  ·  "
            f"Edad: {patient['edad'] if patient['edad'] is not None else '—'}  ·  "
            f"Ocupación: {patient['ocupacion'] or '—'}"
        )
        tk.Label(header_info, text=patient_info, bg=SLATE, fg="#cbd5e1",
                 font=f(9), anchor="w").pack(fill="x")
        date_box = tk.Frame(header, bg=SLATE_LIGHT, padx=12, pady=8)
        date_box.pack(side="right", padx=(14, 0))
        tk.Label(date_box, text="FECHA", bg=SLATE_LIGHT, fg="#cbd5e1",
                 font=f(8, "bold")).pack()
        tk.Label(date_box, text=(recipe["fecha"] or "")[:10], bg=SLATE_LIGHT, fg="white",
                 font=f(10, "bold")).pack(pady=(2, 0))

        content_frame = tk.Frame(dialog, bg=BG)
        content_frame.pack(fill="both", expand=True, pady=(14, 0))
        canvas = tk.Canvas(content_frame, bg=BG, bd=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(content_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        content = tk.Frame(canvas, bg=BG)
        content_window = canvas.create_window((0, 0), window=content, anchor="nw")
        content.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(content_window, width=event.width))
        content.columnconfigure(0, weight=1)
        content.columnconfigure(1, weight=1)

        measures = tk.Frame(content, bg=CARD, highlightbackground=BORDER, highlightthickness=1,
                            padx=16, pady=12)
        measures.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        tk.Label(measures, text="MEDIDAS", bg=CARD, fg=TEXT, font=f(10, "bold"),
                 anchor="w").grid(row=0, column=0, columnspan=6, sticky="w", pady=(0, 8))
        headings = ("OJO", "ESFERA", "CILINDRO", "EJE", "D.I.P.", "A.V.")
        for column, heading in enumerate(headings):
            tk.Label(measures, text=heading, bg="#f1f5f9", fg=MUTED,
                     font=f(8, "bold"), padx=7, pady=7, anchor="w").grid(
                row=1, column=column, sticky="ew", padx=(0, 2))
        measure_rows = (
            ("OD · Derecho", fmt_dioptria(recipe["od_esfera"]), fmt_dioptria(recipe["od_cilindro"]),
             fmt_eje(recipe["od_eje"]) or "—", recipe["od_dip"] or "—", recipe["od_av"] or "—"),
            ("OI · Izquierdo", fmt_dioptria(recipe["oi_esfera"]), fmt_dioptria(recipe["oi_cilindro"]),
             fmt_eje(recipe["oi_eje"]) or "—", recipe["oi_dip"] or "—", recipe["oi_av"] or "—"),
        )
        for row, values in enumerate(measure_rows, start=2):
            for column, value in enumerate(values):
                bg = "#f8fafc" if row == 2 else CARD
                tk.Label(measures, text=value or "—", bg=bg, fg=TEXT,
                         font=f(9, "bold" if column == 0 else "normal"),
                         padx=7, pady=9, anchor="w").grid(
                    row=row, column=column, sticky="ew", padx=(0, 2))
        for column in range(6):
            measures.columnconfigure(column, weight=1 if column else 2)

        wrap_labels = []

        def add_info_card(title, value, row, column, columnspan=1):
            card = tk.Frame(content, bg=CARD, highlightbackground=BORDER, highlightthickness=1,
                            padx=14, pady=11)
            card.grid(row=row, column=column, columnspan=columnspan, sticky="ew",
                      padx=(0, 5) if column == 0 else (5, 0), pady=(0, 10))
            tk.Label(card, text=title.upper(), bg=CARD, fg=MUTED,
                     font=f(8, "bold"), anchor="w").pack(fill="x")
            value_label = tk.Label(card, text=value or "—", bg=CARD, fg=TEXT,
                                   font=f(10, "bold"), anchor="w", justify="left",
                                   wraplength=340)
            value_label.pack(fill="x", pady=(5, 0))
            wrap_labels.append((value_label, columnspan))

        add_info_card(
            "Uso y adición",
            f"Cerca / Lejos: {recipe['vision'] or '—'}\n"
            f"ADD: {fmt_dioptria(recipe['adicion']) or '—'}\n"
            f"Detalle: {recipe['detalle'] or '—'}",
            1, 0)
        add_info_card("Diagnóstico", recipe["diagnosticos"] or "—", 1, 1)
        add_info_card(
            "Lentes y tratamientos",
            f"Tipo: {recipe['lentes'] or '—'}\n"
            f"Material: {recipe['material'] or '—'}\n"
            f"Tratamientos: {recipe['tratamientos'] or '—'}",
            2, 0, 2)
        add_info_card("Observaciones", recipe["observaciones"] or "—", 3, 0, 2)

        def resize_wrapped_labels(event):
            for label, columnspan in wrap_labels:
                available = event.width - 80
                if columnspan == 1:
                    available = available // 2
                label.configure(wraplength=max(180, available))

        canvas.bind("<Configure>", resize_wrapped_labels, add="+")
        RoundedButton(dialog, "Cerrar", dialog.destroy, width=120, height=40,
                      bg=SLATE_LIGHT, hover=SLATE, parent_bg=BG).pack(anchor="e", pady=(12, 0))
        width = min(960, max(680, dialog.winfo_screenwidth() - 40))
        height = min(680, max(460, dialog.winfo_screenheight() - 100))
        center_window(dialog, width, height)
        dialog.grab_set()

    def _require_patient(self):
        if not self.pid:
            ModalDialog(self, "Selecciona un paciente", "Primero elige un paciente de la lista de la izquierda.", "warn")
            return False
        return True

    def new_patient(self):
        def saved(pid):
            self.v_search.set("")
            self.pid = pid
            self.load_patients()
            self.tree_pac.selection_set(str(pid))
            self.tree_pac.see(str(pid))
            self.on_select_patient()
        PatientDialog(self, self.conn, saved)

    def save_receta(self):
        if not self._require_patient():
            return
        try:
            data = {
                "od_esfera": parse_float(self.rv["od_esfera"].get(), "OD esfera", -30, 30),
                "od_cilindro": parse_float(self.rv["od_cilindro"].get(), "OD cilindro", -15, 15),
                "od_eje": parse_int(self.rv["od_eje"].get(), "OD eje", 0, 180),
                "od_adicion": None,
                "oi_esfera": parse_float(self.rv["oi_esfera"].get(), "OI esfera", -30, 30),
                "oi_cilindro": parse_float(self.rv["oi_cilindro"].get(), "OI cilindro", -15, 15),
                "oi_eje": parse_int(self.rv["oi_eje"].get(), "OI eje", 0, 180),
                "oi_adicion": None,
                "dnp": "",
                "od_dip": self.rv["od_dip"].get().strip(),
                "oi_dip": self.rv["oi_dip"].get().strip(),
                "od_av": self.rv["od_av"].get().strip(),
                "oi_av": self.rv["oi_av"].get().strip(),
                "vision": ", ".join(option for option, var in self.vision_vars.items() if var.get()),
                "adicion": parse_float(self.rx_add.get(), "ADD", 0, 5),
                "detalle": self.rx_detail.get().strip(),
                "diagnosticos": ", ".join(option for option, var in self.diagnosis_vars.items() if var.get()),
                "lentes": ", ".join(option for option, var in self.lens_vars.items() if var.get()),
                "material": ", ".join(option for option, var in self.material_vars.items() if var.get()),
                "tratamientos": ", ".join(option for option, var in self.treatment_vars.items() if var.get()),
                "observaciones": self.txt_obs.get("1.0", "end").strip(),
            }
        except ValueError as exc:
            ModalDialog(self, "Dato inválido", str(exc), "warn")
            return
        if not any(v not in (None, "") for v in data.values()):
            ModalDialog(self, "Receta vacía", "Ingresa al menos una medida u observación.", "warn")
            return
        agregar_receta(self.conn, self.pid, data)
        for v in self.rv.values():
            v.set("")
        self.rx_add.set("")
        self.rx_detail.set("")
        for group in (self.vision_vars, self.diagnosis_vars, self.lens_vars,
                      self.material_vars, self.treatment_vars):
            for variable in group.values():
                variable.set(False)
        self.txt_obs.delete("1.0", "end")
        self.load_history()
        ModalDialog(self, "Medidas guardadas", "Las medidas se añadieron al historial del paciente.", "success")

    def show_receta_history(self):
        if not self._require_patient():
            return

        patient = obtener_paciente(self.conn, self.pid)
        dialog = tk.Toplevel(self)
        dialog.title(f"Historial de medidas · {patient['nombre_completo']}")
        dialog.configure(bg=BG, padx=20, pady=18)
        dialog.transient(self.winfo_toplevel())
        tk.Label(dialog, text="Historial de medidas oftálmicas", bg=BG, fg=TEXT,
                 font=f(16, "bold"), anchor="w").pack(fill="x")
        tk.Label(dialog, text=f"Paciente: {patient['nombre_completo']}  ·  Documento: {patient['documento_id']}",
                 bg=BG, fg=MUTED, font=f(10), anchor="w").pack(fill="x", pady=(3, 12))

        columns = (
            ("fecha", "Fecha", 105), ("od_esfera", "OD Esfera", 85), ("od_cilindro", "OD Cilindro", 90),
            ("od_eje", "OD Eje", 70), ("od_dip", "OD D.I.P.", 75), ("od_av", "OD A.V.", 75),
            ("oi_esfera", "OI Esfera", 85), ("oi_cilindro", "OI Cilindro", 90),
            ("oi_eje", "OI Eje", 70), ("oi_dip", "OI D.I.P.", 75), ("oi_av", "OI A.V.", 75),
            ("vision", "Cerca / Lejos", 100), ("adicion", "ADD", 70), ("detalle", "Detalle", 150),
            ("diagnosticos", "Diagnóstico", 160), ("lentes", "Lentes", 110),
            ("material", "Material", 110), ("tratamientos", "Tratamientos", 150),
            ("observaciones", "Observaciones", 220),
        )
        table_frame = tk.Frame(dialog, bg=BG)
        table_frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(table_frame, columns=[item[0] for item in columns],
                            show="headings", selectmode="browse")
        vertical = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
        horizontal = ttk.Scrollbar(table_frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        for key, title, width in columns:
            tree.heading(key, text=title)
            tree.column(key, width=width, minwidth=60, stretch=False, anchor="w")
        tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)

        rows = listar_recetas(self.conn, self.pid)
        for index, recipe in enumerate(rows):
            tree.insert("", "end", tags=("odd",) if index % 2 else (), values=(
                (recipe["fecha"] or "")[:10],
                fmt_dioptria(recipe["od_esfera"]), fmt_dioptria(recipe["od_cilindro"]),
                fmt_eje(recipe["od_eje"]), recipe["od_dip"] or "", recipe["od_av"] or "",
                fmt_dioptria(recipe["oi_esfera"]), fmt_dioptria(recipe["oi_cilindro"]),
                fmt_eje(recipe["oi_eje"]), recipe["oi_dip"] or "", recipe["oi_av"] or "",
                recipe["vision"] or "", fmt_dioptria(recipe["adicion"]), recipe["detalle"] or "",
                recipe["diagnosticos"] or "", recipe["lentes"] or "", recipe["material"] or "",
                recipe["tratamientos"] or "", recipe["observaciones"] or "",
            ))
        if not rows:
            tk.Label(dialog, text="Este paciente aún no tiene medidas registradas.",
                     bg=BG, fg=MUTED, font=f(10)).pack(anchor="w", pady=(8, 0))

        RoundedButton(dialog, "Cerrar", dialog.destroy, width=120, height=40,
                      bg=SLATE_LIGHT, hover=SLATE, parent_bg=BG).pack(anchor="e", pady=(12, 0))
        width = min(1200, max(800, dialog.winfo_screenwidth() - 40))
        height = min(560, max(400, dialog.winfo_screenheight() - 100))
        center_window(dialog, width, height)
        dialog.grab_set()

    def save_sale(self):
        if not self._require_patient():
            return
        producto = self.v_prod.get().strip()
        if not producto:
            ModalDialog(self, "Producto requerido", "Ingresa la descripción del producto o servicio.", "warn")
            return
        try:
            monto = parse_float(self.v_amount.get(), "Monto total", 0.01, 1_000_000)
        except ValueError as exc:
            ModalDialog(self, "Monto inválido", str(exc), "warn")
            return
        if monto is None:
            ModalDialog(self, "Monto requerido", "Ingresa el monto a cobrar.", "warn")
            return

        # Fila 1: Validar Adelanto y calcular Saldo
        adv_raw = self.v_advance.get().strip()
        if adv_raw:
            try:
                adelanto = parse_float(adv_raw, "Adelanto", 0, monto)
            except ValueError as exc:
                ModalDialog(self, "Adelanto inválido", str(exc), "warn")
                return
        else:
            adelanto = monto

        saldo = max(0.0, round(monto - adelanto, 2))

        # Fila 2: Validar Método de Pago, Recibido y Vuelto
        metodo = self.v_method.get()
        recibido_raw = self.v_received.get().strip()
        if metodo == "Efectivo" and recibido_raw:
            try:
                recibido = parse_float(recibido_raw, "Monto recibido", 0, 1_000_000)
            except ValueError as exc:
                ModalDialog(self, "Monto recibido inválido", str(exc), "warn")
                return
            if recibido is not None and adelanto > 0 and recibido < adelanto:
                ModalDialog(self, "Monto insuficiente",
                            f"El monto recibido ({money(recibido)}) es menor que el adelanto/monto a pagar ({money(adelanto)}).",
                            "warn")
                return
            vuelto = max(0.0, round(recibido - adelanto, 2)) if recibido is not None else 0.0
        else:
            recibido = adelanto
            vuelto = 0.0

        bid = agregar_boleta(self.conn, self.pid, round(monto, 2), metodo, producto,
                             adelanto=round(adelanto, 2), saldo=round(saldo, 2),
                             monto_recibido=round(recibido, 2), vuelto=round(vuelto, 2))
        self.last_boleta_id = bid
        b = obtener_boleta(self.conn, bid)
        receta = obtener_ultima_receta(self.conn, self.pid)

        if saldo > 0:
            self.lbl_last.config(
                text=f"Última boleta (Adelanto): {b['numero_correlativo']}  ·  Cobrado hoy: {money(b['total_pagar'])}  ·  Saldo restante: {money(saldo)}  ·  {b['metodo_pago']}",
                fg=EMERALD_DARK,
            )
        else:
            self.lbl_last.config(
                text=f"Última boleta (Venta completa): {b['numero_correlativo']}  ·  Total: {money(b['total_pagar'])}  ·  Cancelado  ·  {b['metodo_pago']}",
                fg=EMERALD_DARK,
            )

        # Limpiar formulario de cobro
        self.v_amount.set("")
        self.v_advance.set("")
        self.v_balance.set("0.00")
        self.v_received.set("")
        self.v_change.set("0.00")
        self._manual_advance = False
        self._recalculate()

        self.load_history()
        self._refresh_dashboard()
        self._check_pending_orders()

        # Abre inmediatamente el modal de la Boleta Digital para imprimir o enviar
        BoletaPreviewDialog(self, _to_dict(b), _to_dict(receta) if receta else None)

    # ── Operaciones de Boleta: WhatsApp e Impresión Térmica
    def _obtener_boleta_reciente(self):
        if not self._require_patient():
            return None, None
        bid = self.last_boleta_id
        if bid is None:
            rows = listar_boletas(self.conn, self.pid)
            bid = rows[0]["id"] if rows else None
        if bid is None:
            ModalDialog(self, "Sin boletas", "Este paciente aún no tiene boletas registradas.", "warn")
            return None, None
        b = obtener_boleta(self.conn, bid)
        receta = obtener_ultima_receta(self.conn, self.pid)
        return _to_dict(b), _to_dict(receta) if receta else None

    def _obtener_boleta_seleccionada(self):
        if not self._require_patient():
            return None, None
        sel = self.tree_bol.selection()
        if not sel:
            ModalDialog(self, "Selecciona una boleta", "Elige una boleta de la tabla de boletas emitidas.", "warn")
            return None, None
        bid = int(sel[0])
        b = obtener_boleta(self.conn, bid)
        receta = obtener_ultima_receta(self.conn, self.pid)
        return _to_dict(b), _to_dict(receta) if receta else None

    def send_last_boleta(self):
        b, receta = self._obtener_boleta_reciente()
        if b:
            WhatsAppDialog(self, b, receta)

    def print_last_ticket(self):
        b, receta = self._obtener_boleta_reciente()
        if b:
            imprimir_ticket_termico(b, receta, ancho_mm=80)

    def preview_last_boleta(self):
        b, receta = self._obtener_boleta_reciente()
        if b:
            BoletaPreviewDialog(self, b, receta)

    def send_selected_boleta(self):
        b, receta = self._obtener_boleta_seleccionada()
        if b:
            WhatsAppDialog(self, b, receta)

    def print_selected_ticket(self):
        b, receta = self._obtener_boleta_seleccionada()
        if b:
            imprimir_ticket_termico(b, receta, ancho_mm=80)

    def preview_selected_boleta(self):
        b, receta = self._obtener_boleta_seleccionada()
        if b:
            BoletaPreviewDialog(self, b, receta)

    def _check_pending_orders(self):
        """Verifica si el paciente seleccionado tiene órdenes con saldo pendiente y actualiza el banner."""
        if not self.pid:
            self.banner_pending.pack_forget()
            return
        orders = obtener_ordenes_pendientes(self.conn, self.pid)
        if orders:
            total_saldo = sum(float(o["saldo"] or 0) for o in orders)
            self.lbl_pending_msg.config(
                text=f"⚠️ Este paciente tiene {len(orders)} orden(es) con saldo pendiente de entrega por {money(total_saldo)}."
            )
            self.banner_pending.pack(fill="x", pady=(0, 12), before=self.box_prod)
        else:
            self.banner_pending.pack_forget()

    def cobrar_saldo_banner(self):
        """Abre el diálogo de liquidación de saldo para la primera orden pendiente del banner."""
        if not self._require_patient():
            return
        orders = obtener_ordenes_pendientes(self.conn, self.pid)
        if not orders:
            ModalDialog(self, "Sin órdenes pendientes", "El paciente no tiene saldos pendientes.", "info")
            return
        target = orders[0]
        b = obtener_boleta(self.conn, target["id"])
        def on_done(new_bid):
            self.load_history()
            self._refresh_dashboard()
            self._check_pending_orders()
            new_b = obtener_boleta(self.conn, new_bid)
            r = obtener_ultima_receta(self.conn, self.pid)
            BoletaPreviewDialog(self, _to_dict(new_b), _to_dict(r) if r else None)
        LiquidarSaldoDialog(self, self.conn, b, on_done)

    def liquidar_selected_saldo(self):
        """Abre el diálogo de liquidación para la boleta seleccionada en la tabla del historial."""
        b, receta = self._obtener_boleta_seleccionada()
        if not b:
            return
        saldo = float(b.get("saldo") or 0)
        if saldo <= 0:
            ModalDialog(self, "Sin saldo pendiente", "Esta boleta ya está totalmente cancelada (saldo 0).", "info")
            return
        def on_done(new_bid):
            self.load_history()
            self._refresh_dashboard()
            self._check_pending_orders()
            new_b = obtener_boleta(self.conn, new_bid)
            r = obtener_ultima_receta(self.conn, self.pid)
            BoletaPreviewDialog(self, _to_dict(new_b), _to_dict(r) if r else None)
        LiquidarSaldoDialog(self, self.conn, b, on_done)


# ───────────────────────────── SHELL PRINCIPAL (RBAC) ─────────────────────────────

class MainShell(tk.Frame):
    """Shell con sidebar de navegación y control de acceso basado en roles."""

    def __init__(self, app, user):
        super().__init__(app, bg=BG)
        self.app, self.user = app, user
        self.is_admin = user["rol"] == "admin"
        self.pages, self.nav_buttons, self.current = {}, {}, None

        sidebar = tk.Frame(self, bg=SLATE, width=250)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        brand_widget(sidebar, SLATE, "white", 190, 60, 18).pack(pady=(30, 4), padx=20)
        tk.Label(sidebar, text="Sistema para ópticas", bg=SLATE, fg="#94a3b8", font=f(9)).pack(pady=(0, 28))

        self.content = tk.Frame(self, bg=BG)
        self.content.pack(side="left", fill="both", expand=True)

        self.pages["ops"] = OperativePage(self.content, app)
        if self.is_admin:
            from optiflow_pos.views.dashboard_view import DashboardPage
            from optiflow_pos.views.configuracion_view import ConfiguracionPage
            from optiflow_pos.views.usuarios_view import UsuariosPage
            self.pages["dash"] = DashboardPage(self.content, app)
            self.pages["users"] = UsuariosPage(self.content, app, user)
            self._add_nav(sidebar, "dash", "📊  Dashboard")

        self._add_nav(sidebar, "ops", "🩺  Pacientes y Ventas")

        if self.is_admin:
            self.pages["config"] = ConfiguracionPage(self.content, app)
            self._add_nav(sidebar, "config", "⚙️  Configuración")
            self._add_nav(sidebar, "users", "👥  Usuarios")

        bottom = tk.Frame(sidebar, bg=SLATE)
        bottom.pack(side="bottom", fill="x", pady=22, padx=20)
        tk.Label(bottom, text=f"👤 {user['usuario']}", bg=SLATE, fg="white", font=f(11, "bold"), anchor="w").pack(fill="x")
        tk.Label(bottom, text="Administrador" if self.is_admin else "Empleado", bg=SLATE, fg="#94a3b8",
                 font=f(9), anchor="w").pack(fill="x", pady=(0, 12))
        RoundedButton(bottom, "Cerrar sesión", app.show_login, width=208, height=40, radius=20,
                      bg=SLATE_LIGHT, hover="#475569", parent_bg=SLATE, font=f(10, "bold")).pack()

        self.show("dash" if self.is_admin else "ops")

    def _add_nav(self, sidebar, key, text):
        btn = tk.Button(sidebar, text=text, anchor="w", font=f(12, "bold"), bd=0, relief="flat",
                        padx=26, pady=14, cursor="hand2", bg=SLATE, fg="#cbd5e1",
                        activebackground=SLATE_LIGHT, activeforeground="white",
                        command=lambda: self.show(key))
        btn.pack(fill="x", pady=1)
        btn.bind("<Enter>", lambda e, b=btn, k=key: b.config(bg=SLATE_LIGHT) if k != self.current else None)
        btn.bind("<Leave>", lambda e, b=btn, k=key: b.config(bg=SLATE) if k != self.current else None)
        self.nav_buttons[key] = btn

    def show(self, key):
        if key in ("dash", "config", "users") and not self.is_admin:
            return
        if self.current:
            self.pages[self.current].pack_forget()
            self.nav_buttons.get(self.current) and self.nav_buttons[self.current].config(bg=SLATE, fg="#cbd5e1")
        self.current = key
        self.pages[key].pack(fill="both", expand=True)
        if key in self.nav_buttons:
            self.nav_buttons[key].config(bg=EMERALD_DARK, fg="white")
        try:
            self.pages[key].on_show()
        except Exception as e:
            print(f"Error en on_show de {key}:", e)
