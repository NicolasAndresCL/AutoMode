# ADR 0002 — `aceptar_todo` sin lista de bloqueo

- **Estado:** aceptada
- **Fecha:** 2026-12-27

## Contexto

Se puede proteger el modo automático total con una lista de bloqueo (borrados, `git push`, etc.) o dejarlo sin
excepciones.

## Decisión

**Sin excepciones**, por decisión explícita del autor. En `aceptar_todo` el motor no evalúa las reglas. Quien
quiera límites usa el modo `reglas`, o define un `deny` en los permisos de Claude Code, que sigue mandando
porque el hook solo se dispara cuando iba a haber pregunta.

## Consecuencias

- **Borrados, pushes, sobrescrituras y cualquier comando que iba a preguntar se ejecutan sin revisión**, y lo que
  hagan puede no tener vuelta atrás.
- Una instrucción maliciosa dentro de un archivo o una página que el agente lea tampoco encuentra ese freno.
- `ExitPlanMode` se acepta: el plan queda aprobado sin mostrarse.
- El historial permite saber qué se aceptó, **después** de ocurrido; no previene nada.
- Recomendación de operación: trabajar en una rama, con commits al día, y pausar (`activo: false`) al terminar.
