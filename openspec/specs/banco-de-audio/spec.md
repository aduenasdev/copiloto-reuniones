# banco-de-audio Specification

## Purpose

Grabaciones de referencia con voz sintética, métricas (WER, palabras inventadas, latencia y tiempo real) y
umbrales por combinación de motores, para que «funciona» se mida igual para todos los motores y `just check`
falle si uno empeora.

## Requirements

### Requirement: Grabaciones con referencia
El banco SHALL guardar en `tests/audio/` grabaciones WAV de 16 kHz, mono y 16 bits, todas listadas en
`tests/audio/banco.toml` con su identificador, su tipo (`limpio`, `dificil` o `sin-voz`), sus voces, su texto de
referencia y el hash SHA-256 del fichero. Las de tipo `sin-voz` SHALL tener la referencia vacía y las demás, no.

#### Scenario: Banco íntegro
- **WHEN** se ejecuta `just check` con el banco tal como está en el repositorio
- **THEN** cada fichero del manifiesto existe, tiene el formato pedido y su hash coincide, y no hay ningún WAV en
  `tests/audio/` fuera del manifiesto

#### Scenario: Grabación cambiada
- **WHEN** un WAV del banco cambia sin regenerar el manifiesto (por ejemplo, `limpio-davefx.wav`)
- **THEN** `just check` falla y nombra la grabación cuyo hash no coincide

### Requirement: Casos que cubre el banco
El banco SHALL incluir, como mínimo:
- voz limpia de dos voces distintas;
- dos turnos separados por una pausa de más de 1 s;
- un discurso continuo de más de 15 s;
- silencio;
- solo ruido;
- voz con ruido;
- dos voces que se pisan;
- voz baja.

#### Scenario: Falta un caso
- **WHEN** se quita del manifiesto la grabación `largo`, o se acorta a menos de 15 s
- **THEN** `just check` falla y dice qué caso falta

### Requirement: Banco reproducible
El banco SHALL poder regenerarse con una sola orden (`just banco-generar`) a partir de voces de Piper con licencia
libre (`es_ES-davefx-medium` y `es_MX-ald-medium`) y de una mezcla con semilla fija, y la orden SHALL reescribir el
manifiesto con los hashes nuevos. Las grabaciones SHALL ser solo voz sintética con textos inventados: el banco SHALL
NOT contener audio de reuniones ni de personas reales.

#### Scenario: Regenerar
- **WHEN** se ejecuta `just banco-generar` dos veces seguidas
- **THEN** se reescriben los WAV y `banco.toml` con los mismos hashes las dos veces, y `just check` sigue en verde

#### Scenario: Falta una voz
- **WHEN** se ejecuta el generador sin el modelo de la voz `ald` descargado
- **THEN** falla antes de escribir nada y dice qué voz falta

### Requirement: Métricas
Para cada combinación de motores, el banco SHALL calcular:
- el error por palabra (WER, con jiwer) sobre el texto normalizado (minúsculas, sin puntuación y con los espacios
  unificados), juntando todas las grabaciones de cada tipo (`limpio` y `dificil`);
- las palabras inventadas: palabras transcritas en las grabaciones `sin-voz`;
- la latencia de cada trozo transcrito, en p50 y p95;
- el factor de tiempo real: tiempo de transcripción dividido por la duración del audio.

#### Scenario: Puntuación y mayúsculas no cuentan
- **WHEN** la referencia es «Buenos días a todos.» y el motor devuelve «buenos días, a todos»
- **THEN** el WER de esa grabación es 0

#### Scenario: Silencio con texto inventado
- **WHEN** el motor devuelve «Gracias.» en `silencio.wav`
- **THEN** las palabras inventadas suben en 1 y el WER de voz limpia no cambia

### Requirement: Errores de los motores
El banco SHALL contar los errores del detector o del motor que avisa la sesión. Cualquier error SHALL hacer fallar
`just banco` y la comprobación de umbrales.

#### Scenario: Motor que falla
- **WHEN** el motor lanza una excepción con cada trozo (grabaciones sintéticas generadas en la prueba)
- **THEN** los errores se cuentan, `just banco` termina con un código distinto de 0 y la comprobación de umbrales
  falla, aunque no haya ninguna palabra inventada

### Requirement: Ejecución por motores
`just banco` SHALL pasar cada grabación por la sesión en vivo con el adaptador de WAV y con el detector y el motor de
voz elegidos por nombre en `bootstrap`, y SHALL mostrar las métricas de cada grabación y las totales. El motor de voz
SHALL cargarse una sola vez por ejecución.

#### Scenario: Motores falsos
- **WHEN** se ejecuta `just banco --vad fake --asr fake`
- **THEN** sale una tabla con todas las grabaciones del manifiesto y las métricas totales, y la orden termina con
  código 0

#### Scenario: Motor desconocido
- **WHEN** se ejecuta `just banco --asr no-existe`
- **THEN** la orden falla con el error de `bootstrap`, que da los nombres disponibles

### Requirement: Umbrales en la comprobación
`tests/audio/umbrales.toml` SHALL fijar, por combinación de detector y motor de voz, el WER máximo de voz limpia y de
voz difícil, el máximo de palabras inventadas y la latencia p95 máxima. `just check` SHALL ejecutar el banco para cada
combinación con umbrales y SHALL fallar si se pasa alguno. Si un motor registrado no puede cargarse
(`EngineUnavailableError`), su combinación SHALL saltarse con el motivo. Un nombre que no está en el registro SHALL
hacer fallar la comprobación.

#### Scenario: Umbral superado
- **WHEN** una combinación da un WER de voz limpia de 0,22 con un máximo de 0,15
- **THEN** `just check` falla con un mensaje que nombra la combinación, la métrica, el valor y el umbral

#### Scenario: Modelo sin descargar
- **WHEN** la fábrica del motor de una combinación con umbrales lanza `EngineUnavailableError`
- **THEN** esa combinación se salta con el motivo y las demás se comprueban

#### Scenario: Nombre mal escrito
- **WHEN** `umbrales.toml` nombra un motor que no está en el registro de `bootstrap`
- **THEN** `just check` falla

#### Scenario: Fichero de umbrales mal escrito
- **WHEN** `umbrales.toml` usa una tabla con otro nombre (por ejemplo, `[[combinaciones]]`) o le falta un campo
- **THEN** `just check` falla en lugar de quedarse sin umbrales que comprobar

#### Scenario: Métrica sin medir
- **WHEN** una combinación no transcribe ningún trozo o el banco no tiene grabaciones de un tipo
- **THEN** la comprobación falla y dice qué métrica quedó sin medir

### Requirement: Fuente de audio desde un WAV
El adaptador `adapters/audio/wav_file.py` SHALL cumplir el puerto `AudioSource` leyendo un WAV de 16 kHz, mono y 16
bits, entregado en trozos de 100 ms con la hora del reloj de la sesión. Con otro formato SHALL fallar al crearse,
diciendo qué formato tiene y cuál espera.

#### Scenario: WAV del banco
- **WHEN** se crea la fuente con `limpio-davefx.wav` y se arranca
- **THEN** entrega trozos float32 en una dimensión, de 100 ms salvo el último, con horas seguidas desde la del reloj, y
  la suma de sus muestras es la del fichero

#### Scenario: Formato equivocado
- **WHEN** se crea la fuente con un WAV de 48 kHz estéreo
- **THEN** falla con un error que dice «48000 Hz, 2 canales» y que espera 16000 Hz y mono

### Requirement: Métricas del detector
El banco SHALL medir también el detector por sí solo: trozos de cada grabación y el más largo, segundos de voz en las
grabaciones `sin-voz`, retraso del corte en p50 y p95 (tiempo de audio entre el final de un trozo y el final del audio
con el que se entrega) y coste de cálculo (tiempo en `feed` y `flush` entre la duración del audio). `just banco` SHALL
mostrarlas con cualquier motor de voz, también con `--asr fake`.

#### Scenario: Silero con el motor falso
- **WHEN** se ejecuta `just banco --vad silero --asr fake` con el modelo descargado
- **THEN** sale, para cada grabación, cuántos trozos hubo y el más largo, y en total la voz en grabaciones sin voz, el
  retraso p50 y p95 y el coste de cálculo

#### Scenario: Retraso de una pausa
- **WHEN** un detector de prueba entrega un trozo que acaba en 2,0 s al recibir el trozo de audio que acaba en 2,8 s
- **THEN** el retraso de ese corte es 0,8 s

### Requirement: Umbrales del detector
`tests/audio/umbrales.toml` SHALL admitir una tabla `[[detector]]` por detector, con `vad`, `trozo_max_s` (trozo más
largo), `voz_sin_voz_max_s` (voz en grabaciones sin voz), `retraso_p95_max_s` y `coste_max`. Una clave desconocida o
un campo que falta SHALL hacer fallar la comprobación. El cambio SHALL dejar la entrada de `silero`, fijada con margen
sobre lo medido y con la medición en el PR.

#### Scenario: Tabla mal escrita
- **WHEN** una entrada `[[detector]]` lleva una clave que no existe (por ejemplo, `retraso_max_s`)
- **THEN** `just check` falla en lugar de ignorarla

### Requirement: Comprobación del detector
Para cada entrada `[[detector]]`, `just check` SHALL pasar el banco con ese detector y el motor de voz falso, y SHALL
fallar si se pasa algún umbral, si `pausas.wav` da menos de dos trozos o si una grabación con voz no da ninguno. Un
detector que no puede cargarse (`EngineUnavailableError`) SHALL saltarse con el motivo; un nombre que no está en el
registro SHALL hacer fallar la comprobación.

#### Scenario: Retraso por encima del umbral
- **WHEN** un detector da un retraso p95 de 1,4 s con un máximo de 1,0 s
- **THEN** `just check` falla con un mensaje que nombra el detector, la métrica, el valor y el umbral

#### Scenario: Pausa que no corta
- **WHEN** un detector con umbrales entrega `pausas.wav` en un solo trozo
- **THEN** la comprobación falla y dice que `pausas` dio un trozo y se esperaban al menos dos

#### Scenario: Voz que no se oye
- **WHEN** un detector con umbrales no entrega ningún trozo de `voz-baja.wav`
- **THEN** la comprobación falla y nombra la grabación

#### Scenario: Detector sin modelo
- **WHEN** la entrada `[[detector]]` de `silero` está en `umbrales.toml` y el modelo no está descargado
- **THEN** esa entrada se salta con el motivo y la orden que lo arregla

### Requirement: Medición sostenida
`just banco --minutos N` SHALL repetir el banco entero con los mismos motores, cargados una sola vez, hasta que pasen
N minutos. Por cada vuelta SHALL mostrar la hora, el factor de tiempo real y la latencia p95, y al final la primera y
la última vuelta. SHALL NOT guardar audio ni texto. Sin `--minutos`, SHALL dar una sola vuelta.

#### Scenario: Unos minutos con motores falsos
- **WHEN** se ejecuta el banco con `--minutos` y un reloj inventado que avanza 1 minuto por vuelta, con 3 minutos
- **THEN** da 3 vueltas, muestra una línea por vuelta y el resumen de la primera y la última

#### Scenario: Sin minutos
- **WHEN** se ejecuta `just banco --vad fake --asr fake`
- **THEN** da una sola vuelta, como antes

### Requirement: Primera combinación con umbrales
`tests/audio/umbrales.toml` SHALL tener una entrada `[[combinacion]]` para `silero` con `parakeet-v3`. Sus umbrales
SHALL fijarse con margen sobre lo medido, con la medición en un comentario. Las palabras inventadas SHALL tener un
máximo de 0.

#### Scenario: Con los modelos descargados
- **WHEN** se ejecuta `just check` con Silero y Parakeet descargados
- **THEN** la combinación se comprueba y pasa

#### Scenario: Sin modelos
- **WHEN** se ejecuta `just check` sin Parakeet descargado
- **THEN** la combinación se salta con el motivo y el resto de la comprobación sigue

### Requirement: Voces comprobadas y fuera del proyecto
El generador SHALL comprobar el SHA-256 del modelo y de la configuración de cada voz antes de usarla. Piper SHALL
ejecutarse como programa aparte, fuera de las dependencias del proyecto.

#### Scenario: Voz cambiada
- **WHEN** el modelo o la configuración de una voz no coincide con su SHA-256
- **THEN** el generador falla antes de escribir nada y dice qué fichero no coincide

#### Scenario: Piper fuera de las dependencias
- **WHEN** se revisa `uv.lock`
- **THEN** no aparece `piper-tts`
