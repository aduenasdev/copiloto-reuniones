# 0004. Proceso con OpenSpec y barreras locales, sin CI

- Estado: aceptada
- Fecha: 2026-12-06
- Decide: Alejandro Dueñas («todo lo recomendado, repo privado, CI local»)
- Nota (21-dic-2026): el repositorio pasa a público, con licencia MIT. GitHub protege ya `main` (solo por PR) y
  bloquea secretos al subir; lo demás de esta decisión sigue igual, también la falta de CI.

## Contexto

La IA programa todo, así que el proceso tiene que hacer que su «hecho» se compruebe. Alejandro eligió:
- repositorio privado;
- comprobaciones locales, sin GitHub Actions.

Con el plan Free de GitHub, un repositorio privado no tiene protección de ramas ni bloqueo de secretos al subir.

## Decisión

- OpenSpec 2.3.0, con cuatro niveles de especificación según el riesgo, una rama y un PR por cambio y el cambio
  archivado en el mismo PR. Los agentes nunca fusionan, y Alejandro fusiona en otra sesión.
- Una sola orden, `just check`, que usan el gancho `pre-push`, el gancho `Stop` de Claude Code y la revisión.
- Ganchos de git con prek:
  - gitleaks y Ruff antes de cada commit;
  - el mensaje en `commit-msg`;
  - `just check` antes de cada push.
- Ganchos y permisos de Claude Code: secretos, carpeta de claves, órdenes prohibidas y confirmación para tocar la
  configuración de las barreras. Todos fallan cerrados.
- Claude programa; Gemini revisa en Antigravity con el *workflow* `revisar-pr`.
- Commitizen para versiones y changelog. Dependabot para avisos de vulnerabilidades.

## Consecuencias

- **Lo que no está:** GitHub no impide un push directo a `main` ni un merge sin revisión. Las barreras son:
  - el gancho del agente, que bloquea `gh pr merge`, el push forzado y `--no-verify`;
  - los ganchos de git;
  - la regla de `AGENTS.md`;
  - la revisión de Alejandro.

  Una persona con prisa puede saltárselas con `--no-verify`; queda a su criterio.
- **Los ganchos del agente son un filtro, no un muro.** Analizan la orden (comillas, heredocs, opciones globales,
  órdenes anidadas y comodines en las rutas), pero una variable o un alias pueden esconder el programa. La primera
  revisión encontró cinco formas de saltarlos; se corrigieron y quedaron como pruebas. Lo que quede lo para la
  revisión de Alejandro.
- **Arrancar gitleaks cuesta 1,5-4 s en este equipo.** El gancho solo lo llama cuando el texto podría llevar un secreto.
- Sin CI, la salida de `just check` se pega en cada PR.
- Si un día el repositorio pasa a público o el plan a Pro, se activan la protección de `main` y el bloqueo de secretos
  en GitHub, con su propio cambio.

## Alternativas descartadas

- **GitHub Actions en `windows-latest`:** sería la barrera fuera del equipo, pero Alejandro prefirió local.
- **Spec Kit, Kiro o BMAD:** más pesados, o atados a un editor; OpenSpec ya es su proceso.
