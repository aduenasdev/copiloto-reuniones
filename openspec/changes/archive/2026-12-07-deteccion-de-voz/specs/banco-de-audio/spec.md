## ADDED Requirements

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
