"""API HTTP local: atender el hook, cambiar el modo, editar el YAML y leer el historial.

Todo /api y el hook exigen el token en la cabecera X-AutoMode-Token, salvo /api/health.
Sin él, cualquier página abierta en el navegador podría activar `aceptar_todo` llamando a localhost.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from automode import __version__
from automode.adapters.esquemas import ConfiguracionEsquema
from automode.adapters.inbound.api.hook import crear_router_hook
from automode.adapters.outbound.configuracion_yaml import analizar_yaml
from automode.application.servicio import ServicioPermisos
from automode.domain.errores import ConfiguracionInvalidaError
from automode.domain.modelos import Accion, Modo

CABECERA_TOKEN = "X-AutoMode-Token"  # noqa: S105  (es el nombre de la cabecera, no un secreto)


class CambioEstado(BaseModel):
    """Cambio parcial: interruptor, modo o ambos."""

    activo: bool | None = None
    modo: Modo | None = None


class TextoYaml(BaseModel):
    """Configuración completa como texto YAML."""

    contenido: str


class RegistroSalida(BaseModel):
    """Línea del historial."""

    momento: datetime
    herramienta: str
    texto: str
    directorio: str
    sesion: str
    modo: str
    accion: Accion
    motivo: str
    regla: str | None = None


def registrar_api(app: FastAPI, servicio: ServicioPermisos, token: str) -> None:
    """Agrega las rutas y el manejador de errores a la aplicación."""

    def exigir_token(x_automode_token: Annotated[str, Header()] = "") -> None:
        if not secrets.compare_digest(x_automode_token.encode(), token.encode()):
            raise HTTPException(status_code=401, detail="Token ausente o incorrecto")

    publico = APIRouter(prefix="/api")
    privado = APIRouter(prefix="/api", dependencies=[Depends(exigir_token)])

    @publico.get("/health")
    def health() -> dict[str, str]:
        return {"estado": "ok", "version": __version__}

    @privado.get("/config")
    def leer_config() -> ConfiguracionEsquema:
        return ConfiguracionEsquema.desde_dominio(servicio.configuracion())

    @privado.patch("/config")
    def cambiar_estado(cambio: CambioEstado) -> ConfiguracionEsquema:
        return ConfiguracionEsquema.desde_dominio(
            servicio.cambiar_estado(activo=cambio.activo, modo=cambio.modo)
        )

    @privado.get("/config/yaml")
    def leer_yaml() -> TextoYaml:
        return TextoYaml(contenido=servicio.configuracion_texto())

    @privado.put("/config/yaml")
    def guardar_yaml(texto: TextoYaml) -> ConfiguracionEsquema:
        return ConfiguracionEsquema.desde_dominio(
            servicio.reemplazar(analizar_yaml(texto.contenido))
        )

    @privado.get("/historial")
    def historial(limite: Annotated[int, Query(ge=1, le=1000)] = 100) -> list[RegistroSalida]:
        return [
            RegistroSalida.model_validate(r, from_attributes=True)
            for r in servicio.historial(limite)
        ]

    @app.exception_handler(ConfiguracionInvalidaError)
    def configuracion_invalida(_: Request, error: ConfiguracionInvalidaError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(error)})

    app.include_router(publico)
    app.include_router(privado)
    app.include_router(crear_router_hook(servicio), dependencies=[Depends(exigir_token)])
