## MODIFIED Requirements

### Requirement: Adaptadores independientes
Cada subpaquete de `meeting_copilot.adapters` (`audio`, `vad`, `asr`, `models`, `settings` y `storage`) SHALL
importar, de la aplicación, solo `meeting_copilot.core`. SHALL NOT importar otro subpaquete de `adapters`, ni `app`,
ni `ui`.

#### Scenario: Un adaptador importa otro
- **WHEN** un módulo de `adapters.asr` importa `meeting_copilot.adapters.vad`
- **THEN** el contrato de independencia de import-linter falla

#### Scenario: Un adaptador importa un caso de uso
- **WHEN** un módulo de `adapters` importa `meeting_copilot.app`
- **THEN** import-linter falla

## REMOVED Requirements

### Requirement: Contrato común de cada puerto
**Reason**: Su batería incluía el generador de texto de la fase 2, que queda fuera del alcance y sale del código.
**Migration**: La sustituye «Contrato común de los motores», con la misma regla y sin el generador de texto.

## ADDED Requirements

### Requirement: Contrato común de los motores
Cada adaptador de un puerto de motor (detector y motor de voz) SHALL pasar la batería de pruebas de contrato de ese
puerto en `tests/contracts/`. Un adaptador nuevo SHALL añadirse a la lista de esa batería en el mismo cambio que lo
crea.

#### Scenario: Motor de voz
- **WHEN** la batería de `SpeechRecognizer` se ejecuta contra un adaptador con un trozo de voz sintético de 1 s,
  generado en la prueba
- **THEN** devuelve un texto (`str`) e `info()` da un nombre y una licencia no vacíos
