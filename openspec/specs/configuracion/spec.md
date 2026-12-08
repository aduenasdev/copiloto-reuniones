# configuracion Specification

## Purpose

Qué recuerda la herramienta entre sesiones: micrófono, salida, motores, carpeta de reuniones, tema, idioma y
«siempre encima», en un TOML de `%APPDATA%`, con valores por defecto si falta o no se entiende, y la preparación de
la reunión que comprueba esa elección antes de empezar.

## Requirements

### Requirement: Configuración mínima
La configuración SHALL tener ocho campos: micrófono, salida, detector de voz, motor de voz, carpeta de guardado,
tema, idioma y siempre encima. Sin configuración guardada, SHALL usar los dispositivos predeterminados de Windows,
el primer detector y motor disponibles, `Documentos\Copiloto de reuniones`, el tema y el idioma del sistema y siempre
encima.

#### Scenario: Primera vez
- **WHEN** se abre el panel sin configuración guardada
- **THEN** la configuración tiene los dispositivos predeterminados, el primer detector y motor disponibles, la carpeta
  por defecto, el tema y el idioma «Como el sistema» y siempre encima activado

### Requirement: Selectores desde los puertos
Las opciones de cada selector SHALL salir de los puertos: los dispositivos de `AudioDevices` y los motores de
`EngineCatalog`, que se construye con los registros de `bootstrap.py`. La interfaz SHALL NOT tener ninguna lista fija
de dispositivos ni de motores, ni un selector de modelo de texto.

#### Scenario: Motor nuevo
- **WHEN** se registra un motor de voz nuevo en `bootstrap.py`
- **THEN** aparece en el selector del motor de voz sin cambiar `ui`

### Requirement: Motor no disponible
Cada motor SHALL mostrar si está disponible. Si no lo está, SHALL decir por qué y cómo arreglarlo, y la configuración
SHALL NOT poder guardarse con ese motor. Desde el código, el arreglo SHALL ser la orden que descarga el modelo (por
ejemplo, `just modelos descargar parakeet-v3`); en la aplicación empaquetada, SHALL ser volver a descomprimir el
`.zip`, porque no tiene esa orden.

#### Scenario: Modelo sin descargar
- **WHEN** se elige un motor cuyo modelo no está descargado
- **THEN** se ve «falta» con la orden para descargarlo y el botón Guardar queda desactivado

#### Scenario: Modelo que falta en el `.exe`
- **WHEN** la aplicación empaquetada no encuentra el modelo de un motor
- **THEN** el aviso dice que se vuelva a descomprimir el `.zip` y no nombra ninguna orden de `just`

### Requirement: Validación al empezar
Antes de empezar una reunión, `SessionSetup` SHALL comprobar la configuración. Si un dispositivo guardado no está o
un motor no está disponible, SHALL devolver los problemas como avisos con código (`Notice`) y la reunión SHALL NOT
empezar, sin abrir otro dispositivo en su lugar.

#### Scenario: Micrófono desconectado
- **WHEN** el micrófono guardado ya no está y se pulsa Empezar
- **THEN** la reunión no empieza y la vista en vivo dice qué micrófono falta y que se elija otro en la configuración

### Requirement: Configuración en disco
La configuración SHALL guardarse en `%APPDATA%\meeting-copilot\config.toml` al pulsar Guardar en el diálogo, y
SHALL leerse al abrir el panel. SHALL contener solo preferencias, nunca texto de una reunión (ADR 0007). Un fichero
que no se puede leer SHALL dar los valores por defecto y un aviso, sin parar el panel.

#### Scenario: Ida y vuelta
- **WHEN** se guarda una configuración y se vuelve a abrir el panel
- **THEN** la configuración leída es la misma

#### Scenario: Fichero roto
- **WHEN** `config.toml` tiene un error de sintaxis
- **THEN** el panel abre con los valores por defecto y avisa de que no pudo leer la configuración

### Requirement: Medidores de prueba
Mientras el diálogo de configuración está abierto, SHALL mostrar el nivel en vivo del micrófono y de la salida
elegidos, y SHALL cerrar esas fuentes al salir. Mientras una reunión está en marcha, la configuración SHALL NOT
poder abrirse.

#### Scenario: Cambiar de micrófono
- **WHEN** se elige otro micrófono en el diálogo
- **THEN** el medidor pasa a mostrar el nivel de ese micrófono, y al cerrar el diálogo no queda ninguna fuente abierta

### Requirement: Sin motores falsos con audio real
Los motores falsos (`fake`) SHALL ofrecerse solo con el audio falso. Con el audio real SHALL NOT aparecer en los
selectores ni elegirse por defecto, aunque no haya ningún modelo.

#### Scenario: Audio real sin modelos
- **WHEN** se abre el panel con el audio real, sin configuración guardada y sin ningún modelo, y se pulsa Empezar
- **THEN** los motores por defecto son `silero` y `parakeet-v3`, la reunión no empieza y el panel avisa de que faltan
  sus modelos
