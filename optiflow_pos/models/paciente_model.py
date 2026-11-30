# -*- coding: utf-8 -*-
"""
Modelo de Paciente: operaciones CRUD de clientes e historial clínico visual (recetas ópticas).
"""

from optiflow_pos.config import now_str


# ───────────────────────────── SCHEMA ─────────────────────────────

def crear_tablas_pacientes(conn):
    """Crea las tablas de pacientes y recetas ópticas si no existen."""
    with conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS pacientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre_completo TEXT NOT NULL,
                documento_id TEXT UNIQUE NOT NULL,
                telefono TEXT,
                fecha_registro DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS recetas_opticas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_paciente INTEGER NOT NULL REFERENCES pacientes(id) ON DELETE CASCADE,
                od_esfera REAL, od_cilindro REAL, od_eje INTEGER, od_adicion REAL,
                oi_esfera REAL, oi_cilindro REAL, oi_eje INTEGER, oi_adicion REAL,
                dnp TEXT, observaciones TEXT,
                fecha DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_pac_nombre ON pacientes(nombre_completo);
            CREATE INDEX IF NOT EXISTS idx_rec_pac ON recetas_opticas(id_paciente, fecha);
        """)
        for table, columns in (
            ("pacientes", {"edad": "INTEGER", "ocupacion": "TEXT"}),
            ("recetas_opticas", {
                "od_dip": "TEXT", "oi_dip": "TEXT", "od_av": "TEXT", "oi_av": "TEXT",
                "vision": "TEXT", "adicion": "REAL", "detalle": "TEXT",
                "diagnosticos": "TEXT", "lentes": "TEXT", "material": "TEXT",
                "tratamientos": "TEXT",
            }),
        ):
            existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
            for name, data_type in columns.items():
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {data_type}")


def seed_pacientes(conn):
    """Inserta paciente y receta de prueba si la tabla está vacía."""
    if conn.execute("SELECT COUNT(*) FROM pacientes").fetchone()[0] == 0:
        with conn:
            cur = conn.execute(
                "INSERT INTO pacientes (nombre_completo, documento_id, telefono, fecha_registro) "
                "VALUES (?,?,?,?)",
                ("María Fernanda Quispe Huamán", "45678912", "51999999999", now_str()),
            )
            conn.execute(
                "INSERT INTO recetas_opticas (id_paciente, od_esfera, od_cilindro, od_eje, od_adicion,"
                " oi_esfera, oi_cilindro, oi_eje, oi_adicion, dnp, observaciones, fecha) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    cur.lastrowid,
                    -1.25, -0.50, 90, None,
                    -1.00, -0.25, 85, None,
                    "62/60", "Receta de prueba (semilla).", now_str(),
                ),
            )


# ───────────────────────────── CONSULTAS DE PACIENTES ─────────────────────────────

def buscar_pacientes(conn, term=""):
    """Busca pacientes por nombre, documento o ID. Retorna hasta 100 resultados."""
    term = (term or "").strip()
    if not term:
        q, p = "SELECT * FROM pacientes ORDER BY id DESC LIMIT 100", ()
    else:
        like = f"%{term}%"
        pid = int(term) if term.isdigit() else -1
        q = (
            "SELECT * FROM pacientes WHERE nombre_completo LIKE ? OR documento_id LIKE ? OR id = ? "
            "ORDER BY nombre_completo LIMIT 100"
        )
        p = (like, like, pid)
    return conn.execute(q, p).fetchall()


def obtener_paciente(conn, pid):
    """Retorna un paciente por su ID."""
    return conn.execute("SELECT * FROM pacientes WHERE id = ?", (pid,)).fetchone()


def crear_paciente(conn, nombre, documento, telefono, edad=None, ocupacion=""):
    """Inserta un nuevo paciente. Retorna el ID generado."""
    with conn:
        cur = conn.execute(
            "INSERT INTO pacientes (nombre_completo, documento_id, telefono, edad, ocupacion, fecha_registro) "
            "VALUES (?,?,?,?,?,?)",
            (nombre.strip(), documento.strip(), telefono.strip(), edad, ocupacion.strip(), now_str()),
        )
    return cur.lastrowid


# ───────────────────────────── CONSULTAS DE RECETAS ─────────────────────────────

def agregar_receta(conn, pid, data):
    """Inserta una nueva receta óptica para el paciente indicado."""
    with conn:
        conn.execute(
            "INSERT INTO recetas_opticas (id_paciente, od_esfera, od_cilindro, od_eje, od_adicion,"
            " oi_esfera, oi_cilindro, oi_eje, oi_adicion, dnp, observaciones,"
            " od_dip, oi_dip, od_av, oi_av, vision, adicion, detalle, diagnosticos,"
            " lentes, material, tratamientos, fecha) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                pid,
                data["od_esfera"], data["od_cilindro"], data["od_eje"], data["od_adicion"],
                data["oi_esfera"], data["oi_cilindro"], data["oi_eje"], data["oi_adicion"],
                data["dnp"], data["observaciones"],
                data["od_dip"], data["oi_dip"], data["od_av"], data["oi_av"],
                data["vision"], data["adicion"], data["detalle"], data["diagnosticos"],
                data["lentes"], data["material"], data["tratamientos"], now_str(),
            ),
        )


def listar_recetas(conn, pid):
    """Lista recetas ópticas de un paciente (más recientes primero)."""
    return conn.execute(
        "SELECT * FROM recetas_opticas WHERE id_paciente = ? ORDER BY fecha DESC, id DESC",
        (pid,),
    ).fetchall()


def obtener_receta(conn, receta_id):
    """Retorna una receta óptica por su ID."""
    return conn.execute(
        "SELECT * FROM recetas_opticas WHERE id = ?",
        (receta_id,),
    ).fetchone()


def obtener_ultima_receta(conn, pid):
    """Retorna la última receta registrada de un paciente o None."""
    return conn.execute(
        "SELECT * FROM recetas_opticas WHERE id_paciente = ? ORDER BY fecha DESC, id DESC LIMIT 1",
        (pid,),
    ).fetchone()


def actualizar_paciente(conn, pid, nombre, documento, telefono, edad=None, ocupacion=""):
    """Actualiza los datos personales de un paciente existente."""
    with conn:
        conn.execute(
            "UPDATE pacientes SET nombre_completo = ?, documento_id = ?, telefono = ?, "
            "edad = ?, ocupacion = ? WHERE id = ?",
            (nombre.strip(), documento.strip(), telefono.strip(), edad, ocupacion.strip(), pid),
        )

