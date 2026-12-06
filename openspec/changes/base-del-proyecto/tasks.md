## 1. Proyecto de Python

- [ ] 1.1 `pyproject.toml` con uv, Python 3.12, paquete `meeting_copilot` en `src/` con sus capas vacías y dependencias de desarrollo fijadas en `uv.lock` (se comprueba con `uv sync --frozen`)
- [ ] 1.2 Configuración de Ruff, pyright estricto, pytest (cobertura mínima del 90 % y `--allow-hosts`), deptry y Commitizen en `pyproject.toml`; contrato de capas en `.importlinter` (se comprueba con `just check`)
- [ ] 1.3 `justfile` con `check`, `lint`, `types`, `arch`, `deps`, `test`, `secrets`, `specs`, `audit`, `fmt` y `hooks` (se comprueba con `just --list` y `just check`)

## 2. Barreras

- [ ] 2.1 Prueba de red: conectar a una dirección externa queda bloqueado (se comprueba con `just test`)
- [ ] 2.2 Prueba de importaciones: `src/` no importa librerías de red, y la prueba falla si se añade una (se comprueba con una prueba que analiza un módulo de ejemplo con `import requests`)
- [ ] 2.3 `scripts/check_commit_msg.py` y sus pruebas: formato convencional, trailer obligatorio en ramas de cambio, id distinto y commits de fusión exentos (se comprueba con `just test` y con un commit de prueba rechazado)
- [ ] 2.4 `.pre-commit-config.yaml` para prek: gitleaks y Ruff antes de cada commit, mensaje en `commit-msg` y `just check` antes de cada push; `.gitleaks.toml` excluye las cachés (se comprueba con `prek install` y un commit con un token de prueba, que se rechaza)
- [ ] 2.5 Ganchos de Claude Code en `scripts/agent_hooks/` y sus pruebas: secreto bloqueado, claves bloqueadas, configuración con confirmación, gitleaks ausente bloquea y Stop sin bucle (se comprueba con `just test`)
- [ ] 2.6 `.claude/settings.json` con los ganchos y los permisos: denegados `gh pr merge`, el push forzado y `gh repo delete` (se comprueba leyendo el fichero y con la carga de ajustes de Claude Code sin errores)

## 3. Agentes

- [ ] 3.1 `AGENTS.md` (proceso, reglas, barreras, mapa y trampas), `CLAUDE.md` con `@AGENTS.md` y `.gemini/settings.json` con `context.fileName` (se comprueba leyendo los ficheros)
- [ ] 3.2 Subagente `.claude/agents/revisor.md` y *workflow* `.agents/workflows/revisar-pr.md` con informe de forma fija (se comprueba leyendo los ficheros)
- [ ] 3.3 `.mcp.json` con Context7 (se comprueba con JSON válido)
- [ ] 3.4 `openspec/config.yaml` con contexto y reglas (se comprueba con `openspec validate --all --strict`)

## 4. Documentación y GitHub

- [ ] 4.1 ADR 0001-0004 en `docs/adr/`, `docs/plan.md` y `docs/licencias.md`; decisiones tomadas anotadas en `docs/decisiones.md` (se comprueba leyendo los ficheros)
- [ ] 4.2 `.github/pull_request_template.md` con el nivel de especificación y la salida de `just check`, y `.github/dependabot.yml` para uv (se comprueba leyendo los ficheros)
- [ ] 4.3 Repositorio privado `aduenasdev/copiloto-reuniones`: rama borrada al fusionar, sin squash y alertas de Dependabot activas (se comprueba con `gh api repos/aduenasdev/copiloto-reuniones`)

## 5. Comprobación

- [ ] 5.1 `just check` en verde y el cambio validado con `openspec validate base-del-proyecto --strict`
- [ ] 5.2 Este PR se archiva en su último commit y no se fusiona en la sesión en que se abre
