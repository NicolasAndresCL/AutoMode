"""Ajustes del proceso, leídos del entorno con prefijo AUTOMODE_ o de ~/.automode/.env.

El .env tiene ruta fija: si dependiera de la carpeta actual, `iniciar` e `instalar-hook` lanzados
desde lugares distintos usarían puertos distintos.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import secrets
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    """Dónde escucha AutoMode y dónde guarda sus archivos."""

    model_config = SettingsConfigDict(
        env_prefix="AUTOMODE_", env_file=Path.home() / ".automode" / ".env", extra="ignore"
    )

    puerto: int = Field(default=8765, ge=1, le=65535)
    directorio: Path = Field(default_factory=lambda: Path.home() / ".automode")

    @property
    def ruta_configuracion(self) -> Path:
        """YAML con el modo y las reglas."""
        return self.directorio / "config.yaml"

    @property
    def ruta_historial(self) -> Path:
        """Decisiones en JSON Lines."""
        return self.directorio / "historial.jsonl"

    @property
    def ruta_token(self) -> Path:
        """Token local que comparten la API, el panel y el hook."""
        return self.directorio / "token"

    def obtener_token(self) -> str:
        """Lee el token o lo crea la primera vez."""
        if self.ruta_token.exists():
            token = self.ruta_token.read_text(encoding="utf-8").strip()
            if token:
                return token
        token = secrets.token_urlsafe(32)
        self.directorio.mkdir(parents=True, exist_ok=True)
        self.ruta_token.write_text(token, encoding="utf-8")
        return token
