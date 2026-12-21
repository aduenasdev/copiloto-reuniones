# Órdenes del proyecto. `just` sin nada ejecuta `just check`.

set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

openspec := "npx -y @fission-ai/openspec@2.3.0"

# Todas las comprobaciones: la usan el gancho pre-push, el gancho Stop de Claude Code y la revisión
check: lint types arch deps test secrets specs

# Formato y lint, sin tocar ficheros
lint:
    uv run --frozen ruff format --check .
    uv run --frozen ruff check .

# Tipos en modo estricto
types:
    uv run --frozen pyright

# Contrato de capas (.importlinter)
arch:
    uv run --frozen lint-imports

# Dependencias declaradas frente a las usadas
deps:
    uv run --frozen deptry src

# Pruebas con cobertura y sin conexiones hacia fuera. Los argumentos llegan tal cual a pytest:
# `just test -k "hooks and push"` funciona aunque `just` use PowerShell.
[positional-arguments]
[script("uv", "run", "--frozen", "python")]
test *args:
    import sys
    import pytest
    sys.exit(pytest.main(sys.argv[1:]))

# Secretos en todo el historial, en lo preparado y en lo modificado sin preparar
secrets:
    gitleaks git . --no-banner --redact
    gitleaks git . --pre-commit --staged --no-banner --redact
    gitleaks git . --pre-commit --no-banner --redact

# Specs y cambios de OpenSpec
specs:
    {{ openspec }} validate --all --strict --no-interactive

# Banco de audio: métricas de un detector y un motor, por ejemplo `just banco --vad fake --asr fake`
banco *args:
    uv run --frozen python -m scripts.banco.evaluar {{ args }}

# Versión final: el .exe de Windows con los modelos dentro y su .zip, en dist\ (spec `ejecutable`)
ejecutable *args:
    uv run --frozen python -m scripts.empaquetar {{ args }}

# Regenera las grabaciones del banco con las voces libres de Piper (davefx y ald) y reescribe banco.toml.
# Piper (GPL-3.0, fuera de las dependencias del proyecto) descarga las voces; el script comprueba su SHA-256.
banco-generar:
    uvx --from piper-tts==1.9.2 python -m piper.download_voices es_ES-davefx-medium es_MX-ald-medium --data-dir build/voces-banco
    uv run --frozen python -m scripts.banco.generar

# Captura: lista micrófonos y salidas; con `--segundos N` mide los niveles en vivo (no guarda audio)
captura *args:
    uv run --frozen python -m scripts.captura {{ args }}

# Abre el panel. `just panel --falso`: audio, configuración y reuniones falsos y en memoria
panel *args:
    uv run --frozen python -m meeting_copilot {{ args }}

# Modelos locales: `just modelos` (estado), `just modelos descargar <modelo>|todos` (necesita red, ADR 0006)
# y `just modelos verificar`
modelos *args:
    uv run --frozen python -m meeting_copilot.adapters.models {{ args }}

# Vulnerabilidades conocidas en las dependencias (necesita red, por eso no está en check)
audit:
    uv run --frozen pip-audit --skip-editable

# Arregla el formato y lo que Ruff sepa arreglar
fmt:
    uv run --frozen ruff format .
    uv run --frozen ruff check --fix .

# Instala los ganchos de git: pre-commit, commit-msg y pre-push
hooks:
    prek install --install-hooks

# OpenSpec con la versión fijada, por ejemplo: just openspec list
openspec *args:
    {{ openspec }} {{ args }}
