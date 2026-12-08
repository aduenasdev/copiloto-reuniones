## MODIFIED Requirements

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
