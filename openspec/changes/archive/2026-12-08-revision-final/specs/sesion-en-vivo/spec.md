## MODIFIED Requirements

### Requirement: Transcripción etiquetada de las dos fuentes
La sesión en vivo SHALL recibir el audio de una o varias fuentes, cada una con su hablante (Yo para el micrófono y
Otros para la salida). SHALL pasar el audio de cada fuente por su propio detector de voz y SHALL transcribir cada
trozo de voz en su propio hilo de trabajo, nunca en el de la fuente. Cada frase SHALL llevar el hablante de su fuente,
y la transcripción SHALL quedar ordenada por el momento de inicio.

#### Scenario: Yo y Otros
- **WHEN** la fuente de Yo y la de Otros entregan trozos sintéticos con voz, generados en la prueba, y se para la
  sesión
- **THEN** la transcripción contiene una frase de cada hablante, etiquetada con su fuente y ordenada por su inicio

#### Scenario: Frase vacía
- **WHEN** el motor de voz devuelve un texto vacío o solo con espacios para un trozo
- **THEN** ese trozo no añade ninguna frase ni avisa a quien escucha
