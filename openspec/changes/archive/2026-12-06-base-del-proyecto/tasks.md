## 1. Proyecto de Python

- [x] 1.1 `pyproject.toml` con uv, Python 3.12, paquete `meeting_copilot` en `src/` con sus capas vacías y dependencias de desarrollo fijadas en `uv.lock` (se comprueba con `uv sync --frozen`)
- [x] 1.2 Configuración de Ruff, pyright estricto, pytest (cobertura mínima del 90 % y `--allow-hosts`), deptry y Commitizen en `pyproject.toml`; contrato de capas en `.importlinter` (se comprueba con `just check`)
- [x] 1.3 `justfile` con `check`, `lint`, `types`, `arch`, `deps`, `test`, `secrets`, `specs`, `audit`, `fmt` y `hooks` (se comprueba con `just --list` y `just check`)

## 2. Barreras

- [x] 2.1 Prueba de red: conectar a una dirección externa queda bloqueado (se comprueba con `just test`)
- [x] 2.2 Prueba de importaciones: `src/` no importa librerías de red, y la prueba falla si se añade una (se comprueba con una prueba que analiza un módulo de ejemplo con `import requests`)
- [x] 2.3 `scripts/check_commit_msg.py` y sus pruebas: formato convencional, trailer obligatorio en ramas de cambio, id distinto y commits de fusión exentos (se comprueba con `just test` y con un commit de prueba rechazado)
- [x] 2.4 `.pre-commit-config.yaml` para prek: gitleaks y Ruff antes de cada commit, mensaje en `commit-msg` y `just check` antes de cada push; `.gitleaks.toml` excluye las cachés (se comprueba con `prek install` y un commit con un token de prueba, que se rechaza)
- [x] 2.5 Ganchos de Claude Code en `scripts/agent_hooks/` y sus pruebas: secreto bloqueado, claves bloqueadas, configuración con confirmación, gitleaks ausente bloquea y Stop sin bucle (se comprueba con `just test`)
- [x] 2.6 `.claude/settings.json` con los ganchos y los permisos: denegados `gh pr merge`, el push forzado y `gh repo delete` (se comprueba ejecutando las órdenes de los ganchos desde Git Bash: `gh pr merge` dentro de una orden compuesta → 2, `git status` → 0, editar `justfile` → confirmación y sin `.venv` → 2)
- [x] 2.7 Correcciones de la revisión del subagente:
  - análisis de órdenes con `shlex`: opciones globales, comillas, heredocs, órdenes anidadas, desactivar ganchos y fusionar por la API;
  - matcher `*`;
  - claves con comodines y trozos entre comillas;
  - escritura en la configuración desde órdenes;
  - importaciones dinámicas de red;
  - el gancho `Stop` mira todo menos la documentación;
  - filtro previo para gitleaks;
  - pruebas de configuración (`tests/test_barrier_config.py`), con un commit real con un secreto en un repositorio temporal.

  Se comprueba con `just test`: 158 pruebas.
- [x] 2.8 Correcciones de la segunda revisión (`/code-review` en la sesión del repositorio):
  - continuaciones de línea (`\` y acento grave);
  - `-S` en el commit;
  - prefijos de opciones largas (`--no-veri`, `--forc`);
  - `bash -lc`, prefijos de `-Command` y orden suelta de PowerShell, más `-EncodedCommand` prohibido;
  - opciones con valor de `env`, `sudo`, `xargs` y `time`, y `env -S`;
  - rutas de Windows en PowerShell;
  - `gh api -XDELETE`;
  - toda la carpeta `.claude/` protegida;
  - `just test` con los argumentos tal cual.

  Se comprueba con `just test` (183 pruebas) y con `just test -k "powershell and not codificada"` (8 seleccionadas).

## 3. Agentes

- [x] 3.1 `AGENTS.md` (proceso, reglas, barreras, mapa y trampas), `CLAUDE.md` con `@AGENTS.md` y `.gemini/settings.json` con `context.fileName` (se comprueba leyendo los ficheros)
- [x] 3.2 Subagente `.claude/agents/revisor.md` y *workflow* `.agents/workflows/revisar-pr.md` con informe de forma fija (se comprueba leyendo los ficheros)
- [x] 3.3 `.mcp.json` con Context7 (se comprueba con JSON válido)
- [x] 3.4 `openspec/config.yaml` con contexto y reglas (se comprueba con `openspec validate --all --strict`)

## 4. Documentación y GitHub

- [x] 4.1 ADR 0001-0004 en `docs/adr/`, `docs/plan.md` y `docs/licencias.md`; decisiones tomadas anotadas en `docs/decisiones.md` (se comprueba leyendo los ficheros)
- [x] 4.2 `.github/pull_request_template.md` con el nivel de especificación y la salida de `just check`, y `.github/dependabot.yml` para uv (se comprueba leyendo los ficheros)
- [x] 4.3 Repositorio privado `aduenasdev/copiloto-reuniones`: rama borrada al fusionar, sin squash y alertas de Dependabot activas (se comprueba con `gh api repos/aduenasdev/copiloto-reuniones`)

## 5. Comprobación

- [x] 5.1 `just check` en verde y el cambio validado con `openspec validate base-del-proyecto --strict`
- [x] 5.2 Este PR se archiva en su último commit y no se fusiona en la sesión en que se abre
