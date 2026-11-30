# -*- coding: utf-8 -*-
"""
Helper de Backup: clonación segura de la base de datos con shutil / sqlite3.backup
hacia la carpeta de respaldos.
"""

import sqlite3
from contextlib import closing
from datetime import datetime

from optiflow_pos.config import BACKUP_DIR


def crear_backup(conn):
    """
    Crea una copia de seguridad íntegra de la base de datos.
    Usa conn.backup() que es seguro incluso con WAL activo.
    Retorna el Path del archivo de respaldo creado.
    """
    BACKUP_DIR.mkdir(exist_ok=True)
    dest = BACKUP_DIR / f"backup_{datetime.now():%Y_%m_%d_%H%M%S}.db"
    with closing(sqlite3.connect(str(dest))) as dst:
        conn.backup(dst)
    return dest
