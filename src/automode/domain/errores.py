"""Errores del dominio, para que cada frontera los distinga.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""


class AutoModeError(Exception):
    """Base de los errores propios."""


class ConfiguracionInvalidaError(AutoModeError):
    """El YAML no se puede leer o no cumple el contrato."""


class AjustesClaudeInvalidosError(AutoModeError):
    """El settings.json de Claude Code no se puede modificar sin riesgo de dañarlo."""
