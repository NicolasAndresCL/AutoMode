# ADR 0001 — Hook de Claude Code en vez de simular clics

- **Estado:** aceptada
- **Fecha:** 2026-12-27

## Contexto

Hay que contestar solo las preguntas sí/no donde el editor no ofrece un modo automático. Dos caminos: un
programa que mire la pantalla y presione «Yes» (clics o teclado), o el mecanismo de hooks de Claude Code.

## Decisión

Un **hook HTTP `PermissionRequest`** que apunta a `http://127.0.0.1:<puerto>/hooks/permission`.

- Recibe datos estructurados (herramienta, entrada, carpeta, sesión), no píxeles: se puede decidir por reglas y
  dejar historial.
- No depende del tema, el idioma, la resolución ni de que la ventana tenga el foco, y no puede presionar un
  botón equivocado.
- `PermissionRequest` y no `PreToolUse`: se dispara solo cuando iba a aparecer la pregunta.
- Para que Claude Code pregunte se responde **204**: este evento no tiene un valor `ask`.
- HTTP y no un comando: la app ya es un servidor, y si está apagada el fallo no bloquea.

Contrato: <https://code.claude.com/docs/en/hooks>.

## Consecuencias

- Sirve solo para Claude Code.
- Depende de que el editor dispare el hook. La extensión de VS Code tuvo fallos (issues 13203 y 31285 de
  `anthropics/claude-code`) y falta probarlo en una sesión real; plan B: `claudeCode.useTerminal: true`.
- Las políticas administradas pueden anularlo; se informa y no se esquiva.
- `AskUserQuestion` queda fuera (exige elegir) y `ExitPlanMode` necesita devolver su entrada en
  `updatedInput`.
- Instalarlo modifica `~/.claude/settings.json`: se toca solo la entrada propia y se respalda antes.
