## 1. Estructura y contratos

- [ ] 1.1 Borrar `audio/` y `transcription/`; crear `adapters/` con `audio`, `vad`, `asr`, `llm` y `storage`, y `bootstrap.py` (se comprueba con `just arch`)
- [ ] 1.2 `.importlinter`: capas `bootstrap` → `ui | adapters` → `app` → `core`, `adapters` no importa `app` y subpaquetes de `adapters` independientes (se comprueba con `just arch` y con una prueba que construye un paquete de ejemplo con una importación prohibida y ve fallar `lint-imports`)
- [ ] 1.3 `tests/test_architecture.py`: `core` solo importa la librería estándar, numpy y `core`; PySide6 solo en `ui` (se comprueba con `just test -k architecture`, con casos que deben fallar)
- [ ] 1.4 numpy como dependencia de ejecución (se comprueba con `uv sync --frozen` y `just deps`)

## 2. Dominio y puertos

- [ ] 2.1 `core/model.py`: `Speaker`, `AudioFrame` (valida float32 en una dimensión), `SpeechSegment`, `Utterance`, `Transcript` (ordenada por inicio), `AudioLevel`, `EngineInfo` y `ChatMessage` (se comprueba con `just test -k model`, también con Hypothesis para el orden)
- [ ] 2.2 `core/ports.py`: los seis puertos como `Protocol` (se comprueba con `just types`: los falsos se asignan a los puertos sin `cast`)

## 3. Adaptadores falsos y contratos

- [ ] 3.1 `fake.py` en cada subpaquete de `adapters` (se comprueba con `just test -k contracts`)
- [ ] 3.2 `tests/contracts/` con la batería de cada puerto, parametrizada por adaptador (se comprueba con `just test -k contracts`)

## 4. Caso de uso y raíz de composición

- [ ] 4.1 `app/live_session.py` con los escenarios de `sesion-en-vivo`: Yo y Otros, frase vacía, nivel, fallo del motor sin el texto en el aviso, voz al final y doble arranque (se comprueba con `just test -k live_session`)
- [ ] 4.2 `bootstrap.py` con el registro por nombre y el error para un nombre desconocido (se comprueba con `just test -k bootstrap`)

## 5. Documentación

- [ ] 5.1 ADR 0005, `AGENTS.md` (capas y mapa), `openspec/config.yaml` (contexto) y `docs/plan.md` (se comprueba leyendo los ficheros y con `just specs`)
- [ ] 5.2 `just check` en verde y revisión del subagente `revisor` (se comprueba con la salida de `just check`, que se pega en el PR)
