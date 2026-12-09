"""Configuración por variables de entorno (nunca secretos en el código)."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    """Ajustes de la aplicación, cargados desde el entorno o ``.env``."""

    model_config = SettingsConfigDict(env_prefix="CRM_", env_file=".env")

    database_url: str = "sqlite:///./crm.db"
    usuario: str = "admin"
    clave: str = "admin1234"
    puerto: int = 8000
    nombre_empresa: str = "Mi Pyme"


ajustes = Ajustes()
