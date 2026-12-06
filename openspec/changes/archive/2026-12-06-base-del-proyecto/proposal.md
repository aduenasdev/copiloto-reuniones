# Proposal: base-del-proyecto

## Why

El repositorio nace con el estudio y las decisiones de partida ([docs/decisiones.md](../../../docs/decisiones.md)), pero sin
código ni reglas. Antes de escribir la primera línea de la aplicación hace falta la base sobre la que trabajarán los
agentes: el proyecto de Python, las reglas que leen Claude y Gemini y, sobre todo, las barreras que hacen que «hecho»
no sea solo la opinión del agente. Las mismas barreras sirven para personas y agentes, y fallan cerradas.

Nivel de especificación: decisión aprobada antes de programar. Toca la garantía de que nada sale del equipo y la
gestión de secretos, y las decisiones las aprobó Alejandro el 6-dic-2026 («todo lo recomendado, repo privado, CI local»).

## What Changes

- Proyecto de Python con **uv** (Python 3.12 fijado, `uv.lock`) y el paquete vacío `meeting_copilot`, organizado en
  capas: `ui` → `app` → `audio` | `transcription` → `core`.
- Comprobaciones: **Ruff** (formato y lint), **pyright** estricto, **pytest** con cobertura, **Hypothesis**,
  **import-linter** (capas), **deptry**, **gitleaks** y validación de OpenSpec. Una sola orden, `just check`, las
  ejecuta todas. `just audit` (pip-audit) queda aparte porque necesita red.
- Barrera «100 % local» en las pruebas: ninguna prueba puede conectarse fuera del propio equipo, y el código de la
  aplicación no puede importar librerías de red.
- Ganchos de git con **prek**:
  - antes de cada commit, gitleaks sobre lo preparado y Ruff;
  - en el mensaje, el formato convencional y el trailer `OpenSpec-Change`;
  - antes de cada push, `just check`.
- Ganchos y permisos de **Claude Code** (`.claude/settings.json`):
  - antes de escribir o ejecutar, gitleaks sobre el contenido;
  - bloqueo de cualquier acceso a `claves-fuera-repos`;
  - confirmación antes de tocar la configuración de las barreras;
  - al terminar, `just check` si hay cambios;
  - prohibido `gh pr merge`, el push forzado y borrar el repositorio.
- Reglas para agentes: `AGENTS.md` como única fuente, `CLAUDE.md` con `@AGENTS.md` y `.gemini/settings.json`
  apuntando a `AGENTS.md`. Subagente `revisor` para Claude, *workflow* `revisar-pr` para Gemini en Antigravity y
  Context7 como servidor MCP del proyecto.
- `openspec/config.yaml` con el contexto del proyecto y las reglas de propuesta, tareas y specs.
- Documentación: ADR de las cuatro decisiones de fondo, `docs/plan.md`, `docs/licencias.md`, plantilla de PR,
  Dependabot y Commitizen para versiones y changelog.

## Capabilities

### New Capabilities

- `barreras`: las comprobaciones que bloquean un cambio antes de que llegue a `main`, iguales para personas y agentes.

### Modified Capabilities

Ninguna.

## Fuera del alcance

- **Código de la aplicación:** captura, voz, interfaz y modelos llegan en los cambios de la fase 1 (`docs/plan.md`).
- **GitHub Actions:** decisión de Alejandro: las comprobaciones son locales.
- **Protección de `main` y bloqueo de secretos en GitHub:** el plan Free no los ofrece en repositorios privados. Lo
  cubren los ganchos locales, los permisos del agente y la revisión (ADR 0004).
- **El script que mide los PR:** llega en su propio cambio. Los datos de GitHub se conservan, así que el primer PR se
  medirá igual.
- **Gemini CLI:** no se instala. Gemini trabaja desde Antigravity, que no tiene ganchos documentados.

## Impact

- Ficheros nuevos en la raíz, `src/`, `tests/`, `scripts/`, `docs/`, `.claude/`, `.agents/`, `.gemini/` y `.github/`.
- Herramientas en el equipo: uv, just, prek y gitleaks (ya instaladas) y Node para ejecutar OpenSpec con `npx`.
- Cada commit y cada push pasan por los ganchos. Sin `prek install`, los ganchos de git no existen: es el primer paso de
  `AGENTS.md`.
