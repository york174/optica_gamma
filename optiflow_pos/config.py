# -*- coding: utf-8 -*-
"""
Configuración global estática de OptiFlow POS.
Define constantes de la aplicación, paleta de colores, rutas y helpers de formato.
"""

import os
import re
from datetime import datetime
from pathlib import Path

# ───────────────────────────── IDENTIDAD ─────────────────────────────
SOFTWARE_NAME = "OptiFlow POS"

# ───────────────────────────── RUTAS ─────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent          # c:\Opti
DB_PATH = BASE_DIR / "optiflow_data.db"
BACKUP_DIR = BASE_DIR / "backups_optiflow"
LOGO_PATH = BASE_DIR / "logo.png"

# ───────────────────────────── FORMATO DE BOLETAS ─────────────────────────────
SERIE_BOLETA = "B001"
COUNTRY_CODE = "51"                # Perú: se antepone si el teléfono tiene 9 dígitos

# ───────────────────────────── PALETA SLATE / OCEAN ─────────────────────────────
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

# ───────────────────────────── TIPOGRAFÍA ─────────────────────────────
FONT = "Segoe UI"

# ───────────────────────────── DIMENSIONES DE VENTANAS ─────────────────────────────
LOGIN_SIZE = (1000, 680)
MAIN_SIZE = (1360, 800)
MAIN_MIN_SIZE = (1100, 700)

# ───────────────────────────── HELPERS DE FORMATO ─────────────────────────────

def f(size=11, weight="normal"):
    """Atajo para tupla de fuente Tkinter."""
    return (FONT, size, weight)


def now_str():
    """Timestamp actual como cadena YYYY-MM-DD HH:MM:SS."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def money(v):
    """Formato monetario peruano: S/ 0.00."""
    return f"S/ {float(v or 0):,.2f}"


def fmt_dioptria(v):
    """Formato con signo para dioptrías."""
    return "" if v is None else f"{v:+.2f}"


def fmt_eje(v):
    """Formato de eje en grados."""
    return "" if v is None else f"{v}°"


def parse_float(txt, name, lo=None, hi=None):
    """Parsea texto como float, con validación de rango opcional."""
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
    """Parsea texto como entero (vía float), con validación de rango opcional."""
    val = parse_float(txt, name, lo, hi)
    return None if val is None else int(round(val))


def normalize_phone(raw):
    """Normaliza un teléfono: antepone código país si tiene 9 dígitos."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 9:
        digits = COUNTRY_CODE + digits
    return digits if len(digits) >= 10 else ""
