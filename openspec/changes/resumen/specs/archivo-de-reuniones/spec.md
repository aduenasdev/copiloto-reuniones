## MODIFIED Requirements

### Requirement: Ida y vuelta
Leer una reunión guardada SHALL devolver las mismas frases (hablante, hora y texto) y los mismos datos de cabecera,
también con textos que llevan caracteres especiales de Markdown, dos puntos o saltos de línea. SHALL devolver
también el mismo resumen, y un fichero sin resumen SHALL leerse con el resumen vacío.

#### Scenario: Texto con símbolos
- **WHEN** se guarda y se lee una frase con «**», «:» y un salto de línea
- **THEN** la frase leída es igual a la guardada, con el salto de línea convertido en espacio

#### Scenario: Resumen que parece una frase
- **WHEN** se guarda y se lee un resumen con una línea `- **[10:00:00] Yo:** algo`
- **THEN** el resumen leído es igual al guardado y las frases no cambian

#### Scenario: Fichero de antes
- **WHEN** se lee un Markdown guardado antes de este cambio
- **THEN** se lee igual que antes, con el resumen vacío

### Requirement: Lista de reuniones
La vista de reuniones SHALL listar los Markdown de la carpeta, de la más nueva a la más vieja, con fecha, título,
duración y frases, y SHALL mostrar el texto de la elegida, solo para leer, con su resumen encima si lo tiene. Un
fichero que no se entiende SHALL salir como «no se puede leer». Borrar SHALL pedir confirmación y borrar el fichero.

#### Scenario: Dos reuniones y un fichero raro
- **WHEN** la carpeta tiene dos reuniones y un Markdown sin cabecera
- **THEN** la lista muestra las dos reuniones, la más nueva primero, y el tercero como «no se puede leer»

#### Scenario: Borrar
- **WHEN** se pide borrar una reunión y se confirma
- **THEN** su fichero desaparece y la lista ya no la muestra

#### Scenario: Reunión con resumen
- **WHEN** se elige en la lista una reunión guardada con resumen
- **THEN** se ve el resumen encima de sus frases

## ADDED Requirements

### Requirement: Resumen en el Markdown
Si la reunión tiene resumen, la cabecera SHALL llevar además `summary_model`, `label_summary` y `label_transcript`, y
el cuerpo SHALL llevar el resumen en su apartado, encima de las frases, con las etiquetas en el idioma de la interfaz
al guardar. Sin resumen, el fichero SHALL ser igual que antes de este cambio.

#### Scenario: Guardar con resumen
- **WHEN** se guarda una reunión con dos frases y un resumen, con la interfaz en español
- **THEN** el fichero tiene `## Resumen` con el resumen y después `## Transcripción` con las dos frases

#### Scenario: Guardar sin resumen
- **WHEN** se guarda una reunión sin resumen
- **THEN** el fichero es igual, byte a byte, al que se escribía antes de este cambio


### Requirement: El resumen que llega después de guardar
Si el resumen termina después de guardar la reunión, la reunión SHALL quedar con cambios sin guardar, y la pregunta
«¿Guardar la transcripción?» SHALL protegerlo. No SHALL guardarse solo.

#### Scenario: Guardar antes de que acabe
- **WHEN** se guarda con el resumen a medias y después termina el resumen
- **THEN** el fichero no cambia y, al empezar otra reunión, se pregunta si guardar
