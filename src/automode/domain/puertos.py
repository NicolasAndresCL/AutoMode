"""Puertos que implementan los adaptadores de salida.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from automode.domain.modelos import Configuracion, Registro


class RepositorioConfiguracion(Protocol):
    """Lee y guarda la configuración; lanza ConfiguracionInvalidaError si está corrupta."""

    def cargar(self) -> Configuracion: ...

    def texto(self) -> str: ...

    def guardar(self, configuracion: Configuracion) -> None: ...


class RepositorioHistorial(Protocol):
    """Guarda decisiones y devuelve las últimas, de la más nueva a la más vieja."""

    def agregar(self, registro: Registro) -> None: ...

    def ultimos(self, limite: int) -> list[Registro]: ...


class Reloj(Protocol):
    """Hora actual con zona horaria."""

    def __call__(self) -> datetime: ...
