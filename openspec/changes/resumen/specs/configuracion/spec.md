## MODIFIED Requirements

### Requirement: Configuración mínima
La configuración SHALL tener nueve campos: micrófono, salida, detector de voz, motor de voz, modelo de texto, carpeta
de guardado, tema, idioma y siempre encima. Sin configuración guardada, SHALL usar los dispositivos predeterminados
de Windows, el primer detector y motor disponibles, el primer modelo de texto real disponible o «Ninguno» si no hay
ninguno, `Documentos\Copiloto de reuniones`, el tema y el idioma del sistema y siempre encima.

#### Scenario: Primera vez
- **WHEN** se abre el panel sin configuración guardada
- **THEN** la configuración tiene los dispositivos predeterminados, el primer detector y motor disponibles, la carpeta
  por defecto, el tema y el idioma «Como el sistema» y siempre encima activado

#### Scenario: Primera vez sin Ollama
- **WHEN** se abre el panel sin configuración guardada y sin Ollama
- **THEN** el modelo de texto es «Ninguno», no el falso

#### Scenario: Configuración de antes
- **WHEN** se lee una configuración guardada antes de este cambio, sin modelo de texto
- **THEN** el modelo de texto es «Ninguno»

### Requirement: Selectores desde los puertos
Las opciones de cada selector SHALL salir de los puertos: los dispositivos de `AudioDevices` y los motores de
`EngineCatalog`, que se construye con los registros de `bootstrap.py`. La interfaz SHALL NOT tener ninguna lista fija
de dispositivos ni de motores. El selector del modelo de texto SHALL estar activo y SHALL ofrecer «Ninguno» además
de los modelos del registro.

#### Scenario: Motor nuevo
- **WHEN** se registra un motor de voz nuevo en `bootstrap.py`
- **THEN** aparece en el selector del motor de voz sin cambiar `ui`

#### Scenario: Modelo de texto
- **WHEN** se abre Configuración
- **THEN** el selector del modelo de texto está activo y tiene «Ninguno» y los modelos del registro, con su
  disponibilidad

## ADDED Requirements

### Requirement: Modelo de texto que falta al empezar
Un modelo de texto guardado que no está disponible al empezar una reunión SHALL NOT impedir empezarla. Al parar, el
panel SHALL avisar de que no hay resumen y por qué.

#### Scenario: Ollama cerrado
- **WHEN** se empieza una reunión con un modelo de texto guardado y Ollama cerrado
- **THEN** la reunión empieza, y al parar sale el aviso `SERVER_MISSING` en lugar del resumen
