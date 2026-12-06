# arquitectura Specification

## Purpose

Reglas de dependencia de la arquitectura hexagonal (ADR 0005): qué puede importar cada parte de la
aplicación, cómo se eligen los adaptadores y qué contrato común cumplen, para poder cambiar de motor de voz,
detector o modelo de texto sin tocar los casos de uso ni la interfaz.

## Requirements

### Requirement: Núcleo sin infraestructura
El paquete `meeting_copilot.core` SHALL contener solo el dominio y los puertos. SHALL NOT importar ningún otro paquete
de la aplicación ni ninguna librería externa salvo numpy. Los puertos SHALL definirse como `typing.Protocol`.

#### Scenario: El núcleo importa una librería de infraestructura
- **WHEN** un módulo de `core` importa, por ejemplo, `onnx_asr`, `pyaudiowpatch` o `meeting_copilot.adapters`
- **THEN** `just check` falla y nombra el módulo y la importación

### Requirement: Casos de uso contra puertos
El paquete `meeting_copilot.app` SHALL importar solo `meeting_copilot.core` dentro de la aplicación. Los casos de uso
SHALL recibir los adaptadores ya construidos, a través de los puertos.

#### Scenario: Un caso de uso importa un adaptador
- **WHEN** un módulo de `app` importa `meeting_copilot.adapters` o `meeting_copilot.ui`
- **THEN** el contrato de capas de import-linter falla

### Requirement: Adaptadores independientes
Cada subpaquete de `meeting_copilot.adapters` (`audio`, `vad`, `asr`, `llm` y `storage`) SHALL importar, de la
aplicación, solo `meeting_copilot.core`. SHALL NOT importar otro subpaquete de `adapters`, ni `app`, ni `ui`.

#### Scenario: Un adaptador importa otro
- **WHEN** un módulo de `adapters.asr` importa `meeting_copilot.adapters.vad`
- **THEN** el contrato de independencia de import-linter falla

#### Scenario: Un adaptador importa un caso de uso
- **WHEN** un módulo de `adapters` importa `meeting_copilot.app`
- **THEN** import-linter falla

### Requirement: Interfaz sin adaptadores
El paquete `meeting_copilot.ui` SHALL NOT importar `meeting_copilot.adapters`. Ningún módulo fuera de `ui` SHALL
importar PySide6.

#### Scenario: PySide6 fuera de la interfaz
- **WHEN** un módulo de `app`, `core`, `adapters` o `bootstrap` importa PySide6
- **THEN** `just check` falla y nombra el módulo

### Requirement: Raíz de composición
`meeting_copilot.bootstrap` SHALL ser el único módulo que importa `adapters` y `app` a la vez. SHALL elegir cada
adaptador por un nombre (por ejemplo, `asr="parakeet-v3"`) a partir de un registro, de modo que cambiar de motor de voz
o de modelo de texto sea cambiar un nombre, no el código de `app` ni de `ui`.

#### Scenario: Motor conocido
- **WHEN** se construye la sesión con `asr="fake"`
- **THEN** la sesión transcribe con el adaptador falso de voz

#### Scenario: Motor desconocido
- **WHEN** se construye la sesión con un nombre que no está en el registro
- **THEN** se lanza un error que nombra el valor pedido y los nombres disponibles

### Requirement: Contrato común de cada puerto
Cada adaptador de un puerto SHALL pasar la batería de pruebas de contrato de ese puerto en `tests/contracts/`. Un
adaptador nuevo SHALL añadirse a la lista de esa batería en el mismo cambio que lo crea.

#### Scenario: Motor de voz
- **WHEN** la batería de `SpeechRecognizer` se ejecuta contra un adaptador con un trozo de voz sintético de 1 s,
  generado en la prueba (el banco de `tests/audio/` llega con el cambio `banco-de-audio`)
- **THEN** devuelve un texto (`str`) e `info()` da un nombre y una licencia no vacíos

#### Scenario: Generador de texto
- **WHEN** la batería de `TextGenerator` pide una respuesta y deja de leer después del primer trozo
- **THEN** recibe al menos un trozo de texto no vacío y cerrar el iterador no lanza ningún error
