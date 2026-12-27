"""Panel web de AutoMode: interruptor y modo, editor de reglas e historial.

Existe para que se vea de un vistazo qué está contestando AutoMode y se pueda cambiar al instante.
Por eso el estado se refresca solo (el YAML se puede editar a mano o desde otra pestaña), nunca se
pisa lo que la persona está escribiendo y una API caída o un YAML roto se informan sin botar la
página. El panel solo habla con la API por HTTP, mediante `ClienteApi`.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from nicegui import events, ui

from automode.adapters.esquemas import ConfiguracionEsquema
from automode.adapters.inbound.ui.cliente import ClienteApi, ErrorApi
from automode.domain.modelos import Modo

SEGUNDOS_REFRESCO = 3.0
LIMITE_HISTORIAL = 100

MODOS = {
    Modo.PREGUNTAR: "Preguntar: Claude Code muestra cada pregunta y tú decides.",
    Modo.REGLAS: "Reglas: responde según las reglas del YAML; la primera que calza gana.",
    Modo.ACEPTAR_TODO: "Aceptar todo: aprueba cada permiso sin mirar las reglas.",
}

_COLUMNAS: list[dict[str, Any]] = [
    {"name": nombre, "label": etiqueta, "field": nombre, "align": "left"}
    for nombre, etiqueta in (
        ("hora", "Hora"),
        ("herramienta", "Herramienta"),
        ("texto", "Texto"),
        ("accion", "Acción"),
        ("motivo", "Motivo"),
    )
]
_COLUMNAS[2] |= {"classes": "break-all", "style": "min-width: 14rem"}


def _hora_local(momento: object) -> str:
    try:
        return datetime.fromisoformat(str(momento)).astimezone().strftime("%d-%m %H:%M:%S")
    except ValueError:
        return str(momento)


def _fila(numero: int, registro: dict[str, Any]) -> dict[str, Any]:
    campos = ("herramienta", "texto", "accion", "motivo")
    return {
        "id": numero,
        "hora": _hora_local(registro.get("momento", "")),
        **{campo: str(registro.get(campo, "")) for campo in campos},
    }


class _Panel:
    """Elementos y estado de una pestaña abierta."""

    def __init__(self, cliente: ClienteApi) -> None:
        self._cliente = cliente
        self._config: ConfiguracionEsquema | None = None
        # Texto del YAML tal como se cargó y configuración a la que corresponde.
        self._yaml_base = ""
        self._yaml_config: ConfiguracionEsquema | None = None
        self._pintando = False
        # Ordena lecturas y escrituras: un refresco lento no puede pisar un cambio más nuevo.
        self._cerrojo = asyncio.Lock()

    def construir(self) -> None:
        """Dibuja la página; los datos llegan con el primer disparo del temporizador."""
        ui.dark_mode(value=None)  # sigue el tema del sistema
        with ui.column().classes("w-full max-w-4xl mx-auto gap-4"):
            ui.label("AutoMode").classes("text-2xl font-bold")
            self._construir_estado()
            self._construir_reglas()
            self._construir_historial()
        ui.timer(SEGUNDOS_REFRESCO, self.refrescar)

    def _construir_estado(self) -> None:
        with ui.card().classes("w-full"):
            ui.label("Estado").classes("text-lg font-medium")
            self._aviso = ui.label().classes("text-negative").mark("aviso")
            self._aviso.set_visibility(False)
            self._resumen = ui.label("Cargando…").mark("resumen")
            self._alerta = ui.badge(
                "ACEPTANDO TODO: cada permiso se aprueba solo", color="negative"
            )
            self._alerta.classes("text-sm p-2").mark("alerta")
            self._alerta.set_visibility(False)
            self._interruptor = ui.switch("AutoMode activo", on_change=self._al_activar)
            self._interruptor.mark("activo")
            self._selector = ui.radio(
                {modo.value: frase for modo, frase in MODOS.items()}, on_change=self._al_elegir_modo
            ).mark("modo")
            self._interruptor.disable()
            self._selector.disable()

    def _construir_reglas(self) -> None:
        with ui.card().classes("w-full"):
            ui.label("Reglas").classes("text-lg font-medium")
            ui.label(
                "Configuración completa en YAML. Al guardar no se conservan los comentarios."
            ).classes("opacity-60")
            self._editor = (
                ui.textarea(label="config.yaml")
                .props('outlined autogrow spellcheck=false input-class="font-mono"')
                .classes("w-full")
                .mark("editor")
            )
            self._error_yaml = ui.label().classes("text-negative break-all").mark("error-yaml")
            self._error_yaml.set_visibility(False)
            self._cambio_externo = ui.label(
                "La configuración cambió mientras editabas: Guardar reemplaza todo con tu texto."
            ).classes("text-warning")
            self._cambio_externo.set_visibility(False)
            with ui.row().classes("gap-2"):
                ui.button("Guardar", icon="save", on_click=self.guardar).mark("guardar")
                ui.button("Recargar", icon="refresh", on_click=self.recargar).props("outline").mark(
                    "recargar"
                )

    def _construir_historial(self) -> None:
        with ui.card().classes("w-full"):
            ui.label("Historial").classes("text-lg font-medium")
            self._error_historial = ui.label().classes("text-negative")
            self._error_historial.set_visibility(False)
            # Las celdas se interpolan como texto: no agregar slots con HTML.
            self._tabla = (
                ui.table(columns=_COLUMNAS, rows=[], row_key="id", pagination=20)
                .props('flat dense wrap-cells no-data-label="Sin decisiones todavía"')
                .classes("w-full")
                .mark("historial")
            )

    @staticmethod
    def _mostrar(etiqueta: ui.label, mensaje: str) -> None:
        etiqueta.set_text(mensaje)
        etiqueta.set_visibility(bool(mensaje))

    def _pintar_estado(self) -> None:
        config = self._config
        self._pintando = True  # asignar valores no debe contar como un cambio de la persona
        try:
            self._interruptor.set_enabled(config is not None)
            self._selector.set_enabled(config is not None)
            if config is not None:
                self._interruptor.set_value(config.activo)
                self._selector.set_value(config.modo.value)
        finally:
            self._pintando = False
        if config is None:
            self._resumen.set_text("Estado desconocido")
        elif not config.activo:
            self._resumen.set_text("En pausa: Claude Code pregunta todo como siempre.")
        else:
            self._resumen.set_text(f"Activo en modo {config.modo.value.replace('_', ' ')}.")
        self._alerta.set_visibility(
            config is not None and config.activo and config.modo is Modo.ACEPTAR_TODO
        )

    def _al_activar(self, evento: events.ValueChangeEventArguments[Any]) -> Awaitable[None] | None:
        return None if self._pintando else self._cambiar(activo=bool(evento.value))

    def _al_elegir_modo(
        self, evento: events.ValueChangeEventArguments[Any]
    ) -> Awaitable[None] | None:
        return None if self._pintando else self._cambiar(modo=Modo(evento.value))

    async def _cambiar(self, *, activo: bool | None = None, modo: Modo | None = None) -> None:
        async with self._cerrojo:
            try:
                self._config = await self._cliente.cambiar_estado(activo=activo, modo=modo)
            except ErrorApi as error:
                ui.notify(f"No se aplicó el cambio: {error}", type="negative")
                self._pintar_estado()  # vuelve a lo último confirmado
                return
            self._pintar_estado()
            await self._sincronizar_editor()

    async def refrescar(self) -> None:
        """Relee estado e historial."""
        await self._refrescar_estado()
        await self._refrescar_historial()

    async def _refrescar_estado(self) -> None:
        async with self._cerrojo:
            try:
                self._config = await self._cliente.leer_config()
            except ErrorApi as error:
                self._config = None
                if error.estado == 422:
                    mensaje = (
                        f"La configuración del disco es inválida: {error}. "
                        "Corrígela en Reglas y pulsa Guardar."
                    )
                else:
                    mensaje = f"Sin datos de la API: {error}"
                self._mostrar(self._aviso, mensaje)
                self._pintar_estado()
                if error.estado == 422:
                    await self._mostrar_yaml_invalido()
                return
            self._mostrar(self._aviso, "")
            self._pintar_estado()
            await self._sincronizar_editor()

    async def _mostrar_yaml_invalido(self) -> None:
        """Trae el texto roto para corregirlo, salvo que haya algo sin guardar."""
        if self._editor.value != self._yaml_base:
            return
        try:
            texto = await self._cliente.leer_yaml()
        except ErrorApi:
            return  # el aviso de estado ya explica el problema
        if texto != self._yaml_base and self._editor.value == self._yaml_base:
            self._cargar_editor(texto)

    async def _sincronizar_editor(self) -> None:
        """Actualiza el editor si la configuración cambió y no hay texto sin guardar."""
        if self._config == self._yaml_config:
            return
        if self._editor.value != self._yaml_base:
            self._cambio_externo.set_visibility(True)
            return
        try:
            texto = await self._cliente.leer_yaml()
        except ErrorApi as error:
            self._mostrar(self._error_yaml, str(error))
            return
        if self._editor.value == self._yaml_base:  # pudo escribir mientras llegaba
            self._cargar_editor(texto)

    def _cargar_editor(self, texto: str) -> None:
        self._yaml_base = texto
        self._yaml_config = self._config
        self._editor.set_value(texto)
        self._cambio_externo.set_visibility(False)
        self._mostrar(self._error_yaml, "")

    async def recargar(self) -> None:
        """Descarta lo escrito y trae el YAML vigente; si falla, no toca el editor."""
        async with self._cerrojo:
            try:
                config = await self._cliente.leer_config()
                texto = await self._cliente.leer_yaml()
            except ErrorApi as error:
                self._mostrar(self._error_yaml, f"No se pudo recargar: {error}")
                return
            self._config = config
            self._mostrar(self._aviso, "")
            self._pintar_estado()
            self._cargar_editor(texto)

    async def guardar(self) -> None:
        """Envía el YAML. Si se rechaza, el texto queda como estaba."""
        enviado = str(self._editor.value or "")
        if not enviado.strip():  # un YAML vacío es válido y borraría todas las reglas
            self._mostrar(self._error_yaml, "El editor está vacío: no se guardó nada.")
            return
        async with self._cerrojo:
            try:
                self._config = await self._cliente.guardar_yaml(enviado)
            except ErrorApi as error:
                self._mostrar(self._error_yaml, f"No se guardó: {error}")
                return
            ui.notify("Configuración guardada", type="positive")
            self._mostrar(self._aviso, "")
            self._mostrar(self._error_yaml, "")
            self._cambio_externo.set_visibility(False)
            self._pintar_estado()
            self._yaml_base = enviado
            self._yaml_config = None  # fuerza a traer la versión normalizada
            await self._sincronizar_editor()

    async def _refrescar_historial(self) -> None:
        try:
            registros = await self._cliente.historial(LIMITE_HISTORIAL)
        except ErrorApi as error:
            self._mostrar(self._error_historial, f"No se pudo leer el historial: {error}")
            return
        self._mostrar(self._error_historial, "")
        filas = [_fila(numero, registro) for numero, registro in enumerate(registros)]
        if filas != self._tabla.rows:
            self._tabla.rows = filas


def crear_panel(cliente: ClienteApi) -> Callable[[], None]:
    """Raíz para `ui.run_with`; cada pestaña tiene su propio estado."""

    def raiz() -> None:
        _Panel(cliente).construir()

    return raiz
