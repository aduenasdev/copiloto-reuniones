# Copiloto de reuniones

Herramienta de escritorio para Windows que escucha una reunión y la transcribe en vivo. Separa lo que dices tú («Yo»,
el micrófono) de lo que dicen los demás («Otros», lo que suena por los altavoces o los auriculares). En una segunda
fase sugerirá respuestas rápidas.

![Vista en vivo del panel, en tema oscuro: frases de Yo y de Otros con su hora y una fila «transcribiendo»](docs/img/panel-oscuro.png)

<sub>La vista en vivo en tema oscuro, con motores de prueba y frases de ejemplo. También hay
[tema claro](docs/img/panel-claro.png): el panel sigue al de Windows.</sub>

**Funciona 100 % en local:** ni el audio ni el texto salen del equipo. La única conexión es la descarga de los
modelos, que se hace una vez y solo cuando la pides (ADR 0006). El resumen lo escribe un modelo de texto que corre
en tu equipo con Ollama, y el programa solo habla con él en `127.0.0.1` (ADR 0012). Nunca se guarda audio, y la
transcripción solo se guarda cuando pulsas Guardar.

## Estado

En desarrollo, fase 1. El plan está en [docs/plan.md](docs/plan.md).

| Parte | Estado |
|---|---|
| Arquitectura hexagonal, banco de audio y barreras | Hecho |
| Descarga verificada de los modelos (`just modelos`) | Hecho |
| Captura del micrófono y de la salida con WASAPI (`just captura`) | Hecho |
| Panel: vista en vivo, configuración, reuniones guardadas y bandeja del sistema (`just panel`) | Hecho |
| Detector de voz Silero (corta cada frase en las pausas) | Hecho |
| Motor de voz Parakeet v3 (texto unos 0,5 s después de cada corte) | Hecho |
| Resumen al parar, con un modelo de texto local (Ollama) | Hecho; falta elegir el modelo con la medición |
| Respuestas rápidas | Pendiente (fase 2) |

## Requisitos

- Windows 10 u 11.
- [uv](https://docs.astral.sh/uv/) y [just](https://just.systems/) en el PATH. Para trabajar en el código, también
  `prek`, `gitleaks` y Node (ver [AGENTS.md](AGENTS.md)).
- Unos 700 MB libres para los modelos.
- Auriculares en las llamadas: sin cancelación de eco, el micrófono recoge lo que suena por los altavoces.

## Puesta en marcha

```sh
uv sync --frozen                  # entorno y dependencias exactas
just modelos descargar todos      # Parakeet v3 y Silero, una sola vez (necesita red)
just captura                      # comprueba que se ven tu micrófono y tu salida
just panel                        # abre el panel
```

Cerrar la ventana no sale del programa: se queda en la bandeja del sistema y sigue escuchando si había una reunión
en marcha. Para salir, clic derecho en su icono → Salir. La interfaz sale en el idioma de Windows (inglés o
español; si no, inglés) y se puede cambiar en Configuración.

Los modelos se ejecutan con onnxruntime, de Microsoft, que trae telemetría activada por defecto. La aplicación la
apaga al arrancar y nunca abre conexiones hacia fuera, y una prueba lo vigila en cada versión. Aun así, onnxruntime
puede dejar un evento de uso del motor (versión y tiempos, nunca audio ni texto) a la telemetría de Windows, que lo
envía o no según la configuración de datos de diagnóstico de Windows ([ADR 0010](docs/adr/0010-telemetria-de-onnxruntime.md)).

## Resumen al parar (opcional)

Al pulsar Parar, si hay un modelo de texto elegido en Configuración, el panel escribe un resumen con las decisiones,
las tareas y los temas, encima de las frases. Se puede cancelar, y se guarda con la reunión al pulsar Guardar. Sin
modelo de texto («Ninguno», lo que sale si no tienes Ollama) todo funciona igual, sin resumen.

1. Instala [Ollama](https://ollama.com/download) para Windows.
2. Apaga sus modelos en la nube: define la variable de entorno de usuario `OLLAMA_NO_CLOUD=1` y vuelve a abrir
   Ollama. El panel, además, rechaza cualquier modelo en la nube.
3. Descarga el modelo, una sola vez: `ollama pull qwen3.5:4b` (unos 3 GB). Si falta, Configuración te dice la orden
   exacta.
4. En Configuración, elige el modelo de texto.

Ollama es un programa aparte, con su propia red: descarga los modelos cuando se lo pides y busca actualizaciones de
sí mismo. El texto de la reunión no sale del equipo, porque el panel solo habla con Ollama en `127.0.0.1` y nunca usa
un modelo en la nube; lo que Ollama haga por su cuenta depende de su configuración ([ADR 0012](docs/adr/0012-modelo-de-texto-local-con-ollama.md)).

## Órdenes

| Orden | Qué hace |
|---|---|
| `just panel` | Abre el panel. Con `--falso`, sin hardware: audio, configuración y reuniones falsos y en memoria |
| `just captura` | Lista micrófonos y salidas. Con `--segundos 5`, mide en vivo el nivel de cada uno. No guarda audio |
| `just modelos` | Estado de los modelos. También `descargar <modelo>\|todos` (red) y `verificar` |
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
| [openspec/](openspec/) | Especificaciones vigentes y cambios en curso |

El repositorio es privado: todos los derechos reservados.
