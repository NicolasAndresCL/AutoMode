"""Entidades del dominio: qué pide Claude Code, qué se le responde y con qué configuración.

Son inmutables y no conocen YAML, HTTP ni el formato de los hooks: eso vive en los adaptadores.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

# Campo que mejor describe cada llamada, en orden de preferencia. Si no hay ninguno, se usa el JSON.
CAMPOS_DESCRIPTIVOS = ("command", "file_path", "notebook_path", "url", "query", "pattern")


class Modo(StrEnum):
    """Cómo responde AutoMode mientras está activo."""

    PREGUNTAR = "preguntar"
    REGLAS = "reglas"
    ACEPTAR_TODO = "aceptar_todo"


class Accion(StrEnum):
    """Respuesta posible. PREGUNTAR significa no decidir: aparece la pregunta normal."""

    PERMITIR = "permitir"
    NEGAR = "negar"
    PREGUNTAR = "preguntar"


@dataclass(frozen=True, slots=True)
class Solicitud:
    """Un permiso que Claude Code está por pedirle a la persona."""

    herramienta: str
    entrada: Mapping[str, Any] = field(default_factory=dict)
    directorio: str = ""
    sesion: str = ""

    @property
    def texto(self) -> str:
        """Texto que comparan las reglas y que se guarda en el historial."""
        for campo in CAMPOS_DESCRIPTIVOS:
            valor = self.entrada.get(campo)
            if isinstance(valor, str) and valor:
                return valor
        return json.dumps(dict(self.entrada), ensure_ascii=False, sort_keys=True, default=str)


@dataclass(frozen=True, slots=True)
class Regla:
    """Regla del modo `reglas`: comodín sobre la herramienta y expresión regular sobre el texto."""

    nombre: str
    accion: Accion
    herramienta: str = "*"
    patron: str = ""


@dataclass(frozen=True, slots=True)
class Configuracion:
    """Estado completo que la persona edita desde el panel o a mano en el YAML."""

    activo: bool = True
    modo: Modo = Modo.PREGUNTAR
    accion_por_defecto: Accion = Accion.PREGUNTAR
    reglas: tuple[Regla, ...] = ()


@dataclass(frozen=True, slots=True)
class Decision:
    """Respuesta a una solicitud y su porqué."""

    accion: Accion
    motivo: str
    regla: str | None = None


@dataclass(frozen=True, slots=True)
class Registro:
    """Línea del historial."""

    momento: datetime
    herramienta: str
    texto: str
    directorio: str
    sesion: str
    modo: str
    accion: Accion
    motivo: str
    regla: str | None = None
