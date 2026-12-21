# Copiloto de reuniones

Herramienta de escritorio para Windows que escucha una reunión y la transcribe en vivo. Separa lo que dices tú («Yo»,
el micrófono) de lo que dicen los demás («Otros», lo que suena por los altavoces o los auriculares). Al terminar, guarda la
transcripción en Markdown.

![Vista en vivo del panel, en tema oscuro: frases de Yo y de Otros con su hora y una fila «transcribiendo»](docs/img/panel-oscuro.png)

<sub>La vista en vivo en tema oscuro, con frases de ejemplo. También hay
[tema claro](docs/img/panel-claro.png): el panel sigue al de Windows.</sub>

**Funciona 100 % en local:** ni el audio ni el texto salen del equipo. El `.exe` ya trae los modelos y no se conecta
a nada; desde el código, la única conexión es la descarga de los modelos, una vez y solo cuando la pides (ADR 0006). Nunca se guarda audio, y la transcripción solo se
guarda cuando pulsas Guardar.

## Descarga

Versión 1.0.2, para Windows 10 u 11 de 64 bits:

1. Abre [Releases](https://github.com/aduenasdev/copiloto-reuniones/releases/latest) y descarga
   `Copiloto-de-reuniones-1.0.2-windows.zip` (unos 530 MB: lleva los modelos de voz dentro).
2. Descomprímelo donde quieras, por ejemplo en `Documentos`.
3. Abre `Copiloto de reuniones\Copiloto de reuniones.exe`. No hace falta instalar nada, ni Python, ni conexión.

Windows SmartScreen puede avisar la primera vez, porque el `.exe` no está firmado: «Más información» → «Ejecutar
de todas formas». No borres ni muevas la carpeta `modelos` que va junto al `.exe`. Las licencias de los modelos y
las librerías están en `LICENCIAS.txt`, dentro del `.zip`.

## Uso

- Pulsa **Empezar**. «Yo» es tu micrófono; «Otros», lo que suena por tus altavoces o auriculares.
- Usa auriculares en las llamadas: sin cancelación de eco, el micrófono recoge también a los demás.
- Pulsa **Parar** y te pregunta si guardas la transcripción, en Markdown, en `Documentos\Copiloto de reuniones`
  (se cambia en Configuración). Nunca se guarda audio.
- Cerrar la ventana no sale del programa: se queda en la bandeja del sistema y sigue escuchando si había una reunión
  en marcha. Para salir, clic derecho en su icono → Salir.
- La interfaz sale en el idioma de Windows (inglés o español; si no, inglés) y se cambia en Configuración.

## Estado

Versión 1.0.2, final: captura los dos audios, transcribe en vivo y guarda el texto al terminar. Resumen y
respuestas rápidas quedan fuera.

| Parte | Estado |
|---|---|
| Arquitectura hexagonal, banco de audio y barreras | Hecho |
| Descarga verificada de los modelos (`just modelos`) | Hecho |
| Captura del micrófono y de la salida con WASAPI (`just captura`) | Hecho |
| Panel: vista en vivo, configuración, reuniones guardadas y bandeja del sistema (`just panel`) | Hecho |
| Detector de voz Silero (corta cada frase en las pausas) | Hecho |
| Motor de voz Parakeet v3 (en el banco, el texto llega en menos de 1,5 s en el 95 % de los cortes) | Hecho |
| `.exe` de Windows con los modelos dentro (`just ejecutable`) | Hecho |
| Resumen al terminar y respuestas rápidas | Fuera de esta versión |

## Desde el código

Para desarrollar o construir el `.exe`:

- Windows 10 u 11.
- [uv](https://docs.astral.sh/uv/) y [just](https://just.systems/) en el PATH. Para trabajar en el código, también
  `prek`, `gitleaks` y Node (ver [AGENTS.md](AGENTS.md)).
- Unos 700 MB libres para los modelos.
- Auriculares en las llamadas: sin cancelación de eco, el micrófono recoge lo que suena por los altavoces.

```sh
uv sync --frozen                  # entorno y dependencias exactas
just modelos descargar todos      # Parakeet v3 y Silero, una sola vez (necesita red)
just captura                      # comprueba que se ven tu micrófono y tu salida
just panel                        # abre el panel
just ejecutable                   # el .exe y su .zip en dist\ (con los modelos ya descargados)
```

Los modelos se ejecutan con onnxruntime, de Microsoft, que trae telemetría activada por defecto. La aplicación la
apaga al arrancar y nunca abre conexiones hacia fuera, y una prueba lo vigila en cada versión. Aun así, onnxruntime
puede dejar un evento de uso del motor (versión y tiempos, nunca audio ni texto) a la telemetría de Windows, que lo
envía o no según la configuración de datos de diagnóstico de Windows ([ADR 0010](docs/adr/0010-telemetria-de-onnxruntime.md)).

## Órdenes

| Orden | Qué hace |
|---|---|
| `just panel` | Abre el panel. Con `--falso`, sin hardware: audio, configuración y reuniones falsos y en memoria |
| `just captura` | Lista micrófonos y salidas. Con `--segundos 5`, mide en vivo el nivel de cada uno. No guarda audio |
| `just modelos` | Estado de los modelos. También `descargar <modelo>\|todos` (red) y `verificar` |
| `just ejecutable` | Construye `dist\Copiloto de reuniones\` y su `.zip`, con los modelos verificados dentro. No usa la red |
| `just banco --vad silero --asr fake` | Mide un detector y un motor de voz con el banco de audio sintético |
| `just check` | Todas las comprobaciones: formato, tipos, capas, pruebas, secretos y especificaciones |

## Documentos

| Documento | Qué hay |
|---|---|
| [AGENTS.md](AGENTS.md) | Reglas para cualquier agente de IA o persona que trabaje en el repositorio |
| [docs/plan.md](docs/plan.md) | Qué falta, por fases |
| [docs/estudio.md](docs/estudio.md) | Herramientas que ya existen, pruebas de viabilidad y producto mínimo |
| [docs/decisiones.md](docs/decisiones.md) | Las 51 decisiones de partida y la medición de los modelos de voz |
| [docs/adr/](docs/adr/) | Decisiones de arquitectura |
| [docs/licencias.md](docs/licencias.md) | Licencias de modelos y librerías, y atribuciones |
| [openspec/](openspec/) | Especificaciones vigentes y cambios archivados |
| [CHANGELOG.md](CHANGELOG.md) | Qué trae cada versión |

Modelos: «Parakeet TDT 0.6B v3», de NVIDIA, con licencia CC-BY-4.0, en su conversión a ONNX int8 de istupakov, y
«Silero VAD», de Silero Team, con licencia MIT. El banco de audio de las pruebas usa las voces libres de Piper
«davefx» (CC0) y «ald» (Unlicense) ([docs/licencias.md](docs/licencias.md)).

## Licencia

[MIT](LICENSE). Los modelos y las librerías mantienen sus propias licencias ([docs/licencias.md](docs/licencias.md)).
