## 1. Banco de audio

- [x] 1.1 `generar.py` sintetiza con Piper por `uvx`, comprueba el SHA-256 de las voces y remuestrea a 16 kHz; fuera `tts.ps1` (se comprueba con `just test -k generar`)
- [x] 1.2 `just banco-generar` descarga las voces y regenera el banco; dos generaciones seguidas dan los mismos hashes (se comprueba regenerando dos veces y comparando `banco.toml`)
- [x] 1.3 Pruebas y specs con `limpio-davefx` y `limpio-ald` (se comprueba con `just check`)
- [x] 1.4 Medición con Silero y Parakeet dentro de los umbrales sin tocarlos (se comprueba con `just banco --vad silero --asr parakeet-v3`, salida en el PR)

## 2. Repositorio público

- [x] 2.1 `LICENSE` MIT y `docs/licencias.md` con Piper y las voces (se comprueba leyéndolos en el PR)
- [x] 2.2 README, AGENTS.md, `docs/plan.md` y la spec `barreras` dicen que el repositorio es público, y el correo de autor es el *noreply*; ADR 0004 y `docs/decisiones.md` conservan lo decidido el 6-dic con una nota fechada del cambio (se comprueba con `git grep -n -i privad`: solo quedan esas líneas históricas)
- [x] 2.3 `just check` en verde y revisión del subagente `revisor` (se comprueba con la salida en el PR)
