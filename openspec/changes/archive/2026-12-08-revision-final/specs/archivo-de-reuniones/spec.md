## MODIFIED Requirements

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

## ADDED Requirements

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
