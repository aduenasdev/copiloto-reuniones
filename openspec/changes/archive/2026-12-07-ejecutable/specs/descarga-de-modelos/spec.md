## MODIFIED Requirements

### Requirement: Carpeta de modelos
Los modelos SHALL guardarse en `%LOCALAPPDATA%\meeting-copilot\modelos\<modelo>\<revisión>\`, o en la carpeta que diga
la variable `MEETING_COPILOT_MODELOS`. Con la aplicación empaquetada (spec `ejecutable`), si no hay variable y existe
la carpeta `modelos\` junto al `.exe`, SHALL usarse esa. La carpeta de un modelo completo SHALL poder usarse sin red.

#### Scenario: Carpeta cambiada
- **WHEN** `MEETING_COPILOT_MODELOS` apunta a otra carpeta
- **THEN** `just modelos` muestra los modelos en esa carpeta y las descargas van allí

#### Scenario: Aplicación empaquetada
- **WHEN** la aplicación empaquetada arranca sin la variable y con `modelos\` junto al `.exe`
- **THEN** usa los modelos de esa carpeta

#### Scenario: Empaquetada sin carpeta al lado
- **WHEN** la aplicación empaquetada arranca sin la variable y sin `modelos\` junto al `.exe`
- **THEN** usa `%LOCALAPPDATA%\meeting-copilot\modelos`
