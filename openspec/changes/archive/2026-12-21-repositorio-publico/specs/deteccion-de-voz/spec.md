## MODIFIED Requirements

### Requirement: Detector Silero en streaming
El adaptador `silero` SHALL cumplir el puerto `VoiceActivityDetector` trozo a trozo: `feed` SHALL devolver solo los
trozos de voz ya cerrados por una pausa, y `flush` SHALL devolver la voz pendiente y volver a empezar con el estado del
modelo a cero. Cada trozo SHALL llevar el hablante de la fuente y su inicio en el reloj de la sesión, y SHALL estar
dentro del audio recibido. SHALL aceptar trozos de cualquier tamaño, aunque no sean múltiplo de la ventana del modelo.

#### Scenario: Silencio
- **WHEN** el detector recibe `silencio.wav` entero y después `flush`
- **THEN** no devuelve ningún trozo

#### Scenario: Trozos de 100 ms
- **WHEN** el detector recibe `limpio-davefx.wav` en trozos de 100 ms (1600 muestras, que no son múltiplo de 512)
- **THEN** devuelve al menos un trozo, y cada uno empieza y acaba dentro de la grabación

#### Scenario: Parar a mitad de frase
- **WHEN** el detector recibe la primera mitad de `limpio-ald.wav` y después `flush`
- **THEN** `flush` devuelve la voz pendiente y un `feed` posterior empieza sin arrastrar estado
