# -*- coding: utf-8 -*-
"""
dashboard_view.py – Panel del administrador (versión mejorada).
Dashboard moderno con selector de fechas, gráfico de ventas por día,
tarjetas KPI y tabla de ventas filtrada por rango.
"""

import tkinter as tk
from tkinter import ttk
from datetime import datetime, timedelta

from optiflow_pos.config import (
    BG, CARD, BORDER, TEXT, MUTED, EMERALD, EMERALD_DARK, OCEAN, AMBER,
    SLATE, SLATE_LIGHT, SLATE_DARK, SOFTWARE_NAME, DANGER,
    f, money,
)
from optiflow_pos.models.venta_model import (
    estadisticas_rango, boletas_rango, ventas_por_dia,
)
from optiflow_pos.utils.backup_helper import crear_backup
from optiflow_pos.config import BACKUP_DIR
from optiflow_pos.views.login_view import (
    RoundedButton, ModalDialog, brand_widget, make_tree,
)


# ───────────────────────────── PALETA EXTENDIDA ─────────────────────────────

_CARD_SHADOW = "#e2e8f0"
_ACCENT_BLUE = "#3b82f6"
_ACCENT_BLUE_DARK = "#2563eb"
_CHART_BAR = "#3b82f6"
_CHART_BAR_HOVER = "#2563eb"
_CHART_GRID = "#e5e7eb"
_CHART_BG = "#fafbfc"
_SEPARATOR = "#e2e8f0"
_QUICK_BTN_BG = "#f1f5f9"
_QUICK_BTN_ACTIVE = "#dbeafe"


# ───────────────────────────── KPI CARD (mejorada) ─────────────────────────────

class StatCard(tk.Frame):
    """Tarjeta KPI moderna con ícono, acento y subtítulo."""

    def __init__(self, parent, title, icon, accent, subtitle=""):
        super().__init__(parent, bg=CARD, highlightbackground=_CARD_SHADOW,
                         highlightthickness=1, padx=0, pady=0)
        # Barra de acento superior
        tk.Frame(self, bg=accent, height=4).pack(fill="x")

        body = tk.Frame(self, bg=CARD, padx=22, pady=18)
        body.pack(fill="both", expand=True)

        # Fila superior: ícono + título
        top = tk.Frame(body, bg=CARD)
        top.pack(fill="x")
        tk.Label(top, text=icon, bg=CARD, fg=accent, font=f(18)).pack(side="left")
        tk.Label(top, text=title.upper(), bg=CARD, fg=MUTED,
                 font=f(9, "bold"), anchor="w").pack(side="left", padx=(10, 0))

        # Valor principal
        self.value = tk.Label(body, text="—", bg=CARD, fg=TEXT, font=f(26, "bold"), anchor="w")
        self.value.pack(fill="x", pady=(10, 2))

        # Subtítulo
        self.subtitle = tk.Label(body, text=subtitle, bg=CARD, fg=MUTED,
                                  font=f(9), anchor="w")
        self.subtitle.pack(fill="x")

    def set(self, text, sub=""):
        self.value.config(text=text)
        if sub:
            self.subtitle.config(text=sub)


# ───────────────────────────── SELECTOR DE FECHAS ─────────────────────────────

class DateRangeSelector(tk.Frame):
    """Panel de selección de rango de fechas con accesos rápidos."""

    QUICK_OPTIONS = [
        ("Hoy", 0),
        ("Ayer", 1),
        ("Últimos 7 días", 7),
        ("Este mes", -1),  # -1 = lógica especial
    ]

    def __init__(self, parent, on_apply):
        super().__init__(parent, bg=CARD, highlightbackground=_CARD_SHADOW,
                         highlightthickness=1, padx=24, pady=16)
        self.on_apply = on_apply
        self._active_quick = None

        # ── Fila principal
        top = tk.Frame(self, bg=CARD)
        top.pack(fill="x")

        # Título
        tk.Label(top, text="📅  Filtrar por fecha", bg=CARD, fg=TEXT,
                 font=f(13, "bold"), anchor="w").pack(side="left")

        # Botones rápidos
        self.quick_frame = tk.Frame(top, bg=CARD)
        self.quick_frame.pack(side="left", padx=(24, 0))
        self._quick_btns = {}
        for label, offset in self.QUICK_OPTIONS:
            btn = tk.Label(self.quick_frame, text=label, bg=_QUICK_BTN_BG, fg=SLATE,
                           font=f(10, "bold"), padx=14, pady=6, cursor="hand2")
            btn.pack(side="left", padx=(0, 6))
            btn.bind("<Enter>", lambda e, b=btn: b.config(bg=_QUICK_BTN_ACTIVE))
            btn.bind("<Leave>", lambda e, b=btn: self._on_leave(b))
            btn.bind("<ButtonRelease-1>", lambda e, o=offset, l=label: self._quick_select(o, l))
            self._quick_btns[label] = btn

        # ── Fila de rango personalizado
        custom = tk.Frame(self, bg=CARD)
        custom.pack(fill="x", pady=(12, 0))

        tk.Label(custom, text="Desde:", bg=CARD, fg=MUTED, font=f(10)).pack(side="left")
        self.v_from = tk.StringVar()
        self.ent_from = ttk.Entry(custom, style="Big.TEntry", width=12,
                                   textvariable=self.v_from)
        self.ent_from.pack(side="left", padx=(6, 16))

        tk.Label(custom, text="Hasta:", bg=CARD, fg=MUTED, font=f(10)).pack(side="left")
        self.v_to = tk.StringVar()
        self.ent_to = ttk.Entry(custom, style="Big.TEntry", width=12,
                                 textvariable=self.v_to)
        self.ent_to.pack(side="left", padx=(6, 20))

        # Botón Aplicar
        btn_apply = RoundedButton(custom, "Aplicar", self._apply, width=110, height=38,
                                   radius=19, bg=_ACCENT_BLUE, hover=_ACCENT_BLUE_DARK,
                                   parent_bg=CARD, font=f(10, "bold"))
        btn_apply.pack(side="left", padx=(0, 8))

        # Botón Restablecer
        btn_reset = RoundedButton(custom, "Restablecer", self._reset, width=130, height=38,
                                   radius=19, bg=SLATE_LIGHT, hover=SLATE,
                                   parent_bg=CARD, font=f(10, "bold"))
        btn_reset.pack(side="left")

        # Placeholder con formato
        tk.Label(custom, text="Formato: AAAA-MM-DD", bg=CARD, fg=MUTED,
                 font=f(8)).pack(side="left", padx=(16, 0))

        # Inicializar campos con Hoy (sin disparar callback; on_show lo hará)
        today = datetime.now().date()
        self.v_from.set(str(today))
        self.v_to.set(str(today))
        self._highlight_quick("Hoy")

    def _on_leave(self, btn):
        label = btn.cget("text")
        if label == self._active_quick:
            btn.config(bg=_QUICK_BTN_ACTIVE)
        else:
            btn.config(bg=_QUICK_BTN_BG)

    def _highlight_quick(self, label):
        self._active_quick = label
        for lbl, btn in self._quick_btns.items():
            if lbl == label:
                btn.config(bg=_QUICK_BTN_ACTIVE, fg=_ACCENT_BLUE)
            else:
                btn.config(bg=_QUICK_BTN_BG, fg=SLATE)

    def _quick_select(self, offset, label):
        today = datetime.now().date()
        if offset == 0:
            d_from = d_to = today
        elif offset == 1:
            d_from = d_to = today - timedelta(days=1)
        elif offset == -1:  # Este mes
            d_from = today.replace(day=1)
            d_to = today
        else:
            d_from = today - timedelta(days=offset - 1)
            d_to = today
        self.v_from.set(str(d_from))
        self.v_to.set(str(d_to))
        self._highlight_quick(label)
        self._apply()

    def _apply(self):
        fi = self.v_from.get().strip()
        ff = self.v_to.get().strip()
        try:
            datetime.strptime(fi, "%Y-%m-%d")
            datetime.strptime(ff, "%Y-%m-%d")
        except ValueError:
            ModalDialog(self, "Fecha inválida",
                        "Ingresa las fechas con formato AAAA-MM-DD\n"
                        "Ejemplo: 2025-10-22", "warn")
            return
        if fi > ff:
            ModalDialog(self, "Rango inválido",
                        "La fecha inicial no puede ser posterior a la fecha final.", "warn")
            return
        self.on_apply(fi, ff)

    def _reset(self):
        self._quick_select(0, "Hoy")

    def get_range_label(self):
        """Retorna una etiqueta legible del rango actual."""
        fi, ff = self.v_from.get(), self.v_to.get()
        if fi == ff:
            try:
                d = datetime.strptime(fi, "%Y-%m-%d")
                return d.strftime("%d/%m/%Y")
            except ValueError:
                return fi
        try:
            d1 = datetime.strptime(fi, "%Y-%m-%d").strftime("%d/%m/%Y")
            d2 = datetime.strptime(ff, "%Y-%m-%d").strftime("%d/%m/%Y")
            return f"{d1} — {d2}"
        except ValueError:
            return f"{fi} — {ff}"


# ───────────────────────────── GRÁFICO DE BARRAS ─────────────────────────────

class SalesChart(tk.Frame):
    """Gráfico de barras dibujado con Canvas puro (sin dependencias externas)."""

    def __init__(self, parent):
        super().__init__(parent, bg=CARD, highlightbackground=_CARD_SHADOW,
                         highlightthickness=1)
        # Header
        self.header = tk.Frame(self, bg=CARD, padx=22, pady=14)
        self.header.pack(fill="x")
        tk.Label(self.header, text="📊  Ventas por día", bg=CARD, fg=TEXT,
                 font=f(13, "bold"), anchor="w").pack(side="left")
        self.lbl_range = tk.Label(self.header, text="", bg=CARD, fg=MUTED,
                                   font=f(10), anchor="e")
        self.lbl_range.pack(side="right")

        # Canvas
        self.canvas = tk.Canvas(self, bg=_CHART_BG, highlightthickness=0, height=220)
        self.canvas.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self.canvas.bind("<Configure>", lambda e: self._draw())

        self._data = []
        self._empty_msg = ""

    def set_data(self, data, range_label=""):
        """data = lista de (fecha_str, total)."""
        self._data = data
        self.lbl_range.config(text=range_label)
        if not data:
            self._empty_msg = "Sin ventas en este periodo"
        else:
            self._empty_msg = ""
        self._draw()

    def _draw(self):
        c = self.canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 10 or h < 10:
            return

        margin_left = 80
        margin_right = 20
        margin_top = 20
        margin_bottom = 50
        chart_w = w - margin_left - margin_right
        chart_h = h - margin_top - margin_bottom

        if not self._data or chart_w < 20 or chart_h < 20:
            c.create_text(w // 2, h // 2, text=self._empty_msg or "Sin datos",
                          font=f(12), fill=MUTED)
            return

        max_val = max(row[1] for row in self._data)
        if max_val == 0:
            max_val = 1

        n = len(self._data)
        bar_total_w = chart_w / n
        bar_w = max(min(bar_total_w * 0.6, 60), 8)
        gap = (bar_total_w - bar_w) / 2

        # Líneas de grilla horizontales (5 niveles)
        for i in range(6):
            y = margin_top + chart_h - (chart_h * i / 5)
            val = max_val * i / 5
            c.create_line(margin_left, y, w - margin_right, y,
                          fill=_CHART_GRID, dash=(2, 4))
            c.create_text(margin_left - 8, y, text=f"S/ {val:,.0f}",
                          font=f(8), fill=MUTED, anchor="e")

        # Línea base
        base_y = margin_top + chart_h
        c.create_line(margin_left, base_y, w - margin_right, base_y,
                      fill=_SEPARATOR, width=1)

        # Barras
        for i, (fecha, total) in enumerate(self._data):
            x = margin_left + i * bar_total_w + gap
            bar_h = (total / max_val) * chart_h if max_val > 0 else 0
            y_top = base_y - bar_h

            # Barra con gradiente simulado (dos rectángulos superpuestos)
            c.create_rectangle(x, y_top, x + bar_w, base_y,
                               fill=_CHART_BAR, outline="", width=0)
            # Reflejo más claro en la parte superior
            highlight_h = min(bar_h * 0.3, 30)
            if highlight_h > 2:
                c.create_rectangle(x, y_top, x + bar_w, y_top + highlight_h,
                                   fill="#60a5fa", outline="", width=0)

            # Valor sobre la barra
            if bar_h > 30:
                c.create_text(x + bar_w / 2, y_top - 8,
                              text=f"S/ {total:,.0f}", font=f(7, "bold"),
                              fill=_ACCENT_BLUE)

            # Etiqueta del eje X (fecha abreviada)
            try:
                d = datetime.strptime(fecha, "%Y-%m-%d")
                label = d.strftime("%d/%m")
            except ValueError:
                label = fecha
            # Rotar texto si hay muchas barras
            if n > 15:
                c.create_text(x + bar_w / 2, base_y + 10, text=label,
                              font=f(7), fill=MUTED, angle=45, anchor="n")
            else:
                c.create_text(x + bar_w / 2, base_y + 14, text=label,
                              font=f(8), fill=MUTED, anchor="n")


# ───────────────────────────── DASHBOARD PAGE ─────────────────────────────

class DashboardPage(tk.Frame):
    """Panel de control del administrador con métricas, gráfico y tabla."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=BG)
        self.app = app
        self._fecha_ini = None
        self._fecha_fin = None

        # ── Scrollable container (para pantallas más pequeñas)
        canvas_scroll = tk.Canvas(self, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=canvas_scroll.yview)
        self.inner = tk.Frame(canvas_scroll, bg=BG, padx=36, pady=28)
        self.inner.bind("<Configure>",
                        lambda e: canvas_scroll.configure(scrollregion=canvas_scroll.bbox("all")))
        canvas_scroll.create_window((0, 0), window=self.inner, anchor="nw")
        canvas_scroll.configure(yscrollcommand=scrollbar.set)
        canvas_scroll.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Mousewheel scroll
        def _on_mousewheel(event):
            canvas_scroll.yview_scroll(int(-1 * (event.delta / 120)), "units")
        canvas_scroll.bind_all("<MouseWheel>", _on_mousewheel)
        # Resize inner frame width to canvas width
        def _on_canvas_configure(event):
            canvas_scroll.itemconfig(canvas_scroll.find_withtag("all")[0], width=event.width)
        canvas_scroll.bind("<Configure>", _on_canvas_configure)

        # ── Encabezado
        header = tk.Frame(self.inner, bg=BG)
        header.pack(fill="x", pady=(0, 6))
        tk.Label(header, text="Panel de Control", bg=BG, fg=TEXT,
                 font=f(22, "bold"), anchor="w").pack(side="left")
        self.lbl_date = tk.Label(header, text="", bg=BG, fg=MUTED,
                                  font=f(11), anchor="e")
        self.lbl_date.pack(side="right")

        # ── Selector de fechas
        self.date_selector = DateRangeSelector(self.inner, self._on_date_apply)
        self.date_selector.pack(fill="x", pady=(8, 20))

        # ── Tarjetas KPI (4 columnas)
        cards_row = tk.Frame(self.inner, bg=BG)
        cards_row.pack(fill="x", pady=(0, 20))

        self.c_total = StatCard(cards_row, "Total Ventas", "💰", EMERALD, "Importe total del periodo")
        self.c_num = StatCard(cards_row, "Nº de Ventas", "🧾", _ACCENT_BLUE, "Ventas completadas")
        self.c_pac = StatCard(cards_row, "Pacientes", "👥", OCEAN, "Pacientes distintos atendidos")
        self.c_avg = StatCard(cards_row, "Ticket Promedio", "📈", AMBER, "Promedio por venta")

        for i, c in enumerate((self.c_total, self.c_num, self.c_pac, self.c_avg)):
            cards_row.columnconfigure(i, weight=1, uniform="kpi")
            padx_left = 0 if i == 0 else 8
            padx_right = 0 if i == 3 else 8
            c.grid(row=0, column=i, sticky="nsew", padx=(padx_left, padx_right))

        # ── Gráfico
        self.chart = SalesChart(self.inner)
        self.chart.pack(fill="x", pady=(0, 20))

        # ── Sección inferior: tabla + respaldos
        lower = tk.Frame(self.inner, bg=BG)
        lower.pack(fill="both", expand=True)
        lower.columnconfigure(0, weight=3)
        lower.columnconfigure(1, weight=2)
        lower.rowconfigure(0, weight=1)

        # ── Tabla de ventas
        left = tk.Frame(lower, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))

        table_header = tk.Frame(left, bg=BG)
        table_header.pack(fill="x", pady=(0, 8))
        tk.Label(table_header, text="🧾  Ventas del periodo", bg=BG, fg=TEXT,
                 font=f(13, "bold"), anchor="w").pack(side="left")
        self.lbl_table_count = tk.Label(table_header, text="", bg=BG, fg=MUTED,
                                         font=f(10), anchor="e")
        self.lbl_table_count.pack(side="right")

        wrap, self.tree = make_tree(left, [
            ("num", "Boleta", 110, "w"),
            ("fec", "Fecha / Hora", 140, "w"),
            ("pac", "Paciente", 200, "w"),
            ("met", "Método de Pago", 110, "w"),
            ("tot", "Total", 100, "e"),
        ], height=10)
        wrap.pack(fill="both", expand=True)

        # ── Panel de respaldos
        right = tk.Frame(lower, bg=CARD, highlightbackground=_CARD_SHADOW,
                         highlightthickness=1, padx=26, pady=24)
        right.grid(row=0, column=1, sticky="nsew", padx=(14, 0))

        tk.Label(right, text="🔒 Seguridad y respaldos", bg=CARD, fg=TEXT,
                 font=f(13, "bold"), anchor="w").pack(fill="x")
        tk.Label(right, text="Genera una copia íntegra de la base de datos en la carpeta "
                              f"«{BACKUP_DIR.name}». Hazlo al cierre de cada jornada.",
                 bg=CARD, fg=MUTED, font=f(10), wraplength=300, justify="left", anchor="w"
                 ).pack(fill="x", pady=(8, 18))
        RoundedButton(right, "💾 Crear Copia de Seguridad", self.do_backup,
                      width=300, height=50, radius=25,
                      bg=SLATE, hover=SLATE_LIGHT, parent_bg=CARD).pack(anchor="w")
        self.lbl_last = tk.Label(right, text="", bg=CARD, fg=MUTED, font=f(9),
                                  wraplength=300, justify="left", anchor="w")
        self.lbl_last.pack(fill="x", pady=(14, 0))

        # Información extra de respaldos
        tk.Frame(right, bg=_SEPARATOR, height=1).pack(fill="x", pady=(18, 14))
        tk.Label(right, text="ℹ️  Los respaldos se crean con sqlite3.backup() "
                              "que es seguro incluso con WAL activo.",
                 bg=CARD, fg=MUTED, font=f(9), wraplength=300, justify="left",
                 anchor="w").pack(fill="x")

    def on_show(self):
        """Llamado cada vez que se navega al dashboard."""
        self.lbl_date.config(text=datetime.now().strftime("%d/%m/%Y · %H:%M"))
        # Aplicar el rango que ya está seleccionado
        fi = self.date_selector.v_from.get()
        ff = self.date_selector.v_to.get()
        if fi and ff:
            self._on_date_apply(fi, ff)
        else:
            self.date_selector._quick_select(0, "Hoy")

    def _on_date_apply(self, fecha_ini, fecha_fin):
        """Callback del selector de fechas. Actualiza todo el dashboard."""
        self._fecha_ini = fecha_ini
        self._fecha_fin = fecha_fin
        conn = self.app.conn

        # ── KPIs
        total, num_ventas, pacientes = estadisticas_rango(conn, fecha_ini, fecha_fin)
        ticket_promedio = total / num_ventas if num_ventas > 0 else 0

        self.c_total.set(money(total), f"En {self.date_selector.get_range_label()}")
        self.c_num.set(str(num_ventas), "ventas completadas")
        self.c_pac.set(str(pacientes), "pacientes distintos")
        self.c_avg.set(money(ticket_promedio),
                       f"S/ {total:,.2f} ÷ {num_ventas}" if num_ventas > 0 else "Sin ventas")

        # ── Gráfico
        data_chart = ventas_por_dia(conn, fecha_ini, fecha_fin)
        chart_data = [(row["dia"], row["total"]) for row in data_chart]
        self.chart.set_data(chart_data, self.date_selector.get_range_label())

        # ── Tabla
        boletas = boletas_rango(conn, fecha_ini, fecha_fin, limit=50)
        self.tree.delete(*self.tree.get_children())
        for i, b in enumerate(boletas):
            self.tree.insert("", "end", tags=("odd",) if i % 2 else (), values=(
                b["numero_correlativo"],
                b["fecha_emision"][:16],
                b["nombre_completo"],
                b["metodo_pago"],
                money(b["total_pagar"]),
            ))
        self.lbl_table_count.config(
            text=f"{len(boletas)} venta{'s' if len(boletas) != 1 else ''} encontrada{'s' if len(boletas) != 1 else ''}"
        )

    def refresh(self):
        """Refresca el dashboard con el filtro de fechas actual."""
        if self._fecha_ini and self._fecha_fin:
            self._on_date_apply(self._fecha_ini, self._fecha_fin)

    def do_backup(self):
        """Ejecuta la copia de seguridad y muestra resultado."""
        try:
            dest = crear_backup(self.app.conn)
        except Exception as exc:
            ModalDialog(self, "Error en el respaldo",
                        f"No se pudo crear la copia:\n{exc}", "error")
            return
        self.lbl_last.config(text=f"✅ Último respaldo: {dest.name}")
        ModalDialog(self, "Copia de seguridad creada",
                    f"El respaldo se guardó correctamente como:\n{dest.name}\n\n"
                    f"Ubicación: {dest.parent}", "success")
