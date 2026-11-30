# -*- coding: utf-8 -*-
"""
OptiFlow POS - MVP de Punto de Venta + Historial Clínico para ópticas.
Python 3.9+  |  Dependencias: Pillow (opcional, solo para el logo)  ->  pip install pillow

Ejecutar:  python optiflow_pos.py
Usuarios de prueba:  admin / admin123   |   empleado / venta123
"""

import hashlib
import hmac
import os
import re
import sqlite3
import tkinter as tk
import urllib.parse
import webbrowser
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tkinter import ttk

try:
    from PIL import Image, ImageTk
    PIL_OK = True
except Exception:  # Pillow no instalado: se usa el fallback de texto
    PIL_OK = False

# ───────────────────────────── CONFIGURACIÓN GLOBAL ─────────────────────────────
SOFTWARE_NAME = "OptiFlow POS"
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "optiflow_data.db"
BACKUP_DIR = BASE_DIR / "backups_optiflow"
LOGO_PATH = BASE_DIR / "logo.png"
SERIE_BOLETA = "B001"
COUNTRY_CODE = "51"            # Perú: se antepone si el teléfono tiene 9 dígitos
LAB_PENDIENTES_DEMO = 5        # No hay tabla de laboratorio en el MVP: valor de demostración

# Paleta Slate / Ocean
SLATE = "#1e293b"
SLATE_DARK = "#0f172a"
SLATE_LIGHT = "#334155"
BG = "#f1f5f9"
CARD = "#ffffff"
BORDER = "#e2e8f0"
TEXT = "#0f172a"
MUTED = "#64748b"
EMERALD = "#10b981"
EMERALD_DARK = "#059669"
OCEAN = "#0ea5e9"
DANGER = "#ef4444"
AMBER = "#f59e0b"

FONT = "Segoe UI"


def f(size=11, weight="normal"):
    return (FONT, size, weight)


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def money(v):
    return f"S/ {float(v or 0):,.2f}"


def fmt_dioptria(v):
    return "" if v is None else f"{v:+.2f}"


def fmt_eje(v):
    return "" if v is None else f"{v}°"


def parse_float(txt, name, lo=None, hi=None):
    txt = (txt or "").strip().replace(",", ".")
    if not txt:
        return None
    try:
        val = float(txt)
    except ValueError:
        raise ValueError(f"«{name}» debe ser un número.")
    if (lo is not None and val < lo) or (hi is not None and val > hi):
        raise ValueError(f"«{name}» debe estar entre {lo} y {hi}.")
    return val


def parse_int(txt, name, lo=None, hi=None):
    val = parse_float(txt, name, lo, hi)
    return None if val is None else int(round(val))


def normalize_phone(raw):
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 9:
        digits = COUNTRY_CODE + digits
    return digits if len(digits) >= 10 else ""


def hash_password(password, salt=None):
    salt = salt or os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 120_000).hex()
    return f"{salt}${digest}"


def verify_password(password, stored):
    try:
        salt, _ = stored.split("$", 1)
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored)


# ───────────────────────────── CAPA DE DATOS ─────────────────────────────
class Database:
    def __init__(self, path):
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        # PRAGMAs síncronos justo después de conectar
        self.conn.execute("PRAGMA journal_mode = WAL;")
        self.conn.execute("PRAGMA synchronous = NORMAL;")
        self.conn.execute("PRAGMA cache_size = -10000;")
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self._create_schema()
        self._seed()

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass

    def _create_schema(self):
        with self.conn:
            self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario TEXT UNIQUE NOT NULL,
                clave TEXT NOT NULL,
                rol TEXT NOT NULL CHECK (rol IN ('admin','trabajador'))
            );
            CREATE TABLE IF NOT EXISTS pacientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre_completo TEXT NOT NULL,
                documento_id TEXT UNIQUE NOT NULL,
                telefono TEXT,
                edad INTEGER,
                ocupacion TEXT,
                fecha_registro DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS recetas_opticas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_paciente INTEGER NOT NULL REFERENCES pacientes(id) ON DELETE CASCADE,
                od_esfera REAL, od_cilindro REAL, od_eje INTEGER, od_adicion REAL,
                oi_esfera REAL, oi_cilindro REAL, oi_eje INTEGER, oi_adicion REAL,
                dnp TEXT, observaciones TEXT,
                od_dip TEXT, oi_dip TEXT, od_av TEXT, oi_av TEXT,
                vision TEXT, adicion REAL, detalle TEXT, diagnosticos TEXT,
                lentes TEXT, material TEXT, tratamientos TEXT,
                fecha DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS boletas_simples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_paciente INTEGER NOT NULL REFERENCES pacientes(id) ON DELETE CASCADE,
                numero_correlativo TEXT UNIQUE NOT NULL,
                total_pagar REAL NOT NULL,
                metodo_pago TEXT NOT NULL,
                fecha_emision DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_pac_nombre ON pacientes(nombre_completo);
            CREATE INDEX IF NOT EXISTS idx_rec_pac ON recetas_opticas(id_paciente, fecha);
            CREATE INDEX IF NOT EXISTS idx_bol_pac ON boletas_simples(id_paciente, fecha_emision);
            CREATE INDEX IF NOT EXISTS idx_bol_fecha ON boletas_simples(fecha_emision);
            """)
            migrations = (
                ("pacientes", {"edad": "INTEGER", "ocupacion": "TEXT"}),
                ("recetas_opticas", {
                    "od_dip": "TEXT", "oi_dip": "TEXT", "od_av": "TEXT", "oi_av": "TEXT",
                    "vision": "TEXT", "adicion": "REAL", "detalle": "TEXT",
                    "diagnosticos": "TEXT", "lentes": "TEXT", "material": "TEXT",
                    "tratamientos": "TEXT",
                }),
            )
            for table, columns in migrations:
                existing = {row["name"] for row in self.conn.execute(f"PRAGMA table_info({table})")}
                for name, data_type in columns.items():
                    if name not in existing:
                        self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {data_type}")

    def _seed(self):
        if self.conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0:
            with self.conn:
                self.conn.executemany(
                    "INSERT INTO usuarios (usuario, clave, rol) VALUES (?,?,?)",
                    [("admin", hash_password("admin123"), "admin"),
                     ("empleado", hash_password("venta123"), "trabajador")])
        if self.conn.execute("SELECT COUNT(*) FROM pacientes").fetchone()[0] == 0:
            with self.conn:
                cur = self.conn.execute(
                    "INSERT INTO pacientes (nombre_completo, documento_id, telefono, fecha_registro) "
                    "VALUES (?,?,?,?)",
                    ("María Fernanda Quispe Huamán", "45678912", "51999999999", now_str()))
                self.conn.execute(
                    "INSERT INTO recetas_opticas (id_paciente, od_esfera, od_cilindro, od_eje, od_adicion,"
                    " oi_esfera, oi_cilindro, oi_eje, oi_adicion, dnp, observaciones, fecha) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (cur.lastrowid, -1.25, -0.50, 90, None, -1.00, -0.25, 85, None,
                     "62/60", "Receta de prueba (semilla).", now_str()))

    # ── Usuarios
    def authenticate(self, usuario, clave):
        row = self.conn.execute("SELECT * FROM usuarios WHERE usuario = ?", (usuario.strip(),)).fetchone()
        if row and verify_password(clave, row["clave"]):
            return dict(row)
        return None

    # ── Pacientes
    def search_patients(self, term=""):
        term = (term or "").strip()
        if not term:
            q, p = "SELECT * FROM pacientes ORDER BY id DESC LIMIT 100", ()
        else:
            like = f"%{term}%"
            pid = int(term) if term.isdigit() else -1
            q = ("SELECT * FROM pacientes WHERE nombre_completo LIKE ? OR documento_id LIKE ? OR id = ? "
                 "ORDER BY nombre_completo LIMIT 100")
            p = (like, like, pid)
        return self.conn.execute(q, p).fetchall()

    def get_patient(self, pid):
        return self.conn.execute("SELECT * FROM pacientes WHERE id = ?", (pid,)).fetchone()

    def create_patient(self, nombre, documento, telefono, edad=None, ocupacion=""):
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO pacientes (nombre_completo, documento_id, telefono, edad, ocupacion, fecha_registro) "
                "VALUES (?,?,?,?,?,?)",
                (nombre.strip(), documento.strip(), telefono.strip(), edad, ocupacion.strip(), now_str()))
        return cur.lastrowid

    # ── Recetas
    def add_receta(self, pid, data):
        with self.conn:
            self.conn.execute(
                "INSERT INTO recetas_opticas (id_paciente, od_esfera, od_cilindro, od_eje, od_adicion,"
                " oi_esfera, oi_cilindro, oi_eje, oi_adicion, dnp, observaciones,"
                " od_dip, oi_dip, od_av, oi_av, vision, adicion, detalle, diagnosticos,"
                " lentes, material, tratamientos, fecha) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pid, data["od_esfera"], data["od_cilindro"], data["od_eje"], data["od_adicion"],
                 data["oi_esfera"], data["oi_cilindro"], data["oi_eje"], data["oi_adicion"],
                 data["dnp"], data["observaciones"],
                 data["od_dip"], data["oi_dip"], data["od_av"], data["oi_av"],
                 data["vision"], data["adicion"], data["detalle"], data["diagnosticos"],
                 data["lentes"], data["material"], data["tratamientos"], now_str()))

    def list_recetas(self, pid):
        return self.conn.execute(
            "SELECT * FROM recetas_opticas WHERE id_paciente = ? ORDER BY fecha DESC, id DESC", (pid,)).fetchall()

    # ── Boletas
    def _next_correlativo(self):
        row = self.conn.execute(
            "SELECT numero_correlativo FROM boletas_simples WHERE numero_correlativo LIKE ? "
            "ORDER BY id DESC LIMIT 1", (f"{SERIE_BOLETA}-%",)).fetchone()
        n = int(row[0].split("-")[1]) + 1 if row else 1
        return f"{SERIE_BOLETA}-{n:06d}"

    def add_boleta(self, pid, total, metodo):
        with self.conn:  # transacción única: correlativo + inserción
            correlativo = self._next_correlativo()
            cur = self.conn.execute(
                "INSERT INTO boletas_simples (id_paciente, numero_correlativo, total_pagar, metodo_pago, "
                "fecha_emision) VALUES (?,?,?,?,?)", (pid, correlativo, total, metodo, now_str()))
        return cur.lastrowid

    def get_boleta(self, bid):
        return self.conn.execute(
            "SELECT b.*, p.nombre_completo, p.telefono FROM boletas_simples b "
            "JOIN pacientes p ON p.id = b.id_paciente WHERE b.id = ?", (bid,)).fetchone()

    def list_boletas(self, pid):
        return self.conn.execute(
            "SELECT * FROM boletas_simples WHERE id_paciente = ? ORDER BY id DESC", (pid,)).fetchall()

    def recent_boletas(self, limit=10):
        return self.conn.execute(
            "SELECT b.*, p.nombre_completo FROM boletas_simples b JOIN pacientes p ON p.id = b.id_paciente "
            "ORDER BY b.id DESC LIMIT ?", (limit,)).fetchall()

    # ── Métricas y respaldo
    def stats_today(self):
        today = datetime.now().strftime("%Y-%m-%d")
        ventas = self.conn.execute(
            "SELECT COALESCE(SUM(total_pagar),0) FROM boletas_simples WHERE substr(fecha_emision,1,10)=?",
            (today,)).fetchone()[0]
        pacientes = self.conn.execute(
            "SELECT COUNT(*) FROM (SELECT id AS p FROM pacientes WHERE substr(fecha_registro,1,10)=? "
            "UNION SELECT id_paciente FROM recetas_opticas WHERE substr(fecha,1,10)=? "
            "UNION SELECT id_paciente FROM boletas_simples WHERE substr(fecha_emision,1,10)=?)",
            (today, today, today)).fetchone()[0]
        return ventas, pacientes

    def backup(self):
        BACKUP_DIR.mkdir(exist_ok=True)
        dest = BACKUP_DIR / f"backup_{datetime.now():%Y_%m_%d_%H%M%S}.db"
        with closing(sqlite3.connect(str(dest))) as dst:
            self.conn.backup(dst)  # copia consistente, segura incluso con WAL activo
        return dest


# ───────────────────────────── WIDGETS REUTILIZABLES ─────────────────────────────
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
    win.update_idletasks()
    w = w or win.winfo_reqwidth()
    h = h or win.winfo_reqheight()
    x = (win.winfo_screenwidth() - w) // 2
    y = max((win.winfo_screenheight() - h) // 2 - 20, 0)
    win.geometry(f"{w}x{h}+{x}+{y}")


def brand_widget(parent, bg, fg, max_w=170, max_h=60, font_size=18):
    """Logo desde logo.png (Pillow) o fallback en texto en negrita."""
    try:
        if not PIL_OK:
            raise RuntimeError("Pillow no disponible")
        img = Image.open(LOGO_PATH)
        img.thumbnail((max_w, max_h))
        photo = ImageTk.PhotoImage(img)
        lbl = tk.Label(parent, image=photo, bg=bg)
        lbl.image = photo  # evita que el GC elimine la imagen
        return lbl
    except Exception:
        return tk.Label(parent, text=SOFTWARE_NAME, bg=bg, fg=fg, font=f(font_size, "bold"))


def make_tree(parent, columns, height=8):
    """Treeview con scrollbar. columns = [(id, titulo, ancho, anchor)]."""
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


def labeled_entry(parent, label, width=18, var=None, bg=CARD):
    box = tk.Frame(parent, bg=bg)
    tk.Label(box, text=label, bg=bg, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
    ent = ttk.Entry(box, style="Big.TEntry", width=width, textvariable=var)
    ent.pack(fill="x", pady=(3, 0))
    return box, ent


def configure_styles(root):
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


# ───────────────────────────── LOGIN ─────────────────────────────
class LoginFrame(tk.Frame):
    def __init__(self, app):
        super().__init__(app, bg=SLATE_DARK)
        self.app = app
        card = tk.Frame(self, bg=CARD, padx=48, pady=40)
        card.place(relx=0.5, rely=0.5, anchor="center")

        brand_widget(card, CARD, SLATE, 200, 70, 24).pack(pady=(0, 6))
        tk.Label(card, text="Inicia sesión para continuar", bg=CARD, fg=MUTED, font=f(11)).pack(pady=(0, 24))

        self.var_user, self.var_pass = tk.StringVar(), tk.StringVar()
        b1, self.ent_user = labeled_entry(card, "USUARIO", 30, self.var_user)
        b1.pack(fill="x", pady=(0, 14))
        b2, self.ent_pass = labeled_entry(card, "CONTRASEÑA", 30, self.var_pass)
        self.ent_pass.configure(show="•")
        b2.pack(fill="x", pady=(0, 8))

        self.lbl_err = tk.Label(card, text="", bg=CARD, fg=DANGER, font=f(10))
        self.lbl_err.pack(fill="x", pady=(0, 10))
        RoundedButton(card, "Ingresar", self.login, width=330, height=52, radius=26,
                      font=f(12, "bold"), parent_bg=CARD).pack()
        tk.Label(card, text=f"© {datetime.now().year} {SOFTWARE_NAME}", bg=CARD, fg="#94a3b8",
                 font=f(9)).pack(pady=(22, 0))

        self.ent_user.focus_set()
        self.app.bind("<Return>", lambda e: self.login())

    def login(self):
        user = self.app.db.authenticate(self.var_user.get(), self.var_pass.get())
        if not user:
            self.lbl_err.config(text="Usuario o contraseña incorrectos.")
            self.var_pass.set("")
            return
        self.app.unbind("<Return>")
        self.app.show_main(user)


# ───────────────────────────── DASHBOARD (solo admin) ─────────────────────────────
class StatCard(tk.Frame):
    def __init__(self, parent, title, accent):
        super().__init__(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        tk.Frame(self, bg=accent, height=5).pack(fill="x")
        inner = tk.Frame(self, bg=CARD, padx=24, pady=20)
        inner.pack(fill="both", expand=True)
        tk.Label(inner, text=title.upper(), bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
        self.value = tk.Label(inner, text="—", bg=CARD, fg=TEXT, font=f(26, "bold"), anchor="w")
        self.value.pack(fill="x", pady=(8, 0))

    def set(self, text):
        self.value.config(text=text)


class DashboardPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=BG, padx=40, pady=32)
        self.app = app
        tk.Label(self, text="Panel de Control", bg=BG, fg=TEXT, font=f(22, "bold"), anchor="w").pack(fill="x")
        self.lbl_date = tk.Label(self, text="", bg=BG, fg=MUTED, font=f(11), anchor="w")
        self.lbl_date.pack(fill="x", pady=(2, 22))

        row = tk.Frame(self, bg=BG)
        row.pack(fill="x")
        self.c_ventas = StatCard(row, "Ventas del Día", EMERALD)
        self.c_pac = StatCard(row, "Pacientes Hoy", OCEAN)
        self.c_lab = StatCard(row, "Pendientes Laboratorio", AMBER)
        for i, c in enumerate((self.c_ventas, self.c_pac, self.c_lab)):
            row.columnconfigure(i, weight=1, uniform="cards")
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0 if i == 2 else 10))

        lower = tk.Frame(self, bg=BG)
        lower.pack(fill="both", expand=True, pady=(26, 0))
        lower.columnconfigure(0, weight=3)
        lower.columnconfigure(1, weight=2)
        lower.rowconfigure(0, weight=1)

        left = tk.Frame(lower, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        tk.Label(left, text="Últimas ventas", bg=BG, fg=TEXT, font=f(13, "bold"), anchor="w").pack(fill="x", pady=(0, 8))
        wrap, self.tree = make_tree(left, [
            ("num", "Boleta", 110, "w"), ("pac", "Paciente", 220, "w"),
            ("met", "Pago", 90, "w"), ("tot", "Total", 100, "e"), ("fec", "Fecha", 140, "w")], height=9)
        wrap.pack(fill="both", expand=True)

        right = tk.Frame(lower, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=26, pady=24)
        right.grid(row=0, column=1, sticky="nsew", padx=(14, 0))
        tk.Label(right, text="🔒 Seguridad y respaldos", bg=CARD, fg=TEXT, font=f(13, "bold"), anchor="w").pack(fill="x")
        tk.Label(right, text="Genera una copia íntegra de la base de datos en la carpeta "
                             f"«{BACKUP_DIR.name}». Hazlo al cierre de cada jornada.",
                 bg=CARD, fg=MUTED, font=f(10), wraplength=300, justify="left", anchor="w"
                 ).pack(fill="x", pady=(8, 18))
        RoundedButton(right, "💾 Crear Copia de Seguridad", self.do_backup, width=300, height=50, radius=25,
                      bg=SLATE, hover=SLATE_LIGHT, parent_bg=CARD).pack(anchor="w")
        self.lbl_last = tk.Label(right, text="", bg=CARD, fg=MUTED, font=f(9), wraplength=300,
                                 justify="left", anchor="w")
        self.lbl_last.pack(fill="x", pady=(14, 0))

    def on_show(self):
        self.lbl_date.config(text=datetime.now().strftime("%d/%m/%Y · %H:%M"))
        ventas, pacientes = self.app.db.stats_today()
        self.c_ventas.set(money(ventas))
        self.c_pac.set(str(pacientes))
        self.c_lab.set(str(LAB_PENDIENTES_DEMO))
        self.tree.delete(*self.tree.get_children())
        for i, b in enumerate(self.app.db.recent_boletas(10)):
            self.tree.insert("", "end", tags=("odd",) if i % 2 else (), values=(
                b["numero_correlativo"], b["nombre_completo"], b["metodo_pago"],
                money(b["total_pagar"]), b["fecha_emision"][:16]))

    def do_backup(self):
        try:
            dest = self.app.db.backup()
        except Exception as exc:
            ModalDialog(self, "Error en el respaldo", f"No se pudo crear la copia:\n{exc}", "error")
            return
        self.lbl_last.config(text=f"Último respaldo: {dest.name}")
        ModalDialog(self, "Copia de seguridad creada",
                    f"El respaldo se guardó correctamente como:\n{dest.name}\n\nUbicación: {dest.parent}",
                    "success")


# ───────────────────────────── NUEVO PACIENTE ─────────────────────────────
class PatientDialog(tk.Toplevel):
    def __init__(self, parent, db, on_saved):
        super().__init__(parent)
        self.db, self.on_saved = db, on_saved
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
            pid = self.db.create_patient(name, doc, tel, age, self.v_occupation.get())
        except sqlite3.IntegrityError:
            ModalDialog(self, "Documento duplicado", "Ya existe un paciente con ese documento.", "error")
            return
        self.destroy()
        self.on_saved(pid)


# ───────────────────────────── MÓDULO OPERATIVO ─────────────────────────────
class OperativePage(tk.Frame):
    PAYMENT_METHODS = ["Efectivo", "Yape", "Plin", "Tarjeta", "Transferencia"]

    def __init__(self, parent, app):
        super().__init__(parent, bg=BG, padx=32, pady=28)
        self.app, self.db = app, app.db
        self.pid = None
        self.last_boleta_id = None

        tk.Label(self, text="Pacientes y Ventas", bg=BG, fg=TEXT, font=f(22, "bold"), anchor="w").pack(fill="x")
        tk.Label(self, text="Busca un paciente para ver su historial, registrar recetas o cobrar.",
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
        self.lbl_name = tk.Label(head, text="Selecciona un paciente", bg=CARD, fg=TEXT, font=f(15, "bold"), anchor="w")
        self.lbl_name.pack(fill="x")
        self.lbl_info = tk.Label(head, text="Aquí verás su documento y teléfono.", bg=CARD, fg=MUTED,
                                 font=f(10), anchor="w")
        self.lbl_info.pack(fill="x", pady=(2, 0))

        nb = ttk.Notebook(right)
        nb.grid(row=1, column=0, sticky="nsew")
        self.tab_hist = tk.Frame(nb, bg=CARD, padx=22, pady=18)
        self.tab_rec = tk.Frame(nb, bg=CARD, padx=22, pady=18)
        self.tab_sale = tk.Frame(nb, bg=CARD, padx=22, pady=18)
        nb.add(self.tab_hist, text="📋 Historial")
        nb.add(self.tab_rec, text="👓 Nueva receta")
        nb.add(self.tab_sale, text="🧾 Venta rápida")
        self._build_history()
        self._build_receta()
        self._build_sale()

    def _build_history(self):
        t = self.tab_hist
        tk.Label(t, text="Recetas ópticas (más reciente primero)", bg=CARD, fg=TEXT, font=f(11, "bold"),
                 anchor="w").pack(fill="x", pady=(0, 6))
        wrap, self.tree_rec = make_tree(t, [
            ("fecha", "Fecha", 110, "w"), ("od", "OD  esf / cil / eje / add", 190, "w"),
            ("oi", "OI  esf / cil / eje / add", 190, "w"), ("dnp", "DIP / A.V.", 110, "center"),
            ("obs", "Observaciones", 160, "w")], height=5)
        wrap.pack(fill="x")
        tk.Label(t, text="Boletas emitidas", bg=CARD, fg=TEXT, font=f(11, "bold"), anchor="w"
                 ).pack(fill="x", pady=(16, 6))
        wrap2, self.tree_bol = make_tree(t, [
            ("num", "Boleta", 120, "w"), ("met", "Método", 110, "w"),
            ("tot", "Total", 110, "e"), ("fec", "Fecha", 150, "w")], height=5)
        wrap2.pack(fill="x")
        RoundedButton(t, "🟢 Enviar por WhatsApp (boleta seleccionada)", self.send_selected_boleta,
                      width=380, height=46, radius=23, parent_bg=CARD).pack(anchor="w", pady=(14, 0))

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
        for col, heading in enumerate(("Esfera", "Cilindro", "Eje (0-180)", "D.I.P.", "A.V."), start=1):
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
            for col, option in enumerate(options):
                variable = tk.BooleanVar(value=False)
                variables[option] = variable
                tk.Checkbutton(t, text=option, variable=variable, bg=CARD, activebackground=CARD,
                               fg=TEXT, selectcolor="#e2e8f0").grid(
                    row=row + 1, column=col, sticky="w", padx=(0, 8))
            return variables

        self.vision_vars = add_check_group("CERCA / LEJOS", ("Cerca", "Lejos"), 4)
        tk.Label(t, text="ADD", bg=CARD, fg=MUTED, font=f(9, "bold")).grid(
            row=6, column=0, sticky="w", pady=(10, 2))
        tk.Label(t, text="DETALLE", bg=CARD, fg=MUTED, font=f(9, "bold")).grid(
            row=6, column=1, columnspan=4, sticky="w", pady=(10, 2))
        self.rx_add, self.rx_detail = tk.StringVar(), tk.StringVar()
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
        self.lens_vars = add_check_group("LENTES", ("Monofocal", "Bifocal", "Multifocal"), 12)
        self.material_vars = add_check_group("MATERIAL", ("Resina", "Policarbonato", "Cristal"), 14)
        self.treatment_vars = add_check_group(
            "TRATAMIENTOS", ("UV 400", "Antireflex", "Filtro Azul", "Fotocromático", "Blue Defense"), 16)
        RoundedButton(t, "💾 Guardar receta", self.save_receta, width=240, height=44,
                      parent_bg=CARD).grid(row=18, column=0, columnspan=3, sticky="w", pady=(14, 4))

    def _build_sale(self):
        t = self.tab_sale
        tk.Label(t, text="Registrar venta rápida", bg=CARD, fg=TEXT, font=f(13, "bold"), anchor="w").pack(fill="x")
        row = tk.Frame(t, bg=CARD)
        row.pack(fill="x", pady=16)
        self.v_amount = tk.StringVar()
        box, ent = labeled_entry(row, "MONTO (S/)", 16, self.v_amount)
        box.pack(side="left", padx=(0, 20))
        box2 = tk.Frame(row, bg=CARD)
        box2.pack(side="left")
        tk.Label(box2, text="MÉTODO DE PAGO", bg=CARD, fg=MUTED, font=f(9, "bold"), anchor="w").pack(fill="x")
        self.v_method = tk.StringVar(value=self.PAYMENT_METHODS[0])
        ttk.Combobox(box2, style="Big.TCombobox", textvariable=self.v_method, values=self.PAYMENT_METHODS,
                     state="readonly", width=16).pack(pady=(3, 0))
        RoundedButton(t, "✔ Registrar venta", self.save_sale, width=260, height=50, radius=25,
                      parent_bg=CARD).pack(anchor="w", pady=(4, 8))
        self.lbl_last = tk.Label(t, text="Aún no se ha registrado ninguna boleta en esta sesión.",
                                 bg=CARD, fg=MUTED, font=f(10), anchor="w")
        self.lbl_last.pack(fill="x", pady=(4, 18))
        RoundedButton(t, "🟢 Enviar por WhatsApp", self.send_last_boleta, width=340, height=60, radius=30,
                      font=f(14, "bold"), parent_bg=CARD).pack(anchor="w")

    # ── Lógica
    def on_show(self):
        self.load_patients()
        if self.pid:
            self.load_history()

    def load_patients(self):
        ch = self.tree_pac.get_children()
        if ch:
            self.tree_pac.delete(*ch)
        for i, p in enumerate(self.db.search_patients(self.v_search.get())):
            self.tree_pac.insert("", "end", iid=str(p["id"]), tags=("odd",) if i % 2 else (),
                                 values=(p["id"], p["nombre_completo"], p["documento_id"]))
        if self.pid and self.tree_pac.exists(str(self.pid)):
            self.tree_pac.selection_set(str(self.pid))

    def on_select_patient(self, _event=None):
        sel = self.tree_pac.selection()
        if not sel:
            return
        self.pid = int(sel[0])
        p = self.db.get_patient(self.pid)
        self.lbl_name.config(text=p["nombre_completo"])
        self.lbl_info.config(text=f"ID {p['id']}  ·  Documento {p['documento_id']}  ·  "
                                  f"Tel. {p['telefono'] or 'sin registrar'}  ·  "
                                  f"Edad: {p['edad'] if p['edad'] is not None else '—'}  ·  "
                                  f"Ocupación: {p['ocupacion'] or '—'}")
        self.last_boleta_id = None
        self.lbl_last.config(text="Aún no se ha registrado ninguna boleta para este paciente en esta sesión.")
        self.load_history()

    def load_history(self):
        ch_r = self.tree_rec.get_children()
        if ch_r:
            self.tree_rec.delete(*ch_r)
        ch_b = self.tree_bol.get_children()
        if ch_b:
            self.tree_bol.delete(*ch_b)
        for i, r in enumerate(self.db.list_recetas(self.pid)):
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
            self.tree_rec.insert("", "end", tags=("odd",) if i % 2 else (), values=(
                (r["fecha"] or "")[:10], od, oi, dip_av, " | ".join(details)))
        for i, b in enumerate(self.db.list_boletas(self.pid)):
            self.tree_bol.insert("", "end", iid=str(b["id"]), tags=("odd",) if i % 2 else (), values=(
                b["numero_correlativo"], b["metodo_pago"], money(b["total_pagar"]), b["fecha_emision"][:16]))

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
        PatientDialog(self, self.db, saved)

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
        self.db.add_receta(self.pid, data)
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
        ModalDialog(self, "Receta guardada", "La receta se añadió al historial del paciente.", "success")

    def save_sale(self):
        if not self._require_patient():
            return
        try:
            monto = parse_float(self.v_amount.get(), "Monto", 0.01, 1_000_000)
        except ValueError as exc:
            ModalDialog(self, "Monto inválido", str(exc), "warn")
            return
        if monto is None:
            ModalDialog(self, "Monto requerido", "Ingresa el monto a cobrar.", "warn")
            return
        bid = self.db.add_boleta(self.pid, round(monto, 2), self.v_method.get())
        self.last_boleta_id = bid
        b = self.db.get_boleta(bid)
        self.lbl_last.config(text=f"Última boleta: {b['numero_correlativo']}  ·  {money(b['total_pagar'])}  ·  {b['metodo_pago']}",
                             fg=EMERALD_DARK)
        self.v_amount.set("")
        self.load_history()
        ModalDialog(self, "Venta registrada", f"Boleta {b['numero_correlativo']} por {money(b['total_pagar'])}.", "success")

    def send_last_boleta(self):
        if not self._require_patient():
            return
        bid = self.last_boleta_id
        if bid is None:
            rows = self.db.list_boletas(self.pid)
            bid = rows[0]["id"] if rows else None
        if bid is None:
            ModalDialog(self, "Sin boletas", "Este paciente aún no tiene boletas. Registra una venta primero.", "warn")
            return
        self.send_whatsapp(bid)

    def send_selected_boleta(self):
        if not self._require_patient():
            return
        sel = self.tree_bol.selection()
        if not sel:
            ModalDialog(self, "Selecciona una boleta", "Elige una boleta de la tabla «Boletas emitidas».", "warn")
            return
        self.send_whatsapp(int(sel[0]))

    def send_whatsapp(self, bid):
        b = self.db.get_boleta(bid)
        phone = normalize_phone(b["telefono"])
        if not phone:
            ModalDialog(self, "Teléfono no válido",
                        "El paciente no tiene un teléfono válido registrado para WhatsApp.", "error")
            return
        nombre = b["nombre_completo"].split()[0].capitalize()
        fecha = datetime.strptime(b["fecha_emision"], "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
        msg = (f"Hola *{nombre}* 👋\n\n"
               f"Gracias por tu compra en *{SOFTWARE_NAME}*.\n\n"
               f"🧾 Boleta N°: *{b['numero_correlativo']}*\n"
               f"💰 Total cobrado: *{money(b['total_pagar'])}*\n"
               f"💳 Método de pago: {b['metodo_pago']}\n"
               f"📅 Fecha: {fecha}\n\n"
               f"¡Que tengas un excelente día! 😊")
        webbrowser.open(f"https://wa.me/{phone}?text={urllib.parse.quote(msg, safe='')}")


# ───────────────────────────── SHELL PRINCIPAL (RBAC) ─────────────────────────────
class MainShell(tk.Frame):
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

        # Principio de menor privilegio: el trabajador solo recibe la pantalla operativa
        self.pages["ops"] = OperativePage(self.content, app)
        if self.is_admin:
            self.pages["dash"] = DashboardPage(self.content, app)
            self._add_nav(sidebar, "dash", "📊  Dashboard")
        self._add_nav(sidebar, "ops", "🩺  Pacientes y Ventas")

        bottom = tk.Frame(sidebar, bg=SLATE)
        bottom.pack(side="bottom", fill="x", pady=22, padx=20)
        tk.Label(bottom, text=f"👤 {user['usuario']}", bg=SLATE, fg="white", font=f(11, "bold"), anchor="w").pack(fill="x")
        tk.Label(bottom, text="Administrador" if self.is_admin else "Trabajador", bg=SLATE, fg="#94a3b8",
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
        if key == "dash" and not self.is_admin:  # defensa adicional
            return
        if self.current:
            self.pages[self.current].pack_forget()
            self.nav_buttons.get(self.current) and self.nav_buttons[self.current].config(bg=SLATE, fg="#cbd5e1")
        self.current = key
        self.pages[key].pack(fill="both", expand=True)
        if key in self.nav_buttons:
            self.nav_buttons[key].config(bg=EMERALD_DARK, fg="white")
        self.pages[key].on_show()


# ───────────────────────────── APLICACIÓN ─────────────────────────────
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(SOFTWARE_NAME)
        self.db = Database(DB_PATH)
        configure_styles(self)
        self.option_add("*Font", f(11))
        self.frame = None
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.show_login()

    def _swap(self, new_frame):
        if self.frame is not None:
            self.frame.destroy()
        self.frame = new_frame
        self.frame.pack(fill="both", expand=True)

    def show_login(self):
        self.title(f"Iniciar sesión · {SOFTWARE_NAME}")
        self.minsize(0, 0)
        self._swap(LoginFrame(self))
        self.geometry("1000x680")
        center_window(self, 1000, 680)

    def show_main(self, user):
        self.title(f"{SOFTWARE_NAME} · {user['usuario']} ({user['rol']})")
        self._swap(MainShell(self, user))
        self.minsize(1100, 700)
        self.geometry("1360x800")
        center_window(self, 1360, 800)

    def on_close(self):
        self.db.close()
        self.destroy()


if __name__ == "__main__":
    import importlib.util
    import sys
    from pathlib import Path

    base_dir = Path(__file__).resolve().parent
    pkg_init = base_dir / "optiflow_pos" / "__init__.py"
    main_file = base_dir / "optiflow_pos" / "main.py"

    spec_pkg = importlib.util.spec_from_file_location(
        "optiflow_pos",
        str(pkg_init),
        submodule_search_locations=[str(base_dir / "optiflow_pos")],
    )
    mod_pkg = importlib.util.module_from_spec(spec_pkg)
    sys.modules["optiflow_pos"] = mod_pkg
    spec_pkg.loader.exec_module(mod_pkg)

    spec_main = importlib.util.spec_from_file_location("optiflow_pos.main", str(main_file))
    mod_main = importlib.util.module_from_spec(spec_main)
    sys.modules["optiflow_pos.main"] = mod_main
    spec_main.loader.exec_module(mod_main)

    mod_main.App().mainloop()
