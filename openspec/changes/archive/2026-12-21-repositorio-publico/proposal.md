## Why

El repositorio pasa a ser público, como portafolio (punto 19 de `docs/decisiones.md`; decisión de Alejandro del
21-dic-2026). Antes hay tres cosas que no pueden salir tal cual:

- el banco de audio está grabado con las voces de Windows Sabina y Raúl, que `docs/licencias.md` solo admitía en un
  repositorio privado;
- el repositorio no tiene licencia: sin ella, nadie puede usar el código que lee;
- la documentación dice en muchos sitios que el repositorio es privado y por qué faltan barreras de GitHub.

## What Changes

- **Banco de audio con voces libres:** `just banco-generar` sintetiza con Piper 1.9.2 y dos voces de
  `rhasspy/piper-voices`: `es_ES-davefx-medium` (datos CC0) y `es_MX-ald-medium` (datos Unlicense). Piper va en su
  propio entorno con `uvx`, fuera de las dependencias del proyecto (es GPL-3.0). La orden descarga las voces con Piper
  y el script comprueba su SHA-256 antes de usarlas. Sin ruido en el generador, la misma frase da siempre el mismo
  audio, y entre frases hay una pausa de 0,4 s, como en una reunión.
- Las grabaciones `limpio-sabina` y `limpio-raul` pasan a ser `limpio-davefx` y `limpio-ald`; los demás casos se
  quedan con su nombre y se regeneran. Los umbrales de `tests/audio/umbrales.toml` no cambian: el banco nuevo los cumple.
- **Licencia MIT** en `LICENSE`, con la atribución de los modelos y las voces en `docs/licencias.md`.
- **Documentación al día:** README, AGENTS.md, ADR 0004, `docs/decisiones.md`, `docs/plan.md` y `docs/licencias.md`
  dicen que el repositorio es público, y el correo de autor pasa a ser el *noreply* de GitHub.

## Out of scope

- Reescribir el historial para quitar las grabaciones de Windows y el correo antiguo de los commits: es una operación
  sobre GitHub (push forzado) que hace Alejandro después de fusionar este cambio, no un commit de esta rama.
- Activar en GitHub la protección de `main` y el bloqueo de secretos: se hace al cambiar la visibilidad.
- Cambiar la aplicación: no toca `src/`.
