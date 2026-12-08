## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: Sin motores falsos con audio real
Los motores falsos (`fake`) SHALL ofrecerse solo con el audio falso. Con el audio real SHALL NOT aparecer en los
selectores ni elegirse por defecto, aunque no haya ningún modelo.

#### Scenario: Audio real sin modelos
- **WHEN** se abre el panel con el audio real, sin configuración guardada y sin ningún modelo, y se pulsa Empezar
- **THEN** los motores por defecto son `silero` y `parakeet-v3`, la reunión no empieza y el panel avisa de que faltan
  sus modelos
