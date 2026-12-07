# Proposal: configuracion

## Why

La captura (PR #5) y los motores ya funcionan detrás de puertos, pero no hay manera de usarlos sin consola. Hace
falta el panel de escritorio, con tres cosas:

- **elegir**: micrófono, salida, detector de voz, motor de voz y carpeta;
- **ver en vivo** cada frase con su hora mientras se procesa, incluida la voz que todavía se está transcribiendo;
- **guardar** la transcripción y volver a las reuniones guardadas.

Todo con PySide6 (ADR 0003). Los selectores salen de los puertos: un motor nuevo registrado en `bootstrap.py`
aparece solo en la lista, sin tocar la interfaz.

Es el producto mínimo **A** que eligió Alejandro el 6-dic-2026, tras estudiar Meetily, Buzz y Hyprnote
(`docs/estudio.md`, apartado 4). Las alternativas eran A con notas propias y A con resumen. El resumen será su propio
cambio, `resumen`, después de `transcripcion`. Maqueta de las vistas: `docs/diseno/panel.html`.

Nivel de especificación: decisión aprobada antes de programar. Escribe transcripciones y configuración en disco. ADR:
[docs/adr/0007-transcripciones-y-configuracion-en-disco.md](../../../docs/adr/0007-transcripciones-y-configuracion-en-disco.md).

## What Changes

- **Dominio y puertos (`core`):**
  - `Settings`, la configuración mínima: micrófono, salida, detector, motor de voz, carpeta de guardado, tema,
    idioma y siempre encima;
  - `Notice` y `NoticeCode`: los avisos y errores llevan un código y la interfaz los traduce;
  - `Meeting` y `MeetingSummary`: una transcripción con su fecha de inicio, título, dispositivos y motores;
  - puertos:
    - `EngineCatalog`: motores registrados, con su información y si están disponibles;
    - `SettingsStore`: leer y guardar la configuración;
    - `MeetingArchive`: guardar, listar, abrir y borrar reuniones. Sustituye a `TranscriptSink`.
  - `SessionListener.on_pending`: un trozo de voz empieza a transcribirse (fila «transcribiendo…»).
- **Casos de uso (`app`):**
  - `SessionSetup`: opciones disponibles, configuración por defecto y validación antes de empezar;
  - `LiveSession`: añade la fecha y hora de inicio y el aviso `on_pending`.
- **Adaptadores:**
  - `adapters/settings/toml_file.py`, en `%APPDATA%`;
  - `adapters/storage/markdown_archive.py`, que escribe Markdown con cabecera y escritura atómica;
  - falsos en memoria para las pruebas.
- **Interfaz (`ui`), con PySide6 y pytest-qt:**
  - **Vista en vivo**, la ventana principal: Empezar/Parar, cronómetro, «Escuchando» con un punto rojo, medidores de Yo y Otros,
    frases con hora y una fila «transcribiendo…» por cada trozo en proceso, avisos y Guardar;
  - **Configuración**: el diálogo con la configuración mínima, medidores de prueba y el estado de cada motor;
  - **Reuniones**: lista de reuniones guardadas, con fecha, título, duración y frases, una vista de lectura, abrir la
    carpeta y borrar.
  - **Bandeja del sistema:** cerrar la ventana la esconde en la bandeja, siempre. El icono distingue parado y
    escuchando. El menú de clic derecho tiene Mostrar, Empezar/Parar, Guardar, Reuniones, Configuración, Abrir la
    carpeta y Salir;
  - **notificaciones** de Windows con el estado, nunca con texto de la reunión;
  - **iconos** SVG propios y una sola instancia del programa;
  - **multidioma** (ADR 0008): inglés por defecto, el idioma de Windows si hay traducción, y por ahora inglés y
    español, en una dataclass `Texts` con un módulo por idioma. Un idioma nuevo es copiar `es.py` y traducirlo;
  - **tema claro y oscuro** que sigue al de Windows, o forzado en la configuración, con los grises neutros de Windows 11, el acento
    menta y las fuentes de alejandroduenasreal.me;
  - puente de hilos: los avisos de la sesión llegan a la interfaz por señales de Qt.
- **Raíz de composición:** registros `SETTINGS_STORES` y `ARCHIVES`, `EngineCatalog` a partir de los registros, y la
  fábrica de sesiones que recibe la interfaz.
- **Orden `just panel`:** abre el panel.
- **README:** qué es, estado, cómo instalar y las órdenes (`just panel`, `just captura` y `just modelos`).
- **Dependencias:** PySide6 y, para las pruebas, pytest-qt.

## Capabilities

### New Capabilities

- `configuracion`: qué se configura, sus valores por defecto, la validación y dónde se guarda.
- `panel`: la vista en vivo y el paso de los avisos de la sesión a la interfaz.
- `archivo-de-reuniones`: cómo se guardan, listan, abren y borran las transcripciones.
- `idiomas`: idioma de la interfaz, textos tipados y completos, idiomas nuevos y avisos con código.

### Modified Capabilities

- `sesion-en-vivo`: nuevo requisito «Aviso de voz en proceso» y fecha de inicio de la transcripción.

## Fuera del alcance

- **Audio en disco**, en ninguna forma (ADR 0007).
- **Autoguardado o copia de recuperación:** descartado en el ADR 0007.
- **Respuestas del modelo de texto (fase 2) y resumen al terminar** (cambio `resumen`): el selector aparece
  desactivado, con «fase 2».
- **Notas propias durante la reunión** (la alternativa B): se puede añadir más adelante.
- **Editar el texto de una reunión guardada, buscar entre reuniones y exportar a otros formatos.**
- **Otros idiomas además de inglés y español, otras paletas de color y opacidad de la ventana.**
- **Traducir las órdenes de desarrollo** (`just modelos`, `just captura`, `just banco`) y los logs: siguen en
  español.
- **Elegir dispositivos por un identificador del sistema** cuando dos tienen el mismo nombre (riesgo de `captura`).
- **Instalador:** se abre con `just panel` (decisión 49).

## Impact

- Ficheros nuevos en `src/meeting_copilot/ui/`, `adapters/settings/` y `adapters/storage/`, con sus pruebas.
- Cambian `core/model.py`, `core/ports.py`, `app/live_session.py`, `bootstrap.py` y la batería de contratos.
- `AGENTS.md` cambia la regla de idioma para la interfaz (ADR 0008).
- `pyproject.toml`, `uv.lock`, `justfile` y `.importlinter` son configuración de las barreras: el gancho del agente
  pide confirmación.
- PySide6 pesa unos cientos de MB en el entorno (ADR 0003).
