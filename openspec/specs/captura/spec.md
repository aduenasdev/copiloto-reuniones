# captura Specification

## Purpose

Cómo la herramienta oye una reunión: lista micrófonos y salidas, captura el micrófono (Yo) y lo que suena por la
salida (Otros) con WASAPI en modo *callback*, lo remuestrea a 16 kHz mono sin guardarlo en disco y lo comprueba a
mano con `just captura`.

## Requirements

### Requirement: Dispositivos
El puerto `AudioDevices` SHALL listar los micrófonos y las salidas de audio, cada uno con su nombre, su tipo y si es
el predeterminado de Windows. Como mucho SHALL haber un predeterminado de cada tipo. El adaptador WASAPI SHALL listar
solo los dispositivos de la API WASAPI, y las salidas SHALL aparecer con su nombre, sin el sufijo « [Loopback]».

#### Scenario: Micrófono y salida
- **WHEN** el sistema tiene un micrófono y unos altavoces en WASAPI, y los mismos repetidos en MME
- **THEN** la lista tiene un micrófono y una salida, cada uno una sola vez y con su nombre

#### Scenario: Predeterminados
- **WHEN** se listan los dispositivos
- **THEN** el micrófono y la salida predeterminados de Windows aparecen marcados, como mucho uno de cada tipo

### Requirement: Abrir por nombre
`AudioDevices.open` SHALL devolver la fuente del dispositivo pedido, con el hablante que le toca: Yo para un
micrófono y Otros para una salida. SHALL buscar el dispositivo por tipo y nombre en el momento de abrirlo. Si ya no
está, SHALL lanzar `AudioDeviceError` con un mensaje en español que nombre el dispositivo.

#### Scenario: Hablante según el tipo
- **WHEN** se abre un micrófono y una salida
- **THEN** la fuente del micrófono es de Yo y la de la salida, de Otros

#### Scenario: Dispositivo desconectado
- **WHEN** se abre un dispositivo que estaba en la lista y ya no está
- **THEN** se lanza `AudioDeviceError` con su nombre, y no queda ningún flujo abierto

### Requirement: Captura por callback
La fuente WASAPI SHALL abrir el dispositivo en modo *callback*, con su frecuencia y sus canales por defecto, en
float32 y con bloques de 100 ms. SHALL NOT hacer lecturas bloqueantes. El *callback* SHALL NOT dejar salir
excepciones: si algo falla, SHALL registrar solo el tipo de la excepción y seguir. `stop` SHALL parar y cerrar el
flujo, y al volver SHALL NOT haber más llamadas a `on_frame`.

#### Scenario: Bloques del dispositivo
- **WHEN** un dispositivo de 48 kHz estéreo entrega 1 s en bloques de 100 ms
- **THEN** la fuente entrega trozos de Yo u Otros, de 16 kHz mono en float32, que suman 1 s con un margen de una
  muestra por trozo

#### Scenario: Fallo dentro del callback
- **WHEN** `on_frame` lanza una excepción con un bloque
- **THEN** el *callback* devuelve `paContinue`, el log solo lleva el tipo de la excepción y el bloque siguiente se
  entrega

#### Scenario: Parar
- **WHEN** se para la fuente y después el dispositivo intenta entregar otro bloque
- **THEN** el flujo está parado y cerrado y `on_frame` no se llama

#### Scenario: Error al abrir
- **WHEN** PortAudio no puede abrir el flujo
- **THEN** se lanza `AudioDeviceError`, que nombra el dispositivo, y la librería de audio se libera

### Requirement: Remuestreo a 16 kHz mono
El audio de cualquier dispositivo SHALL convertirse a 16 kHz mono, en float32 y por bloques, sin saltos entre
bloques. Antes de bajar la frecuencia SHALL quitarse lo que está por encima de 8 kHz. El silencio absoluto SHALL
seguir siendo silencio absoluto.

#### Scenario: Tono de voz
- **WHEN** entra un tono de 1 kHz a 48 kHz estéreo, en bloques de tamaños distintos
- **THEN** sale el mismo tono a 16 kHz, con el mismo nivel (±1 dB) y sin saltos entre bloques

#### Scenario: Frecuencias altas
- **WHEN** entra un tono de 12 kHz a 48 kHz
- **THEN** sale atenuado al menos 30 dB

#### Scenario: Otras frecuencias de entrada
- **WHEN** entra audio a 44,1 kHz o a 16 kHz, mono o estéreo
- **THEN** salen 16 000 muestras por segundo de entrada, con un margen de una muestra por bloque

#### Scenario: Ceros
- **WHEN** entran bloques de ceros
- **THEN** salen bloques de ceros exactos

### Requirement: Hora de los trozos
Cada trozo SHALL llevar como inicio la hora del reloj de la sesión al llegar el bloque, menos su duración. La hora de
los trozos de una fuente SHALL NOT ir hacia atrás.

#### Scenario: Pausa en el loopback
- **WHEN** la salida entrega un bloque en el segundo 1, ninguno durante 5 s porque no suena nada y otro en el
  segundo 6,1
- **THEN** el segundo trozo empieza en 6,0 s y no a continuación del primero

#### Scenario: Jitter
- **WHEN** el reloj da para un trozo una hora anterior al fin del trozo anterior
- **THEN** el trozo empieza al fin del anterior

### Requirement: Diagnóstico con just captura
`just captura` SHALL listar los dispositivos con los predeterminados marcados. Con `--segundos N` SHALL escuchar el
micrófono y la salida elegidos por nombre, o los predeterminados, y SHALL escribir el nivel de cada fuente cada
segundo. SHALL NOT escribir audio en disco.

#### Scenario: Comprobación a mano
- **WHEN** se ejecuta `just captura --segundos 5` mientras suena una voz por los altavoces y se habla al micrófono
- **THEN** la consola muestra niveles por encima de cero para Yo y para Otros, y unas 16 000 muestras por segundo de
  cada fuente
