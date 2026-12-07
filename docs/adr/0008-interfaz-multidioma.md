# 0008. Interfaz multidioma con textos tipados

- Estado: aceptada (pedida y elegida por Alejandro el 6-dic-2026)
- Fecha: 2026-12-06
- Decide: Alejandro Dueñas
- Cambia: la regla «Idioma» de `AGENTS.md`, para la interfaz del panel

## Contexto

La regla de idioma decía «todo en español», también la interfaz. Alejandro quiere un panel multidioma:

- inglés por defecto;
- que intente el idioma de Windows;
- de momento, inglés y español;
- que añadir un tercer idioma sea añadir un fichero.

## Decisión

1. **Textos en una clase Python tipada:**
   - `ui/i18n/texts.py` define `Texts`, una dataclass congelada con un campo `str` por cada texto de la interfaz;
   - cada idioma es un módulo (`ui/i18n/en.py`, `ui/i18n/es.py`) con una constante `TEXTS = Texts(...)` que da
     todos los campos;
   - pyright estricto falla si a un idioma le falta un texto, o si la interfaz usa uno que no existe. El error sale
     en `just check`, antes de abrir el programa.
2. **Añadir un idioma:** copiar `es.py` como `fr.py` y traducir. Los idiomas se descubren solos, por los módulos del
   paquete, y aparecen en el selector con su propio nombre (`language_name`).
3. **Qué idioma se usa:**
   - el elegido en la configuración;
   - con «Como el sistema» (por defecto), el primer idioma de Windows que tenga módulo (`QLocale.system().uiLanguages()`;
     `es-ES` usa `es`);
   - si ninguno lo tiene, inglés.
4. **Plurales y parámetros:**
   - los textos llevan parámetros con nombre, por ejemplo `"{n} phrases"`;
   - los plurales tienen dos campos, `_one` y `_other`, que bastan para inglés y español. Un idioma con más formas
     añadiría campos en su cambio;
   - fechas y horas se escriben con `QLocale` del idioma activo.
5. **Mensajes del dominio:**
   - `core` y `app` no traducen;
   - los avisos y errores que llegan al panel llevan un código (`NoticeCode`) y sus parámetros;
   - la interfaz los convierte en texto con `Texts`, y una prueba comprueba que cada código tiene su texto.
6. **Lo que sigue en español:** documentación, specs, commits, comentarios, logs y las órdenes de desarrollo
   (`just modelos`, `just captura`, `just banco`).

## Consecuencias

- Traducir es editar un fichero Python sencillo, que necesita un mínimo de cuidado con las comillas. A cambio, no
  hace falta ninguna herramienta ni dependencia, y los errores salen antes de ejecutar.
- La cabecera del Markdown guardado usa claves fijas en inglés (`title`, `start`…), para leerla en cualquier
  idioma. Las etiquetas de los hablantes van en el idioma con el que se guardó y quedan anotadas en la cabecera.

## Alternativas descartadas

- **JSON por idioma:** se edita sin tocar código, pero los textos que falten solo los ve una prueba, y el código
  usa claves en texto que pyright no comprueba.
- **gettext (`.po` y `.mo`):** es el estándar clásico y maneja bien los plurales, pero pide compilar los ficheros y
  añadir Babel. Para unos 150 textos y dos idiomas no compensa.
- **Qt Linguist (`.ts` y `.qm`):** solo sirve para la parte de Qt y también pide compilar.
