"""Punto de entrada: `automode [iniciar | instalar-hook | desinstalar-hook | estado]`.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import argparse
import sys

import uvicorn

from automode import __version__
from automode.adapters.outbound.ajustes_claude import AjustesClaude, politicas_bloqueantes
from automode.domain.errores import AutoModeError
from automode.infra.ajustes import Ajustes


def _avisar_politicas() -> None:
    for politica in politicas_bloqueantes():
        print(f"AVISO: una política administrada bloquea los hooks de usuario: {politica}")


def _ejecutar(orden: str) -> None:
    ajustes = Ajustes()
    claude = AjustesClaude()
    if orden == "iniciar":
        from automode.infra.aplicacion import crear_aplicacion

        print(f"AutoMode {__version__}: http://127.0.0.1:{ajustes.puerto}")
        uvicorn.run(crear_aplicacion(ajustes), host="127.0.0.1", port=ajustes.puerto)
    elif orden == "instalar-hook":
        claude.instalar(ajustes.puerto, ajustes.obtener_token())
        print("Hook instalado en ~/.claude/settings.json (respaldo: settings.json.automode.bak)")
        _avisar_politicas()
    elif orden == "desinstalar-hook":
        print("Hook quitado" if claude.desinstalar() else "El hook no estaba instalado")
    else:
        print(f"Versión: {__version__}")
        print(f"Hook instalado: {'sí' if claude.instalado() else 'no'}")
        print(f"Configuración: {ajustes.ruta_configuracion}")
        _avisar_politicas()


def main(argumentos: list[str] | None = None) -> int:
    """Interpreta la línea de comandos y devuelve el código de salida."""
    analizador = argparse.ArgumentParser(prog="automode", description=__doc__)
    analizador.add_argument(
        "orden",
        nargs="?",
        default="iniciar",
        choices=["iniciar", "instalar-hook", "desinstalar-hook", "estado"],
    )
    try:
        _ejecutar(analizador.parse_args(argumentos).orden)
    except AutoModeError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
