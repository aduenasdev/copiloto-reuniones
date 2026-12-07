## ADDED Requirements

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
