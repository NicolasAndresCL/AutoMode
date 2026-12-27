"""Congela las reglas de decisión del motor.

Regresiones que evita: que `aceptar_todo` empiece a respetar reglas de negar (el usuario pidió
que no tenga excepciones), que la pausa o el modo preguntar lleguen a decidir, o que deje de
ganar la primera regla que calza.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import pytest

from automode.domain.modelos import Accion, Configuracion, Modo, Regla, Solicitud
from automode.domain.motor import decidir

NEGAR_TODO = Regla(nombre="Nada", accion=Accion.NEGAR)


def _bash(comando: str) -> Solicitud:
    return Solicitud("Bash", {"command": comando})


@pytest.mark.parametrize(
    "solicitud",
    [
        _bash("rm -rf /"),
        _bash("git push --force"),
        Solicitud("Write", {"file_path": "C:/Windows/system32/x"}),
        Solicitud("mcp__x__borrar", {}),
    ],
)
def test_aceptar_todo_permite_aunque_una_regla_diga_negar(solicitud: Solicitud) -> None:
    configuracion = Configuracion(
        modo=Modo.ACEPTAR_TODO, accion_por_defecto=Accion.NEGAR, reglas=(NEGAR_TODO,)
    )

    assert decidir(solicitud, configuracion).accion is Accion.PERMITIR


@pytest.mark.parametrize("modo", list(Modo))
def test_en_pausa_nunca_decide(modo: Modo) -> None:
    configuracion = Configuracion(activo=False, modo=modo, reglas=(NEGAR_TODO,))

    assert decidir(_bash("ls"), configuracion).accion is Accion.PREGUNTAR


def test_modo_preguntar_ignora_las_reglas() -> None:
    configuracion = Configuracion(modo=Modo.PREGUNTAR, reglas=(Regla("Sí", Accion.PERMITIR),))

    assert decidir(_bash("ls"), configuracion).accion is Accion.PREGUNTAR


def test_gana_la_primera_regla_que_calza() -> None:
    reglas = (
        Regla("Otra herramienta", Accion.NEGAR, herramienta="Edit"),
        Regla("Git", Accion.PERMITIR, herramienta="Bash", patron=r"^git "),
        Regla("Push", Accion.NEGAR, patron="push"),
    )

    decision = decidir(_bash("git push"), Configuracion(modo=Modo.REGLAS, reglas=reglas))

    assert (decision.accion, decision.regla) == (Accion.PERMITIR, "Git")


@pytest.mark.parametrize("defecto", list(Accion))
def test_sin_coincidencia_usa_la_accion_por_defecto(defecto: Accion) -> None:
    configuracion = Configuracion(
        modo=Modo.REGLAS,
        accion_por_defecto=defecto,
        reglas=(Regla("Git", Accion.PERMITIR, patron="^git"),),
    )

    decision = decidir(_bash("ls"), configuracion)

    assert (decision.accion, decision.regla) == (defecto, None)


@pytest.mark.parametrize(
    ("patron_herramienta", "herramienta", "calza"),
    [
        ("*", "Bash", True),
        ("mcp__github__*", "mcp__github__merge", True),
        ("mcp__github__*", "mcp__neon__sql", False),
        ("bash", "Bash", False),
    ],
)
def test_comodin_de_herramienta_distingue_mayusculas(
    patron_herramienta: str, herramienta: str, calza: bool
) -> None:
    configuracion = Configuracion(
        modo=Modo.REGLAS, reglas=(Regla("R", Accion.PERMITIR, herramienta=patron_herramienta),)
    )

    decision = decidir(Solicitud(herramienta), configuracion)

    assert (decision.accion is Accion.PERMITIR) is calza


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ({"command": "ls", "file_path": "a"}, "ls"),
        ({"command": "", "file_path": "a"}, "a"),
        ({"url": "https://x"}, "https://x"),
        ({"b": 1, "a": "ñ"}, '{"a": "ñ", "b": 1}'),
    ],
)
def test_texto_que_comparan_las_reglas(entrada: dict[str, object], esperado: str) -> None:
    assert Solicitud("X", entrada).texto == esperado
