"""Congela los casos de uso con repositorios falsos en memoria.

Regresiones que evita: que una configuración ilegible llegue a aprobar, que un historial que no se
puede escribir cambie o tumbe la decisión, o que cambiar el modo borre las reglas.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import pytest

from automode.application.servicio import ServicioPermisos
from automode.domain.errores import ConfiguracionInvalidaError
from automode.domain.modelos import Accion, Configuracion, Modo, Registro, Regla, Solicitud

AHORA = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)


class ConfiguracionesFalsas:
    def __init__(self, actual: Configuracion | None = None, error: str | None = None) -> None:
        self.actual = actual or Configuracion()
        self.error = error
        self.guardadas: list[Configuracion] = []

    def cargar(self) -> Configuracion:
        if self.error:
            raise ConfiguracionInvalidaError(self.error)
        return self.actual

    def guardar(self, configuracion: Configuracion) -> None:
        self.guardadas.append(configuracion)
        self.actual = configuracion


class HistorialFalso:
    def __init__(self, error: OSError | None = None) -> None:
        self.error = error
        self.registros: list[Registro] = []

    def agregar(self, registro: Registro) -> None:
        if self.error:
            raise self.error
        self.registros.append(registro)

    def ultimos(self, limite: int) -> list[Registro]:
        return self.registros[::-1][:limite]


def _servicio(
    configuraciones: ConfiguracionesFalsas, historial: HistorialFalso | None = None
) -> ServicioPermisos:
    return ServicioPermisos(configuraciones, historial or HistorialFalso(), lambda: AHORA)


def test_resolver_anota_la_decision_completa() -> None:
    historial = HistorialFalso()
    servicio = _servicio(ConfiguracionesFalsas(Configuracion(modo=Modo.ACEPTAR_TODO)), historial)

    servicio.resolver(Solicitud("Bash", {"command": "ls"}, "C:/x", "s1"))

    assert historial.registros == [
        Registro(
            AHORA, "Bash", "ls", "C:/x", "s1", "aceptar_todo", Accion.PERMITIR, "Modo aceptar todo"
        )
    ]


def test_configuracion_invalida_pregunta_y_queda_anotada(
    caplog: pytest.LogCaptureFixture,
) -> None:
    historial = HistorialFalso()
    servicio = _servicio(ConfiguracionesFalsas(error="clave rara"), historial)

    with caplog.at_level(logging.WARNING):
        decision = servicio.resolver(Solicitud("Bash", {"command": "ls"}))

    assert decision.accion is Accion.PREGUNTAR
    assert "clave rara" in decision.motivo
    assert historial.registros[0].modo == "invalido"
    assert "clave rara" in caplog.text


@pytest.mark.parametrize("error", [PermissionError("negado"), OSError("disco lleno")])
def test_fallo_del_historial_no_cambia_la_decision(
    error: OSError, caplog: pytest.LogCaptureFixture
) -> None:
    servicio = _servicio(
        ConfiguracionesFalsas(Configuracion(modo=Modo.ACEPTAR_TODO)), HistorialFalso(error)
    )

    assert servicio.resolver(Solicitud("Bash")).accion is Accion.PERMITIR
    assert "historial" in caplog.text


@pytest.mark.parametrize(
    ("cambio", "activo", "modo"),
    [
        ({"activo": False}, False, Modo.REGLAS),
        ({"modo": Modo.ACEPTAR_TODO}, True, Modo.ACEPTAR_TODO),
        ({}, True, Modo.REGLAS),
    ],
)
def test_cambiar_estado_conserva_lo_demas(
    cambio: dict[str, object], activo: bool, modo: Modo
) -> None:
    reglas = (Regla("Git", Accion.PERMITIR),)
    configuraciones = ConfiguracionesFalsas(
        Configuracion(modo=Modo.REGLAS, accion_por_defecto=Accion.NEGAR, reglas=reglas)
    )

    resultado = _servicio(configuraciones).cambiar_estado(**cambio)

    assert (resultado.activo, resultado.modo) == (activo, modo)
    assert (resultado.reglas, resultado.accion_por_defecto) == (reglas, Accion.NEGAR)
    assert configuraciones.guardadas == [resultado]


def test_reemplazar_consultar_e_historial() -> None:
    configuraciones = ConfiguracionesFalsas()
    servicio = _servicio(configuraciones)
    nueva = Configuracion(modo=Modo.REGLAS)

    servicio.reemplazar(nueva)
    servicio.resolver(Solicitud("Uno"))
    servicio.resolver(Solicitud("Dos"))

    assert servicio.configuracion() == nueva
    assert [r.herramienta for r in servicio.historial(1)] == ["Dos"]
