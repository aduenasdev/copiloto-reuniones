## 0. Aprobación

- [ ] 0.1 Alejandro aprueba el ADR 0006 y este cambio antes de programar (se comprueba con su aprobación en la conversación o en el PR, y el ADR en «aceptada»)

## 1. Catálogo y carpeta

- [ ] 1.1 `adapters/models/catalog.py` con Parakeet v3 int8 y Silero, revisiones y hashes del diseño (se comprueba con `just test -k catalog`: revisiones de 40 hexadecimales, hashes de 64 y tamaños positivos)
- [ ] 1.2 `adapters/models/store.py`: carpeta raíz (`%LOCALAPPDATA%` o `MEETING_COPILOT_MODELOS`), estado y verificación (se comprueba con `just test -k store`: falta, completo, dañado por tamaño y dañado por hash)

## 2. Descarga

- [ ] 2.1 `adapters/models/download.py`: URL con revisión, destinos cerrados con redirecciones, cabeceras, hash sobre la marcha, `.parcial` y `os.replace` (se comprueba con `just test -k download` y un servidor en 127.0.0.1: descarga buena, hash equivocado, corte, redirección prohibida, cabeceras y ya descargado)
- [ ] 2.2 Espacio libre con un margen del 10 % (se comprueba con `just test -k espacio`, simulando `disk_usage`)

## 3. Órdenes y barreras

- [ ] 3.1 `cli.py`, `__main__.py` y `just modelos` (`estado`, `descargar <id>|todos` y `verificar`) (se comprueba con `just test -k cli`, y a mano con `just modelos` y `just modelos descargar whisper-gigante`)
- [ ] 3.2 `test_local_only.py` con la única excepción y la prueba de que no se ensancha; `.importlinter` con `adapters.models` (se comprueba con `just test -k local` y `just arch`)
- [ ] 3.3 Descarga real de los dos modelos y `just modelos verificar` en verde (se comprueba a mano, con red, y luego cargándolos con onnx-asr sin red desde la carpeta descargada)

## 4. Documentación

- [ ] 4.1 ADR 0006 en «aceptada», `docs/licencias.md`, `AGENTS.md` (mapa, órdenes y regla de red) y `docs/plan.md` (se comprueba leyendo los ficheros)
- [ ] 4.2 `just check` en verde y revisión del subagente `revisor` (se comprueba con la salida de `just check` en el PR)
