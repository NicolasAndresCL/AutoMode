"""Cliente HTTP de la API de AutoMode, el único canal del panel hacia la aplicación.

El panel consume la API como cualquier cliente externo, así no puede saltarse el token ni las
validaciones. Todo fallo (red, estado no 2xx o respuesta con otra forma) llega como `ErrorApi` con
un mensaje listo para mostrar, para que la interfaz tenga un solo caso que atender.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import TypeAdapter, ValidationError

from automode.adapters.esquemas import ConfiguracionEsquema
from automode.domain.modelos import Modo

_REGISTROS = TypeAdapter(list[dict[str, Any]])


class ErrorApi(Exception):  # noqa: N818  (nombre del contrato, en español)
    """La API no respondió como se esperaba. `estado` es None si no hubo respuesta HTTP."""

    def __init__(self, mensaje: str, estado: int | None = None) -> None:
        super().__init__(mensaje)
        self.estado = estado


def _detalle(respuesta: httpx.Response) -> str:
    """Extrae el `detail` de FastAPI, que puede ser un texto o una lista de errores."""
    try:
        detalle = respuesta.json()["detail"]
    except ValueError, KeyError, TypeError:
        return f"La API respondió con el estado {respuesta.status_code}"
    if isinstance(detalle, list):
        return "; ".join(str(e.get("msg", e)) if isinstance(e, dict) else str(e) for e in detalle)
    return str(detalle)


class ClienteApi:
    """Operaciones de la API que usa el panel."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def leer_config(self) -> ConfiguracionEsquema:
        """Configuración vigente."""
        return self._configuracion(await self._pedir("GET", "/api/config"))

    async def cambiar_estado(
        self, *, activo: bool | None = None, modo: Modo | None = None
    ) -> ConfiguracionEsquema:
        """Cambia solo lo que se indica."""
        cambio: dict[str, Any] = {}
        if activo is not None:
            cambio["activo"] = activo
        if modo is not None:
            cambio["modo"] = modo.value
        return self._configuracion(await self._pedir("PATCH", "/api/config", json=cambio))

    async def leer_yaml(self) -> str:
        """Configuración completa como texto."""
        datos = await self._pedir("GET", "/api/config/yaml")
        if isinstance(datos, dict) and isinstance(datos.get("contenido"), str):
            return str(datos["contenido"])
        raise ErrorApi("La API devolvió un YAML con un formato inesperado")

    async def guardar_yaml(self, contenido: str) -> ConfiguracionEsquema:
        """Reemplaza la configuración completa."""
        return self._configuracion(
            await self._pedir("PUT", "/api/config/yaml", json={"contenido": contenido})
        )

    async def historial(self, limite: int = 100) -> list[dict[str, Any]]:
        """Últimas decisiones, la más nueva primero."""
        datos = await self._pedir("GET", "/api/historial", params={"limite": limite})
        try:
            return _REGISTROS.validate_python(datos)
        except ValidationError as error:
            raise ErrorApi("La API devolvió un historial con un formato inesperado") from error

    async def _pedir(self, metodo: str, ruta: str, **opciones: Any) -> Any:
        try:
            respuesta = await self._http.request(metodo, ruta, **opciones)
        except httpx.HTTPError as error:
            raise ErrorApi(f"No se pudo conectar con la API ({type(error).__name__})") from error
        if not respuesta.is_success:
            raise ErrorApi(_detalle(respuesta), respuesta.status_code)
        try:
            return respuesta.json()
        except ValueError as error:
            raise ErrorApi("La API devolvió una respuesta que no es JSON") from error

    @staticmethod
    def _configuracion(datos: Any) -> ConfiguracionEsquema:
        try:
            return ConfiguracionEsquema.model_validate(datos)
        except ValidationError as error:
            raise ErrorApi("La API devolvió una configuración con un formato inesperado") from error
