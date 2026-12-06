# Design: arquitectura-hexagonal

## Contexto

Los motores locales cambian rápido: en seis meses puede haber un Parakeet mejor, un Whisper acelerado en la gráfica
Intel o un modelo de texto 4B nuevo. La aplicación tiene que poder cambiar de motor sin tocar la lógica de la sesión
ni la interfaz, y comparar motores con las mismas pruebas.

## Decisiones

### Estructura

```
meeting_copilot/
  core/model.py      Speaker, AudioFrame, SpeechSegment, Utterance, Transcript, AudioLevel, EngineInfo, ChatMessage
  core/ports.py      AudioSource, VoiceActivityDetector, SpeechRecognizer, TextGenerator, TranscriptSink, SessionListener
  app/live_session.py
  adapters/audio|vad|asr|llm|storage/   fake.py ahora; cada adaptador real, en su cambio
  ui/
  bootstrap.py
```

Reglas de dependencia: `bootstrap` → `ui` | `adapters` → `app` → `core`, con estos límites:
- `adapters` no importa `app`;
- los subpaquetes de `adapters` no se conocen entre sí;
- `ui` y `adapters` no se conocen.

### Puertos como `Protocol`, no como clases base

Con `Protocol`, un adaptador cumple el puerto por su forma: no hereda de nada de `core` y pyright estricto comprueba
la conformidad donde se inyecta (`bootstrap`) y en las pruebas de contrato. Así no hay jerarquías que mantener.

### Puertos síncronos

El audio llega por *callback* desde el hilo de PyAudioWPatch, y los motores son llamadas bloqueantes a ONNX. Los
puertos son síncronos, y la concurrencia vive en un solo sitio, `LiveSession`:
- las fuentes encolan los trozos;
- un hilo de trabajo los saca de la cola, los pasa por el detector de su fuente y transcribe.

Sin asyncio, que no aporta nada con motores bloqueantes y complicaría el puente con Qt.

### Un detector de voz por fuente

El detector tiene estado (la voz acumulada desde la última pausa). Si llegaran mezclados los trozos de Yo y de Otros,
las frases se cruzarían. Por eso `LiveSession` recibe una fábrica (`Callable[[], VoiceActivityDetector]`) y crea uno
por fuente.

### `SessionListener` en vez de señales de Qt

`app` no puede importar PySide6. La `ui` implementará `SessionListener` y reenviará cada aviso como una señal de Qt, que
cruza de hilo de forma segura. Los avisos llegan desde el hilo de trabajo o desde el de la fuente (el nivel), y quien
escucha no debe bloquear.

### `TextGenerator`: un iterador que se cierra

`stream(messages) -> Iterator[str]` entrega el texto según se genera. Para cancelar, quien consume deja de leer y
cierra el iterador (`close()`); el adaptador libera la conexión en su `finally`. No hace falta un token de
cancelación aparte.

El adaptador real de la fase 2 usará la API de chat compatible con OpenAI, que comparten Ollama, llama.cpp server, LM
Studio y Foundry Local. Cambiar de servidor o de modelo será cambiar `base_url` y `model`, siempre con `127.0.0.1`.

### Audio como `numpy.ndarray` float32, 16 kHz mono

Todos los motores previstos (Silero, onnx-asr, faster-whisper) trabajan con arrays de numpy. Numpy es cálculo, no
infraestructura, así que `core` puede usarlo. El remuestreo de 48 kHz estéreo a 16 kHz mono es cosa del adaptador de
captura: `AudioFrame` valida que llega en una dimensión y como float32.

### Registro por nombre en `bootstrap`

Un diccionario por puerto, de nombre a fábrica (`{"fake": FakeRecognizer, "parakeet-v3": …}`). Con un nombre
desconocido falla al arrancar, con un mensaje que da los nombres válidos. Sin *entry points* ni descubrimiento
dinámico: los motores están en el repositorio, y un import dinámico esquivaría la prueba «100 % local».

### Dos sitios para los contratos de arquitectura

- **Entre paquetes de la aplicación:** import-linter (`.importlinter`). Un contrato de capas, uno *forbidden*
  (`adapters` no importa `app`) y uno de independencia entre los subpaquetes de `adapters`.
- **Librerías externas:** una prueba que recorre el árbol sintáctico, como `tests/test_local_only.py`, porque
  import-linter solo conoce los paquetes externos que están instalados. Comprueba dos cosas:
  - `core` solo importa la librería estándar (`sys.stdlib_module_names`), numpy y el propio `core`; una lista de lo
    permitido es más segura que una de lo prohibido;
  - PySide6 solo aparece en `ui`.

### Pruebas de contrato

`tests/contracts/test_<puerto>.py`, parametrizadas con una lista de fábricas de adaptadores. Hoy solo contienen los
falsos. Cada cambio de la fase 1 añade su adaptador a la lista. Si un adaptador real necesita un modelo descargado que
no está, su caso se salta con un motivo explícito, nunca en silencio. Esto lo decidirá el cambio `descarga-de-modelos`.

## Riesgos

- **Un puerto mal cortado** obligaría a cambiarlo cuando llegue el primer adaptador real. Mitigación: los puertos
  siguen lo que ya se probó en `docs/estudio.md` (captura por *callback*, VAD por trozos, motor por segmento) y son
  mínimos. Si un adaptador real necesita otra forma, se cambia el puerto en su propio cambio de OpenSpec.
- **Más ficheros que con capas planas.** Es el precio de poder cambiar de motor sin tocar la lógica, y lo pidió
  Alejandro.
