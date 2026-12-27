"""Pruebas del panel contra la API real en memoria, sin navegador ni red.

Cubren lo que dolería si fallara: que lo mostrado sea lo que está en disco, que un cambio
se persista (y que cargar la página no escriba nada), que un YAML rechazado no borre lo escrito y
que una API caída no bote la página.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
from nicegui import ui
from nicegui.testing import User, user_simulation

from automode.adapters.inbound.api.rutas import CABECERA_TOKEN
from automode.adapters.inbound.ui.cliente import ClienteApi, ErrorApi
from automode.adapters.inbound.ui.panel import crear_panel
from automode.infra.ajustes import Ajustes
from automode.infra.aplicacion import crear_api


@pytest.fixture
def ajustes(tmp_path: Path) -> Ajustes:
    return Ajustes(directorio=tmp_path)


@asynccontextmanager
async def panel(
    ajustes: Ajustes, transporte: httpx.AsyncBaseTransport | None = None
) -> AsyncIterator[tuple[User, list[str]]]:
    """Abre el panel y entrega el usuario simulado y los métodos HTTP que usó."""
    metodos: list[str] = []

    async def anotar(peticion: httpx.Request) -> None:
        metodos.append(peticion.method)

    http = httpx.AsyncClient(
        transport=transporte or httpx.ASGITransport(app=crear_api(ajustes)),
        base_url="http://127.0.0.1",
        headers={CABECERA_TOKEN: ajustes.obtener_token()},
        event_hooks={"request": [anotar]},
    )
    async with http, user_simulation(root=crear_panel(ClienteApi(http))) as user:
        await user.open("/")
        yield user, metodos


def elemento[T: ui.element](user: User, tipo: type[T], marca: str) -> T:
    (encontrado,) = user.find(kind=tipo, marker=marca).elements
    return encontrado


async def esperar(condicion: Callable[[], object]) -> None:
    for _ in range(100):
        if condicion():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("La condición no se cumplió a tiempo")


async def test_carga_el_estado_sin_escribir(ajustes: Ajustes) -> None:
    ajustes.ruta_configuracion.write_text("activo: true\nmodo: reglas\n", encoding="utf-8")
    async with panel(ajustes) as (user, metodos):
        await user.should_see("Activo en modo reglas.")
        assert elemento(user, ui.switch, "activo").value is True
        assert elemento(user, ui.radio, "modo").value == "reglas"
        editor = elemento(user, ui.textarea, "editor")
        await esperar(lambda: "modo: reglas" in editor.value)
        await user.should_not_see(marker="alerta")
        assert set(metodos) == {"GET"}


async def test_cambiar_modo_y_pausar_se_persiste(ajustes: Ajustes) -> None:
    async with panel(ajustes) as (user, metodos):
        await user.should_see("Activo en modo preguntar.")
        editor = elemento(user, ui.textarea, "editor")

        elemento(user, ui.radio, "modo").set_value("aceptar_todo")
        await user.should_see(marker="alerta")
        await esperar(lambda: "modo: aceptar_todo" in editor.value)

        user.find(marker="activo").click()
        await user.should_see("En pausa")
        await user.should_not_see(marker="alerta")
        await esperar(lambda: "activo: false" in editor.value)

        guardado = ajustes.ruta_configuracion.read_text(encoding="utf-8")
        assert "activo: false" in guardado
        assert "modo: aceptar_todo" in guardado
        assert metodos.count("PATCH") == 2


async def test_guardar_yaml_valido(ajustes: Ajustes) -> None:
    async with panel(ajustes) as (user, _):
        editor = elemento(user, ui.textarea, "editor")
        await esperar(lambda: editor.value)
        editor.set_value("modo: reglas\n")
        user.find(marker="guardar").click()
        await user.should_see("Activo en modo reglas.")
        await esperar(lambda: "accion_por_defecto" in editor.value)
        assert "modo: reglas" in ajustes.ruta_configuracion.read_text(encoding="utf-8")


async def test_yaml_invalido_conserva_el_texto(ajustes: Ajustes) -> None:
    async with panel(ajustes) as (user, _):
        editor = elemento(user, ui.textarea, "editor")
        await esperar(lambda: editor.value)
        editor.set_value("modo: cualquiera\n")
        user.find(marker="guardar").click()
        await user.should_see("No se guardó")
        assert editor.value == "modo: cualquiera\n"
        assert not ajustes.ruta_configuracion.exists()


async def test_cambiar_modo_no_pisa_lo_escrito(ajustes: Ajustes) -> None:
    async with panel(ajustes) as (user, _):
        editor = elemento(user, ui.textarea, "editor")
        await esperar(lambda: editor.value)
        editor.set_value("borrador")
        elemento(user, ui.radio, "modo").set_value("reglas")
        await user.should_see("La configuración cambió mientras editabas")
        assert editor.value == "borrador"


async def test_configuracion_invalida_en_disco_se_puede_corregir(ajustes: Ajustes) -> None:
    ajustes.ruta_configuracion.write_text("modo: [", encoding="utf-8")
    async with panel(ajustes) as (user, _):
        await user.should_see("La configuración del disco es inválida")
        assert not elemento(user, ui.switch, "activo").enabled

        editor = elemento(user, ui.textarea, "editor")
        await esperar(lambda: editor.value == "modo: [")  # se ve el texto roto, para corregirlo
        editor.set_value("")
        user.find(marker="guardar").click()
        await user.should_see("El editor está vacío")
        assert ajustes.ruta_configuracion.read_text(encoding="utf-8") == "modo: ["

        editor.set_value("modo: reglas\n")
        user.find(marker="guardar").click()
        await user.should_see("Activo en modo reglas.")
        await user.should_not_see("La configuración del disco es inválida")
        assert elemento(user, ui.switch, "activo").enabled


async def test_historial_visible_como_texto(ajustes: Ajustes) -> None:
    ajustes.ruta_historial.write_text(
        '{"momento": "2026-12-27T12:00:00+00:00", "herramienta": "Bash", '
        '"texto": "<b>ls</b>", "directorio": "", "sesion": "", "modo": "reglas", '
        '"accion": "permitir", "motivo": "Regla: listar", "regla": "listar"}\n',
        encoding="utf-8",
    )
    async with panel(ajustes) as (user, _):
        tabla = elemento(user, ui.table, "historial")
        await esperar(lambda: tabla.rows)
        fila = tabla.rows[0]
        assert (fila["herramienta"], fila["texto"], fila["accion"], fila["motivo"]) == (
            "Bash",
            "<b>ls</b>",
            "permitir",
            "Regla: listar",
        )
        assert not tabla.slots.keys() - {"default"}  # sin plantillas que interpreten HTML


async def test_api_caida(ajustes: Ajustes) -> None:
    def fallar(peticion: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sin conexión", request=peticion)

    async with panel(ajustes, httpx.MockTransport(fallar)) as (user, _):
        await user.should_see("Sin datos de la API")
        await user.should_see("Estado desconocido")
        await user.should_see("No se pudo leer el historial")
        assert not elemento(user, ui.radio, "modo").enabled
        user.find(marker="recargar").click()
        await user.should_see("No se pudo recargar")


async def test_cliente_traduce_el_detalle_de_la_api(ajustes: Ajustes) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=crear_api(ajustes)), base_url="http://127.0.0.1"
    ) as http:
        with pytest.raises(ErrorApi, match="Token ausente o incorrecto") as error:
            await ClienteApi(http).leer_config()
    assert error.value.estado == 401
