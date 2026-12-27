"""Casos de uso: decidir un permiso, administrar la configuración y consultar el historial.

Una configuración ilegible nunca aprueba: se responde `preguntar` y Claude Code muestra su pregunta
normal. Un historial que no se puede escribir tampoco cambia la decisión, pero queda en el log.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import logging
import threading
from dataclasses import replace

from automode.domain.errores import ConfiguracionInvalidaError
from automode.domain.modelos import Accion, Configuracion, Decision, Modo, Registro, Solicitud
from automode.domain.motor import decidir
from automode.domain.puertos import Reloj, RepositorioConfiguracion, RepositorioHistorial

logger = logging.getLogger(__name__)


class ServicioPermisos:
    """Orquesta el motor con los repositorios inyectados."""

    def __init__(
        self,
        configuraciones: RepositorioConfiguracion,
        historial: RepositorioHistorial,
        reloj: Reloj,
    ) -> None:
        self._configuraciones = configuraciones
        self._historial = historial
        self._reloj = reloj
        # Reentrante: cambiar_estado lee, modifica y llama a reemplazar sin soltarlo.
        self._cerrojo = threading.RLock()

    def resolver(self, solicitud: Solicitud) -> Decision:
        """Decide la solicitud y la anota en el historial."""
        try:
            configuracion = self._configuraciones.cargar()
            modo = configuracion.modo.value
            decision = decidir(solicitud, configuracion)
        except ConfiguracionInvalidaError as error:
            logger.warning("Configuración inválida, se pregunta: %s", error)
            modo = "invalido"
            decision = Decision(Accion.PREGUNTAR, f"Configuración inválida: {error}")
        registro = Registro(
            momento=self._reloj(),
            herramienta=solicitud.herramienta,
            texto=solicitud.texto,
            directorio=solicitud.directorio,
            sesion=solicitud.sesion,
            modo=modo,
            accion=decision.accion,
            motivo=decision.motivo,
            regla=decision.regla,
        )
        try:
            self._historial.agregar(registro)
        except OSError:
            logger.exception("No se pudo escribir el historial")
        return decision

    def configuracion(self) -> Configuracion:
        """Configuración vigente."""
        return self._configuraciones.cargar()

    def configuracion_texto(self) -> str:
        """Texto guardado, sin validar."""
        return self._configuraciones.texto()

    def reemplazar(self, configuracion: Configuracion) -> Configuracion:
        """Guarda la configuración completa."""
        with self._cerrojo:
            self._configuraciones.guardar(configuracion)
        return configuracion

    def cambiar_estado(
        self, *, activo: bool | None = None, modo: Modo | None = None
    ) -> Configuracion:
        """Cambia solo el interruptor o el modo, conservando las reglas."""
        with self._cerrojo:
            actual = self._configuraciones.cargar()
            return self.reemplazar(
                replace(
                    actual,
                    activo=actual.activo if activo is None else activo,
                    modo=actual.modo if modo is None else modo,
                )
            )

    def historial(self, limite: int) -> list[Registro]:
        """Últimas decisiones, la más nueva primero."""
        return self._historial.ultimos(limite)
