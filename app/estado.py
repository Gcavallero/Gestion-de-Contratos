"""Los datos de la planilla, guardados en SQLite (/data = /storage/contratos).

Antes vivían en el localStorage de cada navegador. Ahora hay un documento por
sociedad (esquema) con todo lo que la planilla agrega al ERP: condición,
empresa, observaciones, estado de cumplido e historial.

Control de concurrencia optimista: cada guardado trae la versión que leyó el
navegador; si otro usuario guardó en el medio, se rechaza (409) y el navegador
recarga. Cada versión reemplazada queda en la tabla `versiones`, así que
cualquier cambio (incluso "Borrar todos los datos") se puede deshacer.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime

from .config import config

MAX_BYTES = 20 * 1024 * 1024
_candado = threading.Lock()


class Conflicto(Exception):
    """Otro usuario guardó después de que este navegador leyó."""


def _conexion() -> sqlite3.Connection:
    config.db_path.parent.mkdir(parents=True, exist_ok=True)
    cn = sqlite3.connect(config.db_path, timeout=15, isolation_level=None)
    cn.execute("PRAGMA journal_mode=WAL")
    cn.execute("PRAGMA busy_timeout=15000")
    return cn


@contextmanager
def _abrir():
    """sqlite3.Connection como context manager no cierra la conexión: esto sí."""
    global _listo
    cn = _conexion()
    try:
        if not _listo:
            _crear_tablas(cn)
            _listo = True
        yield cn
    finally:
        cn.close()


_listo = False


def inicializar() -> None:
    with _abrir():
        pass


def _crear_tablas(cn: sqlite3.Connection) -> None:
    cn.executescript("""
            CREATE TABLE IF NOT EXISTS estado (
                esquema     TEXT PRIMARY KEY,
                version     INTEGER NOT NULL,
                datos       TEXT NOT NULL,
                usuario     TEXT,
                actualizado TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS versiones (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                esquema     TEXT NOT NULL,
                version     INTEGER NOT NULL,
                datos       TEXT NOT NULL,
                usuario     TEXT,
                actualizado TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS versiones_esquema ON versiones (esquema, version);
        """)


def leer(esquema: str) -> dict:
    with _abrir() as cn:
        fila = cn.execute(
            "SELECT version, datos, usuario, actualizado FROM estado WHERE esquema = ?", (esquema,)
        ).fetchone()
    if not fila:
        return {"version": 0, "datos": None, "usuario": None, "actualizado": None}
    return {"version": fila[0], "datos": json.loads(fila[1]), "usuario": fila[2], "actualizado": fila[3]}


def validar(datos) -> str:
    """Devuelve el JSON normalizado o levanta ValueError."""
    if not isinstance(datos, dict) or not isinstance(datos.get("contracts"), dict):
        raise ValueError("Los datos no tienen el formato de la planilla (falta 'contracts').")
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    if len(texto.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Los datos superan el tamaño máximo permitido.")
    return texto


def guardar(esquema: str, version_leida: int, datos: dict, usuario: str) -> int:
    texto = validar(datos)
    ahora = datetime.now().isoformat(timespec="seconds")
    with _candado, _abrir() as cn:
        cn.execute("BEGIN IMMEDIATE")
        try:
            fila = cn.execute(
                "SELECT version, datos, usuario, actualizado FROM estado WHERE esquema = ?", (esquema,)
            ).fetchone()
            actual = fila[0] if fila else 0
            if actual != version_leida:
                raise Conflicto(actual)
            if fila:
                cn.execute(
                    "INSERT INTO versiones (esquema, version, datos, usuario, actualizado) VALUES (?,?,?,?,?)",
                    (esquema, fila[0], fila[1], fila[2], fila[3]),
                )
            nueva = actual + 1
            cn.execute(
                "INSERT INTO estado (esquema, version, datos, usuario, actualizado) VALUES (?,?,?,?,?) "
                "ON CONFLICT(esquema) DO UPDATE SET version=excluded.version, datos=excluded.datos, "
                "usuario=excluded.usuario, actualizado=excluded.actualizado",
                (esquema, nueva, texto, usuario, ahora),
            )
            if config.versiones_guardadas > 0:
                cn.execute(
                    "DELETE FROM versiones WHERE esquema = ? AND id NOT IN ("
                    " SELECT id FROM versiones WHERE esquema = ? ORDER BY id DESC LIMIT ?)",
                    (esquema, esquema, config.versiones_guardadas),
                )
            cn.execute("COMMIT")
        except BaseException:
            cn.execute("ROLLBACK")
            raise
    return nueva


def versiones(esquema: str, limite: int = 50) -> list[dict]:
    with _abrir() as cn:
        filas = cn.execute(
            "SELECT version, usuario, actualizado, length(datos) FROM versiones "
            "WHERE esquema = ? ORDER BY id DESC LIMIT ?", (esquema, limite),
        ).fetchall()
    return [{"version": v, "usuario": u, "actualizado": a, "bytes": b} for v, u, a, b in filas]


def leer_version(esquema: str, version: int) -> dict | None:
    with _abrir() as cn:
        fila = cn.execute(
            "SELECT datos FROM versiones WHERE esquema = ? AND version = ? ORDER BY id DESC LIMIT 1",
            (esquema, version),
        ).fetchone()
    return json.loads(fila[0]) if fila else None


def escribible() -> str | None:
    """None si la base se puede abrir y escribir; si no, el error."""
    try:
        with _abrir() as cn:
            cn.execute("CREATE TABLE IF NOT EXISTS _salud (x INTEGER)")
        return None
    except Exception as error:  # noqa: BLE001
        return f"No se puede escribir {config.db_path}: {error}"
