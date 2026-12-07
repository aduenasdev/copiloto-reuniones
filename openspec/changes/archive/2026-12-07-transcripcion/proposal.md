# Proposal: transcripcion

## Why

El panel ya oye la reunión y corta la voz con Silero en cada pausa, pero cada fila dice «voz de N s»: falta el motor de
voz real. Parakeet TDT 0.6B v3 está elegido (ADR 0002) y ya se descarga y verifica (ADR 0006). Con él se cierra la
fase 1: texto como mucho 2 s después de cada pausa, sin frases inventadas.

Nivel de especificación: decisión aprobada antes de programar. onnx-asr trae código para descargar modelos de Hugging
Face, y eso toca la red: [ADR 0011](../../../../docs/adr/0011-onnx-asr-sin-descarga.md). No guarda audio: la transcripción
sigue en memoria hasta que el usuario pulsa Guardar.

## What Changes

- **Adaptador `adapters/asr/parakeet.py`:** el puerto `SpeechRecognizer` con onnx-asr 0.12 y Parakeet v3 int8.
  - Carga el modelo una vez por proceso desde la carpeta verificada, con `CPUExecutionProvider` y los hilos que dé la
    medición.
  - Devuelve el texto con la puntuación y las mayúsculas del modelo; sin voz entendible, una cadena vacía.
- **Sin red (ADR 0011):**
  - `onnx-asr` sin extras, así que `huggingface_hub` no se instala;
  - `HF_HUB_OFFLINE=1` en `bootstrap`;
  - barreras nuevas: `huggingface_hub` no instalado y `onnx_asr` solo en el adaptador.
- **Composición en `bootstrap`:**
  - `parakeet-v3` en `RECOGNIZERS`, con la etiqueta «Parakeet v3» y su comprobación de disponibilidad;
  - con el modelo descargado es el motor por defecto; sin él, sale como no disponible con
    `just modelos descargar parakeet-v3`.
- **Banco de audio:**
  - primera entrada `[[combinacion]]` en `umbrales.toml`, `silero` con `parakeet-v3`, con umbrales sobre lo medido;
  - `just banco --minutos N` repite el banco durante N minutos y da la latencia y el factor de tiempo real por vuelta,
    para la medición sostenida de una hora con el portátil caliente.
- **Documentación:** `docs/plan.md`, `README.md`, `AGENTS.md` (dónde está cada cosa) y `docs/licencias.md`.

## Capabilities

### New Capabilities

- `transcripcion`: el motor de voz Parakeet v3, cómo se carga, qué devuelve y su disponibilidad en la configuración.

### Modified Capabilities

- `banco-de-audio`: medición sostenida (`--minutos`) y la primera combinación con umbrales.

## Impact

- Dependencia nueva: `onnx-asr>=0.12,<0.13` (MIT, sin extras). `uv.lock` cambia.
- Código: `adapters/asr/parakeet.py`, `bootstrap.py`, `scripts/banco/evaluar.py`, pruebas y `tests/audio/umbrales.toml`.
- `app`, `ui` y `core` no cambian (motor nuevo, AGENTS.md).
- La carga de Parakeet tarda unos 3 a 4 s y ocupa unos 700 MB de memoria. Ocurre al empezar la primera reunión, en el
  hilo de la interfaz, así que el panel se queda quieto ese rato (ver los riesgos del design).

## Qué queda fuera

- **Whisper small de respaldo:** necesita su entrada en el catálogo de modelos y otra medición. Va en su propio
  cambio, si Parakeet falla en reuniones reales.
- **Transcribir en un hilo aparte de la detección:** hoy `LiveSession` detecta y transcribe en el mismo hilo, así que
  mientras Parakeet transcribe un trozo largo, la detección espera (el audio no se pierde: queda en la cola). Este
  cambio no toca `app`; si la medición de una hora o la prueba a mano muestran que el retraso se acumula, se separa en
  otro cambio.
- **Forzar el idioma:** Parakeet lo detecta solo y no se le puede forzar (ADR 0002).
- **Ventana «Acerca de» con la atribución de NVIDIA (CC-BY-4.0):** hace falta antes de distribuir la aplicación; el
  repositorio es privado y la atribución ya está en `docs/licencias.md`.
- **GPU** (`onnx-asr[gpu]`, OpenVINO, DirectML): otro ADR y otra medición.
- **Ajustar el corte de Silero** para dar mejores trozos a Parakeet: solo si el banco lo pide.
