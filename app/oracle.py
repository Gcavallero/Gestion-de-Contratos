"""Lectura de los contratos de venta del ERP (Oracle).

Mismo esquema que Informar CPE (app/oracle.py de Rivara-Interfaz-InformarCPE):

- La base es Oracle 11.2, así que hace falta el modo "thick" de python-oracledb
  (el modo "thin" pide 12.1 o posterior). El Instant Client va en la imagen.
- Las sociedades son esquemas distintos de la misma base: una sola conexión las
  lee a todas. El esquema no se puede pasar por parámetro, así que el nombre se
  valida contra ORACLE_ESQUEMAS antes de interpolarlo. Nunca viene de la pantalla.
- Los valores van siempre por bind variables.

A diferencia de Informar CPE, acá cada esquema se consulta por separado y el
resultado no se mezcla: cada sociedad es una planilla distinta.
"""

from __future__ import annotations

import logging
import threading
from datetime import date, datetime
from decimal import Decimal

from .config import BASE_DIR, config

log = logging.getLogger(__name__)

_inicializado = False
_candado = threading.Lock()

def _leer_sql(nombre: str) -> str:
    """El .sql sin los comentarios (mencionan :desde y no son binds) ni el ';'."""
    texto = (BASE_DIR / "consultas" / nombre).read_text(encoding="utf-8")
    lineas = [l for l in texto.splitlines() if not l.lstrip().startswith("--")]
    return "\n".join(lineas).strip().rstrip(";")


CONSULTA_CONTRATOS = _leer_sql("contratos_pendientes.sql")


class ErrorOracle(RuntimeError):
    pass


def _inicializar() -> None:
    """Carga el Instant Client. Una sola vez por proceso: oracledb falla si se
    llama dos veces."""
    global _inicializado
    with _candado:
        if _inicializado:
            return
        import oracledb

        try:
            if config.oracle_lib_dir:
                oracledb.init_oracle_client(lib_dir=config.oracle_lib_dir)
            else:
                # En Linux las librerías se encuentran por ldconfig, no por
                # lib_dir: el Dockerfile las registra en /etc/ld.so.conf.d.
                oracledb.init_oracle_client()
        except Exception as error:  # ya inicializado, o falta el Instant Client
            if "DPI-1047" in str(error):
                raise ErrorOracle(
                    "No se encuentra el Oracle Instant Client en el contenedor. "
                    f"Revisá el Dockerfile y ORACLE_LIB_DIR. Detalle: {error}"
                ) from error
            log.info("init_oracle_client: %s", error)
        _inicializado = True


def conectar():
    import oracledb

    problemas = config.problemas_oracle()
    if problemas:
        raise ErrorOracle(" · ".join(problemas))
    _inicializar()
    try:
        return oracledb.connect(
            user=config.oracle_usuario,
            password=config.oracle_clave,
            dsn=config.oracle_dsn,
        )
    except Exception as error:
        raise ErrorOracle(f"No se pudo conectar a Oracle ({config.oracle_dsn}): {error}") from error


def probar() -> str:
    """Conecta y devuelve la versión del servidor."""
    with conectar() as cn:
        return cn.version


def esquema_valido(esquema: str) -> str:
    """El nombre se interpola en el SQL: solo se aceptan los del .env."""
    if esquema not in config.oracle_esquemas:
        raise ErrorOracle(f"Esquema desconocido: {esquema!r}. Revisá ORACLE_ESQUEMAS en el .env.")
    return esquema


def filas_contratos(esquema: str) -> list[dict]:
    """Las filas crudas de la consulta (una por contrato y carta de porte)."""
    esquema = esquema_valido(esquema)
    sql = CONSULTA_CONTRATOS.format(esquema=esquema)
    with conectar() as cn:
        cur = cn.cursor()
        cur.execute(sql, {"desde": datetime.combine(config.fecha_desde, datetime.min.time())})
        columnas = [d[0].lower() for d in cur.description]
        filas = [dict(zip(columnas, fila)) for fila in cur]
    log.info("Oracle %s: %s filas de contratos pendientes", esquema, len(filas))
    return filas


# ---------------------------------------------------------------------------
# De filas del ERP a contratos con el formato de la planilla
# ---------------------------------------------------------------------------

def _texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    if isinstance(valor, Decimal) and valor == valor.to_integral_value():
        valor = int(valor)
    return str(valor).strip()


def _numero(valor) -> float:
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return 0.0


def _fecha(valor) -> str:
    if isinstance(valor, (datetime, date)):
        return valor.strftime("%Y-%m-%d")
    return ""


def _periodo(desde, hasta) -> str:
    """'01/03/2026 al 30/04/2026', como se escribe en la planilla."""
    a, b = _fecha(desde), _fecha(hasta)
    fmt = lambda iso: f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"  # noqa: E731
    if a and b:
        return fmt(a) if a == b else f"{fmt(a)} al {fmt(b)}"
    return fmt(a or b) if (a or b) else ""


def contratos(esquema: str) -> list[dict]:
    """Los contratos pendientes del esquema, agrupados, con las CPE de cada uno.

    Los nombres de los campos son los de la planilla (index.html, FIELDS), así
    el front los compara igual que si vinieran de un Excel.
    """
    por_numero: dict[str, dict] = {}
    for f in filas_contratos(esquema):
        numero = _texto(f.get("cnt_numero"))
        if not numero:
            continue
        c = por_numero.get(numero)
        if c is None:
            c = por_numero[numero] = {
                "key": str(int(numero)) if numero.isdigit() else numero.upper(),
                "nro": int(numero) if numero.isdigit() else None,
                "nroTxt": numero,
                "fecha": _fecha(f.get("cnt_fecha")),
                "grano": _texto(f.get("especie_descripcion")) or _texto(f.get("cnt_especie")),
                "corredor": _texto(f.get("corredor_nombre")),
                "ctoExterno": _texto(f.get("cnt_contrato_corredor")),
                "destino": _texto(f.get("comprador_nombre")),
                "locDestino": _texto(f.get("destino_descripcion")),
                "kgContratados": _numero(f.get("cnt_kilos_promedio")),
                "kgEntregados": _numero(f.get("total_kilos_netos")),
                "entrega": _periodo(f.get("cnt_fecha_desde_entregas"), f.get("cnt_fecha_hasta_entregas")),
                "cosecha": _texto(f.get("cnt_cosecha")),
                "procedencia": _texto(f.get("procedencia_descripcion")),
                "moneda": _texto(f.get("cnt_moneda")),
                "cpes": [],
            }
        cpe = _texto(f.get("apc_numero_carta_porte"))
        if cpe:
            c["cpes"].append({"cpe": cpe, "kg": _numero(f.get("kilos_netos_cpe"))})
    salida = [c for c in por_numero.values() if c["nro"] is not None]
    descartados = len(por_numero) - len(salida)
    if descartados:
        log.warning("Oracle %s: %s contratos con número no numérico, ignorados", esquema, descartados)
    return salida
