# panel Specification

## Purpose

La ventana de escritorio: vista en vivo con Yo y Otros, medidores, avisos, guardar, configuración, lista de
reuniones, bandeja del sistema, tema claro y oscuro y una sola instancia, sin conocer los adaptadores y sin sacar
nada de la reunión en logs ni notificaciones.

## Requirements

### Requirement: Frases con hora en vivo
La vista en vivo SHALL mostrar cada frase en cuanto llega, con la hora del reloj de pared (inicio de la reunión más
el inicio de la frase, en formato `hh:mm:ss`), el hablante en su color y el texto, ordenadas por su inicio.

#### Scenario: Frase nueva
- **WHEN** la sesión avisa de una frase de Otros que empieza 12 s después de una reunión iniciada a las 10:30:00
- **THEN** la vista añade la fila «10:30:12 Otros» con su texto

### Requirement: Voz en proceso
Por cada trozo de voz que empieza a transcribirse, la vista SHALL mostrar una fila «transcribiendo…» con su hora,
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
posición y SHALL mostrar «Nuevas frases» (con una flecha hacia abajo).

#### Scenario: Leyendo arriba
- **WHEN** el usuario sube en la lista y llega una frase
- **THEN** la vista no se mueve y aparece «Nuevas frases» (con una flecha hacia abajo)

### Requirement: Estado de escucha visible
Mientras una reunión está en marcha, la vista SHALL mostrar «Escuchando» con un punto rojo y el tiempo transcurrido, y los medidores
de Yo y Otros SHALL moverse con el nivel de cada fuente.

#### Scenario: Empezar y parar
- **WHEN** se pulsa Empezar y después Parar
- **THEN** «Escuchando» con un punto rojo y el cronómetro aparecen al empezar y desaparecen al parar, con la transcripción completa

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
`just panel` SHALL abrir la vista en vivo y el icono de la bandeja, con la configuración guardada o con la de por
defecto.

#### Scenario: Orden
- **WHEN** se ejecuta `just panel`
- **THEN** se abre la vista en vivo, parada, con los selectores de la configuración

### Requirement: Cerrar va a la bandeja
Cerrar la ventana SHALL esconderla en la bandeja del sistema, sin parar la reunión ni salir del programa. La primera
vez SHALL avisar con una notificación de cómo salir. Si Windows no ofrece bandeja, cerrar SHALL salir como Salir.

#### Scenario: Cerrar mientras escucha
- **WHEN** se cierra la ventana con una reunión en marcha
- **THEN** la ventana se esconde, la reunión sigue añadiendo frases y el icono de la bandeja sigue visible

### Requirement: Icono de la bandeja
El icono de la bandeja SHALL distinguir parado y escuchando (con un punto rojo), y su texto emergente SHALL decir
el estado y el tiempo transcurrido. Clic izquierdo SHALL mostrar o esconder la ventana.

#### Scenario: Escuchando escondida
- **WHEN** la ventana está escondida y se empieza una reunión desde el menú
- **THEN** el icono pasa al de escuchando y su texto dice «Copiloto: escuchando» con el tiempo

### Requirement: Menú de la bandeja
Clic derecho en el icono SHALL abrir un menú con Mostrar el panel, Empezar o Parar según el estado, Guardar (activo
si hay frases), Reuniones, Configuración (solo parado), Abrir la carpeta de reuniones y Salir. Salir SHALL preguntar
si hay frases sin guardar, parar la sesión y terminar el programa.

#### Scenario: Estado del menú
- **WHEN** hay una reunión en marcha con frases
- **THEN** el menú muestra Parar, Guardar activo y Configuración desactivado

#### Scenario: Salir sin frases
- **WHEN** se elige Salir sin frases sin guardar
- **THEN** el programa termina sin preguntar y no queda ninguna fuente de audio abierta

### Requirement: Notificaciones sin texto de la reunión
El programa SHALL notificar con la bandeja cuando la ventana se esconde por primera vez, cuando empieza o para la
escucha con la ventana escondida, al guardar, y ante un aviso o error con la ventana escondida. Las notificaciones
SHALL NOT llevar texto ni título de la reunión. Pulsarlas SHALL mostrar la ventana.

#### Scenario: Guardar desde la bandeja
- **WHEN** se guarda la reunión «Revisión de presupuesto» desde el menú
- **THEN** sale la notificación «Reunión guardada», sin el título ni el texto

### Requirement: Una sola instancia
Si el programa ya está abierto, volver a lanzarlo SHALL mostrar la ventana existente y terminar la segunda copia,
con un canal local del propio equipo, nunca de red.

#### Scenario: Segunda vez
- **WHEN** se ejecuta `just panel` con el programa abierto y escondido en la bandeja
- **THEN** la ventana existente se muestra y no queda un segundo programa

### Requirement: Iconos
La ventana, la barra de tareas, la bandeja y los botones SHALL usar iconos SVG propios del proyecto, pintados con
el color del tema, para empezar, parar, guardar, configuración, reuniones, carpeta, salir, aviso y error.

#### Scenario: Iconos presentes
- **WHEN** se abre el panel
- **THEN** la ventana, la bandeja y cada botón tienen su icono, y ninguno falta del paquete

### Requirement: Tema claro y oscuro
El panel SHALL seguir por defecto el tema claro u oscuro de Windows y SHALL cambiar en cuanto Windows cambia, sin
reiniciarse. La configuración SHALL poder forzar Oscuro o Claro. Los colores SHALL ser grises neutros como los de Windows 11
(los de Recortes), con el acento menta, Yo en verde y Otros en azul, aplicados desde un solo módulo de tema.

#### Scenario: Windows cambia de tema
- **WHEN** el tema es «Como Windows» y Windows pasa de claro a oscuro
- **THEN** el panel pasa a la paleta oscura en ese momento, y los iconos se repintan

#### Scenario: Forzar claro
- **WHEN** se elige «Claro» en la configuración con Windows en oscuro
- **THEN** el panel usa la paleta clara y no cambia aunque Windows cambie

#### Scenario: Contraste
- **WHEN** se comprueba cada par de texto y fondo de las dos paletas
- **THEN** todos tienen un contraste de al menos 4,5:1
