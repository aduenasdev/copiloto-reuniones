# Plan

Estado a 2026-12-06. Este fichero dice qué falta; lo hecho está en el código, en `openspec/specs/` y en `docs/adr/`.

## Fase 0 · Base (cambio `base-del-proyecto`)

Proyecto, barreras, reglas para agentes y documentación. En revisión.

## Fase 1 · Captura y transcripción en vivo

Cada punto es un cambio de OpenSpec, en este orden:

1. **`banco-de-audio`:**
   - grabaciones de prueba en `tests/audio/` con su transcripción de referencia: voces de Windows y, con permiso, voces
     reales; silencio, ruido y dos personas que se pisan;
   - error por palabra con jiwer y latencia p50/p95, con umbrales en `just check`.
2. **`descarga-de-modelos`:**
   - orden explícita que descarga Parakeet v3 y Silero, comprueba su hash y los guarda en `%LOCALAPPDATA%`;
   - el único módulo con red, con ADR propio.
3. **`captura`:**
   - micrófono y salida con PyAudioWPatch en modo *callback*;
   - elección de dispositivos, aviso de silencio o salida silenciada y remuestreo a 16 kHz mono.
4. **`deteccion-de-voz`:** Silero VAD; corta en pausas de unos 0,7 s o a los 15 s.
5. **`transcripcion`:**
   - Parakeet v3 con onnx-asr, en un hilo aparte, con Yo y Otros etiquetados;
   - medición sostenida durante una hora.
6. **`panel`:**
   - PySide6 siempre encima, Yo y Otros en dos colores con hora, Empezar/Parar, medidores y Guardar;
   - aviso visible de «escuchando»;
   - contrato de import-linter para que solo `ui` importe PySide6.

Se da por buena cuando, en una llamada real de 10 minutos con 2-3 personas y auriculares, el texto aparece como mucho
2 s después de cada pausa, sin frases inventadas, y la transcripción se guarda al pulsar Guardar.

## Fase 2 · Respuestas rápidas

- Medir Qwen3.5 4B y Gemma 4 E4B con Ollama en el portátil (tokens por segundo y calidad en español) mientras
  transcribe.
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
