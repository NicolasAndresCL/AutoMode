"""Conecta y desconecta el hook de AutoMode en ~/.claude/settings.json.

Solo toca su propia entrada (la reconoce por la ruta del hook), respalda el archivo antes de
escribir y se niega a modificar un JSON que no entiende. También detecta políticas administradas
que bloquean los hooks de usuario: solo informa, no intenta esquivarlas.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

from automode.domain.errores import AjustesClaudeInvalidosError

EVENTO = "PermissionRequest"
RUTA_HOOK = "/hooks/permission"
ESPERA_SEGUNDOS = 10
CLAVES_BLOQUEANTES = ("allowManagedHooksOnly", "disableAllHooks")


def _directorio_administrado() -> Path:
    return Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "ClaudeCode"


def ruta_usuario() -> Path:
    """settings.json de usuario; Claude Code permite mover la carpeta con CLAUDE_CONFIG_DIR."""
    carpeta = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(carpeta) if carpeta else Path.home() / ".claude") / "settings.json"


def _leer_objeto(ruta: Path) -> dict[str, Any]:
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise AjustesClaudeInvalidosError(f"No se pudo leer {ruta}: {error}") from error
    if not isinstance(datos, dict):
        raise AjustesClaudeInvalidosError(f"{ruta} no contiene un objeto JSON")
    return datos


def _es_propio(hook: object) -> bool:
    if not isinstance(hook, dict):
        return False
    url = str(hook.get("url", ""))
    return url.startswith("http://127.0.0.1:") and url.endswith(RUTA_HOOK)


class AjustesClaude:
    """Edita el settings.json de usuario de Claude Code."""

    def __init__(self, ruta: Path | None = None) -> None:
        self._ruta = ruta or ruta_usuario()

    def instalado(self) -> bool:
        """Indica si el hook de AutoMode está presente."""
        return any(
            _es_propio(hook)
            for grupo in self._grupos(_leer_objeto(self._ruta))
            for hook in grupo["hooks"]
        )

    def instalar(self, puerto: int, token: str) -> None:
        """Agrega el hook, reemplazando una instalación anterior."""
        datos = self._sin_propios()
        datos.setdefault("hooks", {}).setdefault(EVENTO, []).append(
            {
                "matcher": "*",
                "hooks": [
                    {
                        "type": "http",
                        "url": f"http://127.0.0.1:{puerto}{RUTA_HOOK}",
                        "headers": {"X-AutoMode-Token": token},
                        "timeout": ESPERA_SEGUNDOS,
                    }
                ],
            }
        )
        self._escribir(datos)

    def desinstalar(self) -> bool:
        """Quita solo el hook de AutoMode; devuelve si había algo que quitar."""
        if not self.instalado():
            return False
        self._escribir(self._sin_propios())
        return True

    def _grupos(self, datos: dict[str, Any]) -> list[dict[str, Any]]:
        hooks = datos.get("hooks", {})
        grupos = hooks.get(EVENTO, []) if isinstance(hooks, dict) else None
        if not isinstance(grupos, list) or not all(
            isinstance(g, dict) and isinstance(g.get("hooks"), list) for g in grupos
        ):
            raise AjustesClaudeInvalidosError(f"La sección hooks de {self._ruta} no es la esperada")
        return grupos

    def _sin_propios(self) -> dict[str, Any]:
        datos = _leer_objeto(self._ruta)
        grupos = self._grupos(datos)
        restantes = []
        for grupo in grupos:
            hooks = [h for h in grupo["hooks"] if not _es_propio(h)]
            if hooks or not grupo["hooks"]:
                restantes.append(grupo | {"hooks": hooks})
        if grupos:
            if restantes:
                datos["hooks"][EVENTO] = restantes
            else:
                del datos["hooks"][EVENTO]
                if not datos["hooks"]:
                    del datos["hooks"]
        return datos

    def _escribir(self, datos: dict[str, Any]) -> None:
        self._ruta.parent.mkdir(parents=True, exist_ok=True)
        # Con el hook ya puesto no se respalda: se perdería el original previo a AutoMode.
        if self._ruta.exists() and not self.instalado():
            shutil.copy2(self._ruta, self._ruta.with_name("settings.json.automode.bak"))
        temporal = self._ruta.with_name("settings.json.automode.tmp")
        temporal.write_text(
            json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        os.replace(temporal, self._ruta)


def politicas_bloqueantes(directorio: Path | None = None) -> list[str]:
    """Claves administradas que impiden correr el hook.

    Lee los archivos administrados; no ve las políticas del registro ni las enviadas desde la
    consola de Claude, que se consultan con /status.
    """
    base = directorio or _directorio_administrado()
    halladas: list[str] = []
    for ruta in [base / "managed-settings.json", *sorted(base.glob("managed-settings.d/*.json"))]:
        datos = _leer_objeto(ruta)
        halladas += [f"{clave} ({ruta})" for clave in CLAVES_BLOQUEANTES if datos.get(clave)]
    return halladas
