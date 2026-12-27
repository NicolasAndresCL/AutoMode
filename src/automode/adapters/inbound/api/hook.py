"""Traduce el evento PermissionRequest de Claude Code a una solicitud, y la decisión a su respuesta.

Se usa PermissionRequest y no PreToolUse porque solo se dispara cuando iba a aparecer la pregunta.
Contrato: https://code.claude.com/docs/en/hooks. Para que Claude Code pregunte se responde 204: no
existe un valor `ask` en este evento.

Dos herramientas son especiales:
- ExitPlanMode solo acepta un `allow` que devuelva su entrada en `updatedInput`.
- AskUserQuestion no es un sí/no: exige elegir una respuesta, así que nunca se contesta.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from automode.application.servicio import ServicioPermisos
from automode.domain.modelos import Accion, Decision, Solicitud

EVENTO = "PermissionRequest"
RUTA_HOOK = "/hooks/permission"
EXIGE_ELEGIR = "AskUserQuestion"
EXIGE_ENTRADA = "ExitPlanMode"


class EventoPermiso(BaseModel):
    """Campos que se usan del evento; los demás se ignoran para tolerar versiones nuevas."""

    model_config = ConfigDict(extra="ignore")

    hook_event_name: str
    tool_name: str = Field(min_length=1)
    tool_input: dict[str, Any] = Field(default_factory=dict)
    cwd: str = ""
    session_id: str = ""


def construir_respuesta(evento: EventoPermiso, decision: Decision) -> dict[str, Any] | None:
    """Cuerpo que espera Claude Code, o None para que muestre su pregunta."""
    if decision.accion is Accion.PREGUNTAR:
        return None
    if decision.accion is Accion.NEGAR:
        detalle: dict[str, Any] = {
            "behavior": "deny",
            "message": f"AutoMode: {decision.motivo}",
        }
    else:
        detalle = {"behavior": "allow"}
        if evento.tool_name == EXIGE_ENTRADA:
            detalle["updatedInput"] = evento.tool_input
    return {"hookSpecificOutput": {"hookEventName": EVENTO, "decision": detalle}}


def crear_router_hook(servicio: ServicioPermisos) -> APIRouter:
    """Ruta que llama Claude Code; quien la registra le agrega la verificación del token."""
    router = APIRouter()

    @router.post(RUTA_HOOK, response_model=None)
    def permiso(evento: EventoPermiso) -> Response:
        if evento.hook_event_name != EVENTO or evento.tool_name == EXIGE_ELEGIR:
            return Response(status_code=204)
        decision = servicio.resolver(
            Solicitud(
                herramienta=evento.tool_name,
                entrada=evento.tool_input,
                directorio=evento.cwd,
                sesion=evento.session_id,
            )
        )
        cuerpo = construir_respuesta(evento, decision)
        return Response(status_code=204) if cuerpo is None else JSONResponse(cuerpo)

    return router
