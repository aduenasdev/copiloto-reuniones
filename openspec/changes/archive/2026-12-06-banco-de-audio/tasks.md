## 1. Núcleo y adaptador

- [x] 1.1 `core/errors.py` con `EngineUnavailableError` (se comprueba con `just test -k banco`: la combinación que lo lanza se salta)
- [x] 1.2 `adapters/audio/wav_file.py` y su entrada en la batería de `tests/contracts/test_io.py`: trozos de 100 ms con el reloj, error con otro formato (se comprueba con `just test -k "wav or contracts"`)

## 2. Generación del banco

- [x] 2.1 `scripts/banco/tts.ps1` con WinRT: voz, texto y salida; falla si falta la voz (se comprueba generando una frase con Sabina y otra con Raúl)
- [x] 2.2 `scripts/banco/generar.py`: frases, composición (silencio, pausas, solape, ruido rosa con semilla, voz baja), WAV de 16 bits y manifiesto con SHA-256 (se comprueba con `just test -k generar`, con una síntesis falsa)
- [x] 2.3 `just banco-generar` y las grabaciones en `tests/audio/` (se comprueba ejecutando la orden dos veces: manifiestos idénticos, 9 grabaciones y 95,6 s; escuchar una muestra de cada tipo queda para la revisión de Alejandro)

## 3. Evaluación

- [x] 3.1 `scripts/banco/evaluar.py`: normalización, WER por tipo con jiwer, palabras inventadas, p50/p95 y factor de tiempo real (se comprueba con `just test -k evaluar`, con los escenarios de la spec)
- [x] 3.2 `just banco` con `--vad` y `--asr` (se comprueba con `just banco --vad fake --asr fake`: tabla completa y código 0; y con `--asr no-existe`: error con los nombres disponibles)
- [x] 3.3 `tests/test_banco.py`: integridad del banco, ejecución con los falsos sobre todas las grabaciones y umbrales de `umbrales.toml` (se comprueba con `just test -k banco`, con un umbral superado, un motor no disponible y un nombre mal escrito simulados)

## 4. Documentación

- [x] 4.1 `docs/licencias.md` (jiwer y voces de Windows), `docs/plan.md` y `AGENTS.md` (mapa y cómo añadir un umbral) (se comprueba leyendo los ficheros)
- [x] 4.2 `just check` en verde y revisión del subagente `revisor` (se comprueba con la salida de `just check` en el PR)
