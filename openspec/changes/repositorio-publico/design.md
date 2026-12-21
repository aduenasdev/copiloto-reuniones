## Context

El banco (`scripts/banco/generar.py`) sintetizaba cada frase con `tts.ps1`, que usa las voces OneCore de Windows por
WinRT. Para publicar el repositorio hacen falta voces con una licencia que permita redistribuir el audio.

## Goals / Non-Goals

**Goals:** voces libres, banco reproducible con una orden, mismos casos y mismos umbrales.

**Non-Goals:** cambiar los textos, los casos o las métricas del banco.

## Decisions

- **Piper con `uvx`, no como dependencia.** Piper 1.9.2 (`piper-tts`) es GPL-3.0. Se ejecuta como programa aparte
  (`uvx --from piper-tts==1.9.2`), igual que antes se ejecutaba `powershell.exe`: no entra en `uv.lock` ni se importa,
  y el código del proyecto puede ir con MIT. Solo lo usa quien regenera el banco.
- **Voces:** `es_ES-davefx-medium` y `es_MX-ald-medium`, dos voces distintas con datos CC0 y Unlicense, ajustadas desde
  `rdh` (CC0), según sus `MODEL_CARD` del 21-dic-2026 (revisión `496a42ec` de `rhasspy/piper-voices`). Se descartan
  `sharvard` (CC-BY-3.0, con atribución) y `daniela` (CC-BY-SA-4.0).
- **Red fuera del código del proyecto.** La descarga la hace Piper (`piper.download_voices`) desde la receta del
  `justfile`; el script solo comprueba el SHA-256 del modelo y de su configuración, que están en `VOICES`. Si no
  coinciden, falla antes de escribir. Las voces quedan en `build/voces-banco/`, que no entra en git.
- **Determinismo:** con `--noise-scale 0 --noise-w-scale 0`, dos generaciones seguidas dan los mismos hashes
  (comprobado). La voz suena algo más plana, lo que no importa para medir.
- **Pausa entre frases** (`--sentence-silence 0.4`): sin ella, `largo` era una sola tirada sin pausas, el detector
  tenía que cortarla a la fuerza y el retraso p95 del corte subía a 1,7 s (umbral 0,9). Con ella el banco se parece al
  anterior, que tenía pausas naturales.
- **Texto en UTF-8:** Piper lee la entrada con la página de códigos de Windows y deletreaba las tildes («integralcia
  tilde 13n»). Se fuerza `PYTHONUTF8=1`.
- Piper da 22 050 Hz: se pasa a 16 kHz con `Resampler`, el mismo de la captura.

## Risks / Trade-offs

- Voz sintética de otra calidad: el banco detecta empeoramientos, no promete la calidad real. Medición del 21-dic-2026
  (Core 5 120U, `just banco --vad silero --asr parakeet-v3`): WER 0 en voz limpia y 0,05 en difícil, 0 palabras
  inventadas, latencia p95 de 0,75 s y retraso del corte p95 de 0,72 s. Todo dentro de los umbrales actuales.
- `just banco-generar` necesita red la primera vez (Piper y las voces, unos 130 MB).
