# AGENTS.md · copiloto-reuniones

Reglas para cualquier agente de IA (Claude Code, Gemini en Antigravity) o persona que trabaje en este repositorio.
Léelas enteras antes de tocar nada.

## Qué es

Herramienta de escritorio para Windows que escucha una reunión, la transcribe en vivo separando lo que dice el usuario
(«Yo», micrófono) de lo que dicen los demás («Otros», salida de audio) y la guarda en Markdown al terminar. Es la
versión final (1.0.2): resumen, respuestas rápidas y separación de voces quedan fuera (`docs/plan.md`).
**Funciona 100 % en local:** ni el audio ni el texto salen del equipo. Python 3.12, PySide6, PyAudioWPatch, Silero VAD
y Parakeet v3 con onnx-asr. Repositorio público `aduenasdev/copiloto-reuniones`, con licencia MIT. El plan está en
`docs/plan.md`; las decisiones, en `docs/decisiones.md` y `docs/adr/`.

## Primer paso en un equipo nuevo

```sh
uv sync --frozen        # entorno y dependencias exactas
just hooks              # ganchos de git: sin esto no hay barreras locales
just check              # todo en verde antes de empezar
```

Herramientas necesarias en el PATH: `uv`, `just`, `prek`, `gitleaks` y Node (para `npx`).

## Proceso: OpenSpec, una rama y un PR por cambio

1. **Nivel de especificación según el riesgo** (el PR lo declara en su plantilla):
   - ninguno, para una errata;
   - una ficha corta en el PR, para un cambio pequeño sin comportamiento nuevo;
   - un cambio de OpenSpec, para todo lo que cambia el comportamiento;
   - una decisión aprobada antes de programar (ADR más cambio de OpenSpec), para lo que toca privacidad, audio en
     disco, red o secretos.
2. **Cambio de OpenSpec:** `just openspec new change <id>` y, dentro de `openspec/changes/<id>/`:
   - `proposal.md`: por qué, qué cambia y **qué queda fuera**;
   - las specs de cada capacidad, con requisitos SHALL/MUST y escenarios WHEN/THEN;
   - `design.md`, si hay decisiones técnicas;
   - `tasks.md`, donde cada tarea dice **cómo se comprueba**.
3. `just openspec validate <id> --strict` en verde **antes de programar**.
4. **Rama corta:** `feat/<id>`, `fix/<id>` o `chore/<id>`. Implementa y marca las tareas `- [x]`.
5. **Commits convencionales en español:** `<tipo>(<ámbito>): <descripción>`, con el trailer `OpenSpec-Change: <id>`
   (el gancho `commit-msg` lo exige en las ramas de cambio). Autor:
   `Alejandro Dueñas <253516461+aduenasdev@users.noreply.github.com>`, cuenta de GitHub `aduenasdev`. Sin `Co-Authored-By` ni firmas de herramientas.
6. **Antes del PR:** `just check` en verde (el gancho `pre-push` lo repite) y revisión del subagente `revisor`. No hay
   CI: la salida de `just check` se pega en el PR.
7. **PR a `main`** con la plantilla. El título se lee en el changelog: escríbelo para eso.
8. **Los agentes nunca fusionan, nunca fuerzan un push, nunca usan `--no-verify` y nunca borran ramas ni el
   repositorio.** Gemini revisa el PR con el *workflow* `revisar-pr` de Antigravity. Alejandro revisa y fusiona (merge
   commit o rebase, nunca squash), **en otra sesión, nunca en la misma en que se abre el PR**. Solo un arreglo urgente,
   con «urgente» en el título, puede fusionarse en la misma sesión.
9. **El archivo de OpenSpec va en el mismo PR:** el último commit antes de abrirlo es
   `just openspec archive <id> --yes`. Si la revisión pide cambios, se corrigen también las specs archivadas.

Las specs vigentes están en `openspec/specs/` (`just openspec list --specs`). Antes de cambiar un comportamiento, léelas.

## Quién hace qué

| | Claude Code | Gemini (Antigravity) | Alejandro |
|---|---|---|---|
| Proponer el cambio de OpenSpec | Sí | No | Aprueba lo que toca privacidad, red o secretos |
| Programar y hacer commits | Sí | No | Puede |
| Revisar | Subagente `revisor` y `/code-review` | *Workflow* `revisar-pr` | Revisión final, en otra sesión |
| Fusionar | Nunca | Nunca | Sí |

## Reglas no negociables

- **100 % local.** La aplicación no abre conexiones fuera del equipo; dentro del equipo sí puede (hoy, solo la tubería
  local de una sola instancia). El `.exe` lleva los modelos dentro y no tiene red (ADR 0012). Los modelos se descargan solo con `just modelos descargar` (ADR 0006):
  `adapters/models/download.py` es el único módulo con red, solo con `urllib.request`, solo hacia Hugging Face por
  HTTPS, con revisión fijada y SHA-256 por fichero, y solo lo importa `adapters/models/cli.py`. Las pruebas lo hacen
  cumplir (`tests/test_local_only.py`); ensanchar la excepción pide otro ADR. `PySide6.QtNetwork` cuenta como red;
  solo `ui/single_instance.py` importa de él `QLocalServer` y `QLocalSocket`, una tubería local del usuario, no red
  (ADR 0009). La aplicación carga los modelos desde su carpeta verificada y nunca descarga nada por su cuenta.
  onnxruntime trae telemetría: se apaga desde la aplicación y `tests/test_local_only.py` falla si sus binarios traen
  un cliente de red (ADR 0010). onnx-asr trae una descarga de Hugging Face: va sin extras, así que
  `huggingface_hub` no se instala (`just check` falla si aparece), y solo `adapters/asr/parakeet.py` lo importa
  (ADR 0011).
- **Sin audio en disco.** La transcripción se guarda solo cuando el usuario pulsa Guardar. Los logs dicen qué pasó,
  nunca lo que se dijo.
- **Secretos:** nunca en el repositorio, en el chat ni en una orden. La carpeta `claves-fuera-repos` no se lee, no se
  busca y no se modifica: el gancho del agente lo bloquea.
- **Idioma:** todo en español (docs, specs, commits, comentarios, logs y mensajes de las órdenes de desarrollo). En
  inglés solo los identificadores del código, los encabezados estructurales de OpenSpec y las palabras SHALL/MUST.
  **La interfaz del panel es multidioma** (ADR 0008):
  - sus textos están en `ui/i18n/`, en una dataclass `Texts` con un módulo por idioma; inglés por defecto e idioma de
    Windows si hay módulo;
  - ningún texto visible va escrito en un widget: se añade a `Texts` y a todos los idiomas;
  - un idioma nuevo es copiar `es.py` y traducirlo;
  - `core` y `app` no traducen: dan códigos (`NoticeCode`) y la interfaz los convierte en texto.
- **Arquitectura hexagonal** (ADR 0005; `.importlinter` y `tests/test_architecture.py`):
  - `core` tiene el dominio y los puertos (`Protocol`), con solo la librería estándar y numpy;
  - `app` (casos de uso) solo conoce `core`;
  - `adapters/<familia>/` implementa los puertos, solo conoce `core` y no conoce las demás familias;
  - `ui` conoce `app` y `core`, nunca `adapters`, y es la única que importa PySide6;
  - `bootstrap.py` es el único que lo une todo.

  **Motor nuevo** (voz o detector): adaptador en `adapters/<familia>/`, registro por nombre en
  `bootstrap.py` y la batería de `tests/contracts/` en verde. `app` y `ui` no se tocan. Un motor de voz o un
  detector, además, se mide con `just banco` y deja su entrada en `tests/audio/umbrales.toml`, con la medición en el
  PR. Un umbral se fija con margen sobre lo medido y no se sube para que algo pase. El banco no se edita a mano: se
  regenera con `just banco-generar`.
- **Tipos estrictos** (pyright `strict`) y cobertura mínima del 90 %. No se baja un umbral ni se desactiva una regla
  para que algo pase: se arregla el código. Si de verdad hace falta, va en la propuesta y lo aprueba Alejandro.
- **Licencias:** el código del repositorio es MIT (`LICENSE`). El código de proyectos AGPL (por ejemplo, Natively)
  se puede leer, pero no copiar. Las licencias de los modelos y de las voces del banco están en `docs/licencias.md`.

## Barreras

Son las mismas para personas y agentes, y fallan cerradas: si una comprobación no puede ejecutarse, la acción se
bloquea.

| Barrera | Dónde | Qué hace |
|---|---|---|
| `just check` | Gancho `pre-push`, gancho `Stop` de Claude Code y antes de cada PR | Formato, lint, tipos, capas, dependencias, pruebas con cobertura, secretos y OpenSpec |
| Secretos | Gancho `pre-commit` (gitleaks sobre lo preparado), gancho del agente (gitleaks sobre lo que va a escribir o ejecutar) y `just secrets` (historial) | Bloquea, sin mostrar el secreto |
| Mensajes de commit | Gancho `commit-msg` (`scripts/check_commit_msg.py`) | Formato convencional y trailer `OpenSpec-Change` |
| Órdenes prohibidas | Permisos y gancho de Claude Code (todas las herramientas, también PowerShell y MCP) | Fusionar (también por la API), forzar un push, borrar ramas remotas, desactivar los ganchos (`--no-verify`, `SKIP`, `core.hooksPath`, `prek uninstall`) y `gh repo delete`, también con opciones globales y en órdenes compuestas o anidadas |
| Configuración de las barreras | Gancho de Claude Code | Pide confirmación antes de editar, o de escribir con una orden, en `justfile`, `pyproject.toml`, `uv.lock`, `.pre-commit-config.yaml`, `.importlinter`, `.gitleaks.toml`, `AGENTS.md`, `CLAUDE.md`, `.claude/`, `.agents/workflows/`, `.gemini/settings.json`, `.mcp.json`, `.git/hooks/`, `openspec/config.yaml`, `scripts/check_commit_msg.py` y `scripts/agent_hooks/` |
| Red | `pytest-socket` y `tests/test_local_only.py` | Las pruebas fallan si algo se conecta fuera o la aplicación importa librerías de red |

El repositorio es público: GitHub protege `main` (solo por PR) y bloquea secretos al subir. Sin CI, la última barrera
sigue siendo local y la revisión es de una persona (ADR 0004). Antigravity no tiene ganchos: con Gemini valen los
ganchos de git y `just check`.

Los ganchos del agente analizan órdenes y rutas como texto: una variable o un alias pueden esconder el programa. No se
busca la forma de esquivarlos. Si un gancho bloquea algo que hace falta, se dice en el PR y lo decide Alejandro.

## Dónde está cada cosa

| Ruta | Qué hay |
|---|---|
| `src/meeting_copilot/` | La aplicación, hexagonal: `core` (dominio y puertos), `app`, `adapters`, `ui` y `bootstrap.py` |
| `tests/` | Pruebas con pytest; contratos de los puertos en `tests/contracts/` |
| `tests/audio/` | Banco de audio: WAV sintéticos, `banco.toml` (generado, con hashes) y `umbrales.toml` (`[[detector]]` y `[[combinacion]]`) |
| `src/meeting_copilot/adapters/audio/` | Fuentes de audio: WASAPI con PyAudioWPatch (`wasapi.py`), remuestreo a 16 kHz (`resample.py`), WAV y falsas |
| `typings/` | Stubs de tipos de librerías que no traen los suyos (PyAudioWPatch y onnxruntime) |
| `src/meeting_copilot/adapters/asr/` | Motores de voz: Parakeet v3 con onnx-asr (`parakeet.py`, ADR 0011) y el falso |
| `src/meeting_copilot/adapters/vad/` | Detectores de voz: Silero en streaming con onnxruntime (`silero.py`, ADR 0010) y el falso |
| `src/meeting_copilot/adapters/models/` | Catálogo de modelos (revisión y hashes), carpeta local y la única descarga con red (ADR 0006) |
| `src/meeting_copilot/adapters/settings/` · `adapters/storage/` | Configuración en TOML (`%APPDATA%`) y reuniones en Markdown, con escritura atómica (ADR 0007) |
| `src/meeting_copilot/ui/` | Panel: `panel.py` decide, `main_window.py` y los diálogos muestran, `bridge.py` pasa los avisos entre hilos, `theme.py` tiene los colores, `i18n/` los textos, `icons/` y `fonts/` |
| `packaging/` · `scripts/empaquetar.py` | Receta de PyInstaller y empaquetado del `.exe` con los modelos verificados en `modelos\` junto a él (spec `ejecutable`). La aplicación empaquetada busca los modelos en la variable `MEETING_COPILOT_MODELOS`, después en esa carpeta y por último en `%LOCALAPPDATA%` |
| `scripts/banco/` | Generación del banco (voces libres de Piper, ejecutado con `uvx`) y evaluación de los motores |
| `scripts/check_commit_msg.py` | Comprobador del gancho `commit-msg` |
| `scripts/agent_hooks/` | Ganchos `PreToolUse` y `Stop` de Claude Code |
| `justfile` | Órdenes del proyecto (`just --list`) |
| `pyproject.toml` · `uv.lock` | Dependencias y configuración de Ruff, pyright, pytest, deptry y Commitizen |
| `.importlinter` · `.gitleaks.toml` · `.pre-commit-config.yaml` | Arquitectura, secretos y ganchos de git |
| `.claude/` | Ajustes, permisos, ganchos, el subagente `revisor` y las skills de OpenSpec |
| `.agents/` | Skills de OpenSpec y el *workflow* `revisar-pr` para Antigravity |
| `.gemini/settings.json` | Hace que Gemini CLI lea este fichero |
| `.mcp.json` | Context7: documentación al día de las librerías |
| `openspec/` | `config.yaml`, specs vigentes y cambios |
| `docs/` | Estudio, decisiones, ADR, plan y licencias |

## Cómo comprobar

```sh
just check                              # todo; termina en verde o dice qué falla
just test -k nombre                     # una prueba
just banco --vad fake --asr fake        # métricas de un detector y un motor con el banco de audio
just banco-generar                      # regenera el banco con Piper (red la primera vez: voces davefx y ald)
just panel                              # abre el panel; `--falso`, sin hardware y todo en memoria
just captura                            # micrófonos y salidas; `--segundos 5` mide niveles en vivo (no guarda audio)
just modelos                            # estado de los modelos locales; `descargar <id>|todos` (red) y `verificar`
just ejecutable                         # el .exe y su .zip en dist\ (versión final; modelos descargados antes)
just fmt                                # arregla formato y lint automático
just audit                              # vulnerabilidades en dependencias (necesita red)
just openspec validate --all --strict   # specs
```

## Trampas conocidas

- **Captura *loopback* de WASAPI:**
  - solo entrega datos mientras suena algo, así que una lectura bloqueante se cuelga: hay que leer siempre en modo
    *callback*;
  - si el dispositivo de salida está silenciado, llega silencio absoluto (ceros): `LiveSession` avisa con
    `on_warning` a los 3 s;
  - `wasapi.py` ya lo resuelve: *callback*, elección por nombre (el índice de PortAudio cambia al enchufar) y hora
    del reloj de la sesión, no por cuenta de muestras.
- **WASAPI compartido** solo acepta el formato del dispositivo (aquí, 48 kHz estéreo). Los modelos piden 16 kHz mono:
  `Resampler` lo convierte. El micrófono tarda alrededor de 1 s en entregar el primer bloque.
- **Whisper alucina con el silencio** («Gracias.»). A ningún motor se le manda un trozo sin voz: para eso está el VAD.
- **Rendimiento en CPU** (Core 5 120U, sin gráfica dedicada):
  - Parakeet v3 int8 tarda 2,3 s en 8,2 s de audio; Whisper small, 10,5 s;
  - Parakeet va mejor con 4 hilos (latencia p95 de 0,96 s en el banco; con 1 hilo, 5,8 s), y su primera llamada
    tarda varias veces más: el adaptador la hace al cargar;
  - más hilos empeoran Whisper (núcleos de eficiencia o calor);
  - Silero corta con unos 0,7 s de retraso (p95 de 0,69 s en el banco) y gasta un 1 % del tiempo del audio, con un hilo;
  - mide antes de suponer.
- **PATH:** `just` y `prek` están en `%USERPROFILE%\.local\bin` y gitleaks, en su carpeta de WinGet. Una consola
  abierta antes de instalarlos no los ve: hay que abrir otra.
- **`VIRTUAL_ENV` de otro proyecto:** uv avisa y usa el `.venv` de este. No pasa nada.
- **`just` en Windows usa PowerShell** (`windows-shell`): en las recetas no vale la sintaxis de bash.
- **Fuentes del panel:** Sora y Atkinson Hyperlegible Next no tienen «●», «⋯», «↓», «✓», «✗» ni «→». Un texto
  de `Texts` con ellos sale con cajas vacías; para eso hay iconos SVG. `test_idiomas` lo comprueba.
- **Modelos en las pruebas:** `tests/conftest.py` da a cada prueba una carpeta de modelos vacía (con Silero
  descargado, sería el detector por defecto y cambiaría lo que ven las pruebas del panel). La que necesita un modelo
  real pide el *fixture* `real_models` y se salta, con el motivo, si no está descargado.
- **Pruebas de la interfaz:** sin ventanas (`QT_QPA_PLATFORM=offscreen`, en `tests/conftest.py`) y con el panel de
  `tests/panel_kit.py`. La pregunta de guardar y la confirmación de borrar se sustituyen (`ask_save`,
  `confirm_delete`): un diálogo modal real bloquearía la prueba.
- **`openspec archive` con una capacidad nueva** deja en `openspec/specs/<capacidad>/spec.md` un `## Purpose` de
  relleno («TBD…»), y `validate --strict` lo rechaza. Hay que escribirlo en el mismo commit de archivo, antes de
  subir.
