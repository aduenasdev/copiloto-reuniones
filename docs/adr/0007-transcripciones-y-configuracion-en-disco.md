# 0007. Transcripciones y configuración en disco

- Estado: propuesta (pendiente de la aprobación de Alejandro, antes de programar)
- Fecha: 2026-12-06
- Decide: Alejandro Dueñas
- Desarrolla: ADR 0001 (todo local), ADR 0003 (PySide6) y las decisiones 36 y 51 de `docs/decisiones.md`

## Contexto

El panel tiene que:

- recordar la configuración: micrófono, salida, motores y carpeta;
- guardar la transcripción de una reunión;
- dejar volver a las reuniones guardadas.

La decisión 51 dice que no hay audio en disco y que la transcripción solo se guarda si se pulsa Guardar. Una
transcripción es texto de terceros: escribirla en disco toca la privacidad, y por eso este ADR va antes de programar.

## Decisión

1. **Nunca hay audio en disco.** Se guarda solo texto. En la interfaz, una «reunión» es una transcripción guardada,
   no una grabación.
2. **La transcripción se guarda solo cuando el usuario lo pide:**
   - pulsando Guardar;
   - o contestando «Guardar» a la pregunta que sale al pulsar Parar, al empezar otra reunión o al salir del programa
     (Salir, en el menú de la bandeja) con una transcripción sin guardar. Cerrar la ventana no sale: el programa
     sigue en la bandeja del sistema, y la reunión con él.

   No hay autoguardado ni copia temporal: si el programa se cuelga, lo que no se guardó se pierde. Es el precio de la
   decisión 51.
3. **Formato y lugar:**
   - un Markdown por reunión, con una cabecera de datos (fecha, hora de inicio, duración, título, dispositivos y
     motores) y una línea por frase: `[10:32:05] Otros: texto`;
   - se guarda en la carpeta elegida en la configuración, por defecto `Documentos\Copiloto de reuniones`;
   - el nombre del fichero lleva la fecha, la hora y el título: `2026-12-06 10-30 Revisión de presupuesto.md`;
   - se escribe en un fichero temporal en la misma carpeta y se renombra, para no dejar nunca un fichero a medias.
4. **El historial solo lee esa carpeta.** No hay base de datos ni índice aparte. Borrar una reunión es borrar su
   fichero, y el panel pregunta antes de borrar.
5. **Configuración:** `%APPDATA%\meeting-copilot\config.toml`, solo con preferencias (nombres de dispositivos y de
   motores, carpeta y opciones del panel), nunca con texto de una reunión. Se lee con `tomllib`, de la librería
   estándar, y se escribe con un escritor propio de pocas líneas, porque los valores son simples.
6. **Las notificaciones de Windows** (las de la bandeja) dicen solo el estado, por ejemplo «Sigue escuchando» o
   «Reunión guardada», nunca texto ni título de la reunión, porque pueden verse en una pantalla compartida.
7. **Los logs** siguen sin texto de la reunión: dicen «reunión guardada en <carpeta>», no lo que se dijo.

## Consecuencias

- Las transcripciones son ficheros normales del usuario: puede leerlas, copiarlas o borrarlas fuera del programa.
- Cifrar en reposo queda fuera. La carpeta está dentro del perfil del usuario de Windows, como cualquier documento.
- No se usa pydantic-settings (decisión 36): la configuración tiene siete campos y se valida en `core` con una
  dataclass. Se ahorra una dependencia.

## Alternativas descartadas

- **Autoguardado periódico o copia de recuperación:** protegería frente a un cuelgue, pero escribe texto de
  terceros sin que el usuario lo pida, en contra de la decisión 51. Si Alejandro lo quiere, sería una opción
  desactivada por defecto y con otro ADR.
- **SQLite con todas las reuniones:** búsquedas más rápidas, pero el texto queda en un fichero opaco que el usuario no
  ve ni borra con facilidad.
- **JSON en vez de Markdown:** más fácil de leer para el programa y peor para la persona. La cabecera del Markdown
  ya da al historial lo que necesita.
