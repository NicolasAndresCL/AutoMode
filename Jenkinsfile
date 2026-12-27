// Resguardo local de AutoMode: las mismas etapas que scripts/ci_local.ps1, en un contenedor efímero.
// Cubre Linux; lo específico de Windows lo verifica ci_local.ps1. No usa credenciales: si algún día
// hace falta una, va en el credential store de Jenkins (withCredentials), nunca aquí.
pipeline {
    agent {
        docker { image 'python:3.14-slim' }
    }

    options {
        timeout(time: 15, unit: 'MINUTES')
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '20'))
    }

    environment {
        // El contenedor corre con el usuario del agente: HOME y el venv deben ser escribibles.
        HOME = "${env.WORKSPACE}/.home-ci"
        PATH = "${env.WORKSPACE}/.venv/bin:${env.PATH}"
        PIP_DISABLE_PIP_VERSION_CHECK = '1'
    }

    stages {
        stage('Lint') {
            steps {
                sh 'rm -rf .venv .home-ci .automode-ci && python -m venv .venv'
                sh 'pip install -q -e ".[dev]"'
                sh 'ruff check .'
                sh 'ruff format --check .'
            }
        }

        stage('Tipos') {
            steps { sh 'mypy' }
        }

        stage('Tests') {
            steps {
                sh '''pytest -rs --cov --cov-report=term-missing --cov-fail-under=85 \
                    --junitxml=reports/junit.xml'''
            }
            post {
                always { junit allowEmptyResults: true, testResults: 'reports/junit.xml' }
            }
        }

        stage('Arranque') {
            environment {
                AUTOMODE_PUERTO = '8765'
                AUTOMODE_DIRECTORIO = "${env.WORKSPACE}/.automode-ci"
            }
            steps {
                // Sin -e: prueba el paquete tal como se instala. La imagen slim no trae curl.
                sh 'pip install -q --no-deps --force-reinstall .'
                sh '''
                    automode > arranque.log 2>&1 &
                    pid=$!
                    trap 'kill $pid 2>/dev/null || true' EXIT
                    python - <<'PY' || { cat arranque.log; exit 1; }
import time
import urllib.request

# Sin proxy: el tráfico es local.
abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
base = "http://127.0.0.1:8765"
for intento in range(30):
    try:
        abrir(f"{base}/api/health", timeout=2)
        break
    except OSError:
        if intento == 29:
            raise
        time.sleep(1)
abrir(f"{base}/", timeout=10)
print("/api/health y / responden")
PY
                '''
            }
        }
    }

    post {
        success { echo 'AutoMode: todas las etapas en verde.' }
        failure { echo 'AutoMode: build en rojo. Mira la primera etapa que falló.' }
    }
}
