## MODIFIED Requirements

### Requirement: Modelo de Parakeet solo de su carpeta verificada
`bootstrap` SHALL dar al adaptador la carpeta de Parakeet solo si está completa y cumple el SHA-256 del catálogo
(ADR 0006). Si falta o no cumple, crear el motor SHALL lanzar `EngineUnavailableError` con `MODEL_MISSING` y la orden
`just modelos descargar parakeet-v3`. El modelo SHALL cargarse una vez por proceso. Los SHA-256 SHALL comprobarse
antes de cargarlo; con el modelo ya cargado en el proceso, una reunión nueva SHALL reutilizarlo sin volver a
calcularlos.

#### Scenario: Sin modelo
- **WHEN** se pide el motor `parakeet-v3` y la carpeta de modelos está vacía
- **THEN** se lanza `EngineUnavailableError` con `MODEL_MISSING` y la orden, y no se abre ninguna conexión

#### Scenario: Fichero dañado
- **WHEN** `encoder-model.int8.onnx` no cumple su SHA-256
- **THEN** el motor no se crea y el aviso es el mismo que sin modelo

#### Scenario: Segunda reunión
- **WHEN** se crea el motor dos veces en el mismo proceso
- **THEN** el modelo se carga una sola vez y los SHA-256 se calculan una sola vez
