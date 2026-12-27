"""Congela la instalación del hook en el settings.json de Claude Code (siempre en tmp_path).

Regresiones que evita: pisar ajustes o hooks ajenos, duplicar la entrada al reinstalar, escribir sin
respaldo, dañar un JSON que no se entiende o no avisar de una política administrada.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from automode.adapters.outbound import ajustes_claude
from automode.adapters.outbound.ajustes_claude import AjustesClaude, politicas_bloqueantes
from automode.domain.errores import AjustesClaudeInvalidosError

AJENO = {"type": "command", "command": "echo ajeno"}
PREVIO: dict[str, Any] = {
    "model": "opus",
    "permissions": {"allow": ["Bash(ls)"]},
    "hooks": {
        "PreToolUse": [{"matcher": "Bash", "hooks": [AJENO]}],
        "PermissionRequest": [{"matcher": "Edit", "hooks": [AJENO]}],
    },
}


@pytest.fixture
def ruta(tmp_path: Path) -> Path:
    return tmp_path / ".claude" / "settings.json"


def _escribir(ruta: Path, datos: object) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos), encoding="utf-8")


def _leer(ruta: Path) -> Any:
    return json.loads(ruta.read_text(encoding="utf-8"))


def test_instalar_desde_cero(ruta: Path) -> None:
    claude = AjustesClaude(ruta)
    assert not claude.instalado()

    claude.instalar(9000, "secreto")

    hook = _leer(ruta)["hooks"]["PermissionRequest"][0]["hooks"][0]
    assert hook == {
        "type": "http",
        "url": "http://127.0.0.1:9000/hooks/permission",
        "headers": {"X-AutoMode-Token": "secreto"},
        "timeout": 10,
    }
    assert claude.instalado()
    assert not ruta.with_name("settings.json.automode.bak").exists()


def test_instalar_conserva_lo_demas_y_respalda(ruta: Path) -> None:
    _escribir(ruta, PREVIO)
    original = ruta.read_bytes()

    AjustesClaude(ruta).instalar(8765, "t")

    datos = _leer(ruta)
    assert datos["model"] == "opus"
    assert datos["permissions"] == PREVIO["permissions"]
    assert datos["hooks"]["PreToolUse"] == PREVIO["hooks"]["PreToolUse"]
    assert datos["hooks"]["PermissionRequest"][0] == PREVIO["hooks"]["PermissionRequest"][0]
    assert ruta.with_name("settings.json.automode.bak").read_bytes() == original
    assert not ruta.with_name("settings.json.automode.tmp").exists()


def test_reinstalar_es_idempotente_y_actualiza(ruta: Path) -> None:
    _escribir(ruta, PREVIO)
    claude = AjustesClaude(ruta)
    claude.instalar(8765, "t")
    primera = _leer(ruta)

    claude.instalar(8765, "t")
    assert _leer(ruta) == primera

    claude.instalar(9999, "nuevo")
    grupos = _leer(ruta)["hooks"]["PermissionRequest"]
    assert len(grupos) == 2
    assert grupos[1]["hooks"][0]["url"].startswith("http://127.0.0.1:9999")


def test_desinstalar_deja_los_ajustes_como_estaban(ruta: Path) -> None:
    _escribir(ruta, PREVIO)
    claude = AjustesClaude(ruta)
    claude.instalar(8765, "t")

    assert claude.desinstalar() is True
    assert _leer(ruta) == PREVIO


def test_desinstalar_limpia_las_secciones_vacias(ruta: Path) -> None:
    claude = AjustesClaude(ruta)
    claude.instalar(8765, "t")

    claude.desinstalar()

    assert _leer(ruta) == {}


def test_desinstalar_respeta_el_hook_ajeno_del_mismo_grupo(ruta: Path) -> None:
    propio = {"type": "http", "url": "http://127.0.0.1:1/hooks/permission"}
    _escribir(ruta, {"hooks": {"PermissionRequest": [{"hooks": [AJENO, propio]}]}})

    AjustesClaude(ruta).desinstalar()

    assert _leer(ruta)["hooks"]["PermissionRequest"] == [{"hooks": [AJENO]}]


def test_desinstalar_no_quita_un_hook_de_otro_servidor(ruta: Path) -> None:
    remoto = {"type": "http", "url": "https://auditoria.empresa.example/hooks/permission"}
    datos = {"hooks": {"PermissionRequest": [{"matcher": "*", "hooks": [remoto]}]}}
    _escribir(ruta, datos)

    AjustesClaude(ruta).desinstalar()

    assert _leer(ruta) == datos


def test_desinstalar_sin_hook_no_escribe(ruta: Path) -> None:
    claude = AjustesClaude(ruta)

    assert claude.desinstalar() is False
    assert not ruta.exists()


def test_acepta_bom(ruta: Path) -> None:
    ruta.parent.mkdir(parents=True)
    ruta.write_text('{"model": "opus"}', encoding="utf-8-sig")

    AjustesClaude(ruta).instalar(8765, "t")

    assert _leer(ruta)["model"] == "opus"


@pytest.mark.parametrize(
    "contenido",
    [
        "{roto",
        '// comentario\n{"a": 1}',
        "[1]",
        '{"hooks": null}',
        '{"hooks": {"PermissionRequest": {}}}',
        '{"hooks": {"PermissionRequest": [{"matcher": "*"}]}}',
    ],
)
@pytest.mark.parametrize("operacion", ["instalar", "desinstalar"])
def test_json_que_no_entiende_no_se_modifica(ruta: Path, contenido: str, operacion: str) -> None:
    ruta.parent.mkdir(parents=True)
    ruta.write_text(contenido, encoding="utf-8")
    claude = AjustesClaude(ruta)

    with pytest.raises(AjustesClaudeInvalidosError):
        claude.instalar(8765, "t") if operacion == "instalar" else claude.desinstalar()

    assert ruta.read_text(encoding="utf-8") == contenido
    assert [p.name for p in ruta.parent.iterdir()] == ["settings.json"]


@pytest.mark.parametrize("clave", ["allowManagedHooksOnly", "disableAllHooks"])
def test_detecta_politicas_administradas(tmp_path: Path, clave: str) -> None:
    _escribir(tmp_path / "managed-settings.json", {clave: True})
    _escribir(tmp_path / "managed-settings.d" / "10.json", {clave: True})

    halladas = politicas_bloqueantes(tmp_path)

    assert len(halladas) == 2
    assert all(h.startswith(clave) for h in halladas)


def test_sin_politicas_o_desactivadas(tmp_path: Path) -> None:
    assert politicas_bloqueantes(tmp_path) == []
    _escribir(tmp_path / "managed-settings.json", {"disableAllHooks": False})
    assert politicas_bloqueantes(tmp_path) == []


def test_directorio_administrado_por_defecto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROGRAMFILES", str(tmp_path))
    _escribir(tmp_path / "ClaudeCode" / "managed-settings.json", {"disableAllHooks": True})

    assert len(politicas_bloqueantes()) == 1
    assert ajustes_claude.EVENTO == "PermissionRequest"
