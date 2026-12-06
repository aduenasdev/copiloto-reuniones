# sesion-en-vivo Specification

## Purpose

Cómo la sesión en vivo convierte el audio del micrófono (Yo) y de la salida (Otros) en una transcripción
etiquetada y ordenada, avisa a la interfaz y sobrevive a los fallos de motores, fuentes y de quien escucha.

## Requirements

### Requirement: Transcripción etiquetada de las dos fuentes
La sesión en vivo SHALL recibir el audio de una o varias fuentes, cada una con su hablante (Yo para el micrófono y
Otros para la salida). SHALL pasar el audio de cada fuente por su propio detector de voz y SHALL transcribir cada
trozo de voz en su propio hilo de trabajo, nunca en el de la fuente. Cada frase SHALL llevar el hablante de su fuente,
y la transcripción SHALL quedar ordenada por el momento de inicio.

#### Scenario: Yo y Otros
- **WHEN** la fuente de Yo y la de Otros entregan trozos sintéticos con voz, generados en la prueba (el banco de
  `tests/audio/` todavía no existe), y se para la sesión
- **THEN** la transcripción contiene una frase de cada hablante, etiquetada con su fuente y ordenada por su inicio

#### Scenario: Frase vacía
- **WHEN** el motor de voz devuelve un texto vacío o solo con espacios para un trozo
- **THEN** ese trozo no añade ninguna frase ni avisa a quien escucha

### Requirement: Reloj común
Todas las fuentes de una sesión SHALL poner la hora de sus trozos con el mismo reloj, que la sesión les pasa al
arrancar, y no contando muestras desde su propio arranque.

#### Scenario: Una fuente arranca más tarde
- **WHEN** la fuente de Otros arranca en el segundo 0 con voz a partir de 0,5 s y la de Yo arranca en el segundo 1
  con voz desde el principio (trozos sintéticos generados en la prueba)
- **THEN** la transcripción tiene primero la frase de Otros, que empieza en 0,5 s, y después la de Yo, en 1 s

### Requirement: Avisos a quien escucha
La sesión SHALL avisar a quien escucha (`SessionListener`) de cada frase nueva, del nivel de cada trozo de audio y de
cada error. Los avisos SHALL NOT pasar por ningún sistema de ventanas: la interfaz los convierte en lo que necesite.

#### Scenario: Frase nueva
- **WHEN** el motor transcribe un trozo con texto
- **THEN** quien escucha recibe la frase con su hablante, su inicio y su fin

#### Scenario: Nivel
- **WHEN** una fuente entrega un trozo de audio
- **THEN** quien escucha recibe el nivel de ese trozo, entre 0 y 1, con su hablante

#### Scenario: Quien escucha falla
- **WHEN** quien escucha lanza una excepción al recibir una frase o un nivel
- **THEN** la sesión registra solo el tipo de la excepción y sigue transcribiendo los trozos siguientes

### Requirement: Un fallo del motor no para la sesión
Si el motor de voz falla con un trozo, la sesión SHALL avisar del error a quien escucha y SHALL seguir con los trozos
siguientes. El aviso y los logs SHALL NOT incluir el texto ni el audio de la reunión.

#### Scenario: Excepción en un trozo
- **WHEN** el motor lanza una excepción con el primer trozo y transcribe bien el segundo
- **THEN** quien escucha recibe un error, que solo nombra el tipo de la excepción, y la frase del segundo trozo

### Requirement: Parar sin perder audio
Al parar, la sesión SHALL parar las fuentes, vaciar los detectores de voz, transcribir lo pendiente y esperar a que
termine el hilo de trabajo antes de volver.

#### Scenario: Voz al final
- **WHEN** la última voz de una fuente no termina en una pausa y se para la sesión
- **THEN** ese trozo se transcribe y está en la transcripción en cuanto `stop()` vuelve

#### Scenario: Una fuente falla al parar
- **WHEN** una fuente lanza una excepción al pararla
- **THEN** las demás fuentes se paran igual, lo pendiente se transcribe, se avisa del error sin el texto de la reunión
  y la sesión queda parada

#### Scenario: Una fuente falla al arrancar
- **WHEN** la segunda fuente lanza una excepción al arrancar
- **THEN** se paran la primera y la segunda, la sesión queda parada y la excepción original llega a quien llamó

#### Scenario: Dos paradas a la vez
- **WHEN** se llama a `stop()` desde varios hilos a la vez y después se vuelve a arrancar
- **THEN** la sesión queda parada una sola vez, y la segunda vuelta también transcribe

#### Scenario: Doble arranque
- **WHEN** se llama a `start()` en una sesión que ya está en marcha
- **THEN** se lanza un error y la sesión sigue como estaba

### Requirement: Aviso de fuente silenciada
La sesión SHALL avisar a quien escucha (`SessionListener.on_warning`, que no cuenta como error) cuando una fuente
entrega 3 s seguidos de silencio absoluto (todas las muestras a cero), porque es lo que llega de una salida o un
micrófono silenciados. SHALL avisar una vez por tramo de
silencio y SHALL nombrar el hablante de la fuente. El aviso SHALL NOT llevar audio ni texto de la reunión.

#### Scenario: Salida silenciada
- **WHEN** la fuente de Otros entrega 3 s de trozos a cero
- **THEN** quien escucha recibe un solo aviso que nombra a Otros y sugiere mirar si está silenciada

#### Scenario: Silencio que se rompe
- **WHEN** la fuente entrega 2 s a cero, un trozo con sonido y otros 2 s a cero
- **THEN** no hay aviso

#### Scenario: Silencio que vuelve
- **WHEN** después de un aviso llega sonido y luego otros 3 s a cero
- **THEN** quien escucha recibe un segundo aviso

#### Scenario: Loopback sin sonido
- **WHEN** la salida no entrega ningún trozo, porque no suena nada, o entrega trozos vacíos
- **THEN** no hay aviso: que no llegue nada no es silencio absoluto

#### Scenario: Ruido de sala
- **WHEN** el micrófono entrega 5 s de ruido muy bajo, pero distinto de cero
- **THEN** no hay aviso

### Requirement: Aviso de voz en proceso
Justo antes de transcribir un trozo de voz, la sesión SHALL avisar a quien escucha con `on_pending` (hablante,
inicio y duración). Cuando el motor termina, con texto, vacío o con un fallo, SHALL avisar con `on_settled`
(hablante e inicio).

#### Scenario: Orden de los avisos
- **WHEN** el motor transcribe un trozo con texto
- **THEN** quien escucha recibe `on_pending`, después la frase y después `on_settled`

#### Scenario: Fallo del motor
- **WHEN** el motor falla con un trozo
- **THEN** quien escucha recibe `on_pending`, el error y `on_settled`

### Requirement: Avisos y errores con código
Los avisos (`on_warning`) y errores (`on_error`) que la sesión da a quien escucha SHALL ser un `Notice` con un código
y sus parámetros (por ejemplo, `SOURCE_SILENT` con el hablante, o `COMPONENT_FAILED` con el componente y el tipo de la
excepción), sin texto de la reunión, para que la interfaz los muestre en su idioma.

#### Scenario: Motor que falla
- **WHEN** el motor lanza una excepción con un trozo
- **THEN** quien escucha recibe un `Notice` con el código `COMPONENT_FAILED`, el componente y el tipo de la excepción

### Requirement: Hora de inicio de la reunión
Al empezar, la sesión SHALL guardar la fecha y hora de inicio con zona horaria, y la transcripción SHALL llevarla,
para que cada frase tenga su hora de reloj.

#### Scenario: Hora de una frase
- **WHEN** una sesión empieza a las 10:30:00 y una frase empieza a los 12 s
- **THEN** la transcripción da 10:30:00 como inicio y la frase sale a las 10:30:12
