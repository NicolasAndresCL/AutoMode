"""Congela la API local: token, Host permitido, cambio de modo, YAML e historial.

Regresiones que evita: que una página del navegador pueda activar `aceptar_todo` sin token o por DNS
rebinding, que un YAML rechazado pise el vigente, o que la API devuelva secretos del historial.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.trustedhost import TrustedHostMiddleware

from automode import __version__
from automode.infra.ajustes import Ajustes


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
def anonimo(ajustes: Ajustes) -> Iterator[TestClient]:
    with TestClient(_app(ajustes), base_url="http://127.0.0.1") as cliente:
        yield cliente


@pytest.fixture
def cliente(anonimo: TestClient, ajustes: Ajustes) -> TestClient:
    anonimo.headers["X-AutoMode-Token"] = ajustes.obtener_token()
    return anonimo


def test_health_es_publico(anonimo: TestClient) -> None:
    respuesta = anonimo.get("/api/health")

    assert respuesta.json() == {"estado": "ok", "version": __version__}


@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [
        ("GET", "/api/config"),
        ("PATCH", "/api/config"),
        ("GET", "/api/config/yaml"),
        ("PUT", "/api/config/yaml"),
        ("GET", "/api/historial"),
    ],
)
@pytest.mark.parametrize("cabeceras", [{}, {"X-AutoMode-Token": "otro"}])
def test_sin_token_401(
    anonimo: TestClient, ajustes: Ajustes, metodo: str, ruta: str, cabeceras: dict[str, str]
) -> None:
    respuesta = anonimo.request(
        metodo, ruta, headers=cabeceras, json={"modo": "aceptar_todo", "contenido": ""}
    )

    assert respuesta.status_code == 401
    assert not ajustes.ruta_configuracion.exists()


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1.evil.example"])
def test_host_ajeno_400(cliente: TestClient, host: str) -> None:
    assert cliente.get("/api/config", headers={"Host": host}).status_code == 400
    assert cliente.get("/api/health", headers={"Host": host}).status_code == 400


def test_host_localhost_con_puerto(cliente: TestClient) -> None:
    assert cliente.get("/api/config", headers={"Host": "localhost:8765"}).status_code == 200


def test_config_por_defecto_y_cambio_parcial(cliente: TestClient) -> None:
    assert cliente.get("/api/config").json() == {
        "activo": True,
        "modo": "preguntar",
        "accion_por_defecto": "preguntar",
        "reglas": [],
    }

    cliente.patch("/api/config", json={"modo": "aceptar_todo"})
    cliente.patch("/api/config", json={"activo": False})

    datos = cliente.get("/api/config").json()
    assert (datos["modo"], datos["activo"]) == ("aceptar_todo", False)
    assert cliente.patch("/api/config", json={"modo": "todo"}).status_code == 422


def test_guardar_y_leer_yaml(cliente: TestClient) -> None:
    yaml = "modo: reglas\nreglas:\n- {nombre: Git, accion: permitir, patron: ^git}\n"

    respuesta = cliente.put("/api/config/yaml", json={"contenido": yaml})

    assert respuesta.json()["reglas"][0]["herramienta"] == "*"
    assert "nombre: Git" in cliente.get("/api/config/yaml").json()["contenido"]


@pytest.mark.parametrize("malo", ["modo: [", "mdo: reglas", "reglas: [{nombre: a, accion: x}]"])
def test_yaml_rechazado_no_pisa_el_vigente(cliente: TestClient, malo: str) -> None:
    cliente.patch("/api/config", json={"modo": "reglas"})

    respuesta = cliente.put("/api/config/yaml", json={"contenido": malo})

    assert respuesta.status_code == 422
    assert respuesta.json()["detail"]
    assert cliente.get("/api/config").json()["modo"] == "reglas"


def test_archivo_corrupto_422_y_se_puede_reparar(cliente: TestClient, ajustes: Ajustes) -> None:
    ajustes.ruta_configuracion.write_text("modo: [", encoding="utf-8")

    assert cliente.get("/api/config").status_code == 422
    assert cliente.patch("/api/config", json={"activo": True}).status_code == 422
    assert cliente.put("/api/config/yaml", json={"contenido": "modo: reglas"}).status_code == 200
    assert cliente.get("/api/config").status_code == 200


def test_historial_con_limite_y_secretos_tapados(cliente: TestClient) -> None:
    for comando in ("primero", "export TOKEN=abc123"):
        cliente.post(
            "/hooks/permission",
            json={
                "hook_event_name": "PermissionRequest",
                "tool_name": "Bash",
                "tool_input": {"command": comando},
            },
        )

    registros = cliente.get("/api/historial", params={"limite": 1}).json()

    assert [r["texto"] for r in registros] == ["export TOKEN=***"]
    for limite in (0, 1001):
        assert cliente.get("/api/historial", params={"limite": limite}).status_code == 422


def test_el_panel_no_se_puede_incrustar_en_otra_web(cliente) -> None:
    respuesta = cliente.get("/api/health")
    assert respuesta.headers["X-Frame-Options"] == "DENY"
