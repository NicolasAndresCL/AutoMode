"""Historial en JSON Lines: un objeto JSON por decisión.

Los comandos pueden traer secretos, así que se tapan los formatos más comunes y se recorta el texto.
Es una ayuda, no una garantía: el archivo es local y se trata como dato privado. Rota a un único
`.1` al pasar de TAMANO_MAXIMO.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

from automode.domain.modelos import Accion, Registro

TAMANO_MAXIMO = 5 * 1024 * 1024
LARGO_TEXTO = 2000
# Se recorta antes de tapar, para que un comando enorme no agote el plazo del hook.
LARGO_ANALIZADO = 4 * LARGO_TEXTO
_CLAVE = r"[\w-]{0,64}(?:password|passwd|secret|token|api[_-]?key)[\w-]{0,64}"
_VALOR = r"(?:\"[^\"]*\"|'[^']*'|[^\s\"']+)"
_SECRETOS = (
    re.compile(r"(?i)(\b(?:bearer|basic)\s+)[^\s\"']+"),
    re.compile(rf"(?i)({_CLAVE}[\"']?\s{{0,8}}[=:]\s{{0,8}}){_VALOR}"),
    re.compile(rf"(?i)(--?{_CLAVE}\s{{1,8}}){_VALOR}"),
    re.compile(r"((?:^|\s)(?:-u|--user)\s{1,8}[\"']?[^\s:\"']{1,128}:)[^\s\"']+"),
    re.compile(r"(://[^/\s:@]{1,128}:)[^@\s]+(?=@)"),
    re.compile(r"()\b(?:gh[pousr]_|github_pat_|sk-|xox[abprs]-|AIza|AKIA)[\w-]{10,}"),
)


def ocultar_secretos(texto: str) -> str:
    """Reemplaza por *** los secretos con forma reconocible."""
    for patron in _SECRETOS:
        texto = patron.sub(r"\1***", texto)
    return texto


class HistorialJsonl:
    """Implementa RepositorioHistorial sobre un archivo local."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta
        self._cerrojo = threading.Lock()

    def agregar(self, registro: Registro) -> None:
        """Agrega una línea, con los secretos tapados."""
        limpio = replace(
            registro, texto=ocultar_secretos(registro.texto[:LARGO_ANALIZADO])[:LARGO_TEXTO]
        )
        datos = asdict(limpio) | {"momento": limpio.momento.isoformat()}
        linea = json.dumps(datos, ensure_ascii=False) + "\n"
        with self._cerrojo:
            self._ruta.parent.mkdir(parents=True, exist_ok=True)
            if self._ruta.exists() and self._ruta.stat().st_size > TAMANO_MAXIMO:
                os.replace(self._ruta, self._ruta.with_suffix(".jsonl.1"))
            with self._ruta.open("a", encoding="utf-8", errors="replace") as archivo:
                archivo.write(linea)

    def ultimos(self, limite: int) -> list[Registro]:
        """Lee las últimas líneas; omite las que estén dañadas."""
        with self._cerrojo:
            if not self._ruta.exists():
                return []
            lineas = self._ruta.read_text(encoding="utf-8", errors="replace").splitlines()
        registros: list[Registro] = []
        for linea in reversed(lineas):
            if len(registros) >= limite:
                break
            try:
                datos = json.loads(linea)
                datos["momento"] = datetime.fromisoformat(datos["momento"])
                datos["accion"] = Accion(datos["accion"])
                registros.append(Registro(**datos))
            except ValueError, TypeError, KeyError:
                continue
        return registros
