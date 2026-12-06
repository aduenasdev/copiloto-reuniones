## ADDED Requirements

### Requirement: Transcripción etiquetada de las dos fuentes
La sesión en vivo SHALL recibir el audio de una o varias fuentes, cada una con su hablante (Yo para el micrófono y
Otros para la salida). SHALL pasar el audio de cada fuente por su propio detector de voz y SHALL transcribir cada trozo
de voz fuera del hilo de la fuente. Cada frase SHALL llevar el hablante de su fuente, y la transcripción SHALL quedar
ordenada por el momento de inicio.

#### Scenario: Yo y Otros
- **WHEN** la fuente de Yo y la de Otros entregan trozos sintéticos con voz, generados en la prueba (el banco de
  `tests/audio/` todavía no existe), y se para la sesión
- **THEN** la transcripción contiene una frase de cada hablante, etiquetada con su fuente y ordenada por su inicio

#### Scenario: Frase vacía
- **WHEN** el motor de voz devuelve un texto vacío o solo con espacios para un trozo
- **THEN** ese trozo no añade ninguna frase ni avisa a quien escucha

### Requirement: Avisos a quien escucha
La sesión SHALL avisar a quien escucha (`SessionListener`) de cada frase nueva, del nivel de cada trozo de audio y de
cada error. Los avisos SHALL NOT pasar por ningún sistema de ventanas: la interfaz los convierte en lo que necesite.

#### Scenario: Frase nueva
- **WHEN** el motor transcribe un trozo con texto
- **THEN** quien escucha recibe la frase con su hablante, su inicio y su fin

#### Scenario: Nivel
- **WHEN** una fuente entrega un trozo de audio
- **THEN** quien escucha recibe el nivel de ese trozo, entre 0 y 1, con su hablante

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

#### Scenario: Doble arranque
- **WHEN** se llama a `start()` en una sesión que ya está en marcha
- **THEN** se lanza un error y la sesión sigue como estaba
