# AutoMode — contesta solo los permisos sí/no de Claude Code

[![CI](https://github.com/NicolasAndresCL/AutoMode/actions/workflows/ci.yml/badge.svg)](https://github.com/NicolasAndresCL/AutoMode/actions/workflows/ci.yml)
![Versión](https://img.shields.io/badge/versi%C3%B3n-0.1.0-blue)
![Python](https://img.shields.io/badge/python-3.14-3776AB)

| | |
|---|---|
| **Versión** | 0.1.0 |
| **Fecha** | 27 de diciembre de 2026 |
| **Autor** | [Nicolás Andrés Cano Leal](#autor) |

AutoMode es una app local para entornos donde el editor no tiene un modo automático propio. **Responde los
permisos sí/no de Claude Code** según un archivo YAML, mediante un hook HTTP `PermissionRequest`: no simula
clics ni mira la pantalla. Tiene tres modos:

| Modo | Qué responde |
|---|---|
| `preguntar` | Nada: aparece la pregunta normal. Es el modo por defecto. |
| `reglas` | Lo que diga la primera regla que calce; si ninguna calza, `accion_por_defecto`. |
| `aceptar_todo` | Acepta **todo**. |

> ⚠️ **`aceptar_todo` no tiene lista de bloqueo, por decisión explícita del autor:** borrados de archivos,
> `git push` y cualquier otro comando que iba a preguntar se ejecutan sin que nadie los vea antes
> ([ADR 0002](docs/adr/0002-aceptar-todo-sin-excepciones.md)).

- **Backend:** FastAPI, arquitectura hexagonal.
- **Interfaz:** NiceGUI, en el mismo proceso, consumiendo la API por HTTP.
- **Persistencia:** archivos en `~/.automode` (YAML, JSON Lines y un token). Sin base de datos.
- **Sin Docker para ejecutarla:** el hook y `~/.claude/settings.json` viven en la máquina del editor, así que la
  app corre ahí.

**Fuente de verdad:** `~/.automode/config.yaml`. Se relee en cada decisión.

Guía paso a paso: [docs/uso.md](docs/uso.md). Si sigue preguntando:
[runbook](docs/runbooks/sigue-preguntando.md).

## Qué contesta y qué no

- El hook **solo se dispara cuando iba a haber una pregunta**. Un `deny` en los permisos de Claude Code sigue
  mandando.
- `AskUserQuestion` **no se contesta**: no es un sí/no, exige elegir una respuesta.
- `ExitPlanMode` **sí se acepta** (en `aceptar_todo`, o si una regla lo permite): eso **aprueba el plan sin
  mostrártelo**.
- Si AutoMode está apagado, en pausa o el YAML es inválido, **aparece la pregunta normal**.
- Las políticas administradas `allowManagedHooksOnly` y `disableAllHooks` dejan el hook sin efecto. La app lo
  avisa (en `instalar-hook` y `estado`) y **no intenta esquivarlas**. Solo lee los archivos administrados: las
  políticas del registro de Windows y las enviadas desde la consola se ven con `/status` en Claude Code.

## Arquitectura

```text
AutoMode/
├── src/automode/
│   ├── main.py                        # CLI: iniciar, instalar-hook, desinstalar-hook, estado
│   ├── domain/
│   │   ├── modelos.py                 # Solicitud, Regla, Configuracion, Decision, Registro
│   │   ├── motor.py                   # función pura (solicitud, configuración) → decisión
│   │   ├── puertos.py                 # Protocols de configuración, historial y reloj
│   │   └── errores.py                 # errores tipados
│   ├── application/servicio.py        # casos de uso
│   ├── adapters/
│   │   ├── esquemas.py                # contrato Pydantic del YAML y de la API
│   │   ├── inbound/api/hook.py        # traduce PermissionRequest ↔ dominio
│   │   ├── inbound/api/rutas.py       # API local con token
│   │   ├── inbound/ui/panel.py        # panel NiceGUI
│   │   ├── inbound/ui/cliente.py      # cliente HTTP que usa el panel
│   │   ├── outbound/configuracion_yaml.py  # lee y escribe config.yaml (atómico)
│   │   ├── outbound/historial_jsonl.py     # historial, tapa secretos y rota
│   │   └── outbound/ajustes_claude.py      # instala el hook y detecta políticas
│   └── infra/                         # ajustes AUTOMODE_* y armado de la app
├── config/config.example.yaml         # ejemplo de modos y reglas
├── docs/                              # guía de uso, ADR y runbook
├── scripts/ci_local.ps1               # verificación completa sobre un clon limpio
├── tests/                             # unit e integration
└── Jenkinsfile                        # la misma verificación en un contenedor Linux
```

**Flujo:** `Claude Code → POST /hooks/permission → servicio → motor → respuesta`, y aparte
`navegador → panel → HTTP → API → servicio`. El dominio no conoce YAML, HTTP ni el formato de los hooks; el
panel no toca archivos.

## Correr en local

Requiere **Python 3.14** (probado en Windows 11). En PowerShell, desde la carpeta del proyecto:

```powershell
py -3.14 -m venv env
```

```powershell
.\env\Scripts\python.exe -m pip install -e .
```

```powershell
.\env\Scripts\automode.exe
```

La última orden queda corriendo; el panel está en <http://127.0.0.1:8765/>. En **otra** terminal:

```powershell
.\env\Scripts\automode.exe instalar-hook
```

| Orden | Qué hace |
|---|---|
| `automode` o `automode iniciar` | Levanta la API y el panel en `127.0.0.1` |
| `automode instalar-hook` | Agrega el hook a `~/.claude/settings.json` (respalda antes) |
| `automode desinstalar-hook` | Quita solo el hook de AutoMode |
| `automode estado` | Versión, si el hook está instalado, ruta del YAML y políticas que lo bloquean |

## Endpoints

Todo escucha solo en `127.0.0.1`. La API y el hook exigen la cabecera `X-AutoMode-Token`, salvo `/api/health`.

| Método | Ruta | Qué hace |
|---|---|---|
| `GET` | `/api/health` | `{"estado": "ok", "version": "0.1.0"}` |
| `GET` | `/api/config` | Configuración vigente |
| `PATCH` | `/api/config` | Cambia `activo`, `modo` o ambos |
| `GET` | `/api/config/yaml` | El texto literal del archivo, aunque sea inválido |
| `PUT` | `/api/config/yaml` | Reemplaza la configuración completa (`{"contenido": "..."}`) |
| `GET` | `/api/historial?limite=100` | Últimas decisiones (1 a 1000), la más nueva primero |
| `POST` | `/hooks/permission` | El hook: 200 con `allow` o `deny`, o 204 para que Claude Code pregunte |

Los errores de la aplicación tienen esta forma:

```json
{"detail": "Token ausente o incorrecto"}
```

| HTTP | Cuándo |
|---|---|
| `400` | Cabecera `Host` distinta de `127.0.0.1` o `localhost` (responde texto plano) |
| `401` | Token ausente o incorrecto |
| `422` | YAML inválido, o una petición que no cumple el contrato (ahí `detail` es una lista) |

## La interfaz

El panel está en `/` y consume la API como cualquier cliente:

- Interruptor y selector de modo, con un aviso visible mientras se está aceptando todo.
- Editor del YAML; **no deja guardar con el editor vacío** y **guardar no conserva los comentarios**.
- Historial de decisiones. El panel se refresca cada 3 segundos sin pisar lo que estás escribiendo.
- Si la API falla o el YAML es inválido, lo informa sin botar la página.

**No tiene inicio de sesión**: quien pueda abrir la página en esta máquina puede cambiar el modo.

## Configuración

`~/.automode/config.yaml` (si no existe, rige el modo `preguntar`). Partir de
[`config/config.example.yaml`](config/config.example.yaml).

| Clave | Valores | Para qué |
|---|---|---|
| `activo` | `true` / `false` | `false` pausa: no decide nada |
| `modo` | `preguntar`, `reglas`, `aceptar_todo` | Cómo responde |
| `accion_por_defecto` | `permitir`, `negar`, `preguntar` | Solo en `reglas`, cuando ninguna calza |
| `reglas[].nombre` | texto | Aparece en el historial |
| `reglas[].accion` | `permitir`, `negar`, `preguntar` | Qué responde si calza |
| `reglas[].herramienta` | comodín (`Bash`, `mcp__github__*`) | Sobre el nombre; distingue mayúsculas |
| `reglas[].patron` | expresión regular | Sobre el comando, la ruta o la URL; vacío = todo |

El `patron` se busca **en cualquier parte del texto**: una regla que permite sin anclar con `^` y `$` también
permite un comando encadenado que la contenga. Las claves desconocidas se rechazan.

## Variables de entorno

Se leen del entorno o de `~/.automode/.env` (partir de `.env.example`).

| Variable | Servicio | Por defecto | Para qué |
|---|---|---|---|
| `AUTOMODE_PUERTO` | API, panel y hook | `8765` | Puerto local. Si cambia, hay que repetir `instalar-hook` |
| `AUTOMODE_DIRECTORIO` | app | `~/.automode` | Carpeta de `config.yaml`, `historial.jsonl` y `token` |

## Datos y secretos

- El token local queda en `~/.automode/token` **y en `~/.claude/settings.json`**. No compartas esos archivos.
- El historial guarda comandos y rutas. Se tapan los formatos comunes de secretos, pero **puede contener datos
  sensibles**: trátalo como privado. Rota a `historial.jsonl.1` al pasar de 5 MB.

## Estado conocido

Probado de punta a punta con la CLI de Claude Code 2.1.295 en Windows 11: `aceptar_todo` aprobó una escritura y
`preguntar` la dejó sin conceder. La extensión de VS Code tuvo fallos con `PermissionRequest` (issues
[13203](https://github.com/anthropics/claude-code/issues/13203) y
[31285](https://github.com/anthropics/claude-code/issues/31285) de `anthropics/claude-code`). **AutoMode aún no
se ha probado en una sesión real de VS Code.** Plan B: activar `claudeCode.useTerminal: true` en los ajustes de
VS Code.

## Verificación

La verificación completa es **local**, antes de cada push:

```powershell
.\scripts\ci_local.ps1
```

Clona `HEAD` en una carpeta temporal, crea un venv nuevo y corre:

1. **Lint, formato y tipos:** `ruff check`, `ruff format --check`, `mypy`.
2. **Tests:** `pytest` con cobertura mínima de 85 %.
3. **Arranque:** `automode` levanta y responden `/api/health` y `/`.

El `Jenkinsfile` repite esas etapas en un contenedor `python:3.14-slim`, como segundo resguardo.

En GitHub Actions, para ahorrar minutos:

| Job | Cuándo corre |
|---|---|
| Lint (ruff) | Push a `main` y cada PR |
| Tests y tipos (Windows), Arranque | Solo a mano (`workflow_dispatch`); si no, aparecen como omitidos |
| Release | Al pushear un tag `vX.Y.Z` |

Cifras de la versión actual: 151 pruebas, 95 % de cobertura (medido el 27 de diciembre de 2026 en Windows 11).

## Decisiones de diseño

- **Hook en vez de clics**: el contrato de Claude Code es estable y auditable; la pantalla no
  ([ADR 0001](docs/adr/0001-hook-en-vez-de-clics.md)).
- **`PermissionRequest` y no `PreToolUse`**: solo se decide cuando había una pregunta que contestar.
- **`aceptar_todo` sin excepciones**: hace lo que dice su nombre; quien quiera límites usa `reglas`
  ([ADR 0002](docs/adr/0002-aceptar-todo-sin-excepciones.md)).
- **Ante la duda, preguntar**: app apagada o YAML roto nunca terminan en una aprobación.
- **Token incluso en localhost**: sin él, una página abierta en el navegador podría activar `aceptar_todo`
  llamando a la API.
- **Políticas administradas se informan, no se esquivan**: la decisión es de quien administra el equipo.
- **CI mínimo en GitHub y completo en local**: ahorra minutos de Actions; el costo es que un verde en GitHub
  **solo garantiza lint y formato**, así que `ci_local.ps1` es obligatorio antes de pushear.

## Autor

**Nicolás Andrés Cano Leal**\
Backend Engineer → SRE | Python · Django · Kubernetes · Terraform · CI/CD

- LinkedIn: [linkedin.com/in/nicolasandrescl](https://www.linkedin.com/in/nicolasandrescl/)
- Portafolio: [nicolasandrescl.github.io](https://nicolasandrescl.github.io/)

AutoMode v0.1.0 · 27 de diciembre de 2026
