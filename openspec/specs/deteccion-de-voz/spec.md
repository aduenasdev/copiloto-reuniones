# deteccion-de-voz Specification

## Purpose

Detector de voz real, Silero VAD en streaming con onnxruntime, detrás del puerto `VoiceActivityDetector`: decide
dónde empieza y acaba cada frase de cada fuente, carga el modelo solo de su carpeta verificada y deja apagada la
telemetría de onnxruntime (ADR 0010).

## Requirements

### Requirement: Detector Silero en streaming
El adaptador `silero` SHALL cumplir el puerto `VoiceActivityDetector` trozo a trozo: `feed` SHALL devolver solo los
trozos de voz ya cerrados por una pausa, y `flush` SHALL devolver la voz pendiente y volver a empezar con el estado del
modelo a cero. Cada trozo SHALL llevar el hablante de la fuente y su inicio en el reloj de la sesión, y SHALL estar
dentro del audio recibido. SHALL aceptar trozos de cualquier tamaño, aunque no sean múltiplo de la ventana del modelo.

#### Scenario: Silencio
- **WHEN** el detector recibe `silencio.wav` entero y después `flush`
- **THEN** no devuelve ningún trozo

#### Scenario: Trozos de 100 ms
- **WHEN** el detector recibe `limpio-sabina.wav` en trozos de 100 ms (1600 muestras, que no son múltiplo de 512)
- **THEN** devuelve al menos un trozo, y cada uno empieza y acaba dentro de la grabación

#### Scenario: Parar a mitad de frase
- **WHEN** el detector recibe la primera mitad de `limpio-raul.wav` y después `flush`
- **THEN** `flush` devuelve la voz pendiente y un `feed` posterior empieza sin arrastrar estado

### Requirement: Cuándo corta
El detector SHALL marcar voz cuando la probabilidad del modelo llega a 0,5 y SHALL dejar de marcarla cuando baja de
0,35. Un trozo SHALL cerrarse tras 0,7 s seguidos sin voz. SHALL llevar 0,1 s de margen antes y después de la voz,
sin salirse del audio recibido. La voz de menos de 0,25 s SHALL descartarse. Ningún trozo SHALL pasar de 15 s: al
llegar a ese límite, SHALL cortarse por la ventana de menor probabilidad de los últimos 3 s, y lo que sigue SHALL
empezar otro trozo.

#### Scenario: Pausa entre dos turnos
- **WHEN** el detector recibe `pausas.wav`, que tiene 1,5 s de silencio entre dos turnos
- **THEN** devuelve al menos dos trozos, y el primero se entrega antes de que acabe el audio, no en `flush`

#### Scenario: Pausa corta dentro de una frase
- **WHEN** las probabilidades dan voz, 0,4 s por debajo de 0,35 y otra vez voz (prueba con probabilidades inventadas)
- **THEN** sale un solo trozo

#### Scenario: Discurso largo
- **WHEN** el detector recibe `largo.wav` (21,4 s casi seguidos)
- **THEN** ningún trozo dura más de 15 s más los márgenes, y entre todos cubren la voz de la grabación

#### Scenario: Ruido de fondo
- **WHEN** el detector recibe `ruido.wav`
- **THEN** la voz que devuelve suma como mucho lo que fija `umbrales.toml` para `silero`

#### Scenario: Ruido corto
- **WHEN** las probabilidades dan voz durante 0,2 s y luego silencio (prueba con probabilidades inventadas)
- **THEN** no sale ningún trozo

### Requirement: Huecos en el reloj de la fuente
La salida de audio solo entrega trozos mientras suena algo, así que entre dos trozos puede faltar tiempo. Si un trozo
empieza más de 0,1 s después de donde acabó el anterior, el detector SHALL tratar el hueco como silencio: SHALL cerrar
la voz pendiente si el hueco llega a la pausa de 0,7 s, y SHALL fechar lo que sigue con la hora del trozo nuevo, no
contando muestras.

#### Scenario: Hueco largo
- **WHEN** llega voz de 0 a 2 s y el siguiente trozo, también con voz, empieza a los 5 s
- **THEN** sale un trozo que acaba cerca de los 2 s, y el siguiente empieza cerca de los 5 s

#### Scenario: Hueco corto
- **WHEN** llega voz de 0 a 2 s y el siguiente trozo con voz empieza a los 2,3 s
- **THEN** sale un solo trozo

### Requirement: Modelo cargado solo de su carpeta verificada
`bootstrap` SHALL dar al adaptador la carpeta de Silero solo si está completa y sus ficheros cumplen el SHA-256 del
catálogo (ADR 0006). El adaptador SHALL NOT descargar nada ni importar librerías de red. Si la carpeta falta o no
cumple, crear el detector SHALL lanzar `EngineUnavailableError` con el aviso `MODEL_MISSING` y la orden
`just modelos descargar silero`. El modelo SHALL cargarse una vez por proceso y SHALL compartirse entre las fuentes;
cada detector SHALL tener su propio estado.

#### Scenario: Modelo sin descargar
- **WHEN** se pide el detector `silero` y la carpeta de modelos está vacía
- **THEN** se lanza `EngineUnavailableError` con `MODEL_MISSING` y la orden, y no se abre ninguna conexión

#### Scenario: Fichero cambiado
- **WHEN** `silero_vad.onnx` de la carpeta no cumple su SHA-256
- **THEN** el detector no se crea y el aviso es el mismo que sin modelo

#### Scenario: Dos fuentes
- **WHEN** la sesión crea un detector para Yo y otro para Otros
- **THEN** el modelo se carga una vez, y la voz de una fuente no cambia los trozos de la otra

### Requirement: Disponible en la configuración
`silero` SHALL estar en el registro `DETECTORS` con la etiqueta «Silero VAD». Con el modelo descargado SHALL salir como
disponible y SHALL ser el detector por defecto; sin él, SHALL salir como no disponible con el motivo y cómo
arreglarlo: la orden desde el código y volver a descomprimir el `.zip` en la aplicación empaquetada.

#### Scenario: Primera vez con el modelo
- **WHEN** no hay configuración guardada y el modelo de Silero está descargado y verificado
- **THEN** el detector por defecto es `silero`

#### Scenario: Sin modelo
- **WHEN** se abre Configuración sin el modelo descargado
- **THEN** «Silero VAD» sale como no disponible, con la orden `just modelos descargar silero`, y no deja guardarlo

### Requirement: onnxruntime solo en los adaptadores
onnxruntime SHALL importarse solo desde `meeting_copilot.adapters`. `core`, `app` y `ui` SHALL NOT importarlo.

#### Scenario: Importación fuera de sitio
- **WHEN** un módulo de `app` importa onnxruntime
- **THEN** `just check` falla y nombra el módulo

### Requirement: Telemetría de onnxruntime apagada
La aplicación SHALL fijar `ORT_DISABLE_TELEMETRY=1` antes de importar onnxruntime y SHALL llamar a
`onnxruntime.disable_telemetry_events()` al cargar un modelo. `just check` SHALL fallar si los binarios de onnxruntime
instalados enlazan un cliente de red o traen la telemetría 1DS (ADR 0010).

#### Scenario: Versión con envío propio
- **WHEN** una subida de onnxruntime trae un binario que enlaza `winhttp.dll`
- **THEN** `just check` falla y nombra el fichero y lo que encontró

#### Scenario: Carga del modelo
- **WHEN** el adaptador carga `silero_vad.onnx`
- **THEN** `ORT_DISABLE_TELEMETRY` vale `1` y los eventos de telemetría están desactivados
