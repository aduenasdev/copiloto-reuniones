## 0. Aprobación

- [x] 0.1 Alejandro elige el mínimo viable: A ahora, y el resumen como cambio propio después de `transcripcion` (se comprueba con su respuesta del 6-dic-2026)
- [x] 0.2 Alejandro aprueba el ADR 0007 y la maqueta `docs/diseno/panel.html` antes de programar (se comprueba con su respuesta y el ADR en «aceptada»)

## 1. Núcleo y casos de uso

- [x] 1.1 `Notice` y `NoticeCode` (los avisos de `LiveSession`, `AudioDeviceError` y `SessionSetup` pasan a llevar código), `Settings`, `Meeting`, `MeetingSummary`, `EngineOption` y los puertos `EngineCatalog`, `SettingsStore` y `MeetingArchive` (sustituye a `TranscriptSink`) (se comprueba con `just test -k model` y `just arch`)
- [x] 1.2 `LiveSession`: `started_at`, `on_pending` y `on_settled` (se comprueba con `just test -k live_session`: orden de avisos con texto, vacío y fallo)
- [x] 1.3 `SessionSetup`: opciones, valores por defecto y validación (se comprueba con `just test -k setup`: primera vez, micrófono desconectado, motor no disponible)

## 2. Adaptadores

- [x] 2.1 `adapters/settings/toml_file.py` y su falso (se comprueba con `just test -k settings`: ida y vuelta, fichero roto, valores raros)
- [x] 2.2 `adapters/storage/markdown_archive.py` y su falso (se comprueba con `just test -k archive`: guardar, nombre, sobrescribir, atómico, ida y vuelta con Hypothesis, lista con fichero raro, borrar, logs sin texto)
- [x] 2.3 Contratos de `SettingsStore` y `MeetingArchive` en `tests/contracts/` y familias nuevas en `.importlinter` (se comprueba con `just test -k contracts` y `just arch`)

## 3. Interfaz

- [x] 3.1 PySide6 y pytest-qt; `ui/bridge.py` con señales (se comprueba con `just test -k bridge`: aviso desde otro hilo llega al de la interfaz)
- [x] 3.2 Vista en vivo: filas con hora, «transcribiendo», desplazamiento, estado, medidores, avisos, título, Guardar y pregunta al parar o salir (se comprueba con `just test -k panel` y `qtbot`)
- [x] 3.3 Diálogo de configuración: selectores desde los puertos, estado de motores, medidores de prueba y bloqueo mientras graba (se comprueba con `just test -k config_dialog`)
- [x] 3.4 Vista de reuniones: lista, lectura y borrar con confirmación (se comprueba con `just test -k reuniones`)
- [x] 3.5 Bandeja del sistema: cerrar esconde, icono parado y escuchando, menú de clic derecho, Salir con pregunta, notificaciones sin texto y una sola instancia (se comprueba con `just test -k bandeja` y `qtbot`)
- [x] 3.6 Tema: `ui/theme.py` con las paletas noche y día del sitio, seguir a Windows con `colorSchemeChanged`, forzar desde la configuración y fuentes Sora y Atkinson Hyperlegible Next dentro del paquete (se comprueba con `just test -k tema`: cambio de esquema simulado, forzar claro y contrastes de al menos 4,5:1)
- [x] 3.7 Iconos SVG propios en `ui/icons/`, incluidos en el paquete (se comprueba con `just test -k iconos`: todos existen y cargan)
- [x] 3.8 Idiomas: `ui/i18n/` con `Texts`, `en.py` y `es.py`, descubrimiento de módulos, elección por el sistema con caída a inglés, cambio en vivo, `NoticeCode` traducidos y fechas con `QLocale` (se comprueba con `just test -k idiomas`: parámetros iguales al inglés, ningún texto vacío, `es-ES` → español, `de-DE` → inglés, un `fr.py` de prueba aparece solo, cada código tiene texto y no hay textos escritos a mano en `ui/`)
- [x] 3.9 Rendimiento: añadir una frase con 5 000 en la lista tarda menos de 5 ms (se comprueba con `just test -k rendimiento`)

## 4. Composición y prueba real

- [x] 4.1 `bootstrap.py`: `EngineCatalog`, registros de configuración y archivo, fábrica de sesiones y `run_panel()`; `__main__.py` y `just panel` (se comprueba con `just test -k bootstrap`)
- [ ] 4.2 Prueba a mano con `just panel`: elegir dispositivos, empezar con una voz por los altavoces, ver filas con hora y «transcribiendo», cerrar a la bandeja y seguir escuchando, parar y guardar desde el menú, abrir la reunión en la lista y salir (se comprueba a mano, con capturas en el PR)
- [x] 4.3 Captura de la vista en vivo en `docs/img/panel-oscuro.png` y `panel-claro.png`, enlazada en `README.md` (se comprueba abriendo el README)

## 5. Documentación y cierre

- [x] 5.1 ADR 0007 en «aceptada», `README.md` al día (estado, instalación y órdenes), `docs/licencias.md` (pytest-qt, Sora y Atkinson Hyperlegible Next con SIL OFL 1.1), `AGENTS.md` (mapa y `just panel`) y `docs/plan.md` (se comprueba leyendo los ficheros)
- [ ] 5.2 `just check` en verde y revisión del subagente `revisor` (se comprueba con la salida de `just check` en el PR)
