# -*- coding: utf-8 -*-
"""
Modelo de Venta: control de transacciones de boletas simples y generación del correlativo
incremental (ej: B001-000001).
"""

from datetime import datetime

from optiflow_pos.config import SERIE_BOLETA, now_str


# ───────────────────────────── SCHEMA ─────────────────────────────

def crear_tabla_boletas(conn):
    """Crea la tabla de boletas y sus índices si no existen."""
    with conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS boletas_simples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_paciente INTEGER NOT NULL REFERENCES pacientes(id) ON DELETE CASCADE,
                numero_correlativo TEXT UNIQUE NOT NULL,
                total_pagar REAL NOT NULL,
                metodo_pago TEXT NOT NULL,
                producto_servicio TEXT DEFAULT 'Lentes y servicios ópticos',
                fecha_emision DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_bol_pac ON boletas_simples(id_paciente, fecha_emision);
            CREATE INDEX IF NOT EXISTS idx_bol_fecha ON boletas_simples(fecha_emision);
        """)
        # Migración segura si la tabla ya existía sin las nuevas columnas
        cols = [r[1] for r in conn.execute("PRAGMA table_info(boletas_simples)").fetchall()]
        if "producto_servicio" not in cols:
            conn.execute("ALTER TABLE boletas_simples ADD COLUMN producto_servicio TEXT DEFAULT 'Lentes y servicios ópticos'")
        if "adelanto" not in cols:
            conn.execute("ALTER TABLE boletas_simples ADD COLUMN adelanto REAL DEFAULT 0")
        if "saldo" not in cols:
            conn.execute("ALTER TABLE boletas_simples ADD COLUMN saldo REAL DEFAULT 0")
        if "monto_recibido" not in cols:
            conn.execute("ALTER TABLE boletas_simples ADD COLUMN monto_recibido REAL DEFAULT 0")
        if "vuelto" not in cols:
            conn.execute("ALTER TABLE boletas_simples ADD COLUMN vuelto REAL DEFAULT 0")
        if "total_orden" not in cols:
            conn.execute("ALTER TABLE boletas_simples ADD COLUMN total_orden REAL DEFAULT 0")
        if "id_boleta_origen" not in cols:
            conn.execute("ALTER TABLE boletas_simples ADD COLUMN id_boleta_origen INTEGER DEFAULT NULL")
        if "tipo_comprobante" not in cols:
            conn.execute("ALTER TABLE boletas_simples ADD COLUMN tipo_comprobante TEXT DEFAULT 'VENTA'")
        if "estado_entrega" not in cols:
            conn.execute("ALTER TABLE boletas_simples ADD COLUMN estado_entrega TEXT DEFAULT 'ENTREGADO'")


# ───────────────────────────── CORRELATIVO ─────────────────────────────

def _siguiente_correlativo(conn):
    """Calcula el siguiente correlativo de la serie (dentro de la misma transacción)."""
    row = conn.execute(
        "SELECT numero_correlativo FROM boletas_simples WHERE numero_correlativo LIKE ? "
        "ORDER BY id DESC LIMIT 1",
        (f"{SERIE_BOLETA}-%",),
    ).fetchone()
    n = int(row[0].split("-")[1]) + 1 if row else 1
    return f"{SERIE_BOLETA}-{n:06d}"


# ───────────────────────────── CONSULTAS ─────────────────────────────

def agregar_boleta(conn, pid, total, metodo, producto="Lentes y servicios ópticos",
                   adelanto=None, saldo=None, monto_recibido=None, vuelto=None):
    """
    Registra una nueva boleta.
    Si saldo > 0:
      Es una boleta de ADELANTO. El importe cobrado en esta boleta (total_pagar) es el adelanto,
      y se preserva el total del pedido (total_orden) y el saldo pendiente.
    Si saldo == 0:
      Es una VENTA regular completa (total_pagar = total).
    Retorna el ID generado.
    """
    if adelanto is None:
        adelanto = total
    if saldo is None:
        saldo = max(0.0, round(total - adelanto, 2))
    if monto_recibido is None:
        monto_recibido = adelanto
    if vuelto is None:
        vuelto = max(0.0, round(monto_recibido - adelanto, 2))

    total_orden = round(float(total), 2)
    es_adelanto = saldo > 0
    tipo_comprobante = "ADELANTO" if es_adelanto else "VENTA"
    estado_entrega = "PENDIENTE" if es_adelanto else "ENTREGADO"

    # En la boleta de adelanto, el total cobrado hoy es exactamente el monto del adelanto
    monto_a_cobrar_boleta = round(float(adelanto), 2) if es_adelanto else total_orden

    nombre_producto = (producto or "Lentes y servicios ópticos").strip()
    if es_adelanto and "adelanto" not in nombre_producto.lower():
        nombre_producto_boleta = f"{nombre_producto} (Adelanto / A cuenta)"
    else:
        nombre_producto_boleta = nombre_producto

    with conn:  # transacción única: correlativo + inserción
        correlativo = _siguiente_correlativo(conn)
        cur = conn.execute(
            "INSERT INTO boletas_simples (id_paciente, numero_correlativo, total_pagar, "
            "metodo_pago, producto_servicio, total_orden, adelanto, saldo, monto_recibido, vuelto, "
            "tipo_comprobante, estado_entrega, fecha_emision) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, correlativo, monto_a_cobrar_boleta, metodo, nombre_producto_boleta,
             total_orden, adelanto, saldo, monto_recibido, vuelto,
             tipo_comprobante, estado_entrega, now_str()),
        )
    return cur.lastrowid


def liquidar_saldo_boleta(conn, id_boleta_origen, metodo, monto_recibido=None, vuelto=None):
    """
    Registra el cobro del saldo pendiente cuando el cliente viene a recoger sus lentes.
    Emite una nueva boleta oficial por el saldo completado y marca la orden como entregada (saldo 0).
    Retorna el ID de la nueva boleta emitida.
    """
    b_orig = conn.execute(
        "SELECT * FROM boletas_simples WHERE id = ?", (id_boleta_origen,)
    ).fetchone()
    if not b_orig:
        raise ValueError("La boleta de origen no fue encontrada.")

    saldo_pendiente = float(b_orig["saldo"] or 0)
    if saldo_pendiente <= 0:
        raise ValueError("Esta orden ya no tiene saldo pendiente por cobrar.")

    total_orden = float(b_orig["total_orden"] or b_orig["total_pagar"] or saldo_pendiente)
    adelanto_previo = float(b_orig["adelanto"] or (total_orden - saldo_pendiente))
    pid = b_orig["id_paciente"]

    if monto_recibido is None:
        monto_recibido = saldo_pendiente
    if vuelto is None:
        vuelto = max(0.0, round(monto_recibido - saldo_pendiente, 2))

    # Limpiar sufijos anteriores para un nombre prolijo
    base_prod = b_orig["producto_servicio"].replace(" (Adelanto / A cuenta)", "").strip()
    nombre_prod = f"{base_prod} (Saldo final / Entrega - Ref: {b_orig['numero_correlativo']})"

    with conn:
        correlativo = _siguiente_correlativo(conn)
        # 1. Registrar nueva boleta por el saldo pagado hoy
        cur = conn.execute(
            "INSERT INTO boletas_simples (id_paciente, numero_correlativo, total_pagar, "
            "metodo_pago, producto_servicio, total_orden, adelanto, saldo, monto_recibido, vuelto, "
            "tipo_comprobante, id_boleta_origen, estado_entrega, fecha_emision) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, correlativo, saldo_pendiente, metodo, nombre_prod,
             total_orden, adelanto_previo, 0.0, monto_recibido, vuelto,
             "LIQUIDACION", id_boleta_origen, "ENTREGADO", now_str()),
        )
        new_bid = cur.lastrowid

        # 2. Actualizar la boleta previa a saldo 0 y estado ENTREGADO
        conn.execute(
            "UPDATE boletas_simples SET saldo = 0.0, estado_entrega = 'ENTREGADO' WHERE id = ?",
            (id_boleta_origen,),
        )

    return new_bid


def obtener_ordenes_pendientes(conn, pid):
    """Retorna las órdenes con saldo pendiente > 0 de un paciente."""
    return conn.execute(
        "SELECT * FROM boletas_simples WHERE id_paciente = ? AND saldo > 0 ORDER BY id DESC",
        (pid,),
    ).fetchall()


def obtener_boleta(conn, bid):
    """Retorna una boleta con los datos del paciente (JOIN)."""
    return conn.execute(
        "SELECT b.*, p.nombre_completo, p.documento_id, p.telefono FROM boletas_simples b "
        "JOIN pacientes p ON p.id = b.id_paciente WHERE b.id = ?",
        (bid,),
    ).fetchone()


def listar_boletas(conn, pid):
    """Lista boletas de un paciente (más recientes primero)."""
    return conn.execute(
        "SELECT * FROM boletas_simples WHERE id_paciente = ? ORDER BY id DESC",
        (pid,),
    ).fetchall()


def boletas_recientes(conn, limit=10):
    """Retorna las últimas boletas con nombre del paciente."""
    return conn.execute(
        "SELECT b.*, p.nombre_completo FROM boletas_simples b "
        "JOIN pacientes p ON p.id = b.id_paciente ORDER BY b.id DESC LIMIT ?",
        (limit,),
    ).fetchall()


def estadisticas_hoy(conn):
    """Retorna (ventas_total, pacientes_activos) del día actual."""
    today = datetime.now().strftime("%Y-%m-%d")
    ventas = conn.execute(
        "SELECT COALESCE(SUM(total_pagar),0) FROM boletas_simples "
        "WHERE substr(fecha_emision,1,10)=?",
        (today,),
    ).fetchone()[0]
    pacientes = conn.execute(
        "SELECT COUNT(*) FROM ("
        "SELECT id AS p FROM pacientes WHERE substr(fecha_registro,1,10)=? "
        "UNION SELECT id_paciente FROM recetas_opticas WHERE substr(fecha,1,10)=? "
        "UNION SELECT id_paciente FROM boletas_simples WHERE substr(fecha_emision,1,10)=?)",
        (today, today, today),
    ).fetchone()[0]
    return ventas, pacientes


# ───────────────────────────── CONSULTAS PARA EL DASHBOARD ─────────────────────────────

def estadisticas_rango(conn, fecha_ini, fecha_fin):
    """
    Retorna (total_importe, num_ventas, pacientes_distintos) para un rango de fechas.
    fecha_ini/fecha_fin: cadenas YYYY-MM-DD.
    La fecha_fin incluye todas las ventas hasta las 23:59:59.
    """
    fin_completo = fecha_fin + " 23:59:59"
    row = conn.execute(
        "SELECT COALESCE(SUM(total_pagar),0), COUNT(*), "
        "COUNT(DISTINCT id_paciente) "
        "FROM boletas_simples "
        "WHERE fecha_emision >= ? AND fecha_emision <= ?",
        (fecha_ini, fin_completo),
    ).fetchone()
    return row[0], row[1], row[2]


def boletas_rango(conn, fecha_ini, fecha_fin, limit=50):
    """
    Retorna las boletas dentro de un rango con datos del paciente.
    Ordenadas de más reciente a más antigua.
    """
    fin_completo = fecha_fin + " 23:59:59"
    return conn.execute(
        "SELECT b.*, p.nombre_completo FROM boletas_simples b "
        "JOIN pacientes p ON p.id = b.id_paciente "
        "WHERE b.fecha_emision >= ? AND b.fecha_emision <= ? "
        "ORDER BY b.id DESC LIMIT ?",
        (fecha_ini, fin_completo, limit),
    ).fetchall()


def ventas_por_dia(conn, fecha_ini, fecha_fin):
    """
    Retorna lista de (fecha, total) agrupado por día para el gráfico.
    Solo incluye días que tengan al menos una venta.
    """
    fin_completo = fecha_fin + " 23:59:59"
    return conn.execute(
        "SELECT substr(fecha_emision,1,10) AS dia, SUM(total_pagar) AS total "
        "FROM boletas_simples "
        "WHERE fecha_emision >= ? AND fecha_emision <= ? "
        "GROUP BY dia ORDER BY dia",
        (fecha_ini, fin_completo),
    ).fetchall()
