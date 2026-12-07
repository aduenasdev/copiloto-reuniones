# Proposal: deteccion-de-voz

## Why

El panel ya oye la reunión de verdad, pero corta la voz con un detector falso: un trozo con nivel bajo es una pausa.
Con ruido de fondo no corta nunca y con voz baja corta a mitad de frase. Hace falta el primer motor real, Silero VAD,
detrás del puerto `VoiceActivityDetector`: decide dónde empieza y acaba cada frase y, por tanto, cuándo puede
transcribirse. Es la mitad del objetivo de la fase 1 (texto como mucho 2 s después de cada pausa).

Nivel de especificación: decisión aprobada antes de programar. No guarda audio: carga un modelo ya descargado y
verificado (ADR 0006) y lo ejecuta con onnxruntime. onnxruntime trae telemetría activada por defecto, y eso toca
privacidad y red: [ADR 0010](../../../../docs/adr/0010-telemetria-de-onnxruntime.md).

## What Changes

- **Adaptador `adapters/vad/silero.py`:** detector en streaming con `silero_vad.onnx` y onnxruntime, sin onnx-asr
  (su detector trabaja con la grabación entera, no trozo a trozo). Dos partes:
  - la lógica de corte, pura y probada con probabilidades inventadas: umbral con histéresis, pausa de 0,7 s, voz
    mínima, margen antes y después, corte a los 15 s por el punto más callado y huecos en el reloj de la fuente;
  - el modelo, cargado una vez por proceso y compartido por las dos fuentes, cada una con su propio estado.
- **Carga solo de la carpeta verificada:** `bootstrap` resuelve la carpeta de Silero, comprueba sus SHA-256 y se la da
  al adaptador. Sin modelo, el motor sale «no disponible» con la orden `just modelos descargar silero`.
- **Registro:** `silero` en `DETECTORS`, con su etiqueta y su comprobación de disponibilidad. Con el modelo
  descargado, la configuración lo elige por defecto en lugar del falso.
- **Banco de audio:** métricas propias del detector (trozos por grabación, trozo más largo, voz detectada en las
  grabaciones sin voz, retraso del corte y coste de cálculo) y una tabla `[[detector]]` en `umbrales.toml`, con la
  primera entrada, la de Silero, fijada con la medición en la mano.
- **Dependencia:** onnxruntime (MIT), que solo importan los adaptadores, con su telemetría apagada desde la
  aplicación y una barrera que falla si sus binarios traen un cliente de red (ADR 0010).
- **Limpieza:** `docs/plan.md` (`configuracion` → PR #6) y un comentario de `tests/test_local_only.py` que aún llama
  «propuesta» al ADR 0009.

## Capabilities

### New Capabilities

- `deteccion-de-voz`: el detector Silero en streaming: cuándo corta, qué entrega, de dónde carga el modelo y qué pasa
  si falta.

### Modified Capabilities

- `banco-de-audio`: métricas y umbrales propios del detector, separados de los del motor de voz.

## Fuera del alcance

- **Motor de voz real** (Parakeet) y la primera combinación de `[[combinacion]]` en `umbrales.toml`: cambio
  `transcripcion`. El WER solo tiene sentido con un motor real.
- **onnx-asr** y `HF_HUB_OFFLINE=1` en `bootstrap`: llegan con `transcripcion`, que es quien usa onnx-asr. Allí se
  instalará `onnx-asr[cpu]` sin el extra `hub`, que es el que trae `huggingface_hub`.
- **Ajustar los parámetros del corte desde la configuración:** quedan fijos en el código; si la medición en llamadas
  reales lo pide, será otro cambio.
- **Separar voces dentro de «Otros»** (fase 3) y cancelación de eco.
- **Grabaciones reales** en el banco: siguen siendo sintéticas (necesitan su propio ADR).

## Impact

- Código: `adapters/vad/silero.py` (nuevo), `bootstrap.py`, `scripts/banco/evaluar.py`, `tests/audio/umbrales.toml`.
- Dependencias: `pyproject.toml` y `uv.lock` ganan onnxruntime. El gancho del agente pide confirmación para tocarlos.
- Pruebas: lógica de corte, contrato del puerto con el modelo real (se salta con el motivo si no está descargado),
  carga y verificación, arquitectura (onnxruntime solo en adaptadores) y banco.
- Documentación: `AGENTS.md` (mapa), `docs/plan.md` y `docs/licencias.md` (onnxruntime ya figura).
