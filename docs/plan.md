# Plan

Estado a 2026-12-06. Este fichero dice qué falta; lo hecho está en el código, en `openspec/specs/` y en `docs/adr/`.

## Fase 0 · Base y arquitectura

- `base-del-proyecto`: hecho (PR #1).
- `arquitectura-hexagonal`: hecho (PR #2). Puertos, adaptadores falsos, sesión en vivo y contratos (ADR 0005).

Desde aquí, cada motor de la fase 1 es un adaptador en `adapters/<familia>/`, registrado en `bootstrap.py` y con la
batería de `tests/contracts/` en verde.

## Fase 1 · Captura y transcripción en vivo

Cada punto es un cambio de OpenSpec, en este orden:

1. **`banco-de-audio`:** hecho (PR #3). Banco sintético con las voces de Windows, `just banco`, y umbrales en
   `just check`, de momento sin ninguno.
   - Pendiente: voces reales, con permiso, en su propio cambio con ADR (son datos personales).
2. **`descarga-de-modelos`:** hecho (PR #4, ADR 0006). `just modelos descargar` baja Parakeet v3 y Silero con
   revisión fijada, comprueba su SHA-256 y los guarda en `%LOCALAPPDATA%\meeting-copilot\modelos`; es el único
   módulo con red.
   - Pendiente para `transcripcion`: pasar a onnx-asr solo la carpeta verificada y poner `HF_HUB_OFFLINE=1` en
     `bootstrap.py`, porque onnx-asr descarga por su cuenta si la carpeta no existe.
3. **`captura`:** en revisión. Micrófono y salida con PyAudioWPatch en modo *callback*, puerto `AudioDevices`,
   remuestreo a 16 kHz mono, aviso de fuente silenciada y `just captura`.
   - Pendiente para `panel`: elegir los dispositivos en la ventana, guardarlos y avisar si uno se desconecta.
4. **`deteccion-de-voz`:** adaptador Silero del puerto `VoiceActivityDetector`; corta en pausas de unos 0,7 s o a
   los 15 s. Se comprueba con `pausas`, `largo`, `silencio` y `ruido` del banco, y mide el retraso del corte.
5. **`transcripcion`:**
   - adaptador Parakeet v3 con onnx-asr del puerto `SpeechRecognizer` (Whisper small, de respaldo); el hilo aparte
     y las etiquetas Yo y Otros ya los pone `LiveSession`;
   - medición sostenida durante una hora y primera entrada de `tests/audio/umbrales.toml`.
6. **`panel`:**
   - PySide6 siempre encima, Yo y Otros en dos colores con hora, Empezar/Parar, medidores y Guardar; la `ui`
     implementa `SessionListener` y el guardado es un adaptador de `TranscriptSink`;
   - aviso visible de «escuchando».

Se da por buena cuando, en una llamada real de 10 minutos con 2-3 personas y auriculares, el texto aparece como mucho
2 s después de cada pausa, sin frases inventadas, y la transcripción se guarda al pulsar Guardar.

## Fase 2 · Respuestas rápidas

- Medir Qwen3.5 4B y Gemma 4 E4B con Ollama en el portátil (tokens por segundo y calidad en español) mientras
  transcribe.
- Adaptador `adapters/llm/` del puerto `TextGenerator` con la API de chat compatible con OpenAI, solo contra
  `127.0.0.1` (Ollama, llama.cpp server, LM Studio o Foundry Local, según la medición). Mete una librería de red:
  ADR propio y aprobación de Alejandro.
- Botón «Sugerir» y aviso cuando Otros hace una pregunta, con los últimos minutos de conversación y un fichero de
  contexto del usuario. El texto aparece mientras se genera.

## Fase 3 · Mejoras

- Separar las voces de «Otros»: diart, Sortformer en streaming o pyannote community-1 al terminar.
- Cancelación de eco para usarla con altavoces (pywebrtc-audio o echoff).
- Resumen al terminar la reunión.
- Empaquetado con Nuitka en modo carpeta.

## Proceso, pendiente

- **Script que mide los PR** (como `scripts/metricas.py` de la web): PR con spec, correcciones, reversiones y tiempo
  hasta fusionar. Los datos de GitHub se conservan, así que se medirá desde el primer PR.
- **Primera versión con Commitizen** (`cz bump`) cuando la fase 1 funcione: crea `CHANGELOG.md` y la etiqueta `v0.1.0`.
