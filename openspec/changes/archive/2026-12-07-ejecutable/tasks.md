## 1. Carpeta de modelos

- [x] 1.1 `models_root` usa `modelos\` junto al `.exe` con la aplicación empaquetada, después de la variable y antes de `%LOCALAPPDATA%` (se comprueba con `just test -k models`)

## 2. Empaquetado

- [x] 2.1 PyInstaller como dependencia de desarrollo y receta en `packaging/` (modo carpeta, sin consola, icono, datos de `meeting_copilot` y de `onnx_asr`, sin `adapters.models.download`) (se comprueba construyendo y con la lista de módulos del paquete)
- [x] 2.2 `scripts/empaquetar.py` y `just ejecutable`: construye, copia los modelos verificados por SHA-256, añade licencias y atribuciones y crea el `.zip`; falla sin `.zip` si falta un modelo o un hash no cuadra (se comprueba con `just test -k empaquetar`, con PyInstaller sustituido)

## 3. Comprobación

- [x] 3.1 El `.exe` arranca y el panel tiene Silero y Parakeet listos (se comprueba a mano: abrir el `.exe` desde `dist\`)
- [ ] 3.2 Una reunión real con el `.exe`: transcribe y guarda (se comprueba a mano, con captura en el PR)

## 4. Documentación y cierre

- [x] 4.1 README (descargar el `.zip` y abrir el `.exe`), `docs/licencias.md` (modelos redistribuidos) y `AGENTS.md` (orden y carpeta nuevas) (se comprueba leyéndolos en el PR)
- [x] 4.2 `just check` en verde y revisión del subagente `revisor` (se comprueba con la salida en el PR)
