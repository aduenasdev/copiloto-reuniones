# archivo-de-reuniones Specification

## Purpose

Cómo se guardan y se consultan las reuniones: solo texto y solo cuando el usuario lo pide, en un Markdown por
reunión con cabecera fija, escrito de forma atómica en la carpeta elegida, y la lista para abrirlas o borrarlas
(ADR 0007).

## Requirements

### Requirement: Solo texto y solo a petición
Una reunión SHALL guardarse solo como texto, nunca como audio, y solo cuando el usuario pulsa Guardar o contesta
«Guardar» a la pregunta (ADR 0007). No SHALL haber autoguardado ni copia temporal.

#### Scenario: Parar sin guardar
- **WHEN** se para una reunión y se contesta «No guardar»
- **THEN** no se escribe ningún fichero

### Requirement: Pregunta antes de perder texto
Si hay frases sin guardar, el panel SHALL preguntar «¿Guardar la transcripción?», con Guardar, No guardar y
Cancelar, al pulsar Parar, al empezar otra reunión y al elegir Salir. Cancelar SHALL dejarlo todo como estaba.

#### Scenario: Salir con frases
- **WHEN** se elige Salir con frases sin guardar y se contesta Cancelar
- **THEN** el programa sigue abierto y la reunión sigue igual

#### Scenario: Salir y guardar
- **WHEN** se elige Salir con una reunión en marcha y se contesta Guardar
- **THEN** la sesión se para, la reunión se guarda con todas sus frases y el programa termina

### Requirement: Markdown con cabecera
Cada reunión SHALL guardarse como un Markdown en la carpeta de la configuración. SHALL llevar una cabecera con
claves fijas en inglés (título, inicio, duración, dispositivos, motores, frases, idioma y etiquetas de los
hablantes) y una línea por frase con su hora, su hablante y su texto, en el idioma de la interfaz al guardar. El nombre del fichero SHALL llevar la fecha, la hora y el título.

#### Scenario: Guardar
- **WHEN** se guarda la reunión «Revisión» empezada el 6-dic-2026 a las 10:30 con dos frases
- **THEN** existe `2026-12-06 10-30 Revisión.md` con su cabecera y las dos frases con hora y hablante

### Requirement: Escritura atómica y sobrescritura
El fichero SHALL escribirse en un temporal de la misma carpeta y renombrarse. Volver a guardar la misma reunión SHALL
sobrescribir su fichero, no crear otro.

#### Scenario: Guardar dos veces
- **WHEN** se guarda una reunión en marcha y después otra vez al pararla
- **THEN** hay un solo fichero, con todas las frases, y ningún temporal

### Requirement: Ida y vuelta
Leer una reunión guardada SHALL devolver las mismas frases (hablante, hora y texto) y los mismos datos de cabecera,
también con textos que llevan caracteres especiales de Markdown, dos puntos o saltos de línea.

#### Scenario: Texto con símbolos
- **WHEN** se guarda y se lee una frase con «**», «:» y un salto de línea
- **THEN** la frase leída es igual a la guardada, con el salto de línea convertido en espacio

### Requirement: Lista de reuniones
La vista de reuniones SHALL listar los Markdown de la carpeta, de la más nueva a la más vieja, con fecha, título,
duración y frases, y SHALL mostrar el texto de la elegida, solo para leer. Un fichero que no se entiende SHALL salir
como «no se puede leer». Borrar SHALL pedir confirmación y borrar el fichero. Si el fichero borrado es el de la reunión
abierta en el panel, esa reunión SHALL volver a contar como sin guardar.

#### Scenario: Dos reuniones y un fichero raro
- **WHEN** la carpeta tiene dos reuniones y un Markdown sin cabecera
- **THEN** la lista muestra las dos reuniones, la más nueva primero, y el tercero como «no se puede leer»

#### Scenario: Borrar
- **WHEN** se pide borrar una reunión y se confirma
- **THEN** su fichero desaparece y la lista ya no la muestra

#### Scenario: Borrar la reunión abierta
- **WHEN** se borra desde Reuniones el fichero de la reunión que sigue en el panel y después se elige Salir
- **THEN** el panel pregunta si se guarda

### Requirement: Logs sin texto
Al guardar, leer o borrar, los logs SHALL decir qué se hizo y dónde, nunca el texto ni el título de la reunión.

#### Scenario: Guardar
- **WHEN** se guarda una reunión
- **THEN** el log dice que se guardó en la carpeta, sin su texto ni su título

### Requirement: Frases de la parada antes de preguntar
Las frases que la sesión transcribe al pararse SHALL contar antes de decidir si se pregunta y antes de guardar. Si al
elegir Salir no había frases sin guardar pero la parada trae alguna, el panel SHALL preguntar entonces; Cancelar deja
el programa abierto, con la reunión parada y esas frases en pantalla.

#### Scenario: Salir mientras alguien habla
- **WHEN** se elige Salir con una reunión en marcha sin frases cerradas y con voz sin terminar en las fuentes
- **THEN** la sesión se para, sus frases entran en la reunión y el panel pregunta antes de terminar

#### Scenario: Parar y guardar
- **WHEN** se pulsa Parar con voz sin terminar en las fuentes y se contesta Guardar
- **THEN** el fichero guardado tiene también las frases de esa voz
