# Runbook — Claude Code sigue preguntando

## Qué significa

Esperabas que AutoMode contestara y apareció la pregunta. Es el fallo seguro: ante cualquier problema no se
aprueba nada. Los comandos son de PowerShell, desde la carpeta del proyecto.

## Primero: ¿debía contestar?

`AskUserQuestion` nunca se contesta. En modo `preguntar`, en pausa, o en `reglas` cuando la acción resultante es
`preguntar`, la pregunta es lo correcto.

## Diagnóstico, en orden

### 1. ¿La app está corriendo?

```powershell
Invoke-RestMethod http://127.0.0.1:8765/api/health
```

Pide el estado (cambia `8765` si usas otro puerto). Se espera `estado: ok`. Si dice que no puede conectar,
inicia la app con `.\env\Scripts\automode.exe`.

### 2. ¿El hook está instalado y hay políticas?

```powershell
.\env\Scripts\automode.exe estado
```

Se espera `Hook instalado: sí` y ningún `AVISO`. Si dice `no`, corre `.\env\Scripts\automode.exe instalar-hook`.
Si hay un `AVISO` de `allowManagedHooksOnly` o `disableAllHooks`, el hook no corre: habla con quien administra el
equipo. **No intentes esquivarlo.**

Además, dentro de Claude Code escribe `/status` para ver las políticas del registro o de la consola, que la app
no ve, y `/hooks` para ver si aparece el hook `PermissionRequest`. Revisa también:

- `disableAllHooks` en tu `~/.claude/settings.json` o en el del proyecto (`estado` solo mira los administrados).
- `allowedHttpHookUrls`: si está definido y no incluye la URL de AutoMode, el hook HTTP no corre.
- `CLAUDE_CONFIG_DIR`: si está definida, Claude Code usa otra carpeta y `instalar-hook` escribe en `~/.claude`.

### 3. ¿Qué dice el historial?

Mira el historial en el panel, o:

```powershell
Get-Content "$HOME\.automode\historial.jsonl" -Tail 5
```

`-Tail 5` muestra las últimas cinco líneas.

| Lo que ves | Causa | Qué hacer |
|---|---|---|
| `"motivo": "Modo preguntar"` | El modo | Cambiar `modo` |
| `"motivo": "AutoMode está en pausa"` | `activo: false` | Reactivar |
| `"modo": "invalido"` | YAML con errores | Corregir `config.yaml`; el `motivo` dice qué falla |
| `"motivo": "Ninguna regla calzó"` | `patron` o `herramienta` no calzan | Ajustar la regla (distingue mayúsculas) |
| `"accion": "permitir"` y aun así preguntó | El editor ignoró la respuesta | Paso 5 |
| No hay línea nueva | El hook no llegó a la app | Paso 4 |

### 4. El hook no llega

- **Token o puerto distintos** (borraste `~/.automode/token`, cambiaste `AUTOMODE_PUERTO` o
  `AUTOMODE_DIRECTORIO`): la app responde 401 o no hay nadie en
  ese puerto. Repite `instalar-hook` con las mismas variables con que inicias la app.
- **Proxy** (sin verificar): si hay variables `HTTP_PROXY`, prueba con `NO_PROXY=127.0.0.1,localhost` antes de
  abrir Claude Code.
- Cierra la sesión de Claude Code y abre una nueva.

### 5. Es la extensión de VS Code

Hubo fallos conocidos con `PermissionRequest` (issues 13203 y 31285 de `anthropics/claude-code`). Activa en los
ajustes de VS Code:

```json
"claudeCode.useTerminal": true
```

Con eso Claude Code corre en la terminal integrada. Si en la terminal funciona y en el panel de la extensión no,
es este caso.
