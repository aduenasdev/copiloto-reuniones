# Design: configuracion

## Contexto

- `LiveSession` ya avisa a quien escucha de cada frase, de cada nivel, de los errores y de los avisos, desde su hilo
  de trabajo y desde los de las fuentes.
- `AudioDevices` (PR #5) lista los dispositivos y los abre.
- Los motores están en registros de `bootstrap.py`.
- La interfaz solo puede importar `app` y `core` (ADR 0005), y es la única que importa PySide6.

## Vistas

### 1. Vista en vivo (ventana principal)

```
┌ Copiloto de reuniones ─────────────────────────────── ☐ ✕ ┐
│ [▶ Empezar]  ● Escuchando  00:12:41      [💾 Guardar] [⚙] [🗂] │
│ Título: [Revisión de presupuesto_________________]          │
│ Yo    ▮▮▮▮▯▯▯▯▯▯   Varios micrófonos (Realtek)              │
│ Otros ▮▮▮▮▮▮▮▯▯▯   Altavoces (Realtek)                      │
├─────────────────────────────────────────────────────────────┤
│ 10:30:12  Otros  Buenos días a todos, empezamos.            │
│ 10:30:18  Yo     Perfecto, ¿revisamos el presupuesto?       │
│ 10:30:25  Otros  Sí. El capítulo dos sube un diez por cien… │
│ 10:30:41  Otros  transcribiendo… (6,2 s)                   │
├─────────────────────────────────────────────────────────────┤
│ ⚠ Otros solo entrega silencio absoluto: ¿está silenciada?   │
│ Parakeet v3 · Silero · 42 frases · sin guardar              │
└─────────────────────────────────────────────────────────────┘
```

- **Cada frase lleva la hora del reloj de pared**: la hora de inicio de la reunión más su segundo de inicio. Yo y
  Otros van en dos colores.
- **Fila «transcribiendo… (6,2 s)»:**
  - sale con `on_pending`, en cuanto el detector cierra un trozo de voz y antes de que el motor lo transcriba;
  - se cambia por la frase cuando llega, o desaparece si el motor no devuelve texto o falla;
  - así se ve que el programa está trabajando aunque el motor tarde.
- **Desplazamiento automático:** baja con cada frase mientras la vista está abajo del todo. Si el usuario sube a leer,
  no le mueve, y sale un botón «Nuevas frases» (con una flecha hacia abajo).
- **Estado:**
  - «Escuchando» con un punto rojo en rojo y el cronómetro mientras graba, que es el aviso visible de la decisión 51;
  - Empezar pasa a Parar.
- **Título:** opcional. Si se deja vacío, se guarda como «Reunión».
- **Guardar:** se puede pulsar en marcha (guarda lo que hay hasta ahora) o parada. Si la reunión ya está guardada,
  la sobrescribe en el mismo fichero.
- **Pregunta «¿Guardar la transcripción?»** con Guardar, No guardar y Cancelar. Sale al pulsar Parar, Empezar (otra
  reunión) o Salir, si hay frases sin guardar (ADR 0007). Cerrar la ventana (✕) no pregunta, porque no sale: la
  ventana se va a la bandeja.
- **Avisos y errores:** en una franja inferior. Los avisos de `on_warning` se quitan solos cuando vuelve el sonido de
  esa fuente. Los errores se cierran a mano.
- **⚙** abre la configuración, que está bloqueada mientras graba. **🗂** abre las reuniones.
- **Siempre encima:** según la configuración, con `Qt.WindowStaysOnTopHint`.

### 2. Configuración (diálogo)

```
┌ Configuración ──────────────────────────────────────────────┐
│ AUDIO                                                        │
│  Micrófono (Yo)   [Varios micrófonos (Realtek)   ▾]  ▮▮▮▯▯▯  │
│  Salida (Otros)   [Altavoces (Realtek)           ▾]  ▮▯▯▯▯▯  │
│                   [↻ Volver a buscar dispositivos]           │
│ MOTORES                                                      │
│  Detector de voz  [Silero VAD                    ▾]    listo │
│  Motor de voz     [Parakeet v3 (int8)            ▾]    falta │
│                   just modelos descargar parakeet-v3         │
│  Modelo de texto  [— fase 2 —                    ▾]  (gris)  │
│ GUARDADO                                                     │
│  Carpeta  [C:\Users\…\Documentos\Copiloto de reuniones] [📁] │
│ PANEL                                                        │
│  ☑ Siempre encima                                            │
│                                  [Cancelar]  [Guardar]       │
└──────────────────────────────────────────────────────────────┘
```

- **Configuración mínima** (`Settings`), ocho campos:

  | Campo | Por defecto |
  |---|---|
  | Micrófono | el predeterminado de Windows |
  | Salida | la predeterminada de Windows |
  | Detector de voz | el primero disponible |
  | Motor de voz | el primero disponible |
  | Carpeta | `Documentos\Copiloto de reuniones` |
  | Tema | Como Windows (también Oscuro o Claro) |
  | Idioma | Como el sistema (también cada idioma con módulo; inglés si Windows usa uno que no está) |
  | Siempre encima | sí |

  El orden de los registros pone delante los reales: `silero` y `parakeet-v3` cuando existan, y después `fake`.
- **Medidores de prueba:** abren solo la fuente del desplegable mientras el diálogo está abierto, para comprobar que
  es el dispositivo bueno. Se cierran al salir.
- **Estado de cada motor:** sale de `EngineCatalog`. Si no está disponible, se dice por qué y cómo arreglarlo, y no
  se deja guardar esa elección.
- **Dispositivo guardado que ya no está:** se marca «no encontrado». Al empezar, `SessionSetup` lo dice en vez de
  abrir otro sin avisar.

### 3. Reuniones

```
┌ Reuniones ─────────────────────────────────────────────────────┐
│ Fecha              Título                     Duración  Frases │
│ 06-dic-2026 10:30  Revisión de presupuesto    00:42:10     212 │
│ 05-dic-2026 16:00  Reunión                    00:15:03      64 │
│ ...                                                            │
├────────────────────────────────────────────────────────────────┤
│ 10:30:12  Otros  Buenos días a todos, empezamos.               │
│ 10:30:18  Yo     Perfecto, ¿revisamos el presupuesto?          │
├────────────────────────────────────────────────────────────────┤
│ [Abrir carpeta]  [Abrir en el editor]  [🗑 Borrar…]  [Cerrar]  │
└────────────────────────────────────────────────────────────────┘
```

- La lista sale de las cabeceras de los Markdown de la carpeta, de la más nueva a la más vieja. Un fichero que no se
  entiende sale como «no se puede leer», no se esconde.
- Al elegir una reunión, abajo sale su texto, solo para leer.
- Borrar pide confirmación y borra el fichero.

### 4. Tema claro y oscuro: grises de Windows 11 con el acento menta

- **Por defecto sigue al tema de Windows:**
  - Qt da el esquema con `QStyleHints.colorScheme()` y avisa del cambio con `colorSchemeChanged`, por ejemplo al
    pasar Windows de claro a oscuro;
  - el panel cambia en ese momento, sin reiniciarse.
- **«Oscuro» o «Claro» en Configuración** lo fuerzan. Volver a «Como Windows» quita la elección
  (`unsetColorScheme()`).
- **Paleta:** los grises neutros de Windows 11, como los de Recortes, para que el panel no desentone junto a las
  demás ventanas. Se queda el acento verde menta del sitio; Yo va en verde y Otros en azul, para distinguirlos de un
  vistazo. La aplica un solo módulo, `ui/theme.py`, que monta la paleta de Qt y una hoja de estilos corta. Los
  widgets no tienen colores propios.

  | Papel | Oscuro | Claro |
  |---|---|---|
  | Fondo | `#202020` | `#f3f3f3` |
  | Fondo 2 (barras) | `#2b2b2b` | `#ebebeb` |
  | Tarjeta | `#272727` | `#fbfbfb` |
  | Borde | `#3d3d3d` | `#dadada` |
  | Texto | `#ffffff` | `#1b1b1b` |
  | Texto 2 | `#d1d1d1` | `#4a4a4a` |
  | Texto 3 (horas, apagado) | `#a0a0a0` | `#616161` |
  | Acento (botón principal, selección, medidor de Yo) | `#3fcf8e` | `#3fcf8e`, y `#0b7a4a` para texto |
  | Yo | `#4fd99a` | `#0b7a4a` |
  | Otros (texto y medidor) | `#7cc4fa` | `#0f5fb0` |
  | Escuchando y error | `#ff7b7b` | `#c42b1c` |
  | Aviso | `#f2cd5c` | `#7a5d00` |

  Yo y Otros se distinguen por color y también por la etiqueta, así que se leen sin color. Los contrastes de texto
  cumplen WCAG AA, comprobados en una prueba.
- **Fuentes del sitio:**
  - Sora para títulos y Atkinson Hyperlegible Next para el texto, las dos con licencia SIL OFL 1.1;
  - van dentro del paquete en `ui/fonts/` y se cargan con `QFontDatabase`;
  - si una falta, se usa Segoe UI;
  - se anotan en `docs/licencias.md`.
- **Iconos:** se pintan con el color de texto del tema activo y se repintan al cambiar el tema.

### 5. Bandeja del sistema, iconos y notificaciones

```
                                   ┌──────────────────────────────┐
                                   │ ▶ Mostrar el panel           │
                                   │ ■ Parar           (en marcha)│
                                   │ 💾 Guardar                    │
                                   │ ──────────────────────────── │
                                   │ 🗂 Reuniones…                 │
                                   │ ⚙ Configuración…  (parado)   │
                                   │ 📂 Abrir la carpeta           │
                                   │ ──────────────────────────── │
                                   │ ✕ Salir                      │
                                   └──────────────────────────────┘
 Barra de tareas:  … ^  🔴🎙  ESP  10:43
                         └ icono del programa: gris parado, con punto rojo escuchando
```

- **Cerrar la ventana (✕) la esconde en la bandeja, siempre.** El programa y la reunión siguen. La primera vez, una
  notificación lo explica: «El copiloto sigue en la bandeja. Para salir, clic derecho en el icono → Salir».
- **Icono de la bandeja:**
  - gris con el programa parado;
  - con un punto rojo mientras escucha. Así el aviso visible de «escuchando» (decisión 51) sigue ahí aunque la
    ventana esté escondida;
  - el texto al pasar el ratón: «Copiloto: escuchando 00:12:41» o «Copiloto: parado».
- **Clic izquierdo** en el icono muestra la ventana o la esconde. **Clic derecho** abre el menú:
  - Mostrar el panel;
  - Empezar o Parar, según el estado;
  - Guardar, activo si hay frases;
  - Reuniones…;
  - Configuración…, solo con el programa parado;
  - Abrir la carpeta de reuniones;
  - Salir: pregunta si hay frases sin guardar, para la sesión y cierra el programa.
- **Notificaciones de Windows** (`QSystemTrayIcon.showMessage`):
  - qué dicen:
    - la ventana se fue a la bandeja (solo la primera vez);
    - empieza o para la escucha estando la ventana escondida;
    - reunión guardada;
    - aviso de fuente silenciada o error, si la ventana está escondida;
  - nunca llevan texto ni título de la reunión (ADR 0007), porque pueden verse en una pantalla compartida;
  - pulsar una notificación muestra la ventana.
- **Una sola instancia (ADR 0009):** si se lanza `just panel` con el programa ya abierto, se muestra la ventana que ya estaba
  (`QLocalServer` con un nombre propio del usuario; es una conexión local, no de red) y la segunda copia termina.
- **Iconos:**
  - un juego propio de SVG sencillos en `src/meeting_copilot/ui/icons/`: programa (micrófono con bocadillo),
    programa escuchando (con punto rojo), empezar, parar, guardar, configuración, reuniones, carpeta, salir, aviso y
    error;
  - dibujados para este proyecto, así que no hay licencia de terceros que anotar;
  - se pintan con el color del tema, para que se vean igual en oscuro;
  - la ventana y la barra de tareas usan el icono del programa.

## Decisiones

### 1. Puertos para todo lo que se elige

- `EngineCatalog.engines(kind) -> list[EngineOption]`:
  - `EngineOption(name, info, available, reason)`;
  - `bootstrap.py` lo construye a partir de `DETECTORS`, `RECOGNIZERS` y `GENERATORS`;
  - la disponibilidad la da una función opcional de cada registro (por ejemplo, «¿está descargado el modelo?»). Los
    falsos están siempre disponibles.
- `SettingsStore.load() -> Settings | None` y `save(settings)`.
- `MeetingArchive`:
  - `save(meeting, folder) -> Path`, que sobrescribe si `meeting.path` ya existe;
  - `summaries(folder) -> list[MeetingSummary]`, `load(path) -> Meeting` y `delete(path)`.

  Sustituye a `TranscriptSink`, que no tenía todavía ningún uso real.
- `EngineCatalog` también construye cada motor (`detector(name)`, `recognizer(name)`), así que `SessionSetup` monta
  la sesión sin que la interfaz vea un adaptador. La interfaz recibe de `bootstrap.py` un `SessionSetup`, un
  `SettingsStore` y un `MeetingArchive`.

### 2. `SessionSetup` en `app`

- `options()` da los dispositivos y los motores de cada tipo.
- `defaults()` da la configuración por defecto, según la tabla.
- `problems(settings)` comprueba la configuración antes de empezar. Si un dispositivo no está o un motor no está
  disponible, devuelve los problemas como `Notice`, para que la vista en vivo los enseñe en su idioma sin arrancar a
  medias.
- `build(settings, listener)` da la `LiveSession` sin empezar, o `SetupError` con los problemas. Nunca abre otro
  dispositivo en lugar del guardado.

### 3. Hora de pared y voz en proceso en la sesión

- `LiveSession.start(started_at=None)` guarda la hora de inicio (un `datetime` con zona horaria; por defecto, la
  de ahora), y la transcripción la lleva. La hora
  de cada frase es `started_at + utterance.start`.
- `on_pending(speaker, start, duration)` se llama en el hilo de trabajo justo antes de `transcribe`. La interfaz casa
  la fila pendiente con la frase por hablante e inicio.
- Cuando el motor termina, con texto, vacío o con fallo, se llama a `on_settled(speaker, start)`: así la fila
  pendiente se quita siempre.

### 4. Puente de hilos con señales de Qt

- `ui/bridge.py` tiene `SessionBridge(QObject)`, que implementa `SessionListener`. Cada método solo emite una señal,
  que es segura entre hilos. Los widgets se conectan a esas señales y se actualizan en el hilo de la interfaz.
- Los niveles llegan diez veces por segundo por fuente. El medidor se repinta con un temporizador de 50 ms usando el
  último valor, para no saturar la cola de eventos.

### 5. Formato del Markdown

```markdown
---
title: Revisión de presupuesto
start: 2026-12-06T10:30:05+01:00
duration_s: 2530
microphone: Varios micrófonos (Realtek(R) Audio)
output: Altavoces (Realtek(R) Audio)
detector: silero
recognizer: parakeet-v3
phrases: 212
language: es
label_me: Yo
label_others: Otros
---

# Revisión de presupuesto

06-dic-2026, de 10:30 a 11:12

- **[10:30:12] Otros:** Buenos días a todos, empezamos.
- **[10:30:18] Yo:** Perfecto, ¿revisamos el presupuesto?
```

- Las claves de la cabecera son fijas y en inglés (ADR 0008), para leer una reunión guardada en cualquier idioma.
  El cuerpo va en el idioma de la interfaz al guardar. `label_me` y `label_others` dicen qué etiqueta es cada
  hablante, y así la lectura no depende de las traducciones.
- La cabecera es `clave: valor`, una por línea. La lee y la escribe el adaptador, sin YAML. Un valor con saltos de
  línea o con `---` se limpia antes de escribirlo.
- La lectura de una reunión vuelve a construir las frases desde las líneas `- **[hh:mm:ss] Hablante:** texto`. Que
  guardar y leer den lo mismo lo comprueba una prueba de ida y vuelta, también con Hypothesis.
- La escritura es atómica: un fichero temporal en la misma carpeta y luego `Path.replace`.

### 6. Pruebas de la interfaz

- Con pytest-qt (`qtbot`) y los adaptadores falsos: fuente con trozos fijos, motor falso, archivo en `tmp_path` y
  configuración en memoria.
- Se comprueban:
  - las filas con hora y la fila «transcribiendo» que se cambia por la frase;
  - la pregunta al parar;
  - Guardar y el fichero que resulta;
  - la lista de reuniones;
  - los selectores que salen de los puertos;
  - la configuración bloqueada mientras graba.
- `QT_QPA_PLATFORM=offscreen` en las pruebas: no abren ventanas.

### 7. Arquitectura

- `ui` importa solo `app`, `core` y PySide6.
- Las familias nuevas `adapters/settings` y `adapters/storage` entran en el contrato de independencia de
  `.importlinter` y en `tests/test_architecture.py`.
- `meeting_copilot/__main__.py` llama a `bootstrap.run_panel()`, que lo construye todo y abre la ventana.

### 8. Idiomas (ADR 0008)

```python
# ui/i18n/texts.py
@dataclass(frozen=True, slots=True)
class Texts:
    language_name: str          # su propio nombre: "English", "Español"
    start: str                  # "Start"
    stop: str                   # "Stop"
    listening: str              # "Listening"
    transcribing: str           # "transcribing ({seconds} s)"
    me: str                     # "Me"
    others: str                 # "Others"
    phrases_one: str            # "{n} phrase"
    phrases_other: str          # "{n} phrases"
    notice_source_silent: str   # "{speaker} only delivers absolute silence: …"
    ...                         # unos 150 en total

# ui/i18n/es.py
TEXTS = Texts(language_name="Español", start="Empezar", stop="Parar", listening="Escuchando", ...)
```

- **Descubrimiento:** `ui/i18n/__init__.py` recorre los módulos del paquete (`pkgutil.iter_modules`) y registra
  cada `TEXTS` por el nombre del módulo, que es el código del idioma (`en`, `es`). No hay ninguna lista que
  mantener.
- **Elección:**
  - la de la configuración;
  - con «Como el sistema», el primero de `QLocale.system().uiLanguages()` que tenga módulo, comparando el código
    de idioma (`es-ES` → `es`);
  - si no hay ninguno, `en`.
- **Uso en la interfaz:**
  - los widgets reciben un objeto `Texts` y escriben `t.start`;
  - al cambiar de idioma en la configuración, cada vista vuelve a poner sus textos (`retranslate()`), sin
    reiniciar;
  - plurales con `plural(n, t.phrases_one, t.phrases_other)`;
  - fechas y horas con `QLocale` del idioma activo, por ejemplo «06-dic-2026» en español y «Dec 6, 2026» en
    inglés.
- **Avisos del dominio:**
  - `core` define `NoticeCode` (por ejemplo, `SOURCE_SILENT`, `COMPONENT_FAILED`, `DEVICE_MISSING`,
    `ENGINE_UNAVAILABLE`) y `Notice(code, params)`;
  - `on_warning` y `on_error` reciben un `Notice`, y `AudioDeviceError` y los problemas de `SessionSetup` también
    lo llevan;
  - `ui/i18n/notices.py` casa cada código con su campo de `Texts`, y una prueba recorre `NoticeCode` para que
    ninguno se quede sin texto;
  - los logs siguen en español y sin datos de la reunión.
- **Pruebas:**
  - pyright comprueba que cada idioma da todos los campos y que la interfaz solo usa campos que existen;
  - pruebas de `just check`:
    - cada texto de cada idioma tiene los mismos parámetros `{...}` que el inglés;
    - ninguno está vacío;
    - se elige bien el idioma del sistema, con su caída a inglés;
    - un widget de ejemplo cambia de idioma en vivo;
  - una prueba busca cadenas escritas a mano en `setText`, `setToolTip` y similares dentro de `ui/`, para que
    ningún texto visible se salte `Texts`.

## Riesgos

- **El tamaño de PySide6** en el entorno. Es aceptado en el ADR 0003.
- **Muchas frases en una reunión larga.** Una lista con modelo (`QListView` y un modelo propio) aguanta miles de
  filas. Se mide con 5 000 frases sintéticas: añadir una no debe tardar más de 5 ms.
- **Salir con la sesión en marcha:** Salir hace la pregunta, para la sesión y espera a que termine antes de cerrar
  el programa. `closeEvent` de la ventana solo la esconde.
- **Windows sin bandeja del sistema** (`QSystemTrayIcon.isSystemTrayAvailable()` falso, raro): entonces ✕ sale como
  una ventana normal, con la pregunta. Así nunca queda un programa invisible y sin forma de cerrarlo.
