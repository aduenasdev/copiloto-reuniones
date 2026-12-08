# 0001. La herramienta funciona 100 % en local

- Estado: aceptada
- Fecha: 2026-12-06
- Decide: Alejandro Dueñas
- Nota (8-dic-2026): la fase 2 quedó fuera del alcance; la excepción de `127.0.0.1` sigue valiendo para la tubería local de una sola instancia (ADR 0009).

## Contexto

El primer estudio usaba Groq para transcribir: 0,55 s por trozo y gratis. Pero una reunión lleva datos de terceros, y
mandar su audio a un servicio en Estados Unidos obliga a avisar, a pedir permiso y a confiar en el proveedor.
Alejandro pidió el 6-dic-2026 que la solución fuera 100 % local.

## Decisión

Mientras la herramienta está en marcha, ni el audio ni el texto salen del equipo. Se permite hablar con el propio
equipo (`127.0.0.1`), por ejemplo con un servidor local de modelos en la fase 2. Los modelos se descargan solo con una
orden explícita, que será el único módulo con librerías de red.

Claude y Gemini se usan para programar, no dentro de la herramienta.

## Consecuencias

- La transcripción y las respuestas dependen de la CPU del portátil, sin gráfica dedicada. Ver ADR 0002.
- Barrera en las pruebas: `pytest-socket` bloquea las conexiones hacia fuera, y `tests/test_local_only.py` impide
  importar librerías de red en la aplicación.
- Sin audio en disco, y logs sin el contenido de la reunión.

## Alternativas descartadas

- **Groq o Gemini en la nube:** más rápidos y mejores, pero el audio sale del equipo.
- **Nube como respaldo opcional:** abre la puerta a usarla sin darse cuenta. Si un día hace falta, será otro ADR.
