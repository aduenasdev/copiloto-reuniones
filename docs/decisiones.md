# Copiloto de reuniones: decisiones de partida

Comprobado el 6-dic-2026. Lista para decidir **antes de crear el repositorio**. Cada decisión lleva número, opciones, la que recomiendo y por qué.

> **Decidido por Alejandro el 6-dic-2026: «todo lo recomendado, repo privado, CI local».** En lo que se aparta de la recomendación o lo concreta:
>
> - **Alcance de «100 % local» (pregunta 1):** solo la herramienta en marcha. Claude y Gemini programan desde sus nubes.
> - **Punto 18, nombre:** `copiloto-reuniones`; el paquete de Python es `meeting_copilot` (identificadores en inglés, punto 7).
> - **Punto 19, repositorio:** privado; público desde el 21-dic-2026 (ver la nota de abajo).
> - **Punto 22, CI:** sin GitHub Actions. `just check` corre en el gancho `pre-push`, en el gancho de Claude Code y antes de cada PR.
> - **Punto 23, seguridad:** con GitHub Free, un repositorio privado no tiene protección de `main` ni bloqueo de secretos al subir. Quedan las alertas de Dependabot y las barreras locales (ADR 0004).
> - **Puntos 10 y 11, Gemini:** revisa con el *workflow* `revisar-pr` de Antigravity. Gemini CLI no se instala.
> - **Punto 44, interfaz:** PySide6.
>
> Las decisiones de fondo están en `docs/adr/`.
>
> **Cambios posteriores (anotados el 8-dic-2026):**
>
> - **Punto 14:** el repositorio solo configura Context7 (`.mcp.json`); Serena queda en la configuración del usuario.
> - **Punto 20:** GitHub Free no protege `main` en un repositorio privado (ADR 0004); la barrera es local.
> - **Punto 36:** la configuración es un TOML propio, sin pydantic-settings (ADR 0007).
> - **Puntos 48 y 49:** la versión final es un `.exe` de PyInstaller en modo carpeta, con los modelos dentro (ADR 0012).
> - **Punto 19 (21-dic-2026):** el repositorio pasa a público, como portafolio, con licencia MIT. El banco de audio
>   se regenera con voces libres de Piper y GitHub protege `main` y bloquea secretos al subir.
> - **Alcance (7-dic-2026):** capturar, transcribir y guardar el texto. El resumen, las respuestas rápidas y la
>   separación de voces quedan fuera (`docs/plan.md`).

## Punto de partida

- **La herramienta funciona 100 % en local.** Ni audio ni texto salen del equipo mientras está en marcha: nada de Groq, Gemini ni otras nubes. Las pruebas con Groq de [estudio.md](estudio.md) solo sirvieron para validar la captura.
- **Claude y Gemini solo se usan para programarla.** El código y las specs sí pasan por sus servicios, como en tus otros proyectos. Si también quieres que el desarrollo sea local, dímelo, porque cambia todo el apartado B.
- **Se trabaja como en alejandroduenasreal.me:**
  - `AGENTS.md` como única fuente de reglas.
  - Un cambio de OpenSpec por cada comportamiento nuevo, una rama y un PR por cambio, y el cambio archivado en el mismo PR.
  - Commits convencionales en español con `OpenSpec-Change`.
  - El agente nunca fusiona y tú revisas en otra sesión.
  - Las mismas barreras para personas y agentes, que fallan cerradas.
  - Cuatro niveles de especificación según el riesgo.
- **Equipo:** Intel Core 5 120U, gráfica Intel integrada, 16 GB y Windows 11. Ya instalados: git 2.53, gh 2.101, uv 0.13.5 y Node 22. No están instalados Gemini CLI, Ollama, gitleaks ni ruff.

## Lo que solo puedes decidir tú

En el resto vale la recomendación salvo que digas otra cosa. Estas no tienen una respuesta obvia:

1. **El alcance de «100 % local»:** ¿solo la herramienta en marcha (lo que asumo) o también el desarrollo?
2. **Punto 19, el repositorio:** ¿público como portafolio o privado?
3. **Punto 18, el nombre**, sobre todo si es público.
4. **Punto 22, la CI:** ¿GitHub Actions, como en tu web, o solo en local, como en el resto de tus proyectos?
5. **Puntos 10 y 11, Gemini:** ¿revisor en Antigravity, o también programa? ¿Instalo Gemini CLI?
6. **Punto 44, la interfaz:** ¿PySide6 (más robusta y fácil de probar) o CustomTkinter (más sencilla)?

## A. Proceso y especificación

| # | Decisión | Opciones | Recomiendo | Por qué |
|---|---|---|---|---|
| 1 | Marco de especificación | **OpenSpec** · GitHub Spec Kit · Kiro (IDE de AWS) · BMAD (equipo de ~20 agentes) · Tessl | OpenSpec | Ya lo usas y es el más ligero: trabaja por cambios, con pocos ficheros. Spec Kit es más pesado, Kiro obliga a cambiar de editor y BMAD es para productos con PRD y arquitectura previa |
| 2 | Versión de OpenSpec | 2.1.1 (la de tu web) · **2.3.0** (última, 2-dic) | 2.3.0, fijada en `npx -y @fission-ai/openspec@2.3.0` | Proyecto nuevo, sin nada que migrar. Se sube a mano y con su propio cambio |
| 3 | Herramientas que configura OpenSpec | Solo Claude Code · **Claude Code + Antigravity** · también Gemini CLI | Claude Code + Antigravity | `openspec init` genera las skills y órdenes de cada herramienta. Desde la 1.11 escribe en la carpeta `.agents/` de Antigravity |
| 4 | Niveles de especificación según el riesgo | **Los 4 de tu nota** (ninguno, ficha en el PR, cambio de OpenSpec, decisión aprobada antes de programar) · siempre OpenSpec | Los 4 niveles | El PR declara su nivel en la plantilla. La decisión previa se aplica a lo que toque privacidad: audio, transcripciones y la garantía de que nada sale del equipo |
| 5 | Reglas en `openspec/config.yaml` | **Las de tu web**: la propuesta dice qué queda fuera y cada tarea dice cómo se comprueba · más reglas | Las de tu web, más una: cada spec de audio dice con qué grabación de prueba se comprueba | Así la comprobación es repetible |
| 6 | Decisiones de arquitectura | Solo el `design.md` de cada cambio · **`design.md` + ADR cortos en `docs/adr/`** (formato MADR) | design.md + ADR | Las decisiones que afectan a todo el proyecto (motor de voz, modelo de texto, interfaz) duran más que un cambio |
| 7 | Idioma | **Todo en español; en inglés solo los identificadores del código** · todo en español, código incluido | Identificadores en inglés | Las librerías, los errores y los ejemplos están en inglés, y el código queda más uniforme. Docs, specs, commits, interfaz y comentarios, en español |
| 8 | Plan y pendientes | **`docs/plan.md` + cambios de OpenSpec** · Issues y Projects de GitHub | docs/plan.md | Igual que en tus otros proyectos: los documentos describen el estado actual y lo pendiente vive en el plan |

## B. Agentes: Claude y Gemini

| # | Decisión | Opciones | Recomiendo | Por qué |
|---|---|---|---|---|
| 9 | Fichero de reglas | **`AGENTS.md` único** · un fichero por herramienta | AGENTS.md único | `CLAUDE.md` solo contiene `@AGENTS.md`. Antigravity lee `AGENTS.md` directamente, y Gemini CLI lo lee con `context.fileName: ["AGENTS.md"]` en `.gemini/settings.json`. Así no hay `GEMINI.md` que se desincronice |
| 10 | Reparto entre modelos | **Claude programa y Gemini revisa** · los dos programan · solo Claude | Claude programa y Gemini revisa | Una revisión con otro modelo encuentra fallos distintos. Los dos trabajan con el mismo `AGENTS.md` y las mismas barreras |
| 11 | Herramienta para Gemini | **Antigravity** (ya lo usas) · instalar también Gemini CLI | Antigravity | Ya admite reglas (`AGENTS.md` y `.agents/rules/`), *workflows* (`.agents/workflows/`) y skills. Gemini CLI tiene ganchos (desde ene-2026), órdenes en TOML y subagentes experimentales; añadirlo solo si quieres revisar desde el terminal |
| 12 | Ganchos del agente (barreras) | **Claude Code**: antes de escribir o ejecutar, buscar secretos y bloquear cambios en la configuración de las comprobaciones; al terminar, `just check` · sin ganchos | Con ganchos | Usan el mismo comprobador que el gancho de git y la CI, y fallan cerrados. El gancho de fin comprueba `stop_hook_active` para no entrar en bucle. Antigravity no tiene ganchos documentados, así que la barrera final queda fuera del agente: git y la CI |
| 13 | Permisos | **Leer libre; editar con aprobación o en modo automático; `git push`, `reset` y borrados con confirmación; nunca `claves-fuera-repos` ni secretos** · más abiertos | Los de tu nota | En `.claude/settings.json` del repo, y la regla equivalente en Antigravity |
| 14 | Servidores MCP | **Serena** (ya lo usas) + **Context7** (documentación al día de las librerías) · más servidores · ninguno | Serena + Context7 | Context7 evita que el agente programe con APIs viejas (faster-whisper, PySide6, onnx-asr). Para GitHub basta `gh`; Playwright no hace falta, porque es una app de escritorio |
| 15 | Subagentes | **Los que trae Claude** (Explore y lectura de webs en Haiku) + uno propio, `revisor` · ninguno propio | Con `revisor` | El revisor lee el diff contra las specs y devuelve un informe corto con forma fija, como cuentas en tu nota de los subagentes |
| 16 | Revisión de cada PR | **`/code-review` de Claude + revisión de Gemini en Antigravity + tu revisión en otra sesión** · añadir un servicio externo (CodeRabbit, Gemini Code Assist en GitHub) | Sin servicios externos | Tres miradas y ningún servicio más con acceso al repositorio. Solo fusionas tú |
| 17 | Medir el trabajo de los agentes | **Un script como `metricas.py` de tu web**: PR con spec, correcciones, reversiones y tiempo hasta fusionar · no medir | Medir desde el primer PR | Línea de partida desde el día 1, como propones en tu plan de 90 días |

## C. Control de versiones y GitHub

| # | Decisión | Opciones | Recomiendo | Por qué |
|---|---|---|---|---|
| 18 | Nombre | `copiloto-reuniones` (la carpeta actual) · otro | Lo eliges tú | Si el repo va a ser público, mejor un nombre en inglés |
| 19 | Visibilidad del repositorio | Privado · **público** (portafolio, como `qmas` y `callreceipts`) | Lo decides tú; me inclino por público | Público enseña cómo trabajas con agentes, igual que tu web. Pide cuidado con nombres y datos personales y con no copiar código AGPL. Si es privado, la CI de Windows gasta minutos del plan gratuito |
| 20 | Ramas y fusión | **`main` protegida; `feat/<id>`, `fix/<id>` o `chore/<id>`; merge commit o rebase, nunca squash; la rama se borra al fusionar** | Igual que la web | Tu proceso actual |
| 21 | Commits | **Convencionales en español + trailer `OpenSpec-Change`, comprobados en el gancho `commit-msg`** · sin comprobar | Comprobados | Autor Alejandro Dueñas (cuenta `aduenasdev`), sin `Co-Authored-By` |
| 22 | CI | **GitHub Actions en `windows-latest`** con el check obligatorio `comprobar` y las acciones fijadas por SHA · sin CI, solo en local | Actions | Tu nota pide que la última barrera esté fuera del agente. Las pruebas usan grabaciones, no micrófono, así que corren en la CI. Hoy solo tu web usa Actions; aquí también estaría justificado |
| 23 | Seguridad del repositorio | **Escaneo de secretos con bloqueo de push, Dependabot (sabe leer `uv.lock`), avisos privados de vulnerabilidades y permisos de Actions en solo lectura** | Todo | Lo mismo que en tu web |
| 24 | Versiones y changelog | **Commitizen** (comprueba commits, sube la versión y genera el changelog) · git-cliff (solo changelog, muy configurable) · python-semantic-release · release-please (PR de release en GitHub) | Commitizen | Una sola herramienta en Python, que funciona en local, con SemVer y `CHANGELOG.md` |

## D. Calidad del código Python

| # | Decisión | Opciones | Recomiendo | Por qué |
|---|---|---|---|---|
| 25 | Proyecto y dependencias | **uv** con `pyproject.toml`, `uv.lock` y Python 3.12 fijado | uv | Ya lo tienes, y la captura funciona con 3.12 |
| 26 | Formato y lint | **Ruff** | Ruff | Sustituye a Black, isort, flake8 y casi todo pylint. Con sus reglas `S` cubre también bandit |
| 27 | Tipos | **pyright estricto** · Pyrefly (1.0 en mayo) · ty (Astral, rapidísimo) · mypy | pyright | El más maduro y el que más encuentra. Los tipos estrictos son una barrera muy útil con código escrito por un agente. ty y Pyrefly, a vigilar |
| 28 | Pruebas | **pytest + pytest-cov** (umbral de cobertura) **+ Hypothesis** (cortador de audio y colas) **+ pytest-qt** (si la interfaz es Qt) · solo pytest | El conjunto | Hypothesis encuentra casos límite que el agente no imagina |
| 29 | Banco de audio | **Grabaciones de prueba con su transcripción de referencia; errores por palabra con `jiwer` y latencia p50/p95, con umbrales en la CI** · sin banco | Con banco | Es la forma de comprobar que «funciona» no es solo la opinión del agente. Se graban con voces sintéticas libres (Piper desde el 21-dic-2026; antes, las de Windows) |
| 30 | Barrera «100 % local» | **pytest-socket**: las pruebas fallan si algo abre una conexión de red, y los modelos se cargan sin red · sin barrera | Con barrera | El requisito principal se comprueba en cada PR y no depende de leer el código |
| 31 | Arquitectura | **import-linter** (prohíbe, por ejemplo, que la captura importe la interfaz) + **deptry** (dependencias sin usar) · sin contratos | Con contratos | Los agentes tienden a mezclar capas; un contrato lo bloquea |
| 32 | Ganchos de git | **prek** (compatible con `.pre-commit-config.yaml`, más rápido) · pre-commit · lefthook | prek | El mismo fichero que pre-commit; el día que haga falta se vuelve atrás |
| 33 | Secretos | **gitleaks** en el gancho de git, en el gancho del agente y en la CI, más el bloqueo de push de GitHub · Betterleaks (del mismo autor, feb-2026) · TruffleHog en la CI | gitleaks | Rápido, MIT y el estándar. Betterleaks es joven y sus cifras las da el propio fabricante |
| 34 | Dependencias vulnerables | **pip-audit** en la CI + Dependabot · osv-scanner | pip-audit | Sencillo y sale de la PyPA |
| 35 | Órdenes del proyecto | **just** (`just check`, `just test`, `just run`) · poethepoet (dentro de `pyproject`) · nox · Makefile | just | Una sola orden `check` para el gancho de git, el del agente y la CI. Se instala con `uv tool install rust-just` |
| 36 | Configuración | **pydantic-settings + TOML en `%APPDATA%`** · solo variables de entorno | pydantic-settings | Validada y tipada; el panel guarda el dispositivo y el modelo elegidos |
| 37 | Logs | **logging de la librería estándar, sin texto ni audio de la reunión** · structlog · loguru | logging estándar | Privacidad: los logs dicen qué pasó, no lo que se dijo |
| 38 | Documentación y diagramas | **Markdown en `docs/` + Mermaid** · MkDocs Material o Zensical | Markdown + Mermaid | GitHub los muestra sin construir nada. Una web de documentación, solo si un día hace falta |
| 39 | Licencia (si es público) | **MIT** · Apache-2.0 | MIT | Revisando las licencias de los modelos (punto 50) |

## E. La aplicación, 100 % local

| # | Decisión | Opciones | Recomiendo | Por qué |
|---|---|---|---|---|
| 40 | Captura | **PyAudioWPatch** · SoundCard · sounddevice | PyAudioWPatch | Probado en tu equipo: *loopback* y micrófono en modo *callback*, con 3.12 |
| 41 | Detección de voz | **Silero VAD** (ONNX, CPU) · TEN VAD · WebRTC VAD | Silero | Precisa y ligera; evita mandar silencio al modelo, que es cuando alucina |
| 42 | Motor de voz | **Parakeet TDT 0.6B v3 int8** con onnx-asr · faster-whisper small · faster-whisper large-v3-turbo · por evaluar: Whisper con OpenVINO en la gráfica Intel, whisper.cpp con Vulkan, Nemotron Speech Streaming es 0.6B, Vosk | Parakeet v3 con onnx-asr; Whisper small de respaldo | Es el único que va bastante más rápido que el tiempo real en tu portátil (apartado F). Español con puntuación, 25 idiomas europeos y licencia CC-BY-4.0. Un trozo de 5 s tarda ~1,4 s |
| 43 | Por trozos o en streaming | **Por trozos, cortando en las pausas** · streaming real (Nemotron Speech Streaming es 0.6B, Zipformer de sherpa-onnx) | Por trozos en la fase 1 | Más sencillo y con mejor calidad. El streaming real se evalúa después si la latencia no basta |
| 44 | Interfaz | **PySide6 (Qt)** · CustomTkinter · pywebview con HTML · Flet · NiceGUI (en el navegador) | PySide6 | Ventana siempre encima, señales entre hilos (la captura no bloquea el panel), medidores de nivel y pruebas con pytest-qt. CustomTkinter es más simple pero se prueba peor. Qt es LGPL: no hay problema enlazándolo como librería |
| 45 | Quién es quién | **Micrófono = Yo, salida = Otros** · además, separar las voces de Otros: diart (en vivo, sobre pyannote), Sortformer en streaming (NVIDIA, hasta 4 voces), pyannote community-1 (al terminar; pide token de Hugging Face) | Yo/Otros en la fase 1; separar voces en la 3 | Sale gratis por la fuente de audio. Separar voces en vivo en CPU no está medido |
| 46 | Eco con altavoces | **Auriculares en la fase 1** · cancelación de eco con pywebrtc-audio (AEC3 de WebRTC) o echoff · quitar duplicados por texto | Auriculares, y cancelación de eco en la fase 3 | La cancelación pide alinear bien el micrófono con la salida en el tiempo |
| 47 | Modelo de texto (fase 2) | **Ollama** · llama.cpp server con Vulkan · LM Studio · OpenVINO GenAI · Foundry Local. Modelos: **Qwen3.5 4B**, Gemma 4 E4B, Phi-4-mini, Llama 3.2 3B, SmolLM3 3B | Ollama y medir Qwen3.5 4B frente a Gemma 4 E4B antes de la fase 2 | Ollama da una API local sencilla. Con 16 GB caben la voz (~1-2 GB) y un modelo 4B cuantizado (~3 GB). En equipos así, la velocidad de un 4B va de unos pocos a decenas de tokens por segundo según la fuente: hay que medirla |
| 48 | Modelos en disco | **Se descargan una vez con una orden explícita, se comprueban por hash y se guardan en `%LOCALAPPDATA%`; luego todo funciona sin red** · incluidos en el instalador | Descarga explícita | Después de instalar no hay ninguna conexión, y el instalador pesa poco |
| 49 | Empaquetado | **Fase 1: `uv run`** · después Nuitka en modo carpeta (menos falsos positivos del antivirus) · PyInstaller en modo carpeta | `uv run` ahora y Nuitka después | El ejecutable de un solo fichero es el que más salta en Defender, con PyInstaller o con Nuitka |
| 50 | Licencias de los modelos | Whisper: MIT · Parakeet v3: CC-BY-4.0 · Silero: MIT · pyannote community-1: CC-BY-4.0 y protegido · Qwen: Apache-2.0 · Gemma: términos propios | Anotarlas en `docs/licencias.md` | Hay que citar las CC-BY. Natively es AGPL: se puede mirar, pero no copiar código |
| 51 | Privacidad | **Sin audio en disco; la transcripción solo se guarda si pulsas Guardar; aviso visible de «escuchando»** | Todo | Y avisar a los demás de que transcribes |

## F. Motor de voz: medición en tu portátil

Medido el 6-dic sobre la frase en español capturada de los altavoces (8,2 s), solo con la CPU y con los ajustes por defecto. Script: `D:\tmp\bench-voz\bench.py`.

| Modelo | Primera carga (con descarga) | Transcripción en caliente | Frente al tiempo real | Texto |
|---|---|---|---|---|
| **Parakeet TDT 0.6B v3 int8** (onnx-asr 0.12, onnxruntime 1.32) | 65,6 s | **2,32 s** | **3,5 veces más rápido** | Exacto |
| faster-whisper small int8 (4 hilos) | 52,7 s | 10,47 s | 0,8: más lento que el tiempo real | Exacto |
| faster-whisper large-v3-turbo int8 | 143,0 s | 37,85 s | 0,2: inviable | Exacto |

Repetí Whisper small con más hilos y fue peor: 35,5 s con 8 hilos y 41,2 s con 12. Puede ser por los núcleos de eficiencia o por el calor tras varios minutos al máximo. El portátil estaba enchufado y en plan Equilibrado.

Lo que dice y lo que no:

- Con 2 núcleos de rendimiento y 8 de eficiencia, **solo Parakeet aguanta en vivo**. Falta medirlo con carga sostenida (una hora de reunión, con el portátil caliente) antes de darlo por bueno. Con dos flujos a la vez (Yo y Otros), y en la fase 2 con el modelo de texto, la CPU se reparte: hay que medirlo en el primer cambio.
- **Es una sola frase, limpia y sintetizada.** Una reunión real (ruido, acentos, gente que se pisa) es más difícil. Por eso el banco de audio (punto 29) es lo primero que se construye.
- Parakeet detecta el idioma solo y no se le puede forzar el español. Una reunión que mezcle idiomas puede confundirlo.
- La gráfica Intel integrada no se ha probado. OpenVINO podría acelerar Whisper en ella; queda como opción para medir.

## G. Qué hace falta instalar

Solo con tu sí, cuando decidas:
- `uv tool install rust-just`, prek, ruff y gitleaks; pyright va como dependencia de desarrollo.
- Ollama (fase 2).
- Gemini CLI (solo si eliges el punto 11 con él).
- El servidor MCP de Context7 (punto 14).

## Fuentes

- OpenSpec: [publicaciones](https://github.com/Fission-AI/OpenSpec/releases), [repositorio](https://github.com/Fission-AI/OpenSpec), [notas de versión](https://releasebot.io/updates/fission-ai/openspec)
- Comparativas de especificación: [Spec Kit, BMAD y OpenSpec](https://dev.to/willtorber/spec-kit-vs-bmad-vs-openspec-choosing-an-sdd-framework-in-2026-d3j), [spec-compare](https://github.com/cameronsjo/spec-compare), [OpenSpec, Spec Kit y Superpowers](https://dev.to/braingrid/openspec-vs-spec-kit-vs-superpowers-stop-shopping-for-the-right-sdd-tool-147l)
- Antigravity: [reglas y workflows](https://antigravity.google/docs/rules-workflows), [personalización](https://antigravity.google/docs/customization-discovery/), [skills](https://codelabs.developers.google.com/getting-started-with-antigravity-skills)
- Gemini CLI: [ficheros de contexto](https://geminicli.com/docs/cli/gemini-md/), [ganchos](https://developers.googleblog.com/tailor-gemini-cli-to-your-workflow-with-hooks/), [órdenes](https://geminicli.com/docs/reference/commands)
- Claude Code: [ganchos](https://code.claude.com/docs/en/hooks-guide), [subagentes](https://code.claude.com/docs/en/sub-agents), [permisos](https://code.claude.com/docs/en/permissions)
- MCP: [lista de Context7](https://context7.com/guides/mcp-server-list), [KDnuggets](https://www.kdnuggets.com/top-5-mcp-servers-for-high-performance-agentic-development)
- Python: [ty, Pyrefly y pyright (Posit)](https://opensource.posit.co/blog/2026-03-31_python-type-checkers/), [uv, Ruff y ty (KDnuggets)](https://www.kdnuggets.com/python-project-setup-2026-uv-ruff-ty-polars), [Python Developer Tooling Handbook](https://buttondown.com/pydevtools/archive/)
- Secretos: [gitleaks frente a TruffleHog](https://appsecsanta.com/secret-scanning-tools/gitleaks-vs-trufflehog), [Betterleaks](https://thenewstack.io/betterleaks-open-source-secret-scanner/)
- Versiones: [Commitizen](https://seedcase-project-decisions.netlify.app/why-semantic-release-with-commitizen), [git-cliff](https://seedcase-project-decisions.netlify.app/why-changelog-with-git-cliff/), [python-semantic-release](https://python-semantic-release.readthedocs.io/en/latest/), [ADR con release-please](https://jojo275.github.io/simple-python-boilerplate/adr/021-automated-release-pipeline)
- Interfaz y empaquetado: [qué librería de interfaz usar](https://www.pythonguis.com/faq/which-python-gui-library/), [Nuitka frente a PyInstaller](https://dev.to/weisshufer/from-pyinstaller-to-nuitka-convert-python-to-exe-without-false-positives-19jf), [falso positivo de PyInstaller](https://discuss.python.org/t/pyinstaller-false-positive/43171)
- Voz local: [Parakeet v3 con FastAPI (cifras de CPU)](https://github.com/groxaxo/parakeet-tdt-0.6b-v3-fastapi-openai), [ficha de Parakeet](https://build.nvidia.com/nvidia/parakeet-tdt-0_6b/modelcard), [Open ASR Leaderboard](https://huggingface.co/blog/open-asr-leaderboard), [Nemotron Speech Streaming en español](https://github-wiki-see.page/m/Azure/azureml-assets/wiki/models-nemotron-speech-streaming-es-0.6b-ft-generic-cpu)
- Separar voces: [comparativa de diarización](https://arxiv.org/html/2509.26177v1), [investigación de diarización en vivo](https://raw.githubusercontent.com/haberwooki/dia_live_captions/main/docs/diarization-research.md)
- Eco: [pywebrtc-audio](https://strandsagents.com/docs/labs/pywebrtc-audio/), [echoff](https://github.com/koljab/echoff)
- Modelos de texto locales: [Ollama, LM Studio y llama.cpp](https://machinelearningmastery.com/ollama-vs-lm-studio-vs-llama-cpp-which-local-ai-runtime-should-you-use-in-2026/), [modelos sin GPU](https://www.popularai.org/p/best-cpu-only-local-llm-2026), [Vulkan en gráficas integradas](https://zenvanriel.com/ai-engineer-blog/local-ai-integrated-graphics-vulkan-offload/)
