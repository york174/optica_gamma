# -*- coding: utf-8 -*-
"""
login_view.py – Formulario minimalista de inicio de sesión.
"""

import tkinter as tk
from datetime import datetime

from optiflow_pos.config import (
    BG, CARD, DANGER, EMERALD, EMERALD_DARK, FONT, MUTED, OCEAN, SLATE,
    SLATE_DARK, SLATE_LIGHT, TEXT, BORDER, SOFTWARE_NAME, LOGO_PATH,
    f, AMBER,
)
from optiflow_pos.models.usuario_model import autenticar

try:
    from PIL import Image, ImageTk
    PIL_OK = True
except Exception:
    PIL_OK = False


# ───────────────────────────── WIDGETS COMPARTIDOS ─────────────────────────────
# Estos widgets se usan en múltiples vistas; se definen aquí para evitar
# dependencias circulares y se re-exportan para el resto de views.

class RoundedButton(tk.Canvas):
    """Botón redondeado dibujado sobre Canvas."""

    def __init__(self, parent, text, command, width=220, height=46, radius=22,
                 bg=EMERALD, hover=EMERALD_DARK, fg="white", font=None, parent_bg=None):
        super().__init__(parent, width=width, height=height, bd=0, highlightthickness=0,
                         bg=parent_bg or parent.cget("bg"), cursor="hand2")
        self._bg, self._hover, self._cmd = bg, hover, command
        r = min(radius, height // 2)
        x1, y1, x2, y2 = 1, 1, width - 1, height - 1
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
               x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        self._shape = self.create_polygon(pts, smooth=True, fill=bg, outline=bg)
        self._text = self.create_text(width // 2, height // 2, text=text, fill=fg, font=font or f(11, "bold"))
        self.bind("<Enter>", lambda e: self._paint(self._hover))
        self.bind("<Leave>", lambda e: self._paint(self._bg))
        self.bind("<ButtonRelease-1>", self._click)

    def _paint(self, color):
        self.itemconfig(self._shape, fill=color, outline=color)

    def _click(self, event):
        if 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height() and self._cmd:
            self._cmd()

    def set_text(self, text):
        self.itemconfig(self._text, text=text)


class ModalDialog(tk.Toplevel):
    """Diálogo modal con ícono de estado y botón Aceptar."""
    COLORS = {"success": (EMERALD, "✔"), "error": (DANGER, "✖"), "info": (OCEAN, "ℹ"), "warn": (AMBER, "!")}

    def __init__(self, parent, title, message, kind="info"):
        super().__init__(parent)
        self.title(f"{title} · {SOFTWARE_NAME}")
        self.configure(bg=CARD)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        color, icon = self.COLORS.get(kind, self.COLORS["info"])
        tk.Label(self, text=icon, bg=color, fg="white", font=f(22, "bold"), width=3, height=1
                 ).pack(side="left", fill="y")
        body = tk.Frame(self, bg=CARD, padx=28, pady=22)
        body.pack(side="left", fill="both", expand=True)
        tk.Label(body, text=title, bg=CARD, fg=TEXT, font=f(14, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text=message, bg=CARD, fg=MUTED, font=f(11), anchor="w", justify="left",
                 wraplength=380).pack(fill="x", pady=(8, 18))
        RoundedButton(body, "Aceptar", self.destroy, width=130, height=40, radius=20,
                      bg=color, hover=color, parent_bg=CARD).pack(anchor="e")
        self.bind("<Return>", lambda e: self.destroy())
        self.bind("<Escape>", lambda e: self.destroy())
        center_window(self)
        self.grab_set()
        self.focus_force()
        self.wait_window()


def center_window(win, w=None, h=None):
    """Centra una ventana en la pantalla."""
    win.update_idletasks()
    w = w or win.winfo_reqwidth()
    h = h or win.winfo_reqheight()
    x = (win.winfo_screenwidth() - w) // 2
    y = max((win.winfo_screenheight() - h) // 2 - 20, 0)
    win.geometry(f"{w}x{h}+{x}+{y}")


def brand_widget(parent, bg, fg, max_w=170, max_h=60, font_size=18):
    """Logo desde archivo o configuración (Pillow) con fallback en texto en negrita."""
    text_to_show = SOFTWARE_NAME
    logo_path_to_use = LOGO_PATH
    try:
        from optiflow_pos.models.configuracion_model import obtener_configuracion
        from optiflow_pos.utils.ticket_helper import _resolver_ruta_logo
        cfg = obtener_configuracion()
        if cfg.get("nombre_comercial"):
            text_to_show = cfg["nombre_comercial"]
        cfg_logo = _resolver_ruta_logo(cfg.get("ruta_logo", ""))
        if cfg_logo:
            logo_path_to_use = cfg_logo
    except Exception:
        pass

    try:
        if not PIL_OK:
            raise RuntimeError("Pillow no disponible")
        img = Image.open(logo_path_to_use)
        img.thumbnail((max_w, max_h))
        photo = ImageTk.PhotoImage(img)
        lbl = tk.Label(parent, image=photo, bg=bg)
        lbl.image = photo  # evita que el GC elimine la imagen
        return lbl
    except Exception:
        return tk.Label(parent, text=text_to_show, bg=bg, fg=fg, font=f(font_size, "bold"))


def labeled_entry(parent, label, width=18, var=None, bg=CARD):
    """Campo de entrada con etiqueta superior."""
    from tkinter import ttk
    box = tk.Frame(parent, bg=bg)
    tk.Label(box, text=label, bg=bg, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
    ent = ttk.Entry(box, style="Big.TEntry", width=width, textvariable=var)
    ent.pack(fill="x", pady=(3, 0))
    return box, ent


def make_tree(parent, columns, height=8):
    """Treeview con scrollbar. columns = [(id, titulo, ancho, anchor)]."""
    from tkinter import ttk
    wrap = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
    tree = ttk.Treeview(wrap, columns=[c[0] for c in columns], show="headings",
                        height=height, selectmode="browse")
    for cid, title, width, anchor in columns:
        tree.heading(cid, text=title)
        tree.column(cid, width=width, anchor=anchor, stretch=True)
    sb = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    tree.tag_configure("odd", background="#f8fafc")
    return wrap, tree


def configure_styles(root):
    """Configura los estilos globales de TTK."""
    from tkinter import ttk
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", font=f(11), background=BG)
    s.configure("Big.TEntry", padding=9, fieldbackground="white", foreground=TEXT,
                bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, font=f(12))
    s.map("Big.TEntry", bordercolor=[("focus", OCEAN)], lightcolor=[("focus", OCEAN)],
          darkcolor=[("focus", OCEAN)])
    s.configure("Big.TCombobox", padding=9, fieldbackground="white", foreground=TEXT,
                bordercolor=BORDER, arrowsize=16, font=f(12))
    s.configure("Treeview", background="white", fieldbackground="white", foreground=TEXT,
                rowheight=34, borderwidth=0, font=f(10))
    s.configure("Treeview.Heading", background=SLATE, foreground="white", font=f(10, "bold"),
                padding=8, borderwidth=0, relief="flat")
    s.map("Treeview.Heading", background=[("active", SLATE_LIGHT)])
    s.map("Treeview", background=[("selected", "#dbeafe")], foreground=[("selected", TEXT)])
    s.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
    s.configure("TNotebook.Tab", padding=(20, 10), font=f(11, "bold"), background="#e2e8f0",
                foreground=MUTED, borderwidth=0)
    s.map("TNotebook.Tab", background=[("selected", CARD)], foreground=[("selected", SLATE)])
    s.configure("Vertical.TScrollbar", background="#cbd5e1", troughcolor=BG, borderwidth=0,
                arrowcolor=MUTED)


# ───────────────────────────── LOGIN VIEW ─────────────────────────────

# Colores premium adicionales para el login
_GRADIENT_TOP = "#0f172a"      # Slate 900
_GRADIENT_MID = "#1e3a5f"      # Blue oscuro intermedio
_ACCENT_GLOW = "#38bdf8"       # Sky 400 para acentos luminosos
_FIELD_BG = "#f8fafc"          # Slate 50 para campos
_FIELD_BORDER = "#cbd5e1"      # Slate 300
_FIELD_FOCUS = "#0ea5e9"       # Ocean

# Información del desarrollador
_AUTHOR_NAME = "Critiaan"
_AUTHOR_PHONE = "951 141 402"


class LoginFrame(tk.Frame):
    """Formulario de inicio de sesión con diseño premium de panel dividido."""

    def __init__(self, app):
        super().__init__(app, bg=_GRADIENT_TOP)
        self.app = app

        # ── Contenedor central elevado (simula card con sombra)
        shadow = tk.Frame(self, bg="#0b1120")
        shadow.place(relx=0.5, rely=0.5, anchor="center", width=864, height=534)

        main_card = tk.Frame(self, bg=CARD)
        main_card.place(relx=0.5, rely=0.5, anchor="center", width=860, height=530)

        # ═══════════════════ PANEL IZQUIERDO (Marca) ═══════════════════
        left = tk.Frame(main_card, bg=SLATE_DARK, width=320)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)

        # Barra superior de acento
        tk.Frame(left, bg=EMERALD, height=4).pack(fill="x")

        # Espaciador superior
        tk.Frame(left, bg=SLATE_DARK, height=60).pack()

        # Ícono decorativo (lente óptico)
        icon_frame = tk.Frame(left, bg=SLATE_DARK)
        icon_frame.pack(pady=(0, 16))
        lens_canvas = tk.Canvas(icon_frame, width=80, height=80, bg=SLATE_DARK,
                                highlightthickness=0)
        lens_canvas.pack()
        # Dibujar ícono de lente estilizado
        lens_canvas.create_oval(10, 10, 70, 70, outline=_ACCENT_GLOW, width=3)
        lens_canvas.create_oval(22, 22, 58, 58, outline=EMERALD, width=2)
        lens_canvas.create_line(40, 5, 40, 18, fill=_ACCENT_GLOW, width=2)
        lens_canvas.create_line(40, 62, 40, 75, fill=_ACCENT_GLOW, width=2)
        lens_canvas.create_line(5, 40, 18, 40, fill=_ACCENT_GLOW, width=2)
        lens_canvas.create_line(62, 40, 75, 40, fill=_ACCENT_GLOW, width=2)

        # Logo / Nombre del software
        brand_widget(left, SLATE_DARK, "white", 220, 50, 22).pack(pady=(0, 8))

        # Línea decorativa
        sep_frame = tk.Frame(left, bg=SLATE_DARK)
        sep_frame.pack(pady=(0, 14))
        sep_canvas = tk.Canvas(sep_frame, width=180, height=3, bg=SLATE_DARK,
                               highlightthickness=0)
        sep_canvas.pack()
        sep_canvas.create_line(0, 1, 60, 1, fill=EMERALD, width=2)
        sep_canvas.create_line(65, 1, 115, 1, fill=_ACCENT_GLOW, width=2)
        sep_canvas.create_line(120, 1, 180, 1, fill=EMERALD, width=2)

        # Subtítulo
        tk.Label(left, text="Sistema de Gestión\npara Ópticas", bg=SLATE_DARK,
                 fg="#94a3b8", font=f(12), justify="center").pack(pady=(0, 8))

        tk.Label(left, text="Punto de Venta · Historial Clínico\nRecetas · Boletas · WhatsApp",
                 bg=SLATE_DARK, fg="#64748b", font=f(9), justify="center").pack(pady=(0, 30))

        # Líneas decorativas inferiores
        for i, (color, w) in enumerate([(EMERALD, 140), (_ACCENT_GLOW, 100), ("#334155", 60)]):
            dec = tk.Canvas(left, width=w, height=2, bg=SLATE_DARK, highlightthickness=0)
            dec.pack(pady=2)
            dec.create_line(0, 1, w, 1, fill=color, width=1)

        # Versión
        tk.Frame(left, bg=SLATE_DARK).pack(fill="both", expand=True)
        tk.Label(left, text="v1.0  ·  MVP", bg=SLATE_DARK, fg="#475569",
                 font=f(8)).pack(pady=(0, 18))

        # ═══════════════════ PANEL DERECHO (Formulario) ═══════════════════
        right = tk.Frame(main_card, bg=CARD)
        right.pack(side="left", fill="both", expand=True)

        # Barra de acento superior derecha
        accent_bar = tk.Canvas(right, height=4, bg=CARD, highlightthickness=0)
        accent_bar.pack(fill="x")
        accent_bar.bind("<Configure>", lambda e: self._draw_gradient_bar(accent_bar))

        form = tk.Frame(right, bg=CARD, padx=52, pady=0)
        form.pack(fill="both", expand=True)

        # Espaciador
        tk.Frame(form, bg=CARD, height=40).pack()

        # Título de bienvenida
        tk.Label(form, text="Bienvenido", bg=CARD, fg=TEXT,
                 font=f(24, "bold"), anchor="w").pack(fill="x")
        tk.Label(form, text="Inicia sesión para acceder al sistema",
                 bg=CARD, fg=MUTED, font=f(11), anchor="w").pack(fill="x", pady=(4, 32))

        # ── Campo USUARIO con ícono
        self.var_user, self.var_pass = tk.StringVar(), tk.StringVar()

        tk.Label(form, text="👤  USUARIO", bg=CARD, fg=SLATE_LIGHT,
                 font=f(9, "bold"), anchor="w").pack(fill="x")
        user_wrap = tk.Frame(form, bg=_FIELD_BORDER, padx=1, pady=1)
        user_wrap.pack(fill="x", pady=(5, 0))
        user_inner = tk.Frame(user_wrap, bg=_FIELD_BG)
        user_inner.pack(fill="x")
        tk.Label(user_inner, text=" 🔑 ", bg=_FIELD_BG, fg=MUTED,
                 font=f(13)).pack(side="left", padx=(6, 0))
        self.ent_user = tk.Entry(user_inner, textvariable=self.var_user, font=f(12),
                                 bg=_FIELD_BG, fg=TEXT, relief="flat", insertbackground=OCEAN,
                                 highlightthickness=0, bd=0)
        self.ent_user.pack(side="left", fill="x", expand=True, ipady=11, padx=(4, 12))

        tk.Frame(form, bg=CARD, height=16).pack()

        # ── Campo CONTRASEÑA con ícono
        tk.Label(form, text="🔒  CONTRASEÑA", bg=CARD, fg=SLATE_LIGHT,
                 font=f(9, "bold"), anchor="w").pack(fill="x")
        pass_wrap = tk.Frame(form, bg=_FIELD_BORDER, padx=1, pady=1)
        pass_wrap.pack(fill="x", pady=(5, 0))
        pass_inner = tk.Frame(pass_wrap, bg=_FIELD_BG)
        pass_inner.pack(fill="x")
        tk.Label(pass_inner, text=" •••", bg=_FIELD_BG, fg=MUTED,
                 font=f(13)).pack(side="left", padx=(6, 0))
        self.ent_pass = tk.Entry(pass_inner, textvariable=self.var_pass, font=f(12),
                                 bg=_FIELD_BG, fg=TEXT, relief="flat", show="•",
                                 insertbackground=OCEAN, highlightthickness=0, bd=0)
        self.ent_pass.pack(side="left", fill="x", expand=True, ipady=11, padx=(4, 12))

        # ── Mensaje de error
        self.lbl_err = tk.Label(form, text="", bg=CARD, fg=DANGER, font=f(10), anchor="w")
        self.lbl_err.pack(fill="x", pady=(10, 6))

        # ── Botón Ingresar (con gradiente visual)
        RoundedButton(form, "Ingresar  →", self.login, width=460, height=52, radius=26,
                      bg=EMERALD, hover=EMERALD_DARK, font=f(13, "bold"), parent_bg=CARD).pack(fill="x")

        # ── Separador con texto
        sep_row = tk.Frame(form, bg=CARD)
        sep_row.pack(fill="x", pady=(24, 0))
        tk.Frame(sep_row, bg=BORDER, height=1).pack(fill="x")

        # ── Derechos de autor – Critiaan
        footer = tk.Frame(form, bg=CARD)
        footer.pack(fill="x", pady=(16, 0))
        tk.Label(footer, text=f"© {datetime.now().year} {SOFTWARE_NAME}",
                 bg=CARD, fg="#94a3b8", font=f(9), anchor="w").pack(side="left")

        author_right = tk.Frame(footer, bg=CARD)
        author_right.pack(side="right")
        tk.Label(author_right, text=f"Dev: {_AUTHOR_NAME}",
                 bg=CARD, fg=SLATE_LIGHT, font=f(9, "bold"), anchor="e").pack(side="left")
        tk.Label(author_right, text=f"  📱 {_AUTHOR_PHONE}",
                 bg=CARD, fg=MUTED, font=f(9), anchor="e").pack(side="left")

        # ── Focus y bind
        self.ent_user.focus_set()
        self.app.bind("<Return>", lambda e: self.login())

        # ── Efecto focus en campos: cambiar borde al enfocar
        for wrap, entry in [(user_wrap, self.ent_user), (pass_wrap, self.ent_pass)]:
            entry.bind("<FocusIn>", lambda e, w=wrap: w.config(bg=OCEAN))
            entry.bind("<FocusOut>", lambda e, w=wrap: w.config(bg=_FIELD_BORDER))

    @staticmethod
    def _draw_gradient_bar(canvas):
        """Dibuja una barra de gradiente de izquierda a derecha."""
        canvas.delete("gradient")
        w = canvas.winfo_width()
        if w < 2:
            return
        colors = [
            (16, 185, 129),   # Emerald
            (14, 165, 233),   # Ocean
            (56, 189, 248),   # Sky
            (14, 165, 233),   # Ocean
            (16, 185, 129),   # Emerald
        ]
        segments = len(colors) - 1
        for x in range(w):
            progress = x / max(w - 1, 1) * segments
            idx = min(int(progress), segments - 1)
            t = progress - idx
            r1, g1, b1 = colors[idx]
            r2, g2, b2 = colors[idx + 1]
            r = int(r1 + (r2 - r1) * t)
            g = int(g1 + (g2 - g1) * t)
            b = int(b1 + (b2 - b1) * t)
            color = f"#{r:02x}{g:02x}{b:02x}"
            canvas.create_line(x, 0, x, 4, fill=color, tags="gradient")

    def login(self):
        """Valida credenciales y delega la transición al controlador (App)."""
        user = autenticar(self.app.conn, self.var_user.get(), self.var_pass.get())
        if not user:
            self.lbl_err.config(text="⚠  Usuario o contraseña incorrectos.")
            self.var_pass.set("")
            return
        self.app.unbind("<Return>")
        self.app.show_main(user)
