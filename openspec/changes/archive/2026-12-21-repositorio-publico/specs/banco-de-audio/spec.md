## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: Voces comprobadas y fuera del proyecto
El generador SHALL comprobar el SHA-256 del modelo y de la configuración de cada voz antes de usarla. Piper SHALL
ejecutarse como programa aparte, fuera de las dependencias del proyecto.

#### Scenario: Voz cambiada
- **WHEN** el modelo o la configuración de una voz no coincide con su SHA-256
- **THEN** el generador falla antes de escribir nada y dice qué fichero no coincide

#### Scenario: Piper fuera de las dependencias
- **WHEN** se revisa `uv.lock`
- **THEN** no aparece `piper-tts`

