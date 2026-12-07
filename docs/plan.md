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
3. **`captura`:** hecho (PR #5). Micrófono y salida con PyAudioWPatch en modo *callback*, puerto `AudioDevices`,
   remuestreo a 16 kHz mono, aviso de fuente silenciada y `just captura`.
4. **`configuracion`:** hecho (PR #6, ADR 0007, 0008 y 0009). Es el producto mínimo A, elegido el 6-dic-2026 frente a
   dos alternativas (estudio en `docs/estudio.md`, apartado 4):
   - panel PySide6 (`just panel`): vista en vivo con la hora de cada frase y la fila «transcribiendo», configuración
     de ocho campos con selectores salidos de los puertos, guardado en Markdown solo a petición, lista de reuniones,
     bandeja del sistema, tema claro y oscuro, e interfaz en inglés y español;
   - funciona ya con la captura real y los motores falsos.
5. **`deteccion-de-voz`:** hecho (PR #7, ADR 0010). Silero en streaming con onnxruntime, sin onnx-asr; corta en
   pausas de 0,7 s o a los 15 s, con 0,65 s de retraso. El banco mide el detector por sí solo (`[[detector]]` en
   `umbrales.toml`).
6. **`transcripcion`:** hecho en su PR (ADR 0011). Parakeet v3 con onnx-asr sin extras (sin `huggingface_hub`),
   4 hilos de onnxruntime y calentamiento al cargar; en el banco, latencia p95 de 0,9 s y WER 0 con voz sintética.
   Primera `[[combinacion]]` en `umbrales.toml` y `just banco --minutos N` para la medición sostenida.
   - Pendiente: la medición sostenida de una hora (`just banco --vad silero --asr parakeet-v3 --minutos 60`); la
     parcial de 10 min dio una p95 estable entre 0,9 y 1,2 s, sin errores.
   - Pendiente: Whisper small de respaldo, en su propio cambio si Parakeet falla en reuniones reales.
   - Pendiente si la prueba real lo pide: transcribir en un hilo aparte de la detección (hoy comparten el de
     `LiveSession`).
7. **`resumen`:** al pulsar Parar, un modelo local (Ollama en `127.0.0.1`) resume decisiones y tareas y lo guarda
   arriba del Markdown. Va después de `transcripcion`, porque solo tiene sentido con el motor de voz real, y adelanta
   de la fase 2 el adaptador `TextGenerator` (ADR propio, porque mete una librería de red local).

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
- Empaquetado con Nuitka en modo carpeta.

## Proceso, pendiente

- **Script que mide los PR** (como `scripts/metricas.py` de la web): PR con spec, correcciones, reversiones y tiempo
  hasta fusionar. Los datos de GitHub se conservan, así que se medirá desde el primer PR.
- **Primera versión con Commitizen** (`cz bump`) cuando la fase 1 funcione: crea `CHANGELOG.md` y la etiqueta `v0.1.0`.
