## 1. Dependencia y barreras (ADR 0011)

- [ ] 1.1 `onnx-asr>=0.12,<0.13` sin extras en `pyproject.toml` y `uv.lock` al día (se comprueba con `uv sync --frozen`, `just deps` en verde y `huggingface_hub` ausente de `uv.lock`; el gancho pide confirmación y Alejandro la da)
- [ ] 1.2 Barrera en `tests/test_local_only.py`: `huggingface_hub` no está instalado, con una prueba que la hace fallar con un paquete inventado (se comprueba con `just test -k local_only`)
- [ ] 1.3 Regla «`onnx_asr` solo en `meeting_copilot.adapters.asr.parakeet`» en `tests/test_architecture.py`, con una prueba que la hace fallar desde `app` y desde `adapters.vad` (se comprueba con `just test -k architecture`)
- [ ] 1.4 `HF_HUB_OFFLINE=1` en `bootstrap` al cargarse (se comprueba con `just test -k bootstrap`)

## 2. Adaptador

- [ ] 2.1 `ParakeetModel(folder)` en `adapters/asr/parakeet.py`: comprueba que la carpeta existe, apaga la telemetría y carga con onnx-asr, `CPUExecutionProvider` e int8; cualquier fallo da `EngineUnavailableError` con `MODEL_MISSING` (se comprueba con `just test -k parakeet`: carpeta que no existe sin llamar a onnx-asr, fichero que no es un modelo, telemetría apagada)
- [ ] 2.2 `ParakeetRecognizer`: `info()` y `transcribe` con cerrojo, sin texto en los logs (se comprueba con `just test -k parakeet`, con el modelo real: voz limpia, ruido blanco y logs a nivel DEBUG; se saltan con el motivo si el modelo no está descargado)
- [ ] 2.3 Batería de `tests/contracts/` para `parakeet-v3` (se comprueba con `just test -k contracts`; se salta si no está descargado)

## 3. Composición

- [ ] 3.1 `parakeet_folder()`, modelo en caché con cerrojo, `parakeet-v3` en `RECOGNIZERS` antes de `fake`, etiqueta en `ENGINE_LABELS` y comprobación en `AVAILABILITY` (se comprueba con `just test -k bootstrap`: sin modelo, fichero dañado, una sola carga y predeterminado con el modelo)

## 4. Medición y banco

- [ ] 4.1 Medir 1, 2 y 4 hilos y el valor por defecto de onnxruntime con `just banco --vad silero --asr parakeet-v3`, fijar el de menor latencia p95 y anotarlo en `design.md` (se comprueba con la tabla de la medición en el PR)
- [ ] 4.2 `--minutos N` en `scripts/banco/evaluar.py` y en `just banco` (se comprueba con `just test -k banco`, con un reloj inventado)
- [ ] 4.3 `[[combinacion]]` de `silero` con `parakeet-v3` en `umbrales.toml`, con margen sobre tres mediciones y la medición en un comentario (se comprueba con `just check` con los modelos descargados)
- [ ] 4.4 Medición sostenida: `just banco --vad silero --asr parakeet-v3 --minutos 60` con el portátil enchufado (se comprueba con la primera y la última vuelta en el PR)

## 5. Documentación

- [ ] 5.1 `docs/plan.md`, `README.md`, `AGENTS.md` y `docs/licencias.md` al día (se comprueba leyéndolos en el PR)

## 6. Prueba a mano

- [ ] 6.1 `just panel` con Silero y Parakeet: hablar al micrófono y poner un vídeo en español por los altavoces; el texto sale en Yo y en Otros como mucho unos 2 s después de cada pausa, y nada con el silencio (se comprueba a mano, con capturas en el PR)

## 7. Cierre

- [ ] 7.1 `just check` en verde y revisión del subagente `revisor` (se comprueba con la salida de `just check` en el PR)
