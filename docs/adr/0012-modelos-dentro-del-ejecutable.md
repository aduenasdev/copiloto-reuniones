# 0012. Modelos dentro del `.exe` de la versión final

- Estado: aceptada (Alejandro pidió la versión final con `.exe` y fusionó el PR #9 el 7-dic-2026; este ADR la
  registra después, en el cambio `revision-final`)
- Fecha: 2026-12-08
- Decide: Alejandro Dueñas
- Completa: ADR 0006 (descarga explícita de modelos), en el punto que dejaba abierto para el empaquetado

## Contexto

ADR 0006 hace que los modelos se bajen con `just modelos descargar`, una orden de desarrollo, y los guarda en
`%LOCALAPPDATA%\meeting-copilot\modelos`. Entre sus alternativas dejaba «incluir los modelos en el instalador» para
el empaquetado. La versión final se reparte como un `.zip` con un `.exe` (spec `ejecutable`), para gente sin Python,
sin `just` y, a veces, sin conexión.

## Decisión

1. **Los modelos van en el `.zip`**, en `modelos\` junto al `.exe`, con la misma estructura de la carpeta de modelos
   (`<id>\<revisión>\`). `just ejecutable` los copia desde la carpeta local ya verificada y vuelve a comprobar el
   SHA-256 de cada copia. Si falta uno o no cuadra, no hay `.zip`.
2. **El `.exe` no tiene red:** no lleva `adapters/models/download.py`, ni su orden, ni `huggingface_hub`. Si falta un
   modelo, avisa de que se vuelva a descomprimir el `.zip`.
3. **Orden de búsqueda de los modelos:** la variable `MEETING_COPILOT_MODELOS`; después, con la aplicación
   empaquetada, `modelos\` junto al `.exe` si existe; por último `%LOCALAPPDATA%` (ADR 0006, punto 7).
4. **Licencias:** Parakeet (CC-BY-4.0) y Silero (MIT) permiten redistribuir citando la autoría. El `.zip` lleva
   `LICENCIAS.txt` con las atribuciones y `licencias\` con los avisos de cada librería (`docs/licencias.md`).

## Consecuencias

- El `.zip` pesa unos 530 MB y se abre sin instalar nada ni tener conexión.
- Una versión nueva de un modelo pide un `.zip` nuevo: el `.exe` nunca actualiza nada.
- Desde el código no cambia nada: `just modelos descargar` sigue siendo la única forma de bajar los modelos.

## Alternativas descartadas

- **Que el `.exe` descargue los modelos la primera vez:** mete red en la aplicación (ADR 0001) y falla sin conexión.
- **Un instalador (MSI) que los ponga en `%LOCALAPPDATA%`:** más piezas que mantener y una firma que no hay. El
  `.zip` basta para la versión final.
