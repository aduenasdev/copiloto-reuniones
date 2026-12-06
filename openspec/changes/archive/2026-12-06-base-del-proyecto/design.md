# Design: base-del-proyecto

## Contexto

Windows 11, Python 3.12 y un portátil sin tarjeta gráfica dedicada. Los agentes son Claude Code (programa) y Gemini en
Antigravity (revisa). Las comprobaciones son locales: no hay GitHub Actions, y el plan Free de GitHub no protege `main`
ni bloquea secretos en repositorios privados. Por eso las barreras tienen que estar en el equipo.

## Decisiones

### Una sola orden: `just check`

`just` ejecuta cada línea de la receta y se detiene en la primera que falla. La receta `check` encadena `lint`,
`types`, `arch`, `deps`, `test`, `secrets` y `specs`. El gancho `pre-push` de prek, el gancho `Stop` de Claude Code y
la revisión usan esa misma orden: no hay dos listas de comprobaciones que puedan separarse.

En Windows, `just` usa PowerShell (`windows-shell`), que está en cualquier equipo; Git Bash no siempre está en el
PATH.

### Barrera «100 % local»

- **En ejecución:** `pytest-socket` con `--allow-hosts=127.0.0.1,::1` bloquea cualquier `connect()` hacia fuera
  durante las pruebas. Se permite el propio equipo porque la fase 2 hablará con un servidor local de modelos.
- **En el código:** una prueba recorre el árbol sintáctico de `src/` y falla si encuentra importaciones de
  librerías de red. La descarga explícita de modelos (decisión 48) será el único módulo exento, y se añadirá a la
  lista con su propio cambio.

### Ganchos de Claude Code

- `PreToolUse`, con el matcher `*` (todas las herramientas: también PowerShell y las de servidores MCP como Serena):
  - **Claves:** bloquea, con código 2, una ruta, un patrón o una orden que apunte a `claves-fuera-repos`. Cuenta
    también las barras invertidas, las mayúsculas, los trozos entre comillas unidos con `+` y los comodines con al
    menos 3 letras fijas (`clav*`). Un comodín corto (`c*`) no cuenta.
  - **Órdenes prohibidas** (Bash y PowerShell):
    - la orden se parte con `shlex` en órdenes simples, respetando comillas y quitando antes los cuerpos de los
      heredocs;
    - se quitan asignaciones de entorno y envoltorios (`env`, `uv run`, `uvx`, `npx`) y se saltan las opciones
      globales de `git` (`-C`, `-c`) y de `gh` (`-R`);
    - se analizan también las órdenes anidadas (`bash -c`, `powershell -Command`, `eval`, `$(…)`);
    - si la orden no se puede analizar (comillas sin cerrar), se busca a lo bruto con expresiones regulares.
  - **Secretos:** comprueba siempre que gitleaks existe (si no, bloquea). Solo lo arranca si el texto tiene algo que
    gitleaks pudiera reconocer: un token de 20 o más caracteres sin espacios o una palabra clave de sus reglas
    genéricas (`key`, `token`, `secret`, `password`…). En este equipo, arrancar gitleaks cuesta 1,5-4 s; así una orden
    corta como `git status` no lo paga.
  - **Configuración de las barreras:** devuelve `permissionDecision: "ask"` si una herramienta de escritura apunta a
    esos ficheros (`file_path`, `notebook_path` o `relative_path`), o si una orden los nombra y además parece escribir
    (`>`, `sed -i`, `rm`, `mv`, `Set-Content`…). Es un indicio, no una prueba.
- `Stop`: si `stop_hook_active` es verdadero, deja terminar. Si hay cambios sin confirmar fuera de `docs/` y de los
  `.md` de la raíz, ejecuta `just check` y, si falla, devuelve el final de la salida con código 2.
- **Límite:** el análisis es de texto. Una variable (`G=gh; $G pr merge`) o un alias esconden el programa. No se intenta
  cubrirlo: la última barrera es la revisión de Alejandro, que es quien fusiona.
- Las órdenes se escriben como `"$CLAUDE_PROJECT_DIR/.venv/Scripts/python.exe" … || exit 2`. Si falta el entorno, el
  `|| exit 2` hace que la barrera bloquee en lugar de dejar pasar: Claude Code solo bloquea con el código 2.
- Los ganchos usan el Python del entorno directamente, no `uv run`, para no añadir medio segundo a cada llamada.

### Permisos de Claude Code

Lectura libre. Se deniegan `gh pr merge`, el push forzado y `gh repo delete`. Piden confirmación `git push`,
`git reset`, `git rebase`, borrar ramas y `rm -rf`. Las claves se protegen con el gancho, no con reglas de ruta, porque
el formato de rutas absolutas de Windows en los permisos no es fiable.

### Mensajes de commit

`scripts/check_commit_msg.py` funciona en el gancho `commit-msg`, sin dependencias. El trailer solo es obligatorio
cuando la rama es `feat|fix|chore/<id>` y existe `openspec/changes/<id>` (o su carpeta archivada). Así, los cambios de
nivel «ninguno» o «ficha» no necesitan un cambio de OpenSpec. Commitizen se usa para versiones y changelog, no para
comprobar mensajes: comprueba el formato, pero no el trailer.

### Capas

`import-linter`, con un contrato `layers`: `ui` → `app` → `audio | transcription` → `core`. `audio` y `transcription`
son independientes entre sí. Los paquetes se crean vacíos para que el contrato exista desde el primer día.

### Gemini y Antigravity

Antigravity lee `AGENTS.md` directamente, y `.gemini/settings.json` hace que Gemini CLI lo lea también si un día se
instala. El *workflow* `.agents/workflows/revisar-pr.md` guía la revisión: lee el diff contra las specs, ejecuta
`just check` y devuelve un informe con forma fija. No toca código, no hace commits y no sube nada.

## Riesgos

- **Un agente puede saltarse un gancho por otro camino.** La primera revisión encontró varios: opciones globales,
  formas de forzar el push, un `;` dentro de un mensaje, comodines, PowerShell y herramientas MCP. La segunda (`/code-review`) encontró otros siete: continuaciones de
  línea, prefijos de opciones, `bash -lc`, PowerShell sin `-Command`, opciones con valor de los envoltorios, rutas de
  Windows y `-XDELETE`. Todos son ya pruebas. Mitigación del resto: la última barrera está fuera del agente, en los ganchos de git, y la revisión es de
  una persona.
- **`git commit --no-verify` desactiva los ganchos de git.** `AGENTS.md` lo prohíbe, y el gancho `pre-push` vuelve a
  comprobarlo todo, salvo que también se use `--no-verify` en el push.
- **`just check` lento en el gancho `Stop`.** Solo corre si hay cambios en código, pruebas o scripts.

## Vuelta atrás

Revertir el PR deja el repositorio como tras el primer commit. Los ganchos de git se quitan con `prek uninstall`.
