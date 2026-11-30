# -*- coding: utf-8 -*-
"""
configuracion_model.py – Modelo de Base de Datos para Configuración del Negocio,
Diseño de Boleta y Parámetros de Ticketera Térmica.
Almacena un registro único con los datos fiscales, identidad de marca y ajustes de impresión.
"""

import sqlite3
from pathlib import Path
from optiflow_pos.config import SOFTWARE_NAME


DEFAULT_CONFIG = {
    "nombre_comercial": "OptiFlow POS",
    "razon_social": "Óptica OptiFlow S.A.C.",
    "ruc": "20601234567",
    "direccion": "Av. Principal 456 · Óptica Central",
    "telefono": "01-234-5678",
    "whatsapp": "951 141 402",
    "ruta_logo": "",
    "ancho_papel": "80mm",
    "impresora_nombre": "",
    "mensaje_pie": "¡Gracias por su preferencia!",
    "condiciones_garantia": "Garantía de lunas por 6 meses por fallas de fábrica. Conserve su ticket para la entrega y cualquier reclamo.",
    "mostrar_receta": 1,
    "cortar_papel": 1,
}


def crear_tabla_configuracion(conn):
    """
    Crea la tabla 'configuracion' si no existe.
    Garantiza que todas las columnas requeridas existan mediante introspección.
    """
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS configuracion (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                nombre_comercial TEXT DEFAULT 'OptiFlow POS',
                razon_social TEXT DEFAULT 'Óptica OptiFlow S.A.C.',
                ruc TEXT DEFAULT '20601234567',
                direccion TEXT DEFAULT 'Av. Principal 456 · Óptica Central',
                telefono TEXT DEFAULT '01-234-5678',
                whatsapp TEXT DEFAULT '951 141 402',
                ruta_logo TEXT DEFAULT '',
                ancho_papel TEXT DEFAULT '80mm',
                impresora_nombre TEXT DEFAULT '',
                mensaje_pie TEXT DEFAULT '¡Gracias por su preferencia!',
                condiciones_garantia TEXT DEFAULT 'Garantía de lunas por 6 meses por fallas de fábrica.',
                mostrar_receta INTEGER DEFAULT 1,
                cortar_papel INTEGER DEFAULT 1
            );
        """)

    # Asegurar que todas las columnas existan en caso de migraciones previas
    cursor = conn.execute("PRAGMA table_info(configuracion);")
    columnas_existentes = {row[1] for row in cursor.fetchall()}

    columnas_necesarias = {
        "nombre_comercial": "TEXT DEFAULT 'OptiFlow POS'",
        "razon_social": "TEXT DEFAULT 'Óptica OptiFlow S.A.C.'",
        "ruc": "TEXT DEFAULT '20601234567'",
        "direccion": "TEXT DEFAULT 'Av. Principal 456 · Óptica Central'",
        "telefono": "TEXT DEFAULT '01-234-5678'",
        "whatsapp": "TEXT DEFAULT '951 141 402'",
        "ruta_logo": "TEXT DEFAULT ''",
        "ancho_papel": "TEXT DEFAULT '80mm'",
        "impresora_nombre": "TEXT DEFAULT ''",
        "mensaje_pie": "TEXT DEFAULT '¡Gracias por su preferencia!'",
        "condiciones_garantia": "TEXT DEFAULT 'Garantía de lunas por 6 meses por fallas de fábrica.'",
        "mostrar_receta": "INTEGER DEFAULT 1",
        "cortar_papel": "INTEGER DEFAULT 1",
    }

    with conn:
        for col, col_def in columnas_necesarias.items():
            if col not in columnas_existentes:
                try:
                    conn.execute(f"ALTER TABLE configuracion ADD COLUMN {col} {col_def};")
                except Exception:
                    pass


def inicializar_configuracion(conn):
    """
    Inserta la fila con id=1 si aún no existe.
    """
    row = conn.execute("SELECT COUNT(*) FROM configuracion WHERE id = 1;").fetchone()
    if row and row[0] == 0:
        with conn:
            conn.execute("""
                INSERT INTO configuracion (
                    id, nombre_comercial, razon_social, ruc, direccion,
                    telefono, whatsapp, ruta_logo, ancho_papel, impresora_nombre,
                    mensaje_pie, condiciones_garantia, mostrar_receta, cortar_papel
                ) VALUES (
                    1, :nombre_comercial, :razon_social, :ruc, :direccion,
                    :telefono, :whatsapp, :ruta_logo, :ancho_papel, :impresora_nombre,
                    :mensaje_pie, :condiciones_garantia, :mostrar_receta, :cortar_papel
                );
            """, DEFAULT_CONFIG)


def _get_conn(conn=None):
    """Retorna la conexión dada o genera una nueva vía obtener_conexion()."""
    if conn is not None:
        return conn, False
    from optiflow_pos.database import obtener_conexion
    return obtener_conexion(), True


def obtener_configuracion(conn=None) -> dict:
    """
    Retorna un diccionario con los valores de configuración actuales.
    Si no existe registro, crea uno por defecto.
    """
    c, auto_close = _get_conn(conn)
    try:
        crear_tabla_configuracion(c)
        inicializar_configuracion(c)
        row = c.execute("SELECT * FROM configuracion WHERE id = 1;").fetchone()
        if not row:
            inicializar_configuracion(c)
            row = c.execute("SELECT * FROM configuracion WHERE id = 1;").fetchone()
        
        res = dict(DEFAULT_CONFIG)
        if row:
            for k in row.keys():
                if k != "id":
                    res[k] = row[k]
        return res
    finally:
        if auto_close:
            c.close()


def guardar_configuracion(datos: dict, conn=None) -> dict:
    """
    Actualiza los valores de configuración en la base de datos (id = 1).
    Retorna el diccionario actualizado.
    """
    c, auto_close = _get_conn(conn)
    try:
        crear_tabla_configuracion(c)
        inicializar_configuracion(c)

        # Campos permitidos para actualización
        campos = [
            "nombre_comercial", "razon_social", "ruc", "direccion",
            "telefono", "whatsapp", "ruta_logo", "ancho_papel",
            "impresora_nombre", "mensaje_pie", "condiciones_garantia",
            "mostrar_receta", "cortar_papel"
        ]

        actualizar = {}
        for campo in campos:
            if campo in datos:
                val = datos[campo]
                if campo in ("mostrar_receta", "cortar_papel"):
                    val = 1 if val else 0
                actualizar[campo] = val

        if actualizar:
            set_clause = ", ".join([f"{k} = :{k}" for k in actualizar.keys()])
            sql = f"UPDATE configuracion SET {set_clause} WHERE id = 1;"
            with c:
                c.execute(sql, actualizar)

        # Retornar estado actualizado
        row = c.execute("SELECT * FROM configuracion WHERE id = 1;").fetchone()
        res = dict(DEFAULT_CONFIG)
        if row:
            for k in row.keys():
                if k != "id":
                    res[k] = row[k]
        return res
    finally:
        if auto_close:
            c.close()
