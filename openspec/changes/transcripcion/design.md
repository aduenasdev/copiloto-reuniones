# Design: transcripcion

## Context

- El puerto `SpeechRecognizer` (`core/ports.py`) tiene `info()` y `transcribe(segment) -> str`, que bloquea.
- `LiveSession` llama a `transcribe` desde su hilo de trabajo, un trozo cada vez. Antes avisa con `on_pending` y
  después con `on_settled`. Si `transcribe` lanza una excepción, la sesión avisa con `COMPONENT_FAILED` y sigue.
- Los trozos llegan de Silero:
  - 16 kHz mono float32;
  - entre 0,25 s y 15 s más los márgenes;
  - cortados en las pausas.
- Parakeet v3 int8 tardó 2,32 s en 8,2 s de audio en el Core 5 120U (ADR 0002), unas 0,28 veces el tiempo real.
- El catálogo (`adapters/models/catalog.py`) ya fija la revisión y los SHA-256 de:
  - `config.json`;
  - `encoder-model.int8.onnx`;
  - `decoder_joint-model.int8.onnx`;
  - `vocab.txt`.
- La telemetría de onnxruntime ya se apaga en `bootstrap` (ADR 0010).

## Goals / Non-Goals

**Goals:**
- texto real en el panel con Parakeet, sin red;
- umbrales del banco para `silero` con `parakeet-v3`;
- medir una hora seguida para ver si el calor del portátil lo frena.

**Non-Goals:**
- cambiar `LiveSession`, la interfaz o el detector;
- Whisper;
- GPU.

## Decisions

### 1. onnx-asr, no onnxruntime directo

Parakeet TDT necesita:
- el preprocesado a mel con los parámetros de NeMo;
- el codificador;
- la decodificación TDT paso a paso, con el decodificador y el *joint*.

onnx-asr lo hace en Python con numpy, es MIT y está tipado (`py.typed`). Silero se hizo a mano porque onnx-asr no tiene
detector en streaming; aquí no hay ese problema. Alternativa descartada: reescribir la decodificación (ADR 0011).

### 2. Carga solo desde la carpeta verificada (ADR 0011)

`bootstrap.parakeet_folder()` hace lo mismo que `silero_folder()`:
- `ready_dir` y `verify` del catálogo;
- si la carpeta falta o no cumple, `missing_model` con `MODEL_MISSING` y la orden `just modelos descargar parakeet-v3`.

El adaptador recibe esa carpeta y llama a:

```python
onnx_asr.load_model(
    "nemo-parakeet-tdt-0.6b-v3",
    folder,
    quantization="int8",
    sess_options=options,
    providers=["CPUExecutionProvider"],
)
```

- Con una carpeta que existe, onnx-asr no intenta descargar.
- Sin `huggingface_hub` instalado, aunque lo intentara, fallaría con `ImportError` antes de abrir una conexión.
- El adaptador comprueba antes que la carpeta existe y convierte cualquier excepción de la carga en
  `EngineUnavailableError` con `MODEL_MISSING`, como Silero.

### 3. Un modelo por proceso

Cargar Parakeet tarda unos segundos y ocupa unos 700 MB. `bootstrap` guarda el modelo con `functools.cache` y un
cerrojo, igual que `_silero_model`. Así, empezar una segunda reunión no lo vuelve a cargar.

Hay un solo hilo de trabajo por sesión, y por tanto una sola llamada a la vez. Aun así, el adaptador protege `recognize`
con un cerrojo: así no depende de cómo use el puerto cada sesión.

### 4. Hilos de onnxruntime: los que dé la medición

El Core 5 120U tiene 2 núcleos de rendimiento y 8 de eficiencia, y con Whisper más hilos empeoraban. El valor de
`intra_op_num_threads` se elige midiendo con el banco 1, 2 y 4 hilos y el valor por defecto de onnxruntime. Se fija el
que da menor latencia p95, y la medición queda en este documento y en `umbrales.toml`.

`inter_op_num_threads` es 1, porque el grafo es secuencial. El nivel de log es 3, como Silero.

### 5. Qué devuelve

- `transcribe` llama a `recognize(segment.samples, sample_rate=16000)` y devuelve el texto tal cual.
- Parakeet ya da puntuación y mayúsculas.
- `LiveSession` quita los espacios de los extremos y descarta el texto vacío.
- El adaptador no escribe el texto en ningún log; una excepción sube con su tipo, y `LiveSession` solo registra el tipo.

`info()` devuelve:
- nombre «Parakeet v3»;
- licencia «CC-BY-4.0 (NVIDIA)»;
- los 25 idiomas europeos del modelo, con el código ISO 639-1.

### 6. Disponibilidad y motor por defecto

- `RECOGNIZERS` pone `parakeet-v3` antes de `fake`, y `AVAILABILITY` comprueba la carpeta sin cargar el modelo.
- `SessionSetup.defaults()` ya toma el primer motor disponible, así que con el modelo descargado el
  predeterminado es Parakeet.
- `EngineChoice.asr` (de `build_live_session`, que usan el banco y las pruebas) sigue con `fake` por defecto, para
  que las pruebas no dependan de lo descargado.

### 7. Medición sostenida en el banco

- `just banco --vad silero --asr parakeet-v3 --minutos 60` repite el banco entero, cargando los motores una sola vez,
  hasta pasar los minutos pedidos.
- Por cada vuelta muestra la hora, el factor de tiempo real y la latencia p95; al final, la primera y la última vuelta.
- No guarda audio ni texto: solo números en la consola.
- Sin `--minutos`, el banco da una vuelta, como hoy.

### 8. Umbrales

La primera `[[combinacion]]` se fija con la medición en la mano, como pide AGENTS.md:
- WER de voz limpia y de voz difícil;
- palabras inventadas, que deben ser 0, porque Silero no manda silencio;
- latencia p95.

Las grabaciones del banco son voz sintética de Windows (Sabina y Raúl), así que el WER real puede ser distinto: el
banco detecta empeoramientos, no promete calidad.

## Risks / Trade-offs

- **onnx-asr cambia su descarga en una versión nueva:** queda por debajo de 0.13, y las barreras de ADR 0011 rompen
  `just check` si llega `huggingface_hub`.
- **La detección espera mientras se transcribe** (mismo hilo): un trozo de 15 s tarda unos 4 s, y mientras tanto los
  trozos de la otra fuente esperan en la cola. Se mide en la prueba a mano y en la hora seguida. Si molesta, otro cambio
  separa los hilos en `LiveSession`.
- **Memoria:** unos 700 MB más mientras la aplicación está abierta. Se acepta: es el motor elegido y se carga una sola
  vez.
- **Primera reunión lenta en arrancar:** la carga tarda unos segundos al pulsar Empezar. El panel ya muestra el
  estado; si la espera molesta, se puede precargar en otro cambio.
- **WER medido con voz sintética:** sirve para comparar, no como calidad absoluta.

## Migration Plan

Nada que migrar:
- quien tenga guardado `asr = "fake"` lo sigue usando hasta que elija Parakeet en Configuración;
- sin configuración guardada y con el modelo descargado, el predeterminado es Parakeet.

## Open Questions

- ¿Cuántos hilos de onnxruntime? Lo decide la medición (decisión 4).
- ¿Aguanta una hora sin que la latencia p95 pase de 2 s? Lo dice la medición sostenida; si no aguanta, se anota en el
  PR y en `docs/plan.md`.
