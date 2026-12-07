# descarga-de-modelos Specification

## Purpose

Descarga explícita de los modelos locales (Parakeet v3 y Silero) con `just modelos`: el único punto de la
aplicación con red (ADR 0006). Fija la revisión y el SHA-256 de cada fichero, solo habla con Hugging Face por
HTTPS, no deja nada a medias y, una vez descargados, todo funciona sin conexión.

## Requirements

### Requirement: Solo con una orden explícita
Los modelos SHALL descargarse solo con `just modelos descargar <modelo>` (o `todos`). La aplicación en marcha SHALL NOT
descargar nada. Antes de bajar, la orden SHALL decir qué modelo baja, cuánto ocupa, de dónde y en qué carpeta lo deja.

#### Scenario: Descargar Silero
- **WHEN** se ejecuta `just modelos descargar silero` con red
- **THEN** la orden dice «Silero VAD», unos 2,3 MB, `huggingface.co/istupakov/silero-vad-onnx` y la carpeta de
  destino, baja los ficheros y termina con el modelo en estado «completo»

#### Scenario: Modelo desconocido
- **WHEN** se ejecuta `just modelos descargar whisper-gigante`
- **THEN** la orden falla sin abrir ninguna conexión y da los nombres disponibles

### Requirement: Catálogo fijado
Cada modelo del catálogo SHALL fijar su repositorio, una revisión exacta (un *commit*, nunca una rama) y la lista de
ficheros con su tamaño y su SHA-256. La descarga SHALL pedir siempre esa revisión.

#### Scenario: Revisión fijada
- **WHEN** se revisa el catálogo
- **THEN** cada revisión tiene 40 caracteres hexadecimales, y cada fichero, un tamaño positivo y un SHA-256 de 64

### Requirement: Verificación y escritura atómica
Cada fichero SHALL comprobarse con su SHA-256 y su tamaño mientras se descarga, en una carpeta `.parcial`. La carpeta
final SHALL aparecer solo cuando todos los ficheros del modelo cuadran. Si un fichero no cuadra o la descarga se corta,
SHALL borrarse lo descargado de ese intento y la orden SHALL fallar diciendo qué fichero falló.

#### Scenario: Hash equivocado
- **WHEN** el servidor entrega un fichero cuyo SHA-256 no es el del catálogo (servidor de prueba en 127.0.0.1)
- **THEN** la orden falla nombrando el fichero, no queda carpeta final ni carpeta `.parcial`, y el estado sigue en
  «falta»

#### Scenario: Corte a mitad
- **WHEN** la conexión se corta antes de terminar un fichero (servidor de prueba en 127.0.0.1)
- **THEN** la orden falla y no queda nada a medias en la carpeta de modelos

#### Scenario: Ya descargado
- **WHEN** se pide descargar un modelo que ya está completo y verificado
- **THEN** la orden lo dice y no abre ninguna conexión

### Requirement: Destinos cerrados
La descarga SHALL conectarse solo por HTTPS a `huggingface.co` o a un host que termine en `.hf.co`, también al seguir
redirecciones. Las peticiones SHALL NOT llevar token, cookies ni datos del usuario o del equipo, salvo un
`User-Agent` genérico con el nombre y la versión de la aplicación.

#### Scenario: Redirección a otro host
- **WHEN** el servidor redirige a `https://ejemplo.com/modelo.onnx` o a una dirección `http://`
- **THEN** la descarga se aborta antes de conectar con ese destino y la orden lo explica

#### Scenario: Cabeceras
- **WHEN** se descarga un fichero (servidor de prueba en 127.0.0.1)
- **THEN** la petición no lleva `Authorization` ni `Cookie`, y su `User-Agent` es `meeting-copilot/<versión>`

### Requirement: Estado y verificación
`just modelos` SHALL listar cada modelo con su nombre, su licencia, su tamaño, su carpeta y su estado: «falta»,
«completo» o «dañado». El estado SHALL comprobarse con la existencia y el tamaño de los ficheros, sin red.
`just modelos verificar` SHALL recalcular el SHA-256 de lo descargado y dar por dañado lo que no cuadre.

#### Scenario: Fichero dañado
- **WHEN** un fichero de un modelo descargado se trunca o se modifica
- **THEN** `just modelos verificar` lo marca como dañado, nombra el fichero y termina con un código distinto de 0

### Requirement: Espacio en disco
Antes de descargar, la orden SHALL comprobar que hay espacio libre para el modelo más un margen del 10 %. Si no lo
hay, SHALL pararse sin descargar.

#### Scenario: Disco lleno
- **WHEN** el espacio libre es menor que el tamaño del modelo más el margen
- **THEN** la orden falla diciendo cuánto hace falta y cuánto hay, sin abrir ninguna conexión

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
