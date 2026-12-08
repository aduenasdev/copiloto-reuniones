## Why

Una revisión completa del repositorio después de la versión 1.0.0 encontró un error que pierde texto, comportamientos
que no encajan con la versión final empaquetada y restos de la fase 2, que quedó fuera del alcance (decisión de
Alejandro del 7-dic-2026). Este cambio los arregla y sale como versión 1.0.1.

## What Changes

- **Salir sin perder frases:** al parar, la sesión transcribe lo que quedaba y esas frases llegan en cola desde el
  hilo de trabajo. Salir decidía si preguntar antes de que llegaran, y Parar con Guardar podía guardar sin ellas.
  Ahora el panel las recibe antes de decidir o guardar, y Salir pregunta también si las trae la parada.
- **Sin motores falsos en el producto:** los motores `fake` solo se ofrecen con el audio falso (`just panel --falso` y
  las pruebas). Con audio real y sin modelos, la reunión no empieza y el panel dice qué modelo falta, en lugar de
  «transcribir» con el motor falso.
- **Aviso de modelo que falta en el `.exe`:** la aplicación empaquetada dice que se vuelva a descomprimir el `.zip`,
  en lugar de dar una orden de `just` que ese usuario no tiene.
- **Fase 2 fuera:** se quitan el selector «Modelo de texto — fase 2 —», el puerto `TextGenerator`, `ChatMessage`,
  `Role`, `EngineKind.GENERATOR`, el adaptador `adapters/llm` y sus textos y pruebas.
- **Archivo:** borrar desde Reuniones el fichero de la reunión abierta la vuelve a dejar sin guardar, para que Salir
  pregunte.
- **Empaquetado:** el `.exe` no mete librerías que no usa (PyYAML, charset-normalizer y `numpy.f2py`), y un fallo al
  empaquetar no deja el `.zip` de una construcción anterior con el mismo nombre.
- Arreglos menores: `EngineUnavailableError` al empezar se avisa en lugar de escaparse, la configuración se escribe
  con `fsync`, y specs, ADR y documentos se ponen al día con lo que hay (versión final, PyInstaller, modelos dentro).

## Out of scope

- Congelación del panel mientras se cargan y verifican los modelos en la primera reunión, aviso al desenchufar un
  dispositivo a mitad de reunión, retrasos del *callback* de WASAPI tomados por huecos y guardar al apagar Windows con
  una reunión en marcha: son riesgos anotados, sin un fallo reproducido, y piden medir o diseñar aparte.
- Firma del `.exe`, instalador y otras plataformas.

## Capabilities

### New Capabilities

### Modified Capabilities

- `configuracion`: motores por defecto sin los falsos y sin el selector de la fase 2; cómo se arregla un modelo que
  falta en la versión empaquetada.
- `archivo-de-reuniones`: las frases de la parada cuentan antes de preguntar o guardar; borrar la reunión abierta.
- `transcripcion`: el SHA-256 de Parakeet se comprueba solo antes de cargarlo.
- `deteccion-de-voz`: el aviso de modelo que falta depende de si la aplicación está empaquetada.
- `arquitectura`: familias de adaptadores reales y sin la batería de `TextGenerator`.
- `ejecutable`: aviso sin modelos, avisos de licencia de las librerías y nada que no se use.
- `sesion-en-vivo`: texto desfasado sobre el banco de audio.
