## 1. Núcleo y dependencia

- [x] 1.1 `DeviceKind`, `AudioDevice` y `speaker_for` en `core/model.py`; puerto `AudioDevices` en `core/ports.py`; `AudioDeviceError` en `core/errors.py` (se comprueba con `just test -k model` y `just arch`)
- [x] 1.2 PyAudioWPatch como dependencia solo de Windows y stub `typings/pyaudiowpatch/__init__.pyi` (se comprueba con `just types` y `just deps` en verde, sin reglas desactivadas)

## 2. Adaptadores

- [x] 2.1 `adapters/audio/resample.py` (se comprueba con `just test -k resample`: tono de 1 kHz conservado ±1 dB y sin saltos entre bloques, 12 kHz atenuado ≥30 dB, 44,1 y 16 kHz, mono y estéreo, ceros exactos)
- [x] 2.2 `adapters/audio/wasapi.py`: dispositivos, abrir por nombre, *callback*, hora de los trozos y parada, con una librería falsa (se comprueba con `just test -k wasapi`: cada escenario de la spec `captura`)
- [x] 2.3 `FakeAudioDevices` en `adapters/audio/fake.py` y contrato de `AudioDevices` y de la fuente WASAPI falsa en `tests/contracts/test_io.py` (se comprueba con `just test -k contracts`)

## 3. Sesión y composición

- [x] 3.1 Aviso de fuente silenciada en `LiveSession` (se comprueba con `just test -k "silenc or loopback"`: los cinco escenarios)
- [x] 3.2 `AUDIO_DEVICES` y `EngineChoice.audio` en `bootstrap.py` (se comprueba con `just test -k bootstrap`)

## 4. Diagnóstico y prueba real

- [x] 4.1 `scripts/captura.py` y `just captura` (se comprueba con `just test -k captura`, con dispositivos falsos)
- [x] 4.2 Prueba con el hardware de este equipo: `just captura` lista micrófono y salidas; `just captura --segundos 5` con una voz por los altavoces y hablando al micrófono da niveles de Yo y de Otros y unas 16 000 muestras por segundo (se comprueba a mano, y la salida va en el PR)

## 5. Documentación y cierre

- [x] 5.1 `docs/licencias.md` (PyAudioWPatch ya está), `AGENTS.md` (mapa y orden `just captura`) y `docs/plan.md` (se comprueba leyendo los ficheros)
- [x] 5.2 `just check` en verde y revisión del subagente `revisor` (se comprueba con la salida de `just check` en el PR)
