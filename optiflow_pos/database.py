# -*- coding: utf-8 -*-
"""
Capa de conexión centralizada a SQLite.
Implementa obtener_conexion() con PRAGMAs optimizados (WAL, NORMAL, foreign_keys=ON).
Todos los módulos deben usar esta función para acceder a la base de datos.
"""

import sqlite3
from optiflow_pos.config import DB_PATH


def obtener_conexion():
    """
    Crea y retorna una conexión SQLite al archivo compartido de datos.
    Inyecta síncronamente los PRAGMAs para rendimiento y consistencia.
    """
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA cache_size = -10000;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn
