"""Configuración leída del entorno. Un solo lugar donde mirar qué se puede tocar."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
RAIZ = BASE_DIR.parent

load_dotenv(RAIZ / ".env")


def _bool(nombre: str, defecto: bool = False) -> bool:
    return os.getenv(nombre, str(defecto)).strip().lower() in ("1", "true", "si", "sí", "yes")


def _mapa(nombre: str, defecto: str = "") -> dict[str, str]:
    """Lee un mapa 'a:b,c:d' del entorno, respetando el orden."""
    salida: dict[str, str] = {}
    for par in os.getenv(nombre, defecto).split(","):
        if ":" in par:
            clave, valor = par.split(":", 1)
            if clave.strip():
                salida[clave.strip()] = valor.strip()
    return salida


def _lista(nombre: str) -> set[str]:
    return {s.strip().lower() for s in os.getenv(nombre, "").split(",") if s.strip()}


@dataclass(frozen=True)
class Config:
    # --- Oracle del ERP (igual que Informar CPE) ---
    # ORACLE_DSN tiene la forma host:puerto/service_name.
    oracle_dsn: str = os.getenv("ORACLE_DSN", "").strip()
    oracle_usuario: str = os.getenv("ORACLE_USUARIO", "").strip()
    oracle_clave: str = os.getenv("ORACLE_PASSWORD", "")
    # Un esquema por sociedad: ESQUEMA:Nombre. Cada uno es una planilla aparte:
    # los contratos de una sociedad nunca se mezclan con los de otra.
    oracle_esquemas: dict[str, str] = field(default_factory=lambda: _mapa(
        "ORACLE_ESQUEMAS", "SYSADMIN:Rivara,SYSADMIN_ELN:La Tranquera Verde"))
    # Solo si el Instant Client no está registrado con ldconfig (en la imagen sí).
    oracle_lib_dir: str = os.getenv("ORACLE_LIB_DIR", "").strip()
    # Desde qué fecha de contrato se traen (CNT_FECHA >= ...). AAAA-MM-DD.
    contratos_desde: str = os.getenv("CONTRATOS_DESDE", "2024-01-01").strip()

    # --- Datos propios de la app (SQLite en /data = /storage/contratos) ---
    db_path: Path = Path(os.getenv("DB_PATH", "/data/contratos.db"))
    # Cuántas versiones anteriores se guardan por sociedad, para volver atrás.
    versiones_guardadas: int = int(os.getenv("VERSIONES_GUARDADAS", "200"))

    # --- Sesión compartida con el portal ---
    # El MISMO valor que el .env del portal: valida la cookie rivara_he.
    jwt_secret: str = os.getenv("JWT_SECRET", "").strip()
    # Cómo llega el CONTENEDOR al portal, para preguntarle si el usuario tiene
    # esta app habilitada (GET /api/auth/me).
    portal_url: str = os.getenv("PORTAL_URL", "http://host.docker.internal:1003").strip().rstrip("/")
    # Puerto del portal para el enlace «Volver al portal» (el host lo pone el navegador).
    portal_puerto: int = int(os.getenv("PORTAL_PUERTO", "1003"))
    # Id con el que se dio de alta la app en el portal.
    app_id: str = os.getenv("APP_ID", "gestion-de-contratos").strip()
    # Mails que pueden modificar, además de los administradores del portal.
    editores: set[str] = field(default_factory=lambda: _lista("EDITORES"))
    # Solo para desarrollo local: saltea el control de sesión.
    auth_desactivada: bool = _bool("AUTH_DESACTIVADA", False)

    @property
    def fecha_desde(self) -> date:
        return date.fromisoformat(self.contratos_desde)

    @property
    def oracle_listo(self) -> bool:
        return not self.problemas_oracle()

    def problemas_oracle(self) -> list[str]:
        faltan = []
        if not self.oracle_dsn:
            faltan.append("ORACLE_DSN (host:puerto/service_name)")
        if not self.oracle_usuario:
            faltan.append("ORACLE_USUARIO")
        if not self.oracle_clave:
            faltan.append("ORACLE_PASSWORD")
        if not self.oracle_esquemas:
            faltan.append("ORACLE_ESQUEMAS (formato ESQUEMA:Nombre,OTRO:Nombre)")
        return [f"Falta {f} en el .env" for f in faltan]

    def validar(self) -> list[str]:
        """Lista de problemas de configuración (vacía si está todo)."""
        problemas = self.problemas_oracle()
        try:
            self.fecha_desde
        except ValueError:
            problemas.append(f"CONTRATOS_DESDE tiene que ser AAAA-MM-DD, no «{self.contratos_desde}»")
        if not self.auth_desactivada and not self.jwt_secret:
            problemas.append("Falta JWT_SECRET (el mismo del portal) o AUTH_DESACTIVADA=true")
        return problemas


config = Config()
