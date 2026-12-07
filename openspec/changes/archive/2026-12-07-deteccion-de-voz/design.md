# Design: deteccion-de-voz

## Context

- **El puerto** `VoiceActivityDetector` es en streaming: `feed(frame)` devuelve los trozos de voz ya cerrados y
  `flush()` la voz pendiente. La sesión crea un detector por fuente, porque tiene estado, y los usa todos desde su
  hilo de trabajo.
- **Los trozos de audio** llegan a 16 kHz mono, de unos 100 ms. Su hora es la del reloj de la sesión, no una cuenta de
  muestras. La salida (*loopback*) solo entrega audio mientras suena algo, así que entre dos trozos puede faltar
  tiempo (`wasapi.py`, `_callback`).
- **El modelo** ya está en el catálogo: `istupakov/silero-vad-onnx`, revisión fijada, `silero_vad.onnx` de 2,3 MB,
  MIT. Se descarga con `just modelos descargar silero` (ADR 0006).
- **onnx-asr 0.12** (leído en su código el 7-dic-2026) tiene un `SileroVad`, pero trabaja con la grabación entera:
  `segment_batch` recibe todo el audio y devuelve los cortes. No sirve para cortar en vivo. Sí deja claro cómo se usa
  el modelo:
  - entrada `input`: 64 muestras de contexto más 512 nuevas (32 ms a 16 kHz);
  - entrada `state` de forma (2, 1, 128) y `sr` con 16 000;
  - salidas `output`, la probabilidad de voz, y `stateN`.
- **Presupuesto de la fase 1:** texto como mucho 2 s después de cada pausa. Parakeet tarda unos 0,3 s por segundo de
  audio en este portátil, así que el detector debe entregar en menos de 1 s.

## Goals / Non-Goals

**Goals:**
- un detector real que corte en las pausas, en vivo, con el reloj de la sesión;
- la lógica de corte, probada sin el modelo;
- cargar solo el modelo verificado, sin ninguna librería con red;
- medir el detector por sí solo en el banco y fijar sus umbrales.

**Non-Goals:**
- el motor de voz real, onnx-asr y `HF_HUB_OFFLINE` (cambio `transcripcion`);
- parámetros ajustables por el usuario;
- separar voces dentro de «Otros».

## Decisions

### 1. Silero con onnxruntime directamente, sin onnx-asr

`adapters/vad/silero.py` ejecuta `silero_vad.onnx` con onnxruntime, ventana a ventana.

Alternativas descartadas:
- **El `SileroVad` de onnx-asr:** solo trabaja con la grabación entera. Además, el detector no necesita nada más de
  onnx-asr.
- **El paquete `silero-vad` de PyPI:** depende de PyTorch, cientos de MB para un modelo de 2,3 MB.
- **webrtcvad:** se equivoca mucho más con ruido, y el banco tiene `voz-con-ruido` y `ruido`.

Consecuencia: este cambio solo añade onnxruntime (MIT, sin red). onnx-asr llega en `transcripcion`.

### 2. Dos piezas: el modelo y la lógica de corte

- **`SileroModel`** tiene la sesión de onnxruntime y una sola operación: probabilidad de una ventana, con el estado
  que le pasan. No guarda estado: lo lleva cada detector.
- **`Segmenter`** recibe probabilidades, una por ventana de 512 muestras, y decide los cortes. Es Python puro con
  numpy.
- **`SileroDetector`** junta las dos. Cumple el puerto: guarda el resto de muestras que no llegan a una ventana, el
  contexto de 64 muestras, el estado del modelo y la hora.

Así los escenarios de corte se prueban con probabilidades inventadas, en milisegundos y sin modelo. El modelo real se
prueba con el contrato del puerto y con el banco.

### 3. Parámetros del corte, fijos en el código

| Parámetro | Valor | Por qué |
|---|---|---|
| Umbral de entrada | 0,5 | El de Silero por defecto |
| Umbral de salida | 0,35 | Entrada menos 0,15, como Silero: evita cortar por una caída suelta |
| Pausa que cierra | 0,7 s | Plan de la fase 1. Las pausas dentro de una frase suelen ser más cortas |
| Voz mínima | 0,25 s | El de Silero por defecto. Menos suele ser un golpe o un clic |
| Margen | 0,1 s antes y después | No comerse el principio ni el final de las palabras |
| Trozo máximo | 15 s | Plan de la fase 1. Por encima, la espera hasta ver texto crece demasiado |

Son constantes con nombre en el adaptador. Si las llamadas reales piden otros valores, se cambian en otro cambio, con
la medición.

### 4. Corte de los trozos largos

Al llegar a 15 s sin pausa, el trozo se corta por la ventana de menor probabilidad de los últimos 3 s, que suele ser
un respiro entre frases. Lo que va detrás de ese punto empieza el trozo siguiente.

Alternativa descartada: cortar justo a los 15 s. Partiría palabras por la mitad, y el motor de voz las transcribiría
mal en los dos trozos.

### 5. Hora y huecos

- La hora de cada trozo de voz sale de la hora del trozo de audio donde empieza, más las muestras desde ese punto.
- Si un trozo de audio empieza más de 0,1 s después de donde acabó el anterior, el detector lo trata como silencio:
  - suma el hueco a la pausa en curso; si llega a 0,7 s, cierra la voz pendiente;
  - vuelve a tomar la hora del trozo nuevo;
  - pone a cero el contexto del modelo, porque el audio no es continuo.
- Si el hueco no llega a la pausa, la voz sigue en el mismo trozo. Para no inventar audio, el trozo junta las muestras
  recibidas y conserva la hora de su inicio.

### 6. Carga del modelo desde `bootstrap`

`adapters/vad` no puede importar `adapters/models`, porque cada familia es independiente (`.importlinter`). Por eso
lo une `bootstrap`:
1. `models_root()` y `ready_dir(SILERO, root)` dan la carpeta;
2. `verify(SILERO, root)` comprueba los SHA-256 (2,3 MB, unos milisegundos);
3. si algo falla, lanza `EngineUnavailableError` con `MODEL_MISSING` y la orden;
4. si todo cuadra, crea el `SileroModel` una vez por proceso, con una caché en `bootstrap`, y cada llamada a la
   fábrica devuelve un `SileroDetector` nuevo con ese modelo.

La comprobación de disponibilidad (`AVAILABILITY["silero"]`) usa el mismo paso 1-2, sin cargar el modelo.

onnxruntime se configura con:
- `CPUExecutionProvider`, explícito;
- 1 hilo en `intra_op` y en `inter_op`. El modelo es diminuto, y los núcleos son para el motor de voz. Se comprueba
  con la medición del coste de cálculo.

Al cargar, el adaptador comprueba que el modelo tiene las entradas y salidas esperadas (`input`, `state`, `sr`,
`output` y `stateN`). Si no, lanza `EngineUnavailableError`.

### 7. Medición en el banco

- `evaluar.py` envuelve el detector en un medidor que apunta:
  - cada trozo de voz que sale, con el final del trozo de audio que lo provocó;
  - el tiempo dentro de `feed` y `flush`.
- Con eso calcula trozos, el más largo, la voz en las grabaciones sin voz, el retraso p50 y p95 y el coste.
- La tabla `[[detector]]` de `umbrales.toml` se lee con la misma rigidez que `[[combinacion]]`: clave desconocida o
  campo que falta, error.
- La comprobación de cada detector usa el motor de voz falso, porque solo mide los cortes.

### 8. Barreras

- `tests/test_architecture.py`: onnxruntime solo se importa desde `meeting_copilot.adapters`.
- `tests/test_local_only.py` ya cubre la red de Python. onnxruntime no necesita ninguna excepción.
- Su telemetría va en el ADR 0010: se apaga desde la aplicación, y una prueba lee sus binarios y falla si traen un
  cliente de red.

## Risks / Trade-offs

- **onnxruntime pesa** unos 15 MB instalado. → Se acepta; es el mismo que necesitará Parakeet.
- **Versiones de onnxruntime:** onnx-asr 0.12 excluye 1.24.1, 1.25.* y 1.26.0. → Se fija la misma restricción desde
  ya, para que `transcripcion` no tenga que cambiarla.
- **Tipos:** onnxruntime trae tipos incompletos. → Si pyright estricto se queja, se escribe un stub mínimo en
  `typings/onnxruntime/`, como con PyAudioWPatch. No se desactiva ninguna regla.
- **`voz-baja.wav` (−20 dB)** puede quedarse por debajo de 0,5. → Si pasa, se dice en el PR con la medición y se
  decide. No se baja el umbral para que pase.
- **Banco sintético:** las voces de Windows no tienen las pausas ni el ruido de una llamada real. → Los umbrales son
  un suelo, no la prueba final. La prueba a mano con el panel y la llamada de 10 minutos del plan siguen siendo la
  referencia.
- **Retraso:** 0,7 s de pausa, más la ventana, más el trozo de 100 ms, dan unos 0,8 s. → Encaja en el presupuesto
  de 2 s si Parakeet cumple lo medido. Si no, se ajusta la pausa en `transcripcion`, con las dos mediciones delante.
