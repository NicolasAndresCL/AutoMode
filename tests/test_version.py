"""Congela que la versión sea la misma en todos los lugares donde vive.

Regresión que evita: subir la versión en pyproject.toml y dejar atrás `automode.__version__`, el
CHANGELOG, o el badge, la tabla o el pie del README.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from automode import __version__

RAIZ = Path(__file__).resolve().parents[1]


def _leer(nombre: str) -> str:
    return (RAIZ / nombre).read_text(encoding="utf-8")


def test_paquete_igual_a_pyproject() -> None:
    assert tomllib.loads(_leer("pyproject.toml"))["project"]["version"] == __version__


def test_changelog_tiene_la_version_como_la_mas_reciente() -> None:
    versiones = re.findall(r"^## \[(\d+\.\d+\.\d+[^\]]*)\]", _leer("CHANGELOG.md"), re.MULTILINE)

    assert versiones, "CHANGELOG sin secciones de versión"
    assert versiones[0] == __version__


def test_readme_badge_tabla_y_pie() -> None:
    readme = _leer("README.md")

    assert f"versi%C3%B3n-{__version__}-" in readme, "badge desfasado"
    assert f"| **Versión** | {__version__} |" in readme, "tabla desfasada"
    assert f"AutoMode v{__version__} ·" in readme.strip().splitlines()[-1], "pie desfasado"
