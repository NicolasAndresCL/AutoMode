# Guía de uso, paso a paso

Todos los comandos son de **PowerShell** (prompt `PS>`). Un comando por bloque, en orden. Si la salida no es la
descrita, detente ahí y guarda el mensaje completo.

## 1. Entrar al proyecto

```powershell
Set-Location C:\dev\projects\AutoMode
```

`Set-Location` cambia de carpeta. **Salida:** ninguna; el prompt muestra la carpeta. Importa porque los
comandos siguientes usan rutas relativas a ella. Si no existe la ruta, usa la de tu copia.

## 2. Crear el entorno virtual

```powershell
py -3.14 -m venv env
```

`py` es el lanzador de Python en Windows; `-3.14` elige esa versión; `-m venv` ejecuta el módulo que crea
entornos; `env` es la carpeta a crear. **Salida:** ninguna. Si dice que no encuentra la versión, instala Python
3.14.

## 3. Instalar

```powershell
.\env\Scripts\python.exe -m pip install -e .
```

`.\env\Scripts\python.exe` usa el Python del entorno sin activarlo; `-m pip install` instala; `-e` instala en
modo editable (los cambios al código se ven sin reinstalar); `.` es este proyecto. **Salida:** termina en
`Successfully installed ...`. Si falla por red o proxy, guarda el error.

## 4. Iniciar

```powershell
.\env\Scripts\automode.exe
```

Sin argumentos equivale a `automode iniciar`. **Salida:** `AutoMode 0.1.0: http://127.0.0.1:8765` y el log del
servidor. La terminal queda ocupada; se detiene con `Ctrl+C`. Si dice que el puerto está en uso, define otro
antes: `$env:AUTOMODE_PUERTO = '8766'` (y repítelo en toda terminal donde uses `automode`).

Abre <http://127.0.0.1:8765/> para ver el panel.

## 5. Instalar el hook

En **otra** terminal, repite el paso 1 y luego:

```powershell
.\env\Scripts\automode.exe instalar-hook
```

`instalar-hook` agrega AutoMode a `~/.claude/settings.json` sin tocar lo demás, y deja un respaldo
`settings.json.automode.bak` si el archivo ya existía. **Salida:** `Hook instalado en ...`. Si además sale
`AVISO: una política administrada bloquea...`, el hook no va a funcionar y no se debe esquivar. Si dice
`Error: No se pudo leer ...`, tu `settings.json` está mal formado: corrígelo y repite.

## 6. Comprobar el estado

```powershell
.\env\Scripts\automode.exe estado
```

**Salida:** la versión, `Hook instalado: sí` y la ruta de la configuración.

## 7. Probar

Primero sin Claude Code. Lee el token en una variable:

```powershell
$token = (Get-Content "$HOME\.automode\token" -Raw).Trim()
```

`Get-Content -Raw` lee el archivo entero como un texto; `.Trim()` quita espacios; `$token =` lo guarda en la
variable. **Salida:** ninguna. No muestres ni compartas su valor.

```powershell
Invoke-WebRequest http://127.0.0.1:8765/hooks/permission -Method Post -Headers @{ 'X-AutoMode-Token' = $token } -ContentType 'application/json' -Body '{"hook_event_name":"PermissionRequest","tool_name":"Bash","tool_input":{"command":"git status"}}' -UseBasicParsing
```

Simula lo que envía Claude Code (no ejecuta `git status`): `-Method Post` es el verbo, `-Headers` manda el token,
`-ContentType` avisa que es JSON, `-Body` es el evento y `-UseBasicParsing` evita depender de Internet Explorer.
**Salida:** `StatusCode : 204` en modo `preguntar` (preguntaría); `200` con `"behavior":"allow"` si el modo lo
permite. Un 401 es token equivocado. Queda una línea en el historial.

Luego, en una sesión nueva de Claude Code, pide algo que normalmente pregunte y revisa el historial en el panel.
Si sigue preguntando, ver el [runbook](runbooks/sigue-preguntando.md).

## 8. Elegir el modo

Desde el panel, o por API:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/api/config -Method Patch -Headers @{ 'X-AutoMode-Token' = $token } -ContentType 'application/json' -Body '{"modo":"aceptar_todo"}'
```

`-Method Patch` cambia solo lo enviado. **Salida:** la configuración con `modo : aceptar_todo`.
**Desde este momento se acepta todo, incluidos borrados y pushes, sin lista de bloqueo.** Para volver, usa
`{"modo":"preguntar"}`.

Para el modo `reglas`, edita `$HOME\.automode\config.yaml` partiendo de `config\config.example.yaml`.

## 9. Pausar y reanudar

```powershell
Invoke-RestMethod http://127.0.0.1:8765/api/config -Method Patch -Headers @{ 'X-AutoMode-Token' = $token } -ContentType 'application/json' -Body '{"activo":false}'
```

**Salida:** `activo : False`. Todo vuelve a preguntar. Para reanudar, repite con `true`. Cerrar la app con
`Ctrl+C` también hace que vuelva a preguntar.

## 10. Desinstalar

Primero el hook:

```powershell
.\env\Scripts\automode.exe desinstalar-hook
```

**Salida:** `Hook quitado` (o `El hook no estaba instalado`). Después detén la app con `Ctrl+C`.

Opcional, **borra la configuración, el historial y el token, sin vuelta atrás**:

```powershell
Remove-Item -Recurse -Force "$HOME\.automode"
```

`-Recurse` incluye el contenido y `-Force` los archivos ocultos o de solo lectura. **Salida:** ninguna.

El respaldo `$HOME\.claude\settings.json.automode.bak` es tu configuración previa a AutoMode: bórralo si no lo
necesitas.
