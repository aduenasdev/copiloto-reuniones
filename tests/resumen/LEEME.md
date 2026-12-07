# Transcripciones de prueba del resumen

Tres reuniones inventadas para medir los modelos de texto (`scripts/resumen/medir.py`, tarea 1 del cambio
`resumen`). Escritas a mano, en español, sin personas ni empresas reales.

| Fichero | Minutos | Qué prueba |
|---|---|---|
| `corta.md` | 10 | Una reunión semanal: pocas decisiones claras, de una vez |
| `media.md` | 30 | Una reunión con un cliente: cifras, fechas y una propuesta descartada, de una vez |
| `larga.md` | 60 | Una planificación trimestral: varios temas y una decisión que cambia a mitad; no cabe de una vez y va por partes |

Cada reunión es un Markdown con el formato de las reuniones guardadas (`adapters/storage/markdown_archive.py`):
cabecera con `label_me: Yo` y `label_others: Otros`, y una línea por frase, `- **[hh:mm:ss] Otros:** texto`. «Otros»
son varias personas, que se nombran al hablar. El texto imita al motor de voz: sin puntuación perfecta, con muletillas
y alguna palabra mal reconocida.

Al lado, `<nombre>.toml` dice lo que un buen resumen debe tener y lo que no:

- `[[decision]]` y `[[tarea]]` (con `responsable` si se dijo): lo que se acordó. Cuenta como acierto.
- `[[descartado]]`: lo que se propuso y no se aceptó, o se cambió después. Si sale como decisión, es un invento.

La puntuación es a mano: aciertos sobre el total de `decision` y `tarea`, e inventos (decisiones, tareas, nombres,
fechas o cifras que no están en la reunión). `tests/test_resumen_banco.py` solo comprueba el formato.
