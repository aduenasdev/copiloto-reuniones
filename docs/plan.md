# Plan

Estado a 2026-12-08: **versión final 1.0.2.** El alcance quedó cerrado el 7-dic-2026 (decisión de Alejandro): la
aplicación captura el micrófono y la salida, transcribe en vivo y guarda el texto al terminar. Lo hecho está en el
código, en `openspec/specs/` y en `docs/adr/`; este fichero resume el camino y lo que queda fuera.

## Hecho

| Cambio | PR | Qué dejó |
|---|---|---|
| `base-del-proyecto` | #1 | Repositorio, barreras y proceso |
| `arquitectura-hexagonal` | #2 | Puertos, adaptadores falsos, sesión en vivo y contratos (ADR 0005) |
| `banco-de-audio` | #3 | Banco sintético (hoy con las voces libres de Piper), `just banco` y umbrales en `just check` |
| `descarga-de-modelos` | #4 | `just modelos descargar`, con revisión fijada y SHA-256; único módulo con red (ADR 0006) |
| `captura` | #5 | Micrófono y salida con PyAudioWPatch en modo *callback* y remuestreo a 16 kHz mono |
| `configuracion` | #6 | Panel PySide6, configuración, reuniones en Markdown, bandeja e idiomas (ADR 0007, 0008 y 0009) |
| `deteccion-de-voz` | #7 | Silero en streaming con onnxruntime y la telemetría apagada (ADR 0010) |
| `transcripcion` | #8 | Parakeet v3 con onnx-asr sin `huggingface_hub`; latencia p95 de 0,9 a 1,4 s en el banco (ADR 0011) |
| `ejecutable` | #9 | Versión 1.0.0: `.exe` con los modelos dentro, en GitHub Releases (ADR 0012) |
| `revision-final` | #10 | Versión 1.0.1: arreglos de la revisión completa del repositorio y fuera la fase 2 |
| — | — | Versión 1.0.2: Parakeet carga en el `.exe` y una sola copia abierta, aunque se lance dos veces a la vez |

## Pendiente de comprobar a mano

- Una reunión real con el `.exe`: en una llamada de 10 minutos con 2-3 personas y auriculares, el texto aparece como
  mucho 2 s después de cada pausa, sin frases inventadas, y la transcripción se guarda.
- La medición sostenida de una hora (`just banco --vad silero --asr parakeet-v3 --minutos 60`). La parcial de 10 min
  dio una p95 estable entre 0,9 y 1,2 s, sin errores.

## Riesgos conocidos, sin arreglar

Ninguno tiene un fallo reproducido; si alguno aparece en uso real, va en su propio cambio.

- La primera reunión carga y verifica Parakeet (unos 650 MB) en el hilo de la interfaz: el panel se queda quieto unos
  segundos al pulsar Empezar.
- Si se desenchufa un dispositivo a mitad de reunión y PortAudio deja de llamar, nada avisa.
- Un *callback* de WASAPI que llega más de 100 ms tarde puede verse como un hueco y partir una frase.
- Apagar o cerrar sesión en Windows con una reunión en marcha no pregunta si se guarda.

## Fuera del alcance

- **Resumen al terminar:** medido con Gemma 4 E4B y Qwen3.5 4B en CPU, tarda de 5 a 22 minutos por reunión. Está
  aparcado en la rama `feat/resumen`, con su cambio de OpenSpec sin archivar.
- **Respuestas rápidas** (la antigua fase 2), **separar las voces de «Otros»**, **cancelación de eco** y otras
  plataformas (Mac y Linux).
- Firma del `.exe` e instalador.
