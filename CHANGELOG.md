# Cambios

## 1.0.2 (2026-12-08)

- El `.exe` ya transcribe: en la 1.0.0 y la 1.0.1, al pulsar Empezar decía que faltaba el modelo de Parakeet, aunque
  estaba. Al paquete le faltaban los metadatos de onnx-asr, que los lee al cargarse; ahora van dentro, y
  `just ejecutable` falla si faltan.
- Solo puede haber una copia abierta: lanzarlo dos veces a la vez (por ejemplo, con un doble clic repetido) ya no deja
  dos programas; la segunda copia muestra la primera y se cierra.

## 1.0.1 (2026-12-08)

- Salir con alguien hablando ya no pierde las últimas frases: el panel las recoge, pregunta si se guarda y las
  guarda. Parar con Guardar también las incluye.
- Sin modelos, la reunión no empieza y el panel dice qué modelo falta, en lugar de transcribir con un motor de prueba.
  En el `.exe`, el aviso dice que se vuelva a descomprimir el `.zip`.
- Configuración ya no muestra el selector «Modelo de texto — fase 2 —».
- Borrar desde Reuniones el fichero de la reunión abierta la deja sin guardar, para que Salir pregunte.
- El `.exe` es algo más ligero: no lleva librerías que no usa.

## 1.0.0 (2026-12-07)

Primera versión final para Windows: captura el micrófono y la salida, transcribe en vivo con Parakeet v3 y Silero, y
guarda la transcripción en Markdown al terminar. Se descarga como `.zip` con el `.exe` y los modelos dentro.
