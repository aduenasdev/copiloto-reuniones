# Copiloto de reuniones: estudio y decisión

Comprobado el 6-dic-2026. Objetivo: una herramienta en Windows que capture el audio de una reunión (lo que dices tú y lo que dicen los otros 1-2 participantes), lo transcriba en vivo y, en una segunda fase, sugiera respuestas rápidas.

> **Nota (8-dic-2026):** es el estudio de partida. El alcance final (capturar, transcribir y guardar el texto) está en [plan.md](plan.md); el resumen y las respuestas rápidas quedaron fuera.
>
> **Requisito del 6-dic: la herramienta funciona 100 % en local.** Groq, Gemini y cualquier otra nube quedan fuera mientras está en marcha. Las pruebas con Groq de este estudio solo validaron la captura. El motor de voz, el modelo de texto y el resto de decisiones están en [decisiones.md](decisiones.md). Los apartados 2 y 3 se conservan como estudio de partida.

## 1. Qué existe ya

### Productos comerciales (de pago, en la nube)

| Herramienta | Qué hace | Respuestas en vivo | Precio aprox. |
|---|---|---|---|
| Cluely | Capa sobre la pantalla que escucha la llamada y sugiere qué decir | Sí | 20-40 $/mes, plan gratis limitado |
| Final Round AI | Copiloto de entrevistas: escucha al entrevistador y propone respuestas | Sí | desde 25 $/mes; gratis con sesiones de 15 min |
| Otter, Fireflies, tl;dv | Transcripción y actas después de la reunión | No | 8-20 $/usuario/mes |
| Granola | Bloc de notas con IA que completa tus notas con lo hablado | No | precios cambiados en 2026 |
| Tactiq | Extensión de Chrome sin bot que transcribe Meet, Zoom y Teams | No (resúmenes) | gratis 10 transcripciones/mes; Pro ~8 $ |

Conclusión: los que responden en vivo (Cluely, Final Round) son de pago y mandan todo a su nube; los baratos solo toman notas.

### Proyectos abiertos con respuesta en vivo (lo más parecido a lo que quieres)

| Proyecto | Tecnología | Qué aporta | Pega |
|---|---|---|---|
| **Natively** (BrdgAI/Natively) | Escritorio, Windows 10/11 y macOS | Captura **micrófono y sistema por separado**, transcripción en vivo y respuestas con contexto; Ollama, OpenAI o Claude con tu clave | AGPL-3.0; muy orientado a marketing; no consta Groq |
| **Pluely** (iamsrikanthnani/pluely) | Tauri, ~10 MB, instalador para Windows | Alternativa abierta a Cluely; varios proveedores de IA y modelos propios | Licencia dudosa (MIT o GPL según la fuente); centrado en capturas de pantalla |
| MeetingCopilot | Windows, trae tu clave | Reconocimiento de voz en streaming y respuestas en primera persona | Pequeño (~130 estrellas) |
| Meetingly | Escritorio | Transcripción local, respuestas y preguntas sugeridas | Poco documentado |

### Proyectos abiertos de transcripción y actas (sin respuesta en vivo)

| Proyecto | Qué aporta |
|---|---|
| **Meetily** (Zackriya-Solutions/meetily, MIT, ~12.800 estrellas) | El más maduro. Micrófono + sistema, Whisper o Parakeet en local (Vulkan en Windows), resúmenes con Ollama, Claude, **Groq** u OpenRouter. La separación por hablante está prevista para su versión de pago |
| Steno (ruzin/stenoai) | Captura del sistema en Windows con etiquetas **[You]/[Others]**, resúmenes con Ollama (alfa) |
| TalkTrack, teamsTranscribe | Captura WASAPI + faster-whisper en local; prototipos |

### Extensiones de Chrome abiertas

| Proyecto | Cómo captura |
|---|---|
| meeper (serg-plusplus, pas1ko) | `chrome.tabCapture` + Whisper + ChatGPT; varias pestañas a la vez |
| whisper_client_extension (qduc) | Documento *offscreen* que manda el audio de la pestaña a un servidor Whisper por WebSocket |
| recallai/chrome-recording-transcription-extension | Ejemplo de `tabCapture` + *offscreen*, solo Google Meet |

Trampa conocida de las extensiones: al capturar una pestaña, deja de sonar salvo que reconectes el audio a la salida dentro del documento *offscreen*.

### Piezas para construirlo

| Pieza | Para qué |
|---|---|
| **PyAudioWPatch** 0.2.12.9 | Captura *loopback* WASAPI (lo que suena por la salida) y micrófono desde Python. Instala bien en Python 3.12 |
| SoundCard | Alternativa a la anterior, también con *loopback* |
| **Silero VAD** | Detecta cuándo hay voz para cortar el audio en las pausas |
| RealtimeSTT | Librería con VAD + faster-whisper en local; útil como referencia o como respaldo sin red |
| WhisperLive, whisper_streaming (sustituido por SimulStreaming) | Transcripción en streaming con Whisper local; pensados para GPU |

### APIs de transcripción gratuitas o con crédito

| Servicio | Tipo | Límite gratuito |
|---|---|---|
| **Groq** `whisper-large-v3-turbo` | Por trozos (no streaming), muy rápido | 20 peticiones/min, 2.000/día, 7.200 s de audio/hora, 28.800 s/día. Las cabeceras de tu cuenta confirman 2.000 peticiones/día. Según terceros cobra mínimo 10 s por petición |
| Deepgram Nova-3 | Streaming real **con separación de hablantes** | ~200 $ de crédito único según terceros (sin confirmar en su web); español en el modelo multilingüe |
| AssemblyAI | Streaming | Crédito inicial (sin comprobar) |
| Gemini Live API | Streaming de audio | Sesiones de 10-15 min y pocas sesiones a la vez en el plan gratuito |

## 2. Pruebas hechas en tu equipo

Equipo: Intel Core 5 120U, gráfica Intel integrada, 16 GB, Windows 11, Python 3.12.

| Prueba | Resultado |
|---|---|
| Instalar PyAudioWPatch y SoundCard en Python 3.12 | Bien |
| Captura *loopback* de la salida por defecto (monitor GFTY989 por HDMI) | Funciona, pero llega **silencio**: esa salida está silenciada y al 0 %. Con el silencio, Whisper se inventa «Gracias.» |
| Captura *loopback* de los altavoces Realtek mientras suena una frase en español | Audio correcto (nivel ~3.000-4.400) |
| Esa captura (8 s) a Groq `whisper-large-v3-turbo` y `whisper-large-v3` | **Transcripción exacta en 0,54 s y 0,58 s** |
| Sugerir una respuesta con Groq | `gpt-oss-20b` 0,25 s · `gpt-oss-120b` 0,48 s · `qwen3.8-27b` 0,90 s. Límite gratuito: **8.000 tokens/min y 1.000 peticiones/día** |

Modelos que da hoy tu clave de Groq: `whisper-large-v3`, `whisper-large-v3-turbo`, `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `qwen/qwen3.8-27b` (además de modelos de voz y de filtrado que no sirven aquí). Ya no hay Llama 3.3 70B.

Trampas que han salido:

1. **El *loopback* no entrega datos mientras no suena nada**: una lectura bloqueante se queda colgada. Hay que leer con *callback*.
2. **Si la salida está silenciada, llega silencio**: hay que capturar la salida por la que oyes la reunión, dejarla elegir en el panel y avisar si solo llegan ceros.
3. **WASAPI compartido solo acepta el formato del dispositivo** (aquí 48 kHz estéreo): hay que remuestrear a 16 kHz mono antes de mandarlo.
4. **Whisper alucina con el silencio** («Gracias.», «Subtítulos por…»): no mandar nunca trozos sin voz; para eso está el VAD.

Los scripts de estas pruebas usaban Groq y se quedaron fuera del repositorio por el requisito de que todo sea local. Están en `D:\tmp\bench-voz\estudio-groq\`, y la medición de los modelos locales, en `D:\tmp\bench-voz\bench.py`.

## 3. Decisión: cómo hacerlo

**Construir una herramienta propia en Python**, pequeña, en lugar de adaptar una existente. Natively y Pluely ya hacen gran parte, y conviene probar uno antes de dedicar tiempo; pero ninguno junta lo que pides: Groq gratis para transcribir, español, Python, panel sencillo y saber quién habla.

### Python en escritorio, no extensión de Chrome

| | Python + WASAPI | Extensión de Chrome |
|---|---|---|
| Fuentes | Cualquier app: Meet, Teams o Zoom, en navegador o de escritorio | Solo pestañas de Chrome |
| Saber quién habla | Gratis: micrófono = **Yo**, salida = **Otros** | Micrófono y pestaña por separado, pero con más permisos |
| Claves | Se quedan en tu equipo (`claves-fuera-repos`) | Dentro de la extensión o en un servidor aparte |
| Complejidad | Un programa | Manifest V3, documento *offscreen*, trampa del silencio en la pestaña |

La extensión solo tendría sentido más adelante, si quieres ver las respuestas dentro de la propia ventana de Meet.

### Arquitectura de la fase 1

```
Micrófono  ──► VAD ──► trozo 2-15 s ──┐
                                       ├─► cola ─► Groq whisper-large-v3-turbo ─► panel  [Yo]  / [Otros]
Salida (loopback) ─► VAD ─► trozo ────┘                                          └─► transcripción .md
```

- **Captura**: dos flujos con PyAudioWPatch en modo *callback*. En el panel eliges micrófono y salida, con medidores de nivel y aviso de silencio.
- **Corte**: Silero VAD a 16 kHz mono. Se manda un trozo cuando hay una pausa de ~0,7 s o al llegar a 15 s. Así el texto aparece ~1 s después de cada pausa.
- **Transcripción**: Groq `whisper-large-v3-turbo` con `language=es`. Un limitador respeta 20 peticiones/min y 7.200 s/hora. De respaldo, `whisper-large-v3` y después Gemini.
- **Panel**: Tkinter (viene con Python), ventana siempre encima, Yo y Otros en dos colores con hora, botones Empezar/Parar y Guardar. **No se guarda audio, solo texto.**
- **Eco**: si usas altavoces, el micrófono recoge también a los otros y el texto sale repetido. En la fase 1 se usan **auriculares**; quitar duplicados queda para después.

### Fases

| Fase | Contenido | Se da por buena cuando |
|---|---|---|
| 0 (hecha) | Estudio y pruebas de viabilidad | — |
| **1** | Captura + transcripción en vivo con Yo/Otros en el panel | En una llamada real de 10 min con 2-3 personas: texto como mucho 2 s después de cada pausa, sin «Gracias.» inventados, sin pasar los límites de Groq y transcripción guardada |
| 2 | Respuestas rápidas: botón «Sugerir» y aviso automático cuando Otros hace una pregunta. `gpt-oss-20b` con razonamiento bajo, los últimos ~3 min de conversación y un fichero de contexto tuyo. El texto aparece mientras se genera | Sugerencia en menos de 1,5 s, sin pasar los 8.000 tokens/min |
| 3 | Separar las dos voces de «Otros» (huella de voz local o Deepgram), resumen al terminar, quitar el eco | Según cómo vayan las anteriores |

### Presupuesto con el plan gratuito de Groq

- Una reunión de 1 h con dos flujos y VAD manda solo los tramos con voz: cabe en los 7.200 s/hora. Si es cierto el mínimo de 10 s por petición, el tope real son ~720 trozos/hora (12 por minuto), así que conviene no cortar trozos demasiado cortos.
- 2.000 peticiones/día de transcripción dan para unas 3-4 horas de reunión al día.
- Las respuestas (fase 2) tienen su propio límite: 1.000/día y 8.000 tokens/min.

### Privacidad

- El audio va a Groq (Estados Unidos). Avisa a los demás de que transcribes, y no lo uses en conversaciones con datos de salud o de clientes que no deban salir.
- No se guarda audio en disco; la transcripción solo se guarda si pulsas Guardar.

## 4. Herramientas locales de reuniones y producto mínimo (6-dic-2026)

Las tres más usadas que transcriben reuniones en el propio equipo:

| | Meetily | Buzz | Hyprnote (ahora anarlog) |
|---|---|---|---|
| Uso | 11 000-18 000 estrellas (las fuentes no coinciden) | ~14 400 estrellas | Conocida (YC S25), sin cifra |
| Licencia | MIT, con versión Pro de pago | MIT | GPLv3: no copiar código |
| Windows | Sí | Sí | No, solo macOS |
| Capta | Micrófono y sistema, sin bot | Sobre todo micrófono, y ficheros | Micrófono y sistema |
| Motor | Parakeet TDT 0.6B v3 en ONNX o whisper.cpp | Whisper | Whisper |
| Quién habla | Separar voces solo en Pro | Separa voces antes de transcribir | — |
| Guarda | SQLite local | Lista de transcripciones; TXT, SRT y VTT | Notas locales |
| Lo propio | Resumen con Ollama | Ficheros y ventana de presentación | Notas propias que la IA completa |

Otras solo para Windows con captura WASAPI del micrófono y la salida: Meet2Notes, TalkTrack, AudioTranscriber y
OpenWhisper; VoxMinutes es AGPL.

Lo que se saca para este proyecto:

- Parakeet v3 en ONNX (Meetily) y Qt (Buzz) confirman los ADR 0002 y 0003.
- Yo/Otros por la fuente de audio sale gratis, y Meetily lo cobra.
- Markdown legible en vez de SQLite (ADR 0007): el usuario ve y borra sus transcripciones.

Productos mínimos que se estudiaron:

- **A, elegido:** vista en vivo con hora y fila «transcribiendo», configuración mínima, guardar en Markdown y lista
  de reuniones (cambio `configuracion`).
- **B:** A más notas propias con hora, al estilo Hyprnote. Queda para más adelante.
- **C:** A más resumen local al terminar, al estilo Meetily. Será el cambio `resumen`, después de `transcripcion`.

Fuentes: [Meetily](https://github.com/Zackriya-Solutions/meetily),
[reseña de Meetily 2026](https://dev.to/andrew-ooo/meetily-review-2026-privacy-first-ai-meeting-assistant-29h3),
[Buzz](https://github.com/chidiwilliams/buzz),
[estrellas de Buzz](https://awesome.ecosyste.ms/projects/github.com%2Fchidiwilliams%2Fbuzz),
[Hyprnote en HN](https://hn.svelte.dev/item/44725306),
[comparativa de Humla](https://humla.team/blog/best-open-source-meeting-notetakers).

## Fuentes

- Groq: [límites](https://console.groq.com/docs/rate-limits), [voz a texto](https://console.groq.com/docs/speech-to-text), [comparativa de APIs gratuitas de Whisper](https://dev.to/build996/free-whisper-api-groq-deepgram-assemblyai-compared-562m)
- Meetily: [repositorio](https://github.com/Zackriya-Solutions/meetily), [reseña 2026](https://dev.to/andrew-ooo/meetily-review-2026-privacy-first-ai-meeting-assistant-29h3)
- Natively: [repositorio](https://github.com/BrdgAI/Natively) · Pluely: [repositorio](https://github.com/iamsrikanthnani/pluely), [Show HN](https://hn.svelte.dev/item/44949395)
- Steno: [wiki](https://github.com/ruzin/stenoai/wiki) · TalkTrack: [repositorio](https://github.com/ObscureAintSecure/TalkTrack) · teamsTranscribe: [repositorio](https://github.com/digitask-dev/teamsTranscribe)
- Comerciales: [alternativas a Cluely](https://dupple.com/learn/cluely-alternatives), [Fellow: alternativas a Cluely](https://fellow.ai/blog/cluely-alternatives-ai-meeting-assistants/), [TechRepublic: tomadores de notas 2026](https://www.techrepublic.com/article/news-best-ai-meeting-note-takers-2026/), [Granola frente a Tactiq](https://www.plaud.ai/blogs/articles/granola-vs-tactiq)
- Chrome: [captura de audio en extensiones](https://developer.chrome.com/docs/extensions/mv3/screen_capture), [meeper](https://github.com/serg-plusplus/meeper), [whisper_client_extension](https://awesome.ecosyste.ms/projects/github.com%2Fqduc%2Fwhisper_client_extension), [ejemplo de Recall.ai](https://github.com/recallai/chrome-recording-transcription-extension), [hilo sobre la pestaña que deja de sonar](https://groups.google.com/a/chromium.org/g/chromium-extensions/c/JI7AW48PxGs/m/QZ69ZIx1AgAJ)
- Captura en Windows: [PyAudioWPatch](https://pypi.org/project/PyAudioWPatch), [Microsoft: grabación loopback](https://learn.microsoft.com/en-us/windows/win32/coreaudio/loopback-recording)
- Librerías: [RealtimeSTT](https://pypi.org/project/realtimestt), [WhisperLive](https://github.com/collabora/whisper-live), [whisper_streaming](https://github.com/ufal/whisper_streaming)
- Otros servicios: [precios de Deepgram](https://deepgram.com/pricing), [comparativa de precios de Deepgram (Gladia)](https://gladia.io/blog/deepgram-pricing), [límites de Gemini Live](https://firebase.google.com/docs/ai-logic/live-api/limits-and-specs)
