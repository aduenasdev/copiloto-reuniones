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
cerrojo, como `_silero_model`. Así, empezar una segunda reunión no lo vuelve a cargar. Tampoco vuelve a calcular
los SHA-256: son 650 MB y, con el modelo ya en memoria, solo congelarían el panel otra vez.

Hay un solo hilo de trabajo por sesión, y por tanto una sola llamada a la vez. Aun así, el adaptador protege `recognize`
con un cerrojo: así no depende de cómo use el puerto cada sesión.

La primera llamada a onnx-asr tarda varias veces más que las siguientes: 4,4 s frente a 1,3 s con 7,9 s de voz, medido
el 7-dic-2026. Por eso, al cargarse, el modelo transcribe 1 s de silencio, y la primera frase de la reunión no paga
ese coste.

### 4. Hilos de onnxruntime: 4, por medición

El Core 5 120U tiene 2 núcleos de rendimiento y 8 de eficiencia, y con Whisper más hilos empeoraban. El valor de
`intra_op_num_threads` se eligió midiendo con el banco (`silero` con `parakeet-v3`, dos vueltas cada uno, 7-dic-2026):

| Hilos | Tiempo real | Latencia p50 | Latencia p95 |
|---|---|---|---|
| 1 | 0,56–0,67 | 2,38–2,80 s | 5,80–7,08 s |
| 2 | 0,12–0,15 | 0,66–0,69 s | 1,23–1,91 s |
| 3 | 0,11 | 0,50–0,53 s | 1,07–1,12 s |
| **4** | **0,10** | **0,44–0,47 s** | **0,94–0,98 s** |
| 6 | 0,11 | 0,54–0,55 s | 1,01 s |
| por defecto (0) | 0,17 | 1,00 s | 1,26–1,30 s |

Se fija 4 (`THREADS` en el adaptador). Silero sigue con 1 hilo: gasta un 1 % del tiempo del audio.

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
- **El panel se congela al empezar la primera reunión:** `SessionSetup.build` crea el motor en el hilo de la interfaz,
  y cargar Parakeet con su calentamiento tarda unos 3 a 4 s. Las reuniones siguientes reutilizan el modelo. Cargarlo en
  segundo plano toca `app` o `ui`, que un motor nuevo no cambia: se comprueba en la prueba a mano y, si molesta, va en
  otro cambio.
- **WER medido con voz sintética:** sirve para comparar, no como calidad absoluta.

## Migration Plan

Nada que migrar:
- quien tenga guardado `asr = "fake"` lo sigue usando hasta que elija Parakeet en Configuración;
- sin configuración guardada y con el modelo descargado, el predeterminado es Parakeet.

## Open Questions

- ¿Cuántos hilos de onnxruntime? 4 (decisión 4).
- ¿Aguanta una hora sin que la latencia p95 pase de 2 s? Medición parcial del 7-dic-2026: 52 vueltas en 10 min 49 s,
  sin errores; p95 de 1,66 s en la primera vuelta, entre 0,9 y 1,2 s después, 2,03 s en la peor y 0,94 s en la
  última. La de una hora queda pendiente (decisión de Alejandro).
