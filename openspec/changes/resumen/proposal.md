# Proposal: resumen

## Why

Al terminar una reunión, lo que se quiere es saber qué se decidió y qué hay que hacer, no releer una hora de frases.
Con la transcripción real (`transcripcion`), un modelo de texto local puede resumirlo al pulsar Parar. Este cambio
adelanta de la fase 2 el puerto `TextGenerator` con su primer adaptador real. Sirve también de base para las
respuestas rápidas.

Nivel de especificación: decisión aprobada antes de programar. La aplicación tiene que hablar con un servidor de
modelos en `127.0.0.1`, y eso es red y manda el texto de la reunión a otro programa:
[ADR 0012](../../../docs/adr/0012-modelo-de-texto-local-con-ollama.md).

## What Changes

- **Adaptador `adapters/llm/ollama.py`** del puerto `TextGenerator`, con la API propia de Ollama (`/api/chat`) por
  `http.client`, solo hacia `127.0.0.1:11434` (ADR 0012).
  - Entrega la respuesta a trozos, sin el modo «pensar» y con el contexto fijado.
  - Comprueba que el modelo está descargado y que es local, no un modelo «cloud».
- **Caso de uso `app/summary.py`:** resume la transcripción en su propio hilo.
  - Prepara las instrucciones, con Yo y Otros como hablantes.
  - Si la reunión no cabe en el contexto, la resume por partes y luego junta las partes.
  - El resultado es un Markdown corto con tres apartados: decisiones, tareas (con quién, si se dijo) y temas, en el
    idioma de la reunión.
- **Al pulsar Parar,** si hay un modelo de texto elegido y la reunión tiene frases:
  - el resumen empieza solo y se ve en el panel mientras se escribe, encima de la transcripción;
  - se puede cancelar, y se cancela solo al empezar otra reunión.
- **Guardar** incluye el resumen en el Markdown, en un apartado encima de las frases. Si el resumen llega después de
  guardar, la reunión vuelve a quedar «sin guardar» y la pregunta de siempre lo protege.
- **Configuración:**
  - el selector «Modelo de texto» deja de estar desactivado y tiene la opción «Ninguno», que no resume;
  - el registro de `bootstrap` tiene un modelo, el que gane la medición entre Qwen3.5 4B y Gemma 4 E4B;
  - si Ollama no está abierto o falta el modelo, sale como no disponible, con lo que falta (por ejemplo,
    `ollama pull <modelo>`).
- **Barreras (ADR 0012):**
  - `http.client` solo en `adapters/llm/ollama.py`, y ese módulo solo lo importa `bootstrap`;
  - el adaptador no conecta con ninguna dirección que no sea `127.0.0.1`.
- **Medición:**
  - velocidad (tokens por segundo al leer y al escribir) y tiempo hasta el resumen de una reunión de 10, 30 y 60
    minutos;
  - calidad en español con transcripciones de prueba con decisiones y tareas conocidas, para Qwen3.5 4B y
    Gemma 4 E4B.

## Capabilities

### New Capabilities

- `resumen`: el resumen al parar, el caso de uso, el adaptador de Ollama y su disponibilidad.

### Modified Capabilities

- `archivo-de-reuniones`: el Markdown lleva el resumen, si lo hay, y lo lee de vuelta.
- `configuracion`: nueve campos, con el modelo de texto activo y la opción «Ninguno».
- `barreras`: la segunda excepción de red, `http.client` hacia `127.0.0.1` en un solo módulo.
- `panel`: la zona del resumen, su estado y cancelarlo.

## Impact

- **Código:**
  - `core/model.py`: `Meeting.summary`, el campo `generator` de `Settings` y avisos nuevos (`SERVER_MISSING`);
  - `adapters/llm/ollama.py`;
  - `app/summary.py` y `app/session_setup.py`;
  - `adapters/storage/markdown_archive.py` y `adapters/settings/toml_file.py`;
  - `bootstrap.py`;
  - `ui/`: zona del resumen, selector y textos en todos los idiomas.
- **Sin dependencias nuevas de Python.** Ollama y el modelo se instalan aparte. Hacen falta para el resumen, no para
  lo demás.
- **Formato del Markdown:**
  - los ficheros sin resumen siguen igual y se siguen leyendo;
  - los nuevos llevan dos claves más en la cabecera (`summary_model`, `label_summary`).
- **Memoria y CPU:** un modelo de 4B cuantizado ocupa unos 3 GB más. El resumen usa la CPU después de parar, cuando
  Parakeet ya no transcribe.

## Qué queda fuera

- **Respuestas rápidas («Sugerir») durante la reunión:** fase 2, con su propio cambio.
- **Otros servidores** (llama.cpp server, LM Studio o Foundry Local) y **la GPU integrada:** otro adaptador u otra
  medición.
- **Editar el resumen en el panel:** se edita en el Markdown.
- **Resumir una reunión ya guardada** desde la lista de reuniones: otro cambio, si hace falta.
- **Instalar Ollama o descargar modelos desde la aplicación:** se hace a mano, con la guía del README.
- **Cargar el modelo de texto antes de parar:** la primera vez tarda en cargarse; se mide, y si molesta va en otro
  cambio.
