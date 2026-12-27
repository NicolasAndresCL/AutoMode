"""Congela la línea de comandos y los ajustes del proceso, sin tocar el ~/.claude ni ~/.automode
reales.

Regresiones que evita: que una orden use otra ruta o puerto, que `iniciar` escuche fuera de
127.0.0.1, que el token cambie en cada arranque o que un error propio salga como traza en vez de
código 1.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import json
import sys
from functools import partial
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from automode import __version__
from automode import main as cli
from automode.adapters.outbound.ajustes_claude import AjustesClaude
from automode.infra.ajustes import Ajustes


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    ruta = tmp_path / "claude" / "settings.json"
    monkeypatch.chdir(tmp_path)  # para no leer un .env del proyecto
    monkeypatch.setenv("AUTOMODE_DIRECTORIO", str(tmp_path / "automode"))
    monkeypatch.setenv("AUTOMODE_PUERTO", "9123")
    monkeypatch.setattr(cli, "AjustesClaude", partial(AjustesClaude, ruta))
    monkeypatch.setattr(cli, "politicas_bloqueantes", lambda: [])
    return ruta


def test_instalar_estado_y_desinstalar(settings: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["instalar-hook"]) == 0
    hook = json.loads(settings.read_text(encoding="utf-8"))["hooks"]["PermissionRequest"][0]
    assert hook["hooks"][0]["url"] == "http://127.0.0.1:9123/hooks/permission"
    assert hook["hooks"][0]["headers"]["X-AutoMode-Token"] == Ajustes().obtener_token()

    assert cli.main(["estado"]) == 0
    assert f"Versión: {__version__}" in (salida := capsys.readouterr().out)
    assert "Hook instalado: sí" in salida

    assert cli.main(["desinstalar-hook"]) == 0
    assert cli.main(["desinstalar-hook"]) == 0
    salida = capsys.readouterr().out
    assert "Hook quitado" in salida
    assert "no estaba instalado" in salida


def test_avisa_las_politicas(
    settings: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "politicas_bloqueantes", lambda: ["disableAllHooks (x)"])

    cli.main(["estado"])

    assert "AVISO" in capsys.readouterr().out


def test_error_propio_devuelve_1(settings: Path, capsys: pytest.CaptureFixture[str]) -> None:
    settings.parent.mkdir(parents=True)
    settings.write_text("{roto", encoding="utf-8")

    assert cli.main(["instalar-hook"]) == 1
    assert capsys.readouterr().err.startswith("Error:")


@pytest.mark.parametrize("argumentos", [[], ["iniciar"]])
def test_iniciar_escucha_solo_en_local(
    settings: Path, monkeypatch: pytest.MonkeyPatch, argumentos: list[str]
) -> None:
    llamadas: list[tuple[Any, dict[str, Any]]] = []
    falso = ModuleType("automode.infra.aplicacion")
    falso.crear_aplicacion = lambda ajustes: "app"  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "automode.infra.aplicacion", falso)
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **kw: llamadas.append((app, kw)))

    assert cli.main(argumentos) == 0
    assert llamadas == [("app", {"host": "127.0.0.1", "port": 9123})]


def test_orden_desconocida(settings: Path) -> None:
    with pytest.raises(SystemExit):
        cli.main(["borrar"])


def test_token_estable_y_regenerado_si_esta_vacio(tmp_path: Path) -> None:
    ajustes = Ajustes(directorio=tmp_path / "d")

    token = ajustes.obtener_token()

    assert len(token) >= 32
    assert ajustes.obtener_token() == token
    ajustes.ruta_token.write_text("  \n", encoding="utf-8")
    assert ajustes.obtener_token() not in ("", token)
    assert ajustes.ruta_configuracion == tmp_path / "d" / "config.yaml"
    assert ajustes.ruta_historial == tmp_path / "d" / "historial.jsonl"
