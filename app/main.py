"""Gestión de Contratos de Granos — app de la intranet Rivara.

Los contratos de venta salen del ERP (Oracle, una consulta por sociedad) y lo
que agrega la planilla (condición, empresa, observaciones, cumplidos e
historial) se guarda en SQLite. El front es la misma planilla de siempre
(app/static/index.html); acá están la sesión del portal, la consulta al ERP
y el guardado.
"""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import estado, oracle
from .auth import Usuario, url_portal, usuario_de
from .config import BASE_DIR, config

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger(__name__)

STATIC = BASE_DIR / "static"


@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    try:
        estado.inicializar()
    except Exception as error:  # noqa: BLE001 — /salud lo reporta
        log.error("No se pudo inicializar la base: %s", error)
    for problema in config.validar():
        log.warning("Configuración: %s", problema)
    yield


app = FastAPI(title="Gestión de Contratos", lifespan=ciclo_de_vida, docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _esquema(esquema: str) -> str:
    if esquema not in config.oracle_esquemas:
        raise HTTPException(status_code=404, detail="Sociedad desconocida")
    return esquema


def _editor(request: Request) -> Usuario:
    usuario = usuario_de(request)
    if not usuario.puede_editar:
        raise HTTPException(status_code=403, detail="solo-editores")
    return usuario


# ---------------------------------------------------------------------------
# Página
# ---------------------------------------------------------------------------

PAGINA_ERROR = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Gestión de Contratos</title>
<style>body{{font:15px system-ui,sans-serif;background:#F4F3EC;color:#23301F;display:grid;place-items:center;min-height:90vh;margin:0}}
div{{background:#fff;border-radius:14px;padding:28px 32px;box-shadow:0 2px 10px rgba(35,48,31,.08);max-width:460px}}
a{{color:#3c5a32}}</style></head><body><div><h2>{titulo}</h2><p>{texto}</p>
<p><a href="{portal}">Volver al portal</a></p></div></body></html>"""


@app.get("/", response_class=HTMLResponse)
def inicio(request: Request):
    portal = url_portal(request)
    try:
        usuario_de(request)
    except HTTPException as error:
        if error.status_code == 401:
            return RedirectResponse(portal, status_code=303)
        if error.status_code == 403:
            return HTMLResponse(PAGINA_ERROR.format(
                titulo="Sin acceso", portal=portal,
                texto="Tu usuario no tiene habilitada <b>Gestión de Contratos</b>. "
                      "Pedíselo a un administrador del portal."), status_code=403)
        return HTMLResponse(PAGINA_ERROR.format(
            titulo="El portal no responde", portal=portal,
            texto="No se pudo verificar tu sesión con el portal. Probá de nuevo en un momento."),
            status_code=503)
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

@app.get("/api/sesion")
def sesion(request: Request):
    usuario = usuario_de(request)
    return {
        "usuario": usuario.publico(),
        "sociedades": [{"esquema": e, "nombre": n} for e, n in config.oracle_esquemas.items()],
        "portal": url_portal(request),
        "erp": {"listo": config.oracle_listo, "desde": config.contratos_desde},
    }


@app.get("/api/estado/{esquema}")
def leer_estado(request: Request, esquema: str):
    usuario_de(request)
    return estado.leer(_esquema(esquema))


@app.put("/api/estado/{esquema}")
async def guardar_estado(request: Request, esquema: str):
    usuario = await run_in_threadpool(_editor, request)
    esquema = _esquema(esquema)
    try:
        cuerpo = json.loads(await request.body())
        version = int(cuerpo["version"])
        datos = cuerpo["datos"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(status_code=400, detail="Cuerpo inválido: se espera {version, datos}")
    try:
        nueva = await run_in_threadpool(estado.guardar, esquema, version, datos, usuario.email or usuario.nombre)
    except estado.Conflicto as conflicto:
        return JSONResponse({"error": "conflicto", "version": conflicto.args[0]}, status_code=409)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return {"version": nueva}


@app.get("/api/estado/{esquema}/versiones")
def listar_versiones(request: Request, esquema: str):
    _editor(request)
    return estado.versiones(_esquema(esquema))


@app.get("/api/estado/{esquema}/versiones/{version}")
def bajar_version(request: Request, esquema: str, version: int):
    """Una versión anterior completa, en el mismo formato que el respaldo .json."""
    _editor(request)
    datos = estado.leer_version(_esquema(esquema), version)
    if datos is None:
        raise HTTPException(status_code=404, detail="No existe esa versión")
    nombre = f"contratos_{esquema}_v{version}.json"
    return JSONResponse(datos, headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


@app.get("/api/erp/{esquema}")
def contratos_erp(request: Request, esquema: str):
    """Los contratos de venta pendientes de esa sociedad, tal como están en el ERP."""
    usuario = usuario_de(request)
    esquema = _esquema(esquema)
    try:
        contratos = oracle.contratos(esquema)
    except oracle.ErrorOracle as error:
        raise HTTPException(status_code=502, detail=str(error))
    except Exception as error:  # noqa: BLE001 — errores de Oracle (ORA-xxxxx)
        log.exception("Consulta de contratos %s", esquema)
        raise HTTPException(status_code=502, detail=f"Error consultando el ERP: {error}")
    log.info("ERP %s: %s contratos pendientes (pedido por %s)", esquema, len(contratos), usuario.email)
    return {
        "esquema": esquema,
        "sociedad": config.oracle_esquemas[esquema],
        "consultado": datetime.now().isoformat(timespec="seconds"),
        "desde": config.contratos_desde,
        "contratos": contratos,
    }


@app.get("/api/erp-prueba")
def erp_prueba(request: Request):
    """Para verificar la conexión a Oracle después de desplegar (solo admins)."""
    if not usuario_de(request).es_admin:
        raise HTTPException(status_code=403, detail="solo-admins")
    try:
        return {"ok": True, "version_oracle": oracle.probar()}
    except Exception as error:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": str(error)}, status_code=502)


@app.get("/salud")
def salud():
    """Healthcheck del contenedor: 503 si falta configuración o no se puede
    escribir la base. No consulta Oracle: el healthcheck corre cada 30 s."""
    problemas = config.validar()
    error_db = estado.escribible()
    if error_db:
        problemas.append(error_db)
    cuerpo = {"estado": "ok" if not problemas else "configuracion incompleta", "problemas": problemas}
    return JSONResponse(cuerpo, status_code=200 if not problemas else 503)
