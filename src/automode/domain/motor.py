"""Motor de decisión: función pura de (solicitud, configuración) a decisión.

En `aceptar_todo` no hay excepciones, por pedido explícito: las reglas solo actúan en el modo
`reglas`, donde gana la primera que calza, en el orden del archivo.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import re
from fnmatch import fnmatchcase

from automode.domain.modelos import Accion, Configuracion, Decision, Modo, Regla, Solicitud


def _calza(regla: Regla, solicitud: Solicitud) -> bool:
    if not fnmatchcase(solicitud.herramienta, regla.herramienta):
        return False
    return not regla.patron or re.search(regla.patron, solicitud.texto) is not None


def decidir(solicitud: Solicitud, configuracion: Configuracion) -> Decision:
    """Devuelve la respuesta que corresponde según el modo vigente."""
    if not configuracion.activo:
        return Decision(Accion.PREGUNTAR, "AutoMode está en pausa")
    if configuracion.modo is Modo.PREGUNTAR:
        return Decision(Accion.PREGUNTAR, "Modo preguntar")
    if configuracion.modo is Modo.ACEPTAR_TODO:
        return Decision(Accion.PERMITIR, "Modo aceptar todo")
    for regla in configuracion.reglas:
        if _calza(regla, solicitud):
            return Decision(regla.accion, f"Regla: {regla.nombre}", regla.nombre)
    return Decision(configuracion.accion_por_defecto, "Ninguna regla calzó")
