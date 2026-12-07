## 1. Dependencia y barreras

- [x] 1.1 onnxruntime en `pyproject.toml` con las exclusiones de onnx-asr 0.12 (1.24.1, 1.25.* y 1.26.0) y `uv.lock` al día (se comprueba con `uv sync --frozen` y `just deps` en verde; el gancho pide confirmación y Alejandro la da)
- [x] 1.2 Si pyright estricto lo pide, stub mínimo en `typings/onnxruntime/` (se comprueba con `just types` en verde, sin reglas desactivadas)
- [x] 1.3 Telemetría de onnxruntime (ADR 0010): `ORT_DISABLE_TELEMETRY=1` en `bootstrap` antes de importarlo y `disable_telemetry_events()` al cargar el modelo (se comprueba con `just test -k telemetria`)
- [x] 1.4 Barrera en `tests/test_local_only.py`: los binarios de onnxruntime instalados no enlazan `winhttp`, `wininet`, `ws2_32`, curl, mbedTLS ni OpenSSL, ni traen 1DS, con pruebas que la hacen fallar con un binario inventado (se comprueba con `just test -k local_only`)
- [x] 1.5 Regla «onnxruntime solo en `meeting_copilot.adapters`» en `tests/test_architecture.py`, con una prueba que la hace fallar desde `app` (se comprueba con `just test -k architecture`)

## 2. Lógica de corte

- [x] 2.1 `Segmenter` en `adapters/vad/silero.py` con los parámetros del design (se comprueba con `just test -k segmenter`: pausa corta, ruido corto, márgenes sin salirse del audio, cierre a los 0,7 s, corte a los 15 s por el punto más callado de los últimos 3 s)
- [x] 2.2 Huecos en el reloj de la fuente y trozos que no son múltiplo de 512 (se comprueba con `just test -k segmenter`: los escenarios «Hueco largo» y «Hueco corto», y trozos de 1600 muestras)

## 3. Modelo y adaptador

- [x] 3.1 `SileroModel`: sesión de onnxruntime con `CPUExecutionProvider` y un hilo, comprobación de entradas y salidas al cargar (se comprueba con `just test -k silero`; con un fichero que no es el modelo, `EngineUnavailableError`)
- [x] 3.2 `SileroDetector`: contexto de 64 muestras, estado por detector, `flush` que vuelve a empezar (se comprueba con `just test -k silero`, con el modelo real: los escenarios «Silencio», «Trozos de 100 ms», «Parar a mitad de frase», «Pausa entre dos turnos», «Discurso largo» y «Dos fuentes»; se saltan con el motivo si el modelo no está descargado)

## 4. Composición

- [x] 4.1 `bootstrap`: carpeta verificada con `ready_dir` y `verify`, caché del modelo, `silero` en `DETECTORS`, `ENGINE_LABELS` y `AVAILABILITY` (se comprueba con `just test -k bootstrap`: «Modelo sin descargar» y «Fichero cambiado» con una carpeta temporal en `MEETING_COPILOT_MODELOS`, sin red)
- [x] 4.2 Detector por defecto y motor no disponible en la configuración (se comprueba con `just test -k "bootstrap and silero"`: «Primera vez con el modelo» y «Sin modelo» con `RegistryCatalog` y `SessionSetup`; el diálogo ya no deja guardar un motor no disponible, `test_config_dialog_motor_no_disponible_no_deja_guardar`)
- [x] 4.3 Contrato del puerto con `silero` en `tests/contracts/test_engines.py` (se comprueba con `just test -k contracts`; con el modelo, en verde; sin él, saltado con el motivo)

## 5. Banco de audio

- [x] 5.1 Métricas del detector en `scripts/banco/evaluar.py` y en la salida de `just banco` (se comprueba con `just test -k banco`: «Retraso de una pausa» con un detector de prueba, y `just banco --vad silero --asr fake` muestra la tabla)
- [x] 5.2 Tabla `[[detector]]` en `umbrales.toml`: lectura estricta y comprobación con `pausas` y las grabaciones con voz (se comprueba con `just test -k umbral`: «Retraso por encima del umbral», «Pausa que no corta», «Voz que no se oye», «Detector sin modelo» y «Tabla mal escrita»)
- [x] 5.3 Medir Silero con `just banco --vad silero --asr fake` tres veces y fijar la entrada `[[detector]]` de `silero` con margen sobre lo medido (se comprueba con `just check` en verde; la medición va en el PR)

## 6. Prueba real

- [x] 6.1 `just panel` con Silero y el motor falso: hablar con pausas al micrófono y poner un vídeo por los altavoces; las filas «voz de N s» salen al acabar cada frase y no con el ruido de fondo (se comprueba a mano, con capturas en el PR)

## 7. Documentación y cierre

- [x] 7.1 `AGENTS.md` (mapa: `adapters/vad/`), `docs/plan.md` (`configuracion` → PR #6, `deteccion-de-voz` hecho), `docs/licencias.md` (onnxruntime, ya presente: comprobar la versión) y el comentario de `tests/test_local_only.py` sobre el ADR 0009 (se comprueba leyendo los ficheros)
- [x] 7.2 `just check` en verde y revisión del subagente `revisor` (se comprueba con la salida de `just check` en el PR)
