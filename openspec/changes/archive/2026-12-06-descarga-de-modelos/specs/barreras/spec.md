## MODIFIED Requirements

### Requirement: Nada sale del equipo en las pruebas
Las pruebas SHALL fallar si el código intenta conectarse a cualquier dirección que no sea el propio equipo
(127.0.0.1 o ::1). El código de la aplicación SHALL NOT importar librerías de red, tampoco de forma dinámica con un
nombre escrito en el código. La única excepción SHALL ser `meeting_copilot.adapters.models.download`, que puede
importar `urllib.request` y nada más (ADR 0006).

#### Scenario: Conexión hacia fuera durante las pruebas
- **WHEN** una prueba intenta abrir una conexión a una dirección externa
- **THEN** la conexión se bloquea antes de salir y la prueba falla

#### Scenario: Importar una librería de red
- **WHEN** un módulo de la aplicación importa una librería de red (por ejemplo, `requests`, `httpx`, `ssl` o
  `urllib.request`), o la carga con `importlib.import_module("httpx")`
- **THEN** la comprobación única falla y nombra el módulo y la librería

#### Scenario: Red fuera del módulo de descarga
- **WHEN** cualquier módulo distinto de `meeting_copilot.adapters.models.download` importa `urllib.request`, o ese
  módulo importa otra librería de red (por ejemplo, `http.client` o `huggingface_hub`)
- **THEN** la comprobación única falla y nombra el módulo y la librería
