"""Congela la lectura y escritura del YAML.

Regresiones que evita: que un archivo mal escrito (clave desconocida, regex rota, YAML inválido)
se acepte y termine aprobando, que editar a mano no surta efecto, o que guardar deje el archivo
a medias.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

from pathlib import Path

import pytest

from automode.adapters.outbound.configuracion_yaml import (
    ConfiguracionYaml,
    analizar_yaml,
    volcar_yaml,
)
from automode.domain.errores import ConfiguracionInvalidaError
from automode.domain.modelos import Accion, Configuracion, Modo, Regla

EJEMPLO = Path(__file__).resolve().parents[2] / "config" / "config.example.yaml"

INVALIDOS = {
    "sintaxis": "modo: [",
    "clave_desconocida": "modo: aceptar_todo\nmdo: x",
    "clave_en_regla": "reglas:\n- {nombre: a, accion: permitir, patrn: ls}",
    "regex_rota": "reglas:\n- {nombre: a, accion: permitir, patron: '('}",
    "regex_desbordada": "reglas:\n- {nombre: a, accion: permitir, patron: 'a{99999999999}'}",
    "fecha_imposible": "modo: aceptar_todo\nactivo: 2026-13-45",
    "modo_inexistente": "modo: todo",
    "nombre_vacio": "reglas:\n- {nombre: '', accion: permitir}",
    "sin_accion": "reglas:\n- {nombre: a}",
    "raiz_lista": "- modo",
}


@pytest.mark.parametrize("texto", INVALIDOS.values(), ids=INVALIDOS.keys())
def test_contenido_invalido_lanza_el_error_del_dominio(texto: str) -> None:
    with pytest.raises(ConfiguracionInvalidaError):
        analizar_yaml(texto)


@pytest.mark.parametrize("texto", ["", "# solo un comentario\n"])
def test_vacio_equivale_a_preguntar(texto: str) -> None:
    assert analizar_yaml(texto) == Configuracion()


def test_el_ejemplo_versionado_es_valido() -> None:
    configuracion = analizar_yaml(EJEMPLO.read_text(encoding="utf-8"))

    assert configuracion.modo is Modo.PREGUNTAR
    assert configuracion.reglas


def test_ida_y_vuelta_conserva_todo() -> None:
    original = Configuracion(
        activo=False,
        modo=Modo.REGLAS,
        accion_por_defecto=Accion.NEGAR,
        reglas=(Regla("Año ñ", Accion.PERMITIR, "Bash", r"^git\s"),),
    )

    texto = volcar_yaml(original)

    assert "Año ñ" in texto
    assert analizar_yaml(texto) == original


def test_archivo_inexistente_usa_el_defecto(tmp_path: Path) -> None:
    assert ConfiguracionYaml(tmp_path / "no.yaml").cargar() == Configuracion()


def test_edicion_a_mano_surte_efecto_en_la_siguiente_lectura(tmp_path: Path) -> None:
    ruta = tmp_path / "config.yaml"
    repositorio = ConfiguracionYaml(ruta)
    repositorio.guardar(Configuracion(modo=Modo.REGLAS))
    assert repositorio.cargar().modo is Modo.REGLAS

    ruta.write_text("modo: aceptar_todo", encoding="utf-8")

    assert repositorio.cargar().modo is Modo.ACEPTAR_TODO


def test_guardar_crea_la_carpeta_y_no_deja_temporales(tmp_path: Path) -> None:
    ruta = tmp_path / "sub" / "config.yaml"

    ConfiguracionYaml(ruta).guardar(Configuracion())

    assert [p.name for p in ruta.parent.iterdir()] == ["config.yaml"]


@pytest.mark.parametrize("caso", ["no_utf8", "es_carpeta"])
def test_archivo_ilegible_lanza_el_error_del_dominio(tmp_path: Path, caso: str) -> None:
    ruta = tmp_path / "config.yaml"
    if caso == "no_utf8":
        ruta.write_bytes(b"modo: \xff\xfe")
    else:
        ruta.mkdir()

    with pytest.raises(ConfiguracionInvalidaError):
        ConfiguracionYaml(ruta).cargar()
