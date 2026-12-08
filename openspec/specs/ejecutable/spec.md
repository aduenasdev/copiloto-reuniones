# ejecutable Specification

## Purpose

Versión final de la aplicación para Windows: un `.exe` que se descarga en un `.zip`, sin instalar nada, con los modelos de voz verificados dentro, sin red y con sus licencias.

## Requirements

### Requirement: Versión empaquetada
`just ejecutable` SHALL construir en `dist\` una carpeta `Copiloto de reuniones` con `Copiloto de reuniones.exe`, sin
consola, y un `.zip` con esa carpeta. El `.exe` SHALL abrir el panel con doble clic, sin Python ni otra instalación.

#### Scenario: Construir
- **WHEN** se ejecuta `just ejecutable` con los modelos descargados y verificados
- **THEN** en `dist\` quedan la carpeta con el `.exe` y el `.zip`, y la orden termina sin error

#### Scenario: Abrir
- **WHEN** se abre el `.exe` en un equipo sin Python
- **THEN** sale el panel con Silero y Parakeet listos, y una reunión se transcribe y se guarda

### Requirement: Modelos dentro y verificados
El paquete SHALL llevar los modelos del catálogo en `modelos\` junto al `.exe`, con la estructura de la carpeta de
modelos. Al empaquetar, SHALL comprobar el SHA-256 de cada fichero y SHALL fallar sin crear el `.zip` si falta un
modelo o un hash no cuadra.

#### Scenario: Modelo que falta
- **WHEN** se ejecuta `just ejecutable` sin Parakeet descargado
- **THEN** la orden falla, dice que lo descargue con `just modelos descargar parakeet-v3` y no crea el `.zip`

#### Scenario: Hash que no cuadra
- **WHEN** un fichero del modelo copiado no tiene el SHA-256 del catálogo
- **THEN** la orden falla y no crea el `.zip`

### Requirement: Sin red en el paquete
El paquete SHALL NOT llevar el módulo de descarga de modelos (`adapters.models.download`) ni su orden. Las barreras de
red de la aplicación SHALL seguir igual.

#### Scenario: Sin descarga
- **WHEN** se listan los módulos que PyInstaller mete en el paquete
- **THEN** no está `meeting_copilot.adapters.models.download`

### Requirement: Licencias en el paquete
El `.zip` SHALL llevar las licencias de los modelos y de las fuentes, un fichero con las atribuciones (Parakeet,
CC-BY-4.0, citando a NVIDIA; Silero, MIT) y, en `licencias\`, los ficheros de licencia y avisos de copyright que trae
cada librería incluida. El paquete SHALL NOT llevar librerías que la aplicación no usa.

#### Scenario: Atribución
- **WHEN** se abre el `.zip`
- **THEN** hay un fichero de licencias con la atribución de Parakeet a NVIDIA y la licencia de Silero

#### Scenario: Avisos de las librerías
- **WHEN** se abre el `.zip`
- **THEN** `licencias\` tiene una carpeta por cada librería incluida (PySide6, shiboken6, onnxruntime, onnx-asr,
  PyAudioWPatch y numpy), con sus ficheros de licencia

### Requirement: Sin modelos en el paquete
Si la aplicación empaquetada no encuentra un modelo, SHALL avisar de que se vuelva a descomprimir el `.zip`, sin
nombrar órdenes de desarrollo, y la reunión SHALL NOT empezar con otro motor.

#### Scenario: Carpeta de modelos borrada
- **WHEN** se borra `modelos\` junto al `.exe` y se pulsa Empezar
- **THEN** la reunión no empieza y el aviso dice que se vuelva a descomprimir el `.zip`

### Requirement: Empaquetado fallido sin `.zip`
Si `just ejecutable` falla, en `dist\` SHALL NOT quedar ningún `.zip` con el nombre de esa versión, tampoco el de
una construcción anterior.

#### Scenario: Modelo que falta con un `.zip` anterior
- **WHEN** ya hay un `.zip` de la misma versión en `dist\` y se ejecuta `just ejecutable` sin un modelo
- **THEN** la orden falla y ese `.zip` ya no está
