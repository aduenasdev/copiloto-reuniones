## ADDED Requirements

### Requirement: Frases con hora en vivo
La vista en vivo SHALL mostrar cada frase en cuanto llega, con la hora del reloj de pared (inicio de la reunión más
el inicio de la frase, en formato `hh:mm:ss`), el hablante en su color y el texto, ordenadas por su inicio.

#### Scenario: Frase nueva
- **WHEN** la sesión avisa de una frase de Otros que empieza 12 s después de una reunión iniciada a las 10:30:00
- **THEN** la vista añade la fila «10:30:12 Otros» con su texto

### Requirement: Voz en proceso
Por cada trozo de voz que empieza a transcribirse, la vista SHALL mostrar una fila «⋯ transcribiendo» con su hora,
su hablante y su duración. La fila SHALL cambiarse por la frase cuando llegue y SHALL quitarse si el motor no da
texto o falla.

#### Scenario: Se transcribe
- **WHEN** llega `on_pending` de un trozo y después su frase
- **THEN** primero se ve la fila «transcribiendo» y luego la frase en su lugar, sin filas pendientes

#### Scenario: Sin texto
- **WHEN** llega `on_pending` de un trozo y el motor devuelve un texto vacío
- **THEN** la fila «transcribiendo» desaparece

### Requirement: Desplazamiento automático
La vista SHALL bajar con cada fila nueva solo si ya estaba abajo del todo. Si el usuario ha subido, SHALL mantener su
posición y SHALL mostrar «↓ Nuevas frases».

#### Scenario: Leyendo arriba
- **WHEN** el usuario sube en la lista y llega una frase
- **THEN** la vista no se mueve y aparece «↓ Nuevas frases»

### Requirement: Estado de escucha visible
Mientras una reunión está en marcha, la vista SHALL mostrar «● Escuchando» y el tiempo transcurrido, y los medidores
de Yo y Otros SHALL moverse con el nivel de cada fuente.

#### Scenario: Empezar y parar
- **WHEN** se pulsa Empezar y después Parar
- **THEN** «● Escuchando» y el cronómetro aparecen al empezar y desaparecen al parar, con la transcripción completa

### Requirement: Avisos y errores
Los avisos de la sesión (`on_warning`) y los errores (`on_error`) SHALL mostrarse en una franja de la vista. Un aviso
de fuente silenciada SHALL quitarse solo cuando esa fuente vuelve a entregar sonido.

#### Scenario: Salida silenciada
- **WHEN** llega el aviso de que Otros solo entrega silencio absoluto
- **THEN** la franja lo muestra hasta que llega un nivel de Otros mayor que cero

### Requirement: Avisos entre hilos
Los avisos de la sesión SHALL llegar a la interfaz por señales de Qt desde el hilo que sea, y los widgets SHALL
tocarse solo en el hilo de la interfaz.

#### Scenario: Frase desde otro hilo
- **WHEN** la sesión avisa de una frase desde su hilo de trabajo
- **THEN** la fila se añade en el hilo de la interfaz

### Requirement: Siempre encima
La ventana SHALL quedarse encima de las demás cuando la configuración lo pide, y SHALL dejar de hacerlo en cuanto
se desactiva.

#### Scenario: Desactivar
- **WHEN** se desactiva «Siempre encima» y se guarda la configuración
- **THEN** la ventana deja de tener la marca de siempre encima

### Requirement: Abrir el panel
`just panel` SHALL abrir la vista en vivo con la configuración guardada, o con la de por defecto.

#### Scenario: Orden
- **WHEN** se ejecuta `just panel`
- **THEN** se abre la vista en vivo, parada, con los selectores de la configuración
