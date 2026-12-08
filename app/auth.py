"""Sesión del portal (Rivara-Intranet).

Mismo criterio que Movimiento de granos (server/src/auth.js):

1. La cookie `rivara_he` es un JWT HS256 firmado con el JWT_SECRET del portal.
   Por RFC 6265 la cookie que el portal setea en :1003 llega igual a este puerto.
2. La firma dice QUIÉN es, pero no si tiene ESTA app habilitada: eso lo sabe el
   portal, así que se le pregunta a su /api/auth/me con la misma cookie y se
   mira si APP_ID está en la lista. Ocultar la tarjeta en el portal no protege
   nada: el control tiene que estar acá.
3. Si el portal no responde, no se deja entrar (falla cerrada).
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

import jwt
import requests
from fastapi import HTTPException, Request

from .config import config

log = logging.getLogger(__name__)

COOKIE_SESION = "rivara_he"
CACHE_SEGUNDOS = 60

_cache: dict[str, tuple[float, dict]] = {}
_candado = threading.Lock()


@dataclass(frozen=True)
class Usuario:
    id: str
    nombre: str
    email: str
    es_admin: bool
    puede_editar: bool

    def publico(self) -> dict:
        return {"nombre": self.nombre, "email": self.email,
                "esAdmin": self.es_admin, "puedeEditar": self.puede_editar}


def _consultar_portal(token: str) -> dict:
    ahora = time.monotonic()
    with _candado:
        previo = _cache.get(token)
        if previo and previo[0] > ahora:
            return previo[1]
    try:
        r = requests.get(f"{config.portal_url}/api/auth/me",
                         cookies={COOKIE_SESION: token}, timeout=5)
        if r.status_code == 401:
            resultado = {"estado": "sin-sesion"}
        elif not r.ok:
            resultado = {"estado": "portal-caido", "detalle": f"HTTP {r.status_code}"}
        else:
            datos = r.json()
            habilitada = any(a.get("id") == config.app_id for a in datos.get("apps") or [])
            resultado = {"estado": "ok" if habilitada else "sin-permiso",
                         "usuario": datos.get("usuario") or {}}
    except (requests.RequestException, ValueError) as error:
        resultado = {"estado": "portal-caido", "detalle": str(error)}

    # Un portal caído no se cachea: apenas vuelva, se reintenta.
    if resultado["estado"] != "portal-caido":
        with _candado:
            _cache[token] = (ahora + CACHE_SEGUNDOS, resultado)
            if len(_cache) > 500:
                for k in [k for k, (hasta, _) in _cache.items() if hasta < ahora]:
                    _cache.pop(k, None)
    return resultado


def usuario_de(request: Request) -> Usuario:
    """El usuario de la sesión, o HTTPException 401/403/503."""
    if config.auth_desactivada:
        return Usuario("dev", "Desarrollo", "dev@localhost", True, True)

    token = request.cookies.get(COOKIE_SESION)
    if not token or not config.jwt_secret:
        raise HTTPException(status_code=401, detail="sin-sesion")
    try:
        payload = jwt.decode(token, config.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="sin-sesion")

    portal = _consultar_portal(token)
    if portal["estado"] == "sin-sesion":
        raise HTTPException(status_code=401, detail="sin-sesion")
    if portal["estado"] == "portal-caido":
        log.error("No se pudo consultar el portal en %s: %s", config.portal_url, portal.get("detalle"))
        raise HTTPException(status_code=503, detail="portal-caido")
    if portal["estado"] == "sin-permiso":
        raise HTTPException(status_code=403, detail="sin-permiso")

    u = portal.get("usuario") or {}
    email = str(u.get("email") or payload.get("email") or "").lower()
    es_admin = bool(u.get("esAdmin", payload.get("role") == "ADMIN"))
    return Usuario(
        id=str(u.get("id") or payload.get("sub") or ""),
        nombre=str(u.get("nombre") or payload.get("name") or email),
        email=email,
        es_admin=es_admin,
        puede_editar=es_admin or email in config.editores,
    )


def url_portal(request: Request) -> str:
    """El portal, con el host por el que entró el navegador (funciona por IP y por nombre)."""
    host = request.url.hostname
    return f"{request.url.scheme}://{host}:{config.portal_puerto}/" if host else "/"
