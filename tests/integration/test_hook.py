"""Congela el contrato del hook PermissionRequest de extremo a extremo.

Regresiones que evita: un JSON que Claude Code no entienda, contestar AskUserQuestion, perder la
entrada de ExitPlanMode, o que una configuración rota o un historial que falla cambien la respuesta.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.trustedhost import TrustedHostMiddleware

from automode.infra.ajustes import Ajustes

RUTA = "/hooks/permission"


def _app(ajustes: Ajustes) -> FastAPI:
    try:
        from automode.infra.aplicacion import crear_api
    except ModuleNotFoundError as error:
        if not (error.name or "").startswith("automode.adapters.inbound.ui"):
            raise
    else:
        return crear_api(ajustes)

    from automode.adapters.inbound.api.rutas import registrar_api
    from automode.adapters.outbound.configuracion_yaml import ConfiguracionYaml
    from automode.adapters.outbound.historial_jsonl import HistorialJsonl
    from automode.application.servicio import ServicioPermisos

    app = FastAPI()
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    servicio = ServicioPermisos(
        ConfiguracionYaml(ajustes.ruta_configuracion),
        HistorialJsonl(ajustes.ruta_historial),
        lambda: datetime.now(UTC),
    )
    registrar_api(app, servicio, ajustes.obtener_token())
    return app


@pytest.fixture
def ajustes(tmp_path: Path) -> Ajustes:
    return Ajustes(directorio=tmp_path)


@pytest.fixture
def cliente(ajustes: Ajustes) -> Iterator[TestClient]:
    with TestClient(
        _app(ajustes), base_url="http://127.0.0.1", raise_server_exceptions=False
    ) as prueba:
        prueba.headers["X-AutoMode-Token"] = ajustes.obtener_token()
        yield prueba


def _configurar(ajustes: Ajustes, texto: str) -> None:
    ajustes.ruta_configuracion.write_text(texto, encoding="utf-8")


def _evento(herramienta: str = "Bash", **extra: Any) -> dict[str, Any]:
    return {
        "hook_event_name": "PermissionRequest",
        "tool_name": herramienta,
        "tool_input": {"command": "ls"},
        "cwd": "C:/x",
        "session_id": "s",
    } | extra


def test_allow_exacto_y_tolera_campos_desconocidos(cliente: TestClient, ajustes: Ajustes) -> None:
    _configurar(ajustes, "modo: aceptar_todo")

    respuesta = cliente.post(RUTA, json=_evento(campo_nuevo={"x": 1}, permission_mode="default"))

    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "hookSpecificOutput": {
            "hookEventName": "PermissionRequest",
            "decision": {"behavior": "allow"},
        }
    }


def test_deny_exacto(cliente: TestClient, ajustes: Ajustes) -> None:
    _configurar(ajustes, "modo: reglas\nreglas: [{nombre: No ls, accion: negar, patron: ls}]")

    respuesta = cliente.post(RUTA, json=_evento())

    assert respuesta.json() == {
        "hookSpecificOutput": {
            "hookEventName": "PermissionRequest",
            "decision": {"behavior": "deny", "message": "AutoMode: Regla: No ls"},
        }
    }


@pytest.mark.parametrize(
    "configuracion",
    [
        "modo: preguntar",
        "activo: false\nmodo: aceptar_todo",
        "modo: reglas",
        "modo: [",
        "modo: aceptar_todo\nclave_rara: 1",
        "modo: aceptar_todo\nreglas: [{nombre: a, accion: permitir, patron: '('}]",
        "modo: aceptar_todo\nreglas: [{nombre: a, accion: permitir, patron: 'a{99999999999}'}]",
        "modo: aceptar_todo\nactivo: 2026-13-45",
    ],
)
def test_sin_decision_204_vacio(cliente: TestClient, ajustes: Ajustes, configuracion: str) -> None:
    _configurar(ajustes, configuracion)

    respuesta = cliente.post(RUTA, json=_evento())

    assert (respuesta.status_code, respuesta.content) == (204, b"")


def test_exit_plan_mode_devuelve_la_entrada(cliente: TestClient, ajustes: Ajustes) -> None:
    _configurar(ajustes, "modo: aceptar_todo")
    entrada = {"plan": "# Plan ñ", "extra": [1, {"a": None}]}

    respuesta = cliente.post(RUTA, json=_evento("ExitPlanMode", tool_input=entrada))

    assert respuesta.json()["hookSpecificOutput"]["decision"] == {
        "behavior": "allow",
        "updatedInput": entrada,
    }


@pytest.mark.parametrize(
    "configuracion",
    ["modo: aceptar_todo", "modo: reglas\naccion_por_defecto: negar", "modo: reglas"],
)
def test_ask_user_question_nunca_se_contesta(
    cliente: TestClient, ajustes: Ajustes, configuracion: str
) -> None:
    _configurar(ajustes, configuracion)

    respuesta = cliente.post(RUTA, json=_evento("AskUserQuestion"))

    assert respuesta.status_code == 204
    assert not ajustes.ruta_historial.exists()


def test_otro_evento_204(cliente: TestClient, ajustes: Ajustes) -> None:
    _configurar(ajustes, "modo: aceptar_todo")

    respuesta = cliente.post(RUTA, json=_evento(hook_event_name="PreToolUse"))

    assert respuesta.status_code == 204


@pytest.mark.parametrize("token", ["", "otro"])
def test_sin_token_401(cliente: TestClient, ajustes: Ajustes, token: str) -> None:
    _configurar(ajustes, "modo: aceptar_todo")

    respuesta = cliente.post(RUTA, json=_evento(), headers={"X-AutoMode-Token": token})

    assert respuesta.status_code == 401
    assert not ajustes.ruta_historial.exists()


def test_host_ajeno_400(cliente: TestClient) -> None:
    respuesta = cliente.post(RUTA, json=_evento(), headers={"Host": "evil.example"})

    assert respuesta.status_code == 400


def test_fallo_al_escribir_historial_no_cambia_la_decision(
    cliente: TestClient, ajustes: Ajustes
) -> None:
    _configurar(ajustes, "modo: aceptar_todo")
    ajustes.ruta_historial.mkdir()  # abrirlo como archivo falla con OSError

    respuesta = cliente.post(RUTA, json=_evento())

    assert respuesta.json()["hookSpecificOutput"]["decision"] == {"behavior": "allow"}


def test_texto_con_surrogate_suelto_no_cambia_la_decision(
    cliente: TestClient, ajustes: Ajustes
) -> None:
    _configurar(ajustes, "modo: aceptar_todo")
    cuerpo = json.dumps(_evento(tool_input={"command": "echo \ud800"}))  # va como \ud800

    respuesta = cliente.post(RUTA, content=cuerpo, headers={"Content-Type": "application/json"})

    assert respuesta.status_code == 200
    assert respuesta.json()["hookSpecificOutput"]["decision"] == {"behavior": "allow"}
