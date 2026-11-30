# -*- coding: utf-8 -*-
"""
configuracion_view.py – Vista del Módulo de Configuración del Negocio,
Diseño de Boleta y Parámetros de Ticketera Térmica.
Accesible únicamente para usuarios con rol de Administrador (RBAC).

Diseñado en 2 columnas:
- Columna Izquierda: Formulario de Control organizado en tarjetas temáticas
  (Identidad, Parámetros de Impresión, Mensajes y Botones de Acción).
- Columna Derecha: Simulador / Vista Previa en tiempo real con estética de papel térmico.
"""

import os
import shutil
import tkinter as tk
from tkinter import ttk, filedialog
from pathlib import Path

from optiflow_pos.config import (
    BG, CARD, BORDER, TEXT, MUTED, EMERALD, EMERALD_DARK, OCEAN,
    SLATE, SLATE_LIGHT, SLATE_DARK, SOFTWARE_NAME, DANGER, AMBER,
    BASE_DIR, f,
)
from optiflow_pos.models.configuracion_model import (
    obtener_configuracion, guardar_configuracion,
)
from optiflow_pos.utils.ticket_helper import (
    obtener_texto_ticket, imprimir_ticket_prueba, obtener_impresoras_sistema,
    _resolver_ruta_logo,
)
from optiflow_pos.views.login_view import (
    RoundedButton, ModalDialog, labeled_entry,
)

try:
    from PIL import Image, ImageTk
    PIL_OK = True
except Exception:
    PIL_OK = False


# Colores específicos del simulador térmico
_THERMAL_BG = "#ffffff"
_THERMAL_BORDER = "#cbd5e1"
_CARD_SHADOW = "#e2e8f0"


class ConfiguracionPage(tk.Frame):
    """
    Página de Configuración del Administrador.
    Permite personalizar los datos de la óptica, el ancho de papel térmico,
    las opciones de receta y corte, y previsualizar los cambios en tiempo real.
    """

    def __init__(self, parent, app):
        super().__init__(parent, bg=BG)
        self.app = app
        self.conn = app.conn

        self.logo_image_preview = None
        self.logo_sim_preview = None
        self._updating_sim = False

        # ── Contenedor dividido en 2 columnas
        # Columna Izquierda: Scrollable con Formulario
        # Columna Derecha: Simulador de Ticket Térmico
        self.columnconfigure(0, weight=6, minsize=540)
        self.columnconfigure(1, weight=4, minsize=380)
        self.rowconfigure(0, weight=1)

        self._build_left_form()
        self._build_right_simulator()

        # Cargar datos desde la base de datos
        self.cargar_datos()

    # ═══════════════════════════════════════════════════════════════════════
    # COLUMNA IZQUIERDA: FORMULARIO DE CONTROL
    # ═══════════════════════════════════════════════════════════════════════

    def _build_left_form(self):
        """Construye el panel scrollable con los grupos de configuración."""
        left_container = tk.Frame(self, bg=BG)
        left_container.grid(row=0, column=0, sticky="nsew", padx=(28, 14), pady=24)

        canvas_scroll = tk.Canvas(left_container, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(left_container, orient="vertical", command=canvas_scroll.yview)
        self.form_inner = tk.Frame(canvas_scroll, bg=BG)

        self.form_inner.bind("<Configure>",
            lambda e: canvas_scroll.configure(scrollregion=canvas_scroll.bbox("all")))
        canvas_window = canvas_scroll.create_window((0, 0), window=self.form_inner, anchor="nw")

        def _on_canvas_configure(e):
            canvas_scroll.itemconfig(canvas_window, width=e.width)
        canvas_scroll.bind("<Configure>", _on_canvas_configure)

        def _on_mousewheel(e):
            canvas_scroll.yview_scroll(int(-1 * (e.delta / 120)), "units")
        canvas_scroll.bind_all("<MouseWheel>", _on_mousewheel)

        canvas_scroll.configure(yscrollcommand=scrollbar.set)
        canvas_scroll.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ── Encabezado principal
        head = tk.Frame(self.form_inner, bg=BG)
        head.pack(fill="x", pady=(0, 16))
        tk.Label(head, text="Configuración del Negocio y Ticketera", bg=BG, fg=TEXT,
                 font=f(20, "bold"), anchor="w").pack(fill="x")
        tk.Label(head, text="Personaliza los datos tributarios, la identidad gráfica y los parámetros de impresión térmica.",
                 bg=BG, fg=MUTED, font=f(10), anchor="w").pack(fill="x", pady=(2, 0))

        # ── Variables reactivas
        self.v_nombre = tk.StringVar()
        self.v_razon = tk.StringVar()
        self.v_ruc = tk.StringVar()
        self.v_direccion = tk.StringVar()
        self.v_telefono = tk.StringVar()
        self.v_whatsapp = tk.StringVar()
        self.v_ruta_logo = tk.StringVar()
        self.v_ancho_papel = tk.StringVar(value="80mm")
        self.v_impresora = tk.StringVar()
        self.v_mostrar_receta = tk.IntVar(value=1)
        self.v_cortar_papel = tk.IntVar(value=1)
        self.v_mensaje_pie = tk.StringVar()

        # Listeners para actualización en vivo del simulador
        for var in (self.v_nombre, self.v_razon, self.v_ruc, self.v_direccion,
                    self.v_telefono, self.v_whatsapp, self.v_ancho_papel,
                    self.v_mensaje_pie):
            var.trace_add("write", lambda *args: self.actualizar_simulador())

        # ── Sección 1: Identidad y Datos del Negocio
        self._build_card_identidad()

        # ── Sección 2: Parámetros de Impresión y Ticketera
        self._build_card_impresion()

        # ── Sección 3: Mensajes y Condiciones de Garantía
        self._build_card_mensajes()

        # ── Sección 4: Barra de Acciones
        self._build_card_acciones()

    def _build_card_identidad(self):
        """Tarjeta: Logo y datos fiscales de la óptica."""
        card = tk.Frame(self.form_inner, bg=CARD, highlightbackground=_CARD_SHADOW,
                        highlightthickness=1, padx=22, pady=18)
        card.pack(fill="x", pady=(0, 16))

        # Título de tarjeta con acento
        tk.Frame(card, bg=OCEAN, height=3).pack(fill="x", pady=(0, 12))
        trow = tk.Frame(card, bg=CARD)
        trow.pack(fill="x", pady=(0, 12))
        tk.Label(trow, text="🏢  Identidad del Negocio y Datos Fiscales", bg=CARD, fg=TEXT,
                 font=f(13, "bold"), anchor="w").pack(side="left")

        # ── Fila de Logotipo
        logo_box = tk.Frame(card, bg="#f8fafc", highlightbackground=BORDER, highlightthickness=1, padx=14, pady=12)
        logo_box.pack(fill="x", pady=(0, 14))

        lbl_logo_title = tk.Label(logo_box, text="LOGOTIPO DEL NEGOCIO (PREVIEW)", bg="#f8fafc", fg=MUTED, font=f(9, "bold"))
        lbl_logo_title.pack(anchor="w", pady=(0, 8))

        logo_inner = tk.Frame(logo_box, bg="#f8fafc")
        logo_inner.pack(fill="x")

        # Marco para la miniatura
        self.logo_preview_frame = tk.Frame(logo_inner, bg="white", width=120, height=70,
                                           highlightbackground=BORDER, highlightthickness=1)
        self.logo_preview_frame.pack(side="left", padx=(0, 16))
        self.logo_preview_frame.pack_propagate(False)

        self.lbl_logo_thumb = tk.Label(self.logo_preview_frame, text="Sin logo\ncargado", bg="white",
                                       fg=MUTED, font=f(8), justify="center")
        self.lbl_logo_thumb.pack(fill="both", expand=True)

        logo_btns = tk.Frame(logo_inner, bg="#f8fafc")
        logo_btns.pack(side="left", fill="both", expand=True)

        btn_row = tk.Frame(logo_btns, bg="#f8fafc")
        btn_row.pack(anchor="w", pady=(2, 6))

        RoundedButton(btn_row, "📁 Seleccionar Logo (.png/.jpg)", self.seleccionar_logo,
                      width=230, height=36, radius=18, bg=SLATE_LIGHT, hover=SLATE,
                      parent_bg="#f8fafc", font=f(9, "bold")).pack(side="left", padx=(0, 8))

        RoundedButton(btn_row, "🗑️ Quitar", self.quitar_logo,
                      width=90, height=36, radius=18, bg=BORDER, hover="#cbd5e1",
                      fg=TEXT, parent_bg="#f8fafc", font=f(9, "bold")).pack(side="left")

        self.lbl_logo_path = tk.Label(logo_btns, text="Ruta: Ningún archivo seleccionado", bg="#f8fafc",
                                      fg=MUTED, font=f(8), anchor="w")
        self.lbl_logo_path.pack(fill="x")

        # ── Campos de datos fiscales en cuadrícula de 2 columnas
        grid = tk.Frame(card, bg=CARD)
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        # Nombre Comercial y Razón Social
        b1, _ = labeled_entry(grid, "NOMBRE COMERCIAL (APARECE EN EL TICKET) *", 28, self.v_nombre)
        b1.grid(row=0, column=0, sticky="ew", padx=(0, 8), pady=4)

        b2, _ = labeled_entry(grid, "RAZÓN SOCIAL / TITULAR", 28, self.v_razon)
        b2.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=4)

        # RUC y Teléfono
        b3, _ = labeled_entry(grid, "R.U.C. (11 DÍGITOS) *", 28, self.v_ruc)
        b3.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=4)

        b4, _ = labeled_entry(grid, "TELÉFONO DE CONTACTO", 28, self.v_telefono)
        b4.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=4)

        # Dirección y WhatsApp
        b5, _ = labeled_entry(grid, "DIRECCIÓN DEL ESTABLECIMIENTO", 28, self.v_direccion)
        b5.grid(row=2, column=0, sticky="ew", padx=(0, 8), pady=4)

        b6, _ = labeled_entry(grid, "WHATSAPP DE ATENCIÓN", 28, self.v_whatsapp)
        b6.grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=4)

    def _build_card_impresion(self):
        """Tarjeta: Ancho de papel, selección de impresora y switches operativos."""
        card = tk.Frame(self.form_inner, bg=CARD, highlightbackground=_CARD_SHADOW,
                        highlightthickness=1, padx=22, pady=18)
        card.pack(fill="x", pady=(0, 16))

        tk.Frame(card, bg=EMERALD, height=3).pack(fill="x", pady=(0, 12))
        trow = tk.Frame(card, bg=CARD)
        trow.pack(fill="x", pady=(0, 12))
        tk.Label(trow, text="🖨️  Parámetros de Impresión y Ticketera", bg=CARD, fg=TEXT,
                 font=f(13, "bold"), anchor="w").pack(side="left")

        # Fila 1: Selector de ancho de papel
        row_ancho = tk.Frame(card, bg=CARD)
        row_ancho.pack(fill="x", pady=(0, 12))

        tk.Label(row_ancho, text="ANCHO DEL PAPEL TÉRMICO:", bg=CARD, fg=MUTED,
                 font=f(9, "bold"), anchor="w").pack(fill="x", pady=(0, 6))

        ancho_btns_frame = tk.Frame(row_ancho, bg=CARD)
        ancho_btns_frame.pack(fill="x")

        # Botones estilo selector segmentado para 80mm y 58mm
        self.btn_80mm = tk.Button(ancho_btns_frame, text="📄  80 mm (Estándar POS)", font=f(10, "bold"),
                                  bd=0, relief="flat", padx=16, pady=8, cursor="hand2",
                                  command=lambda: self.set_ancho_papel("80mm"))
        self.btn_80mm.pack(side="left", padx=(0, 8))

        self.btn_58mm = tk.Button(ancho_btns_frame, text="🧾  58 mm (Compacto / Portátil)", font=f(10, "bold"),
                                  bd=0, relief="flat", padx=16, pady=8, cursor="hand2",
                                  command=lambda: self.set_ancho_papel("58mm"))
        self.btn_58mm.pack(side="left")

        # Fila 2: Selección de Impresora del Sistema
        row_imp = tk.Frame(card, bg=CARD)
        row_imp.pack(fill="x", pady=(8, 14))

        tk.Label(row_imp, text="IMPRESORA DISPONIBLE DEL SISTEMA:", bg=CARD, fg=MUTED,
                 font=f(9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))

        imp_control = tk.Frame(row_imp, bg=CARD)
        imp_control.pack(fill="x")

        self.cb_impresoras = ttk.Combobox(imp_control, style="Big.TCombobox",
                                          textvariable=self.v_impresora, state="readonly")
        self.cb_impresoras.pack(side="left", fill="x", expand=True, padx=(0, 8))

        RoundedButton(imp_control, "🔄 Refrescar", self.refrescar_impresoras,
                      width=110, height=38, radius=19, bg=SLATE_LIGHT, hover=SLATE,
                      parent_bg=CARD, font=f(9, "bold")).pack(side="left")

        # Fila 3: Switches de configuración del ticket
        row_switches = tk.Frame(card, bg="#f8fafc", highlightbackground=BORDER, highlightthickness=1, padx=14, pady=10)
        row_switches.pack(fill="x", pady=(4, 0))

        # Checkbox 1: Medidas oftálmicas
        cb_rx = tk.Checkbutton(row_switches, text="¿Incluir bloque de medidas oftálmicas (OD / OI) en el ticket?",
                               variable=self.v_mostrar_receta, bg="#f8fafc", activebackground="#f8fafc",
                               fg=TEXT, selectcolor="white", font=f(10, "bold"), cursor="hand2",
                               command=self.actualizar_simulador)
        cb_rx.pack(anchor="w", pady=(0, 6))

        # Checkbox 2: Corte de papel
        cb_corte = tk.Checkbutton(row_switches, text="¿Activar corte automático de papel al finalizar impresión?",
                                 variable=self.v_cortar_papel, bg="#f8fafc", activebackground="#f8fafc",
                                 fg=TEXT, selectcolor="white", font=f(10, "bold"), cursor="hand2",
                                 command=self.actualizar_simulador)
        cb_corte.pack(anchor="w")

    def _build_card_mensajes(self):
        """Tarjeta: Mensaje de pie de ticket y condiciones de garantía."""
        card = tk.Frame(self.form_inner, bg=CARD, highlightbackground=_CARD_SHADOW,
                        highlightthickness=1, padx=22, pady=18)
        card.pack(fill="x", pady=(0, 16))

        tk.Frame(card, bg=AMBER, height=3).pack(fill="x", pady=(0, 12))
        trow = tk.Frame(card, bg=CARD)
        trow.pack(fill="x", pady=(0, 12))
        tk.Label(trow, text="📝  Mensajes del Ticket y Condiciones de Garantía", bg=CARD, fg=TEXT,
                 font=f(13, "bold"), anchor="w").pack(side="left")

        # Mensaje de despedida
        b_pie, _ = labeled_entry(card, "MENSAJE DE PIE DE PÁGINA (EJ: ¡GRACIAS POR SU PREFERENCIA!)",
                                 38, self.v_mensaje_pie)
        b_pie.pack(fill="x", pady=(0, 10))

        # Condiciones de garantía (multilínea)
        tk.Label(card, text="CONDICIONES DE GARANTÍA Y ENTREGA (TEXTO LEGAL / INFORMATIVO):",
                 bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))

        self.txt_garantia = tk.Text(card, height=4, width=44, font=f(10), relief="flat", bg="#f8fafc",
                                    highlightbackground=BORDER, highlightthickness=1,
                                    highlightcolor=OCEAN, padx=10, pady=8)
        self.txt_garantia.pack(fill="x")
        self.txt_garantia.bind("<KeyRelease>", lambda e: self.actualizar_simulador())

    def _build_card_acciones(self):
        """Tarjeta: Botones de Guardar Cambios e Imprimir Ticket de Prueba."""
        card = tk.Frame(self.form_inner, bg=BG)
        card.pack(fill="x", pady=(4, 20))

        action_row = tk.Frame(card, bg=BG)
        action_row.pack(fill="x")

        RoundedButton(action_row, "💾 Guardar Cambios", self.guardar_datos,
                      width=240, height=48, radius=24, bg=EMERALD, hover=EMERALD_DARK,
                      parent_bg=BG, font=f(11, "bold")).pack(side="left", padx=(0, 12))

        RoundedButton(action_row, "🖨️ Imprimir Ticket de Prueba", self.imprimir_prueba,
                      width=260, height=48, radius=24, bg=SLATE, hover=SLATE_LIGHT,
                      parent_bg=BG, font=f(11, "bold")).pack(side="left", padx=(0, 12))

        self.lbl_status = tk.Label(card, text="", bg=BG, fg=EMERALD_DARK, font=f(10, "bold"), anchor="w")
        self.lbl_status.pack(fill="x", pady=(8, 0))

    # ═══════════════════════════════════════════════════════════════════════
    # COLUMNA DERECHA: SIMULADOR DE TICKET TÉRMICO
    # ═══════════════════════════════════════════════════════════════════════

    def _build_right_simulator(self):
        """Construye el contenedor visual simulador de papel térmico monoespaciado."""
        sim_container = tk.Frame(self, bg=BG)
        sim_container.grid(row=0, column=1, sticky="nsew", padx=(14, 28), pady=24)
        sim_container.rowconfigure(1, weight=1)
        sim_container.columnconfigure(0, weight=1)

        # Encabezado del simulador
        sim_head = tk.Frame(sim_container, bg=BG)
        sim_head.grid(row=0, column=0, sticky="ew", pady=(0, 12))

        tk.Label(sim_head, text="👁️  Vista Previa en Vivo (Simulador)", bg=BG, fg=TEXT,
                 font=f(14, "bold"), anchor="w").pack(side="left")

        self.lbl_badge_ancho = tk.Label(sim_head, text="Papel 80 mm", bg="#e2e8f0", fg=SLATE,
                                        font=f(9, "bold"), padx=10, pady=3)
        self.lbl_badge_ancho.pack(side="right")

        # Contenedor que emula el rollo de papel térmico
        self.paper_frame = tk.Frame(sim_container, bg=_THERMAL_BG,
                                    highlightbackground=_THERMAL_BORDER,
                                    highlightthickness=2, padx=14, pady=16)
        self.paper_frame.grid(row=1, column=0, sticky="nsew")
        self.paper_frame.rowconfigure(1, weight=1)
        self.paper_frame.columnconfigure(0, weight=1)

        # Franja dentada decorativa superior (efecto borde de corte de ticketera)
        cut_top = tk.Canvas(self.paper_frame, height=8, bg=_THERMAL_BG, highlightthickness=0)
        cut_top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        cut_top.bind("<Configure>", lambda e: self._draw_paper_cut(cut_top))

        # Área de texto monoespaciado del ticket
        text_frame = tk.Frame(self.paper_frame, bg=_THERMAL_BG)
        text_frame.grid(row=1, column=0, sticky="nsew")

        self.txt_simulador = tk.Text(text_frame, font=("Courier New", 9),
                                     bg=_THERMAL_BG, fg="#0f172a", bd=0, relief="flat",
                                     padx=6, pady=4, wrap="none")
        sb_sim = ttk.Scrollbar(text_frame, orient="vertical", command=self.txt_simulador.yview)
        self.txt_simulador.configure(yscrollcommand=sb_sim.set)

        self.txt_simulador.pack(side="left", fill="both", expand=True)
        sb_sim.pack(side="right", fill="y")

        # Pie del simulador con botón de prueba rápida
        sim_foot = tk.Frame(sim_container, bg=BG)
        sim_foot.grid(row=2, column=0, sticky="ew", pady=(12, 0))

        tk.Label(sim_foot, text="* La vista previa refleja inmediatamente los textos y switches activos.",
                 bg=BG, fg=MUTED, font=f(8), anchor="w").pack(side="left")

    @staticmethod
    def _draw_paper_cut(canvas):
        """Dibuja dientes triangulares simulando el corte de la cuchilla superior."""
        canvas.delete("teeth")
        w = canvas.winfo_width()
        if w < 10:
            return
        step = 10
        points = []
        for x in range(0, w + step, step):
            y = 0 if (x // step) % 2 == 0 else 6
            points.extend([x, y])
        points.extend([w, 8, 0, 8])
        canvas.create_polygon(points, fill="#e2e8f0", outline="", tags="teeth")

    # ═══════════════════════════════════════════════════════════════════════
    # MÉTODOS DE DATOS Y EVENTOS
    # ═══════════════════════════════════════════════════════════════════════

    def on_show(self):
        """Invocado cuando el administrador navega a esta vista."""
        self.cargar_datos()

    def set_ancho_papel(self, ancho):
        """Actualiza el selector visual de ancho de papel."""
        self.v_ancho_papel.set(ancho)
        if ancho == "80mm":
            self.btn_80mm.config(bg=SLATE, fg="white")
            self.btn_58mm.config(bg="#e2e8f0", fg=TEXT)
            self.lbl_badge_ancho.config(text="Papel 80 mm (42 col)")
        else:
            self.btn_80mm.config(bg="#e2e8f0", fg=TEXT)
            self.btn_58mm.config(bg=SLATE, fg="white")
            self.lbl_badge_ancho.config(text="Papel 58 mm (32 col)")
        self.actualizar_simulador()

    def refrescar_impresoras(self):
        """Enumera las impresoras instaladas en el sistema."""
        impresoras = obtener_impresoras_sistema()
        self.cb_impresoras["values"] = impresoras
        curr = self.v_impresora.get()
        if not curr or curr not in impresoras:
            if impresoras:
                self.v_impresora.set(impresoras[0])

    def cargar_datos(self):
        """Carga la configuración almacenada en la base de datos."""
        cfg = obtener_configuracion(self.conn)

        self.v_nombre.set(cfg.get("nombre_comercial") or SOFTWARE_NAME)
        self.v_razon.set(cfg.get("razon_social") or "")
        self.v_ruc.set(cfg.get("ruc") or "")
        self.v_direccion.set(cfg.get("direccion") or "")
        self.v_telefono.set(cfg.get("telefono") or "")
        self.v_whatsapp.set(cfg.get("whatsapp") or "")
        self.v_ruta_logo.set(cfg.get("ruta_logo") or "")

        ancho = cfg.get("ancho_papel") or "80mm"
        self.set_ancho_papel(ancho)

        self.refrescar_impresoras()
        imp_guardada = cfg.get("impresora_nombre") or ""
        if imp_guardada:
            self.v_impresora.set(imp_guardada)

        self.v_mostrar_receta.set(1 if cfg.get("mostrar_receta", 1) else 0)
        self.v_cortar_papel.set(1 if cfg.get("cortar_papel", 1) else 0)
        self.v_mensaje_pie.set(cfg.get("mensaje_pie") or "¡Gracias por su preferencia!")

        self.txt_garantia.delete("1.0", "end")
        self.txt_garantia.insert("1.0", cfg.get("condiciones_garantia") or "")

        self._actualizar_preview_logo()
        self.actualizar_simulador()

    def seleccionar_logo(self):
        """Abre el diálogo de selección de archivo y copia la imagen al proyecto."""
        tipos = [("Archivos de imagen (*.png, *.jpg, *.jpeg)", "*.png;*.jpg;*.jpeg"),
                 ("Todos los archivos", "*.*")]
        archivo_origen = filedialog.askopenfilename(
            parent=self.winfo_toplevel(),
            title="Seleccionar Logo del Negocio",
            filetypes=tipos
        )
        if not archivo_origen:
            return

        try:
            # Crear directorio seguro 'assets' dentro del proyecto si no existe
            assets_dir = BASE_DIR / "assets"
            assets_dir.mkdir(parents=True, exist_ok=True)

            ext = Path(archivo_origen).suffix.lower()
            if ext not in (".png", ".jpg", ".jpeg"):
                ext = ".png"

            nombre_destino = f"logo_negocio{ext}"
            ruta_destino = assets_dir / nombre_destino

            # Copiar imagen de forma segura
            shutil.copy2(archivo_origen, ruta_destino)

            # Guardar ruta relativa dentro del proyecto
            ruta_relativa = str(Path("assets") / nombre_destino).replace("\\", "/")
            self.v_ruta_logo.set(ruta_relativa)

            self._actualizar_preview_logo()
            self.actualizar_simulador()
            self.lbl_status.config(text="✅ Logo cargado y optimizado correctamente.", fg=EMERALD_DARK)
        except Exception as exc:
            ModalDialog(self, "Error al cargar logo", f"No se pudo copiar el archivo:\n{exc}", "error")

    def quitar_logo(self):
        """Elimina la referencia al logotipo configurado."""
        self.v_ruta_logo.set("")
        self._actualizar_preview_logo()
        self.actualizar_simulador()
        self.lbl_status.config(text="ℹ️ Logo removido.", fg=MUTED)

    def _actualizar_preview_logo(self):
        """Actualiza la miniatura del logo en la columna izquierda."""
        ruta_rel = self.v_ruta_logo.get().strip()
        if not ruta_rel:
            self.lbl_logo_thumb.config(image="", text="Sin logo\ncargado")
            self.lbl_logo_path.config(text="Ruta: Ningún archivo seleccionado")
            return

        ruta_abs = _resolver_ruta_logo(ruta_rel)
        if ruta_abs and PIL_OK:
            try:
                img = Image.open(ruta_abs)
                img.thumbnail((110, 60))
                self.logo_image_preview = ImageTk.PhotoImage(img)
                self.lbl_logo_thumb.config(image=self.logo_image_preview, text="")
                self.lbl_logo_path.config(text=f"Ruta: {ruta_rel}")
                return
            except Exception:
                pass

        self.lbl_logo_thumb.config(image="", text=f"Logo:\n{Path(ruta_rel).name}")
        self.lbl_logo_path.config(text=f"Ruta: {ruta_rel}")

    def obtener_datos_formulario(self):
        """Recolecta los datos de los controles en un diccionario."""
        return {
            "nombre_comercial": self.v_nombre.get().strip() or SOFTWARE_NAME,
            "razon_social": self.v_razon.get().strip(),
            "ruc": self.v_ruc.get().strip(),
            "direccion": self.v_direccion.get().strip(),
            "telefono": self.v_telefono.get().strip(),
            "whatsapp": self.v_whatsapp.get().strip(),
            "ruta_logo": self.v_ruta_logo.get().strip(),
            "ancho_papel": self.v_ancho_papel.get().strip() or "80mm",
            "impresora_nombre": self.v_impresora.get().strip(),
            "mensaje_pie": self.v_mensaje_pie.get().strip(),
            "condiciones_garantia": self.txt_garantia.get("1.0", "end").strip(),
            "mostrar_receta": 1 if self.v_mostrar_receta.get() else 0,
            "cortar_papel": 1 if self.v_cortar_papel.get() else 0,
        }

    def actualizar_simulador(self):
        """Genera el texto térmico formateado y actualiza el simulador monoespaciado."""
        if self._updating_sim:
            return
        self._updating_sim = True
        try:
            cfg = self.obtener_datos_formulario()

            # Boleta de demostración realista
            boleta_demo = {
                "numero_correlativo": "B001-000452",
                "fecha_emision": "2026-10-26 11:30:00",
                "nombre_completo": "Carlos Mendoza Ruiz",
                "documento_id": "45892147",
                "telefono": "987654321",
                "producto_servicio": "Montura Acetato + Lunas Resina AR",
                "total_pagar": 280.00,
                "metodo_pago": "Yape",
            }

            receta_demo = {
                "od_esfera": -1.75,
                "od_cilindro": -0.50,
                "od_eje": 90,
                "od_adicion": 1.25,
                "oi_esfera": -1.50,
                "oi_cilindro": -0.25,
                "oi_eje": 85,
                "oi_adicion": 1.25,
                "dnp": "64 mm",
            }

            ancho_mm = 58 if "58" in cfg.get("ancho_papel", "80mm") else 80
            texto = obtener_texto_ticket(boleta_demo, receta_demo, ancho_mm=ancho_mm, config=cfg)

            self.txt_simulador.config(state="normal")
            self.txt_simulador.delete("1.0", "end")
            self.txt_simulador.insert("1.0", texto)
            self.txt_simulador.config(state="disabled")
        finally:
            self._updating_sim = False

    def guardar_datos(self):
        """Valida y guarda los datos de configuración en SQLite."""
        datos = self.obtener_datos_formulario()

        if not datos["nombre_comercial"]:
            ModalDialog(self, "Nombre requerido", "Ingresa el nombre comercial del negocio.", "warn")
            return

        try:
            guardar_configuracion(datos, self.conn)
            self.lbl_status.config(text="✅ ¡Configuración guardada correctamente en el sistema!", fg=EMERALD_DARK)
            ModalDialog(self, "Configuración guardada",
                        "Los datos del negocio, diseño de boleta y parámetros de ticketera "
                        "se guardaron con éxito en la base de datos.", "success")
        except Exception as exc:
            ModalDialog(self, "Error al guardar", f"No se pudo guardar la configuración:\n{exc}", "error")

    def imprimir_prueba(self):
        """Dispara una impresión térmica de prueba usando los parámetros configurados."""
        datos = self.obtener_datos_formulario()
        ancho_mm = 58 if "58" in datos.get("ancho_papel", "80mm") else 80
        try:
            imprimir_ticket_prueba(config=datos, ancho_mm=ancho_mm)
            self.lbl_status.config(text=f"🖨️ Ticket de prueba ({ancho_mm}mm) enviado a impresión.", fg=OCEAN)
        except Exception as exc:
            ModalDialog(self, "Error de impresión", f"No se pudo generar el ticket de prueba:\n{exc}", "error")
