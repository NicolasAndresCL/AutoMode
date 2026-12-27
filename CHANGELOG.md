# Changelog

Formato [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [SemVer](https://semver.org/lang/es/).

## [Sin publicar]

## [0.1.0] — 2026-12-27

### Agregado

- Hook HTTP `PermissionRequest` que responde los permisos sí/no de Claude Code.
- Modos `preguntar`, `reglas` y `aceptar_todo` (este último sin lista de bloqueo).
- Configuración en `~/.automode/config.yaml`, releída en cada decisión.
- API local con token y panel web en el mismo proceso, con editor del YAML e historial.
- Historial en JSON Lines con los formatos comunes de secretos tapados y rotación.
- CLI `automode`: `iniciar`, `instalar-hook`, `desinstalar-hook` y `estado`, con aviso de políticas
  administradas que bloquean los hooks.
- Verificación completa local (`scripts/ci_local.ps1` y `Jenkinsfile`); en GitHub Actions, lint con ruff,
  tests y arranque a mano, y release por tag.
- Guía de uso, ADR 0001 y 0002 y runbook.
