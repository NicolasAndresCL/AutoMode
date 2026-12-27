"""Arma la aplicación: une repositorios, casos de uso, API y panel en un solo proceso.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
from fastapi import FastAPI, Request, Response
from nicegui import ui
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.trustedhost import TrustedHostMiddleware

from automode import __version__
from automode.adapters.inbound.api.rutas import CABECERA_TOKEN, registrar_api
from automode.adapters.inbound.ui.cliente import ClienteApi
from automode.adapters.inbound.ui.panel import crear_panel
from automode.adapters.outbound.configuracion_yaml import ConfiguracionYaml
from automode.adapters.outbound.historial_jsonl import HistorialJsonl
from automode.application.servicio import ServicioPermisos
from automode.infra.ajustes import Ajustes


async def _impedir_marcos(request: Request, siguiente: RequestResponseEndpoint) -> Response:
    """Evita que otra web incruste el panel y consiga un clic en `aceptar_todo`."""
    respuesta = await siguiente(request)
    respuesta.headers["X-Frame-Options"] = "DENY"
    respuesta.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    return respuesta


def crear_api(ajustes: Ajustes) -> FastAPI:
    """API sin panel. Solo acepta Host local, para frenar el DNS rebinding."""
    app = FastAPI(title="AutoMode", version=__version__)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.middleware("http")(_impedir_marcos)
    servicio = ServicioPermisos(
        ConfiguracionYaml(ajustes.ruta_configuracion),
        HistorialJsonl(ajustes.ruta_historial),
        lambda: datetime.now(UTC),
    )
    registrar_api(app, servicio, ajustes.obtener_token())
    return app


def crear_aplicacion(ajustes: Ajustes) -> FastAPI:
    """API más panel en `/`. El panel consume la API por HTTP, como cualquier cliente."""
    app = crear_api(ajustes)
    cliente = ClienteApi(
        httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{ajustes.puerto}",
            headers={CABECERA_TOKEN: ajustes.obtener_token()},
            timeout=5,
            trust_env=False,  # un proxy corporativo no debe recibir el tráfico local
        )
    )
    ui.run_with(app, root=crear_panel(cliente), title="AutoMode", language="es")
    return app
