## MODIFIED Requirements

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

## ADDED Requirements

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
