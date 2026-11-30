# -*- coding: utf-8 -*-
"""
Modelo de Usuario: validación de credenciales y control de accesos (RBAC).
"""

import hashlib
import hmac
import os

from optiflow_pos.config import now_str


# ───────────────────────────── HASHING DE CONTRASEÑAS ─────────────────────────────

def hash_password(password, salt=None):
    """Genera hash PBKDF2-HMAC-SHA256 con sal. Retorna 'salt$digest'."""
    salt = salt or os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), 120_000
    ).hex()
    return f"{salt}${digest}"


def verify_password(password, stored):
    """Verifica una contraseña contra el hash almacenado (comparación en tiempo constante)."""
    try:
        salt, _ = stored.split("$", 1)
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored)


# ───────────────────────────── SCHEMA Y SEED DE USUARIOS ─────────────────────────────

def crear_tabla_usuarios(conn):
    """Crea la tabla de usuarios si no existe."""
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario TEXT UNIQUE NOT NULL,
                clave TEXT NOT NULL,
                rol TEXT NOT NULL CHECK (rol IN ('admin','trabajador')),
                activo INTEGER NOT NULL DEFAULT 1
            );
        """)
        columns = {row[1] for row in conn.execute("PRAGMA table_info(usuarios)")}
        if "activo" not in columns:
            conn.execute("ALTER TABLE usuarios ADD COLUMN activo INTEGER NOT NULL DEFAULT 1")
        conn.execute("UPDATE usuarios SET activo = 1 WHERE activo IS NULL")


def seed_usuarios(conn):
    """Inserta usuarios de prueba si la tabla está vacía."""
    if conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0:
        with conn:
            conn.executemany(
                "INSERT INTO usuarios (usuario, clave, rol) VALUES (?,?,?)",
                [
                    ("admin", hash_password("admin123"), "admin"),
                    ("empleado", hash_password("venta123"), "trabajador"),
                ],
            )


# ───────────────────────────── CONSULTAS ─────────────────────────────

def autenticar(conn, usuario, clave):
    """
    Valida credenciales. Retorna dict del usuario si son correctas, None si no.
    """
    row = conn.execute(
        "SELECT * FROM usuarios WHERE usuario = ? AND activo = 1", (usuario.strip(),)
    ).fetchone()
    if row and verify_password(clave, row["clave"]):
        return dict(row)
    return None


def listar_usuarios(conn):
    """Lista usuarios ordenados por nombre."""
    return conn.execute(
        "SELECT id, usuario, rol, activo FROM usuarios ORDER BY usuario COLLATE NOCASE"
    ).fetchall()


def crear_usuario(conn, usuario, clave, rol):
    """Crea un usuario validando sus datos y almacena solo el hash de la contraseña."""
    usuario = usuario.strip()
    if not 3 <= len(usuario) <= 32:
        raise ValueError("El usuario debe tener entre 3 y 32 caracteres.")
    if len(clave) < 8:
        raise ValueError("La contraseña debe tener al menos 8 caracteres.")
    if rol not in ("admin", "trabajador"):
        raise ValueError("Selecciona un rol válido.")
    if conn.execute(
        "SELECT 1 FROM usuarios WHERE usuario = ? COLLATE NOCASE", (usuario,)
    ).fetchone():
        raise ValueError("Ya existe una cuenta con ese nombre de usuario.")
    with conn:
        cursor = conn.execute(
            "INSERT INTO usuarios (usuario, clave, rol, activo) VALUES (?, ?, ?, 1)",
            (usuario, hash_password(clave), rol),
        )
    return cursor.lastrowid


def cambiar_rol_usuario(conn, usuario_id, rol, usuario_actual_id):
    """Cambia el rol sin permitir bloquear la cuenta propia o dejar el sistema sin admins."""
    if rol not in ("admin", "trabajador"):
        raise ValueError("Selecciona un rol válido.")
    if usuario_id == usuario_actual_id:
        raise ValueError("No puedes cambiar el rol de tu propia cuenta.")
    row = conn.execute(
        "SELECT rol, activo FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if row is None:
        raise ValueError("El usuario seleccionado ya no existe.")
    if row["rol"] == "admin" and row["activo"] and rol != "admin":
        admins = conn.execute(
            "SELECT COUNT(*) FROM usuarios WHERE rol = 'admin' AND activo = 1"
        ).fetchone()[0]
        if admins <= 1:
            raise ValueError("No se puede quitar el rol del último administrador activo.")
    with conn:
        conn.execute("UPDATE usuarios SET rol = ? WHERE id = ?", (rol, usuario_id))


def cambiar_estado_usuario(conn, usuario_id, activo, usuario_actual_id):
    """Suspende o reactiva una cuenta; nunca permite suspender la cuenta propia."""
    if usuario_id == usuario_actual_id:
        raise ValueError("No puedes suspender tu propia cuenta.")
    row = conn.execute(
        "SELECT rol, activo FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if row is None:
        raise ValueError("El usuario seleccionado ya no existe.")
    activo = 1 if activo else 0
    if row["rol"] == "admin" and row["activo"] and not activo:
        admins = conn.execute(
            "SELECT COUNT(*) FROM usuarios WHERE rol = 'admin' AND activo = 1"
        ).fetchone()[0]
        if admins <= 1:
            raise ValueError("No se puede suspender al último administrador activo.")
    with conn:
        conn.execute("UPDATE usuarios SET activo = ? WHERE id = ?", (activo, usuario_id))


def eliminar_usuario(conn, usuario_id, usuario_actual_id):
    """Elimina una cuenta, protegiendo la sesión propia y el último administrador activo."""
    if usuario_id == usuario_actual_id:
        raise ValueError("No puedes eliminar tu propia cuenta.")
    row = conn.execute(
        "SELECT rol, activo FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if row is None:
        raise ValueError("El usuario seleccionado ya no existe.")
    if row["rol"] == "admin" and row["activo"]:
        admins = conn.execute(
            "SELECT COUNT(*) FROM usuarios WHERE rol = 'admin' AND activo = 1"
        ).fetchone()[0]
        if admins <= 1:
            raise ValueError("No se puede eliminar al último administrador activo.")
    with conn:
        conn.execute("DELETE FROM usuarios WHERE id = ?", (usuario_id,))
