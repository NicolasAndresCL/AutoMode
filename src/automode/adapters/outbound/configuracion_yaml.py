"""Configuración en YAML, releída en cada decisión para que editarla a mano surta efecto.

Si el archivo no existe se usa la configuración por defecto (modo `preguntar`). Se escribe en un
temporal y se reemplaza, para que nunca se lea a medias.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import ValidationError

from automode.adapters.esquemas import ConfiguracionEsquema
from automode.domain.errores import ConfiguracionInvalidaError
from automode.domain.modelos import Configuracion


def analizar_yaml(texto: str) -> Configuracion:
    """Valida un YAML y lo convierte; lanza ConfiguracionInvalidaError con el detalle."""
    try:
        datos = yaml.safe_load(texto)
        return ConfiguracionEsquema.model_validate({} if datos is None else datos).a_dominio()
    except ValidationError as error:
        detalle = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'raíz'}: {e['msg']}" for e in error.errors()
        )
        raise ConfiguracionInvalidaError(detalle) from error
    # PyYAML deja escapar ValueError con fechas imposibles; ValidationError también lo es.
    except (yaml.YAMLError, ValueError) as error:
        raise ConfiguracionInvalidaError(f"YAML mal formado: {error}") from error


def volcar_yaml(configuracion: Configuracion) -> str:
    """Serializa la configuración en el orden del contrato."""
    datos = ConfiguracionEsquema.desde_dominio(configuracion).model_dump(mode="json")
    return yaml.safe_dump(datos, allow_unicode=True, sort_keys=False)


class ConfiguracionYaml:
    """Implementa RepositorioConfiguracion sobre un archivo."""

    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def cargar(self) -> Configuracion:
        """Lee el archivo, o la configuración por defecto si no existe."""
        return analizar_yaml(self.texto())

    def texto(self) -> str:
        """Contenido literal, aunque sea inválido, para poder corregirlo desde el panel."""
        try:
            return self._ruta.read_text(encoding="utf-8")
        except FileNotFoundError:
            return volcar_yaml(Configuracion())
        except (OSError, UnicodeDecodeError) as error:
            raise ConfiguracionInvalidaError(f"No se pudo leer {self._ruta}: {error}") from error

    def guardar(self, configuracion: Configuracion) -> None:
        """Escribe de forma atómica. Los comentarios del YAML no se conservan."""
        self._ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = self._ruta.with_suffix(".tmp")
        temporal.write_text(volcar_yaml(configuracion), encoding="utf-8")
        os.replace(temporal, self._ruta)
