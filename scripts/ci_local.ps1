<#
.SYNOPSIS
    Verificación completa de AutoMode sobre un clon limpio de HEAD.

.DESCRIPTION
    GitHub Actions solo corre ruff, así que esto es lo que hay que pasar antes de
    cada push. Se clona HEAD en una carpeta temporal (no se usa el working copy),
    se instala en un venv nuevo con Python 3.14 y se corre lint, formato, tipos,
    tests con cobertura y arranque de la app. Al final borra la carpeta temporal,
    aunque algo falle.

    La prueba de arranque usa el puerto 8799 y una carpeta de datos dentro del
    clon: no toca ~/.automode ni ~/.claude.

.EXAMPLE
    .\scripts\ci_local.ps1

    Refactor: Nicolás Cano Leal / Fecha: 2026-12-27
#>

# 'Continue' y no 'Stop': en PowerShell 5.1, cualquier línea que un comando nativo
# escriba en stderr sería un error terminante. Cada paso se mide con $LASTEXITCODE.
$ErrorActionPreference = 'Continue'

$repo = git -C $PSScriptRoot rev-parse --show-toplevel
if ($LASTEXITCODE -ne 0) { Write-Host 'Esto no es un repositorio git.' -ForegroundColor Red; exit 1 }

$destino = Join-Path ([IO.Path]::GetTempPath()) ("automode-ci-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
$puertoPrevio = $env:AUTOMODE_PUERTO
$directorioPrevio = $env:AUTOMODE_DIRECTORIO
$fallos = 0

function Invoke-Paso([string]$nombre, [scriptblock]$bloque) {
    Write-Host "`n=== $nombre ===" -ForegroundColor Cyan
    & $bloque
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  X $nombre falló (exit $LASTEXITCODE)" -ForegroundColor Red
        $script:fallos++
    } else {
        Write-Host "  OK $nombre" -ForegroundColor Green
    }
}

try {
    git clone --quiet $repo $destino
    if ($LASTEXITCODE -ne 0) { throw 'git clone falló (¿hay algún commit?)' }
    Push-Location $destino
    py -3.14 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'no se pudo crear el venv con Python 3.14' }
    $bin = Join-Path $destino '.venv\Scripts'
    & "$bin\python.exe" -m pip install --quiet --disable-pip-version-check -e ".[dev]"
    if ($LASTEXITCODE -ne 0) { throw 'pip install falló' }

    # Mismos entrypoints que el workflow (ruff, mypy, pytest), no "python -m".
    Invoke-Paso 'ruff check'   { & "$bin\ruff.exe" check . }
    Invoke-Paso 'ruff format'  { & "$bin\ruff.exe" format --check . }
    Invoke-Paso 'mypy'         { & "$bin\mypy.exe" }
    Invoke-Paso 'pytest + cov' { & "$bin\pytest.exe" -rs --cov --cov-report=term-missing --cov-fail-under=85 }

    # Arranque: sin -e, prueba el paquete tal como se instala.
    & "$bin\python.exe" -m pip install --quiet --disable-pip-version-check --no-deps --force-reinstall .
    if ($LASTEXITCODE -ne 0) { throw 'pip install . falló' }

    $env:AUTOMODE_PUERTO = '8799'
    $env:AUTOMODE_DIRECTORIO = Join-Path $destino '.automode-ci'
    $base = "http://127.0.0.1:$env:AUTOMODE_PUERTO"

    curl.exe --noproxy '*' --silent --max-time 2 --output NUL "$base/api/health"
    if ($LASTEXITCODE -eq 0) { throw "el puerto $env:AUTOMODE_PUERTO ya está en uso" }

    $proceso = Start-Process -FilePath "$bin\automode.exe" -PassThru -NoNewWindow `
        -RedirectStandardOutput (Join-Path $destino 'salida.log') `
        -RedirectStandardError (Join-Path $destino 'errores.log')
    try {
        Invoke-Paso '/api/health' {
            curl.exe --noproxy '*' --fail --silent --show-error --retry 30 --retry-delay 1 --retry-all-errors "$base/api/health"
        }
        Invoke-Paso 'panel /' { curl.exe --noproxy '*' --fail --silent --show-error --output NUL "$base/" }
    } finally {
        # /T mata también el Python hijo que abre automode.exe.
        taskkill /PID $proceso.Id /T /F | Out-Null
        Start-Sleep -Seconds 1
        if ($fallos -gt 0) { Get-Content (Join-Path $destino 'errores.log') -ErrorAction SilentlyContinue }
    }
} catch {
    Write-Host "  X $($_.Exception.Message)" -ForegroundColor Red
    $fallos++
} finally {
    $env:AUTOMODE_PUERTO = $puertoPrevio
    $env:AUTOMODE_DIRECTORIO = $directorioPrevio
    if ((Get-Location).Path -like "$destino*") { Pop-Location }
    Remove-Item -Recurse -Force $destino -ErrorAction SilentlyContinue
}

if ($fallos -eq 0) { Write-Host "`nTodo en verde." -ForegroundColor Green; exit 0 }
Write-Host "`n$fallos paso(s) en rojo: NO pushees todavía." -ForegroundColor Red
exit 1
