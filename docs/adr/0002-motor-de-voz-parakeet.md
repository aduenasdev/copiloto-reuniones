# 0002. Motor de voz: Parakeet TDT 0.6B v3 con onnx-asr

- Estado: aceptada
- Fecha: 2026-12-06
- Decide: Alejandro Dueñas (todo lo recomendado en `docs/decisiones.md`, punto 42)
- Nota (8-dic-2026): la fase 2 quedó fuera del alcance; con 4 hilos, el factor de tiempo real medido en el banco es de 0,09 a 0,18 (`tests/audio/umbrales.toml`).

## Contexto

Con todo en local (ADR 0001), el motor de voz corre en la CPU de un Intel Core 5 120U (2 núcleos de rendimiento y 8 de
eficiencia), sin gráfica dedicada. Medición del 6-dic-2026 sobre 8,2 s de español capturados de los altavoces:

| Modelo | En caliente | Frente al tiempo real |
|---|---|---|
| Parakeet TDT 0.6B v3 int8 (onnx-asr 0.12) | 2,32 s | 3,5 veces más rápido |
| faster-whisper small int8 | 10,47 s | más lento |
| faster-whisper large-v3-turbo int8 | 37,85 s | inviable |

Los tres acertaron el texto, pero era una sola frase limpia y sintetizada.

## Decisión

Parakeet TDT 0.6B v3 int8 con onnx-asr, transcribiendo por trozos cortados en las pausas por Silero VAD. Whisper small
queda como respaldo.

## Consecuencias

- Un trozo de 5 s tarda unos 1,4 s: el texto aparece poco después de cada pausa.
- Parakeet detecta el idioma solo y no se le puede forzar el español. Una reunión que mezcle idiomas puede confundirlo.
- Licencia CC-BY-4.0: hay que citarlo (`docs/licencias.md`).
- Falta medirlo durante una hora con el portátil caliente, con dos flujos a la vez y, en la fase 2, con el modelo de
  texto compitiendo por la CPU. El banco de audio es lo primero de la fase 1.

## Alternativas por medir

Whisper con OpenVINO en la gráfica Intel, whisper.cpp con Vulkan y Nemotron Speech Streaming es 0.6B (streaming real
en CPU).
