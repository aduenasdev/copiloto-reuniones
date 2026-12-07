# Design: resumen

## Context

- El puerto `TextGenerator` (`core/ports.py`) ya existe:
  - `info()`;
  - `stream(messages) -> Generator[str]`, que se cancela dejando de leer y llamando a `close()`.
- Solo hay un adaptador falso, y el selector «Modelo de texto» aparece desactivado, con «fase 2».
- `LiveSession.stop()` vuelve con todo transcrito; el panel guarda con `MeetingArchive.save(meeting, folder)`
  (Markdown, ADR 0007).
- El equipo es un Core 5 120U con 16 GB y sin gráfica dedicada. Parakeet ya ocupa unos 700 MB.
- Una hora de reunión son unas 8000 a 10 000 palabras, unos 12 000 a 15 000 tokens.
- Ollama (ADR 0012):
  - escucha en `127.0.0.1:11434`;
  - su `/api/chat` acepta `options.num_ctx`, `think: false` y `stream`, y responde con un JSON por línea;
  - `/api/tags` lista los modelos descargados.

## Goals / Non-Goals

**Goals:**
- un resumen útil (decisiones, tareas y temas) poco después de parar, sin que el texto salga del equipo;
- que funcione igual sin Ollama: sin resumen y diciendo por qué;
- dejar el puerto `TextGenerator` real, listo para la fase 2.

**Non-Goals:**
- respuestas durante la reunión;
- otros servidores;
- editar el resumen;
- instalar Ollama.

## Decisions

### 1. API propia de Ollama, no la compatible con OpenAI

La compatible con OpenAI no deja fijar `num_ctx`: con el valor por defecto de 4096 tokens, una reunión de 20 minutos
ya no cabe, y Ollama recorta el centro sin avisar.

`/api/chat` va con:
- `stream: true`;
- `think: false`, porque los modelos con razonamiento gastarían minutos de CPU en pensar;
- `keep_alive: "5m"`;
- `options`: `num_ctx` y `temperature: 0.2`.

Cada línea de la respuesta es un JSON con `message.content`, y la última lleva `done: true` con los contadores
(`prompt_eval_count`, `eval_count` y las duraciones). Los contadores van a los logs; el texto, nunca.

### 2. `http.client` y solo `127.0.0.1` (ADR 0012)

- `HOST = "127.0.0.1"` y `PORT = 11434` son constantes. El constructor del adaptador acepta otro puerto solo para las
  pruebas, con un servidor falso, y siempre en `127.0.0.1`: otra dirección lanza `ValueError`.
- No se lee `OLLAMA_HOST` ni el proxy del sistema: `http.client.HTTPConnection` no usa proxy si no se le pide.
- Tiempos de espera:
  - 2 s para conectar;
  - 1 s para `/api/tags`;
  - 120 s entre trozos de la respuesta, porque leer un texto largo en la CPU tarda.

### 3. Disponibilidad sin bloquear

La comprobación (`AVAILABILITY` en `bootstrap`) llama a `/api/tags` con 1 s de espera:
- sin respuesta → aviso `SERVER_MISSING`, con el nombre «Ollama»;
- el modelo no está → `MODEL_MISSING`, con la orden `ollama pull <modelo>`;
- el modelo está pero tiene `remote_host` o tamaño 0 → no disponible, porque es un modelo «cloud»; aviso
  `MODEL_REMOTE`.

Se llama al abrir Configuración y al validar antes de empezar, como hoy. Con Ollama cerrado, la conexión se rechaza
en milisegundos.

### 4. Qué modelo: el que gane la medición

Candidatos de `docs/decisiones.md` (punto 47): **Qwen3.5 4B** y **Gemma 4 E4B**, cuantizados a 4 bits, como los da
Ollama. Se miden con un guion de desarrollo (`scripts/resumen/medir.py`) y tres transcripciones de prueba en
`tests/resumen/`:
- de 10, 30 y 60 minutos;
- escritas a mano, sin personas reales, con decisiones y tareas conocidas.

Qué se mide:
- velocidad al leer y al escribir, en tokens por segundo;
- tiempo total hasta el resumen;
- memoria;
- cuántas decisiones y tareas conocidas recoge cada uno y si inventa alguna. Esto lo puntúa Alejandro, a mano.

Gana el que recoja más sin inventar, siempre que la de 60 minutos tarde menos de 3 minutos. Si ninguno lo cumple, se
anota y se decide con los números. El ganador es la única entrada real del registro `GENERATORS`.

### 5. Caso de uso en `app/summary.py`

`Summarizer(generator, listener)` hace el trabajo en su propio hilo:
- `start(transcript, labels)` lo empieza;
- `cancel()` lo para.

Avisa a quien escucha con:
- `on_summary_text(trozo)`;
- `on_summary_done(texto)`;
- `on_summary_failed(Notice)`.

`app` no traduce: las instrucciones al modelo son texto fijo en español, porque no son interfaz, y piden responder en
el idioma en que se habló.

Formato de la transcripción para el modelo: una línea por frase, `[hh:mm:ss] Yo: texto` o `[hh:mm:ss] Otros: texto`.
`Yo` es quien usa la herramienta, y las instrucciones lo dicen.

Formato pedido: Markdown con `### Decisiones`, `### Tareas` y `### Temas`, cada uno con viñetas. Si no hay nada en un
apartado, «Ninguna» o «Ninguno».

### 6. Reuniones largas: por partes

- El contexto se fija en `num_ctx = 16384` tokens.
- Los tokens se estiman con 1 token por cada 3,5 caracteres, una cota prudente para el español.
- Si la transcripción y las instrucciones caben en unos 12 000 tokens, va de una vez.
- Si no, se parte por frases en trozos de unos 10 000 tokens, se resume cada uno con las mismas instrucciones y
  después se juntan los resúmenes parciales en uno, con instrucciones para unir.

Solo el resumen final se muestra a trozos; de los parciales se ve «Resumiendo, parte 1 de 3». El número de partes se
prueba con una transcripción inventada y un generador falso que cuenta las llamadas.

`num_ctx` y el límite se ajustan con la medición. Con 16 GB, 16K de contexto en un 4B caben con holgura.

### 7. Cuándo y cómo se ve

- Al pulsar Parar, con un modelo elegido y al menos una frase, el panel empieza el resumen.
- La zona del resumen va encima de la lista de frases y se puede plegar. Muestra:
  - el estado: «Resumiendo…», «Resumiendo, parte 2 de 3», «Listo» o el aviso de error;
  - el texto, mientras se escribe;
  - un botón «Cancelar» mientras trabaja.
- Al empezar otra reunión, el resumen en marcha se cancela. Si hay texto sin guardar, la pregunta de siempre sale
  antes.
- Con «Ninguno», o si Ollama no está, no hay zona del resumen. Si no está, sale un aviso en la franja, una vez por
  reunión.

### 8. Guardar con resumen (ADR 0007, formato ampliado)

`Meeting` gana `summary: str = ""` y `summary_model: str = ""`. El Markdown, si hay resumen:

```text
---
...claves de siempre...
summary_model: qwen3.5:4b
label_summary: Resumen
label_transcript: Transcripción
---

# Título

2026-12-07 10:30 - 11:15

## Resumen

### Decisiones
- …

## Transcripción

- **[10:30:05] Yo:** …
```

- Las etiquetas van en el idioma de la interfaz al guardar, como las de los hablantes (ADR 0008).
- Sin resumen, el fichero es exactamente como hoy.
- Al leer, el resumen es el texto entre `## <label_summary>` y `## <label_transcript>`. Las frases siguen siendo las
  líneas con el formato de frase, y solo cuentan las que van después.
- Ida y vuelta probada, también con un resumen que contiene líneas que parecen frases.

Si se guarda antes de que acabe el resumen, se guarda sin él. Cuando llega, la reunión queda «sin guardar» y la
pregunta de siempre lo protege. No hay autoguardado.

### 9. Configuración: noveno campo

- `Settings.generator: str`, con `"none"` («Ninguno») como valor especial.
- El selector muestra «Ninguno» y los modelos del registro, con su disponibilidad.
- Sin configuración guardada:
  - el predeterminado es el primer modelo real disponible;
  - si no hay ninguno, «Ninguno»;
  - el falso no cuenta como predeterminado.
- Un modelo guardado que deja de estar disponible (Ollama cerrado) no impide empezar la reunión: se avisa al parar y
  no se resume. Un detector o motor de voz que falta sí lo impide, como hoy, porque sin ellos no hay reunión.

## Risks / Trade-offs

- **Tarda en la CPU:** leer 15 000 tokens a unos 50–100 tokens por segundo son de 2,5 a 5 minutos. Se mide; el panel
  enseña el progreso y se puede cancelar. Si es inaceptable, se baja a un modelo más pequeño o se resume por partes
  mientras la reunión sigue (otro cambio).
- **Inventa:** un modelo pequeño puede inventar tareas.
  - las instrucciones piden «solo lo que se dijo» y temperatura baja;
  - la medición cuenta lo inventado;
  - el resumen se guarda junto a la transcripción, que es la fuente.
- **Ollama mal configurado** (escuchando fuera o con modelos «cloud»): la aplicación solo habla con `127.0.0.1` y
  rechaza los modelos remotos, pero no controla Ollama. El README lo explica y pide `OLLAMA_NO_CLOUD=1`.
- **Formato del Markdown ampliado:** riesgo de romper la lectura de ficheros viejos. Pruebas de ida y vuelta con
  ficheros con y sin resumen.
- **Primera carga del modelo:** Ollama tarda unos segundos en cargarlo; `keep_alive` de 5 minutos lo mantiene para un
  segundo resumen.

## Migration Plan

- Una configuración guardada sin `generator` se lee con `"none"`: nada cambia hasta que el usuario elige un modelo.
- Los Markdown viejos se leen igual, sin resumen.

## Open Questions

- ¿Qwen3.5 4B o Gemma 4 E4B? La medición (decisión 4).
- ¿`num_ctx` de 16K u otro? La medición (decisión 6).
- ¿Resumen automático al parar, o solo con un botón «Resumir»? Esta propuesta lo hace automático, con Cancelar. Lo
  confirma Alejandro al aprobar.
