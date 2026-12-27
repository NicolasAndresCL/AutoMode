"""Contrato Pydantic de la configuración, compartido por el YAML y la API.

Se rechazan claves desconocidas: un `patrn:` mal escrito dejaría una regla que calza con todo.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from automode.domain.modelos import Accion, Configuracion, Modo, Regla


class ReglaEsquema(BaseModel):
    """Regla tal como se escribe en el YAML."""

    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(min_length=1)
    accion: Accion
    herramienta: str = Field(default="*", min_length=1)
    patron: str = ""

    @field_validator("patron")
    @classmethod
    def _patron_compila(cls, valor: str) -> str:
        try:
            re.compile(valor)
        except (re.error, OverflowError) as error:
            raise ValueError(f"expresión regular inválida: {error}") from error
        return valor


class ConfiguracionEsquema(BaseModel):
    """Archivo de configuración completo."""

    model_config = ConfigDict(extra="forbid")

    activo: bool = True
    modo: Modo = Modo.PREGUNTAR
    accion_por_defecto: Accion = Accion.PREGUNTAR
    reglas: list[ReglaEsquema] = Field(default_factory=list)

    def a_dominio(self) -> Configuracion:
        """Convierte a la entidad del dominio."""
        return Configuracion(
            activo=self.activo,
            modo=self.modo,
            accion_por_defecto=self.accion_por_defecto,
            reglas=tuple(Regla(**regla.model_dump()) for regla in self.reglas),
        )

    @classmethod
    def desde_dominio(cls, configuracion: Configuracion) -> ConfiguracionEsquema:
        """Construye el esquema desde la entidad."""
        return cls(
            activo=configuracion.activo,
            modo=configuracion.modo,
            accion_por_defecto=configuracion.accion_por_defecto,
            reglas=[
                ReglaEsquema(
                    nombre=r.nombre, accion=r.accion, herramienta=r.herramienta, patron=r.patron
                )
                for r in configuracion.reglas
            ],
        )
