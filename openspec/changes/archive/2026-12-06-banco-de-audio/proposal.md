# Proposal: banco-de-audio

## Why

Sin un banco de grabaciones con su transcripción de referencia, «funciona» es solo la opinión del agente. Tampoco
habría forma objetiva de comparar Parakeet con Whisper, ni de decidir si un motor nuevo es mejor. La arquitectura
hexagonal (ADR 0005) ya permite cambiar de motor con un nombre. Falta medirlos con las mismas grabaciones y que
`just check` falle si uno empeora. Es lo primero de la fase 1 (`docs/plan.md`), antes de cualquier motor real.

Nivel de especificación: cambio de OpenSpec. No toca la red ni los secretos. Las grabaciones son voz sintética de
Windows con textos inventados, sin ninguna reunión ni persona real, y la aplicación sigue sin escribir audio. Las voces
reales quedan fuera (abajo).

## What Changes

- **Grabaciones de prueba** en `tests/audio/`: WAV de 16 kHz mono en 16 bits, con voz sintética de Windows (Sabina y
  Raúl, es-MX):
  - voz limpia de cada voz;
  - dos turnos separados por una pausa;
  - un discurso de más de 15 s;
  - silencio;
  - solo ruido;
  - voz con ruido (10 dB de relación señal-ruido);
  - dos voces que se pisan;
  - voz baja.
- **Manifiesto** `tests/audio/banco.toml`. Cada grabación lleva su tipo, sus voces, su texto de referencia y el hash
  SHA-256 del fichero. Una prueba comprueba el formato, los hashes y que no haya grabaciones fuera del manifiesto.
- **`just banco-generar`** regenera el banco: las voces de Windows por WinRT (`scripts/banco/tts.ps1`) y la mezcla con
  ruido y solapes, con una semilla fija.
- **`just banco --vad <nombre> --asr <nombre>`** pasa cada grabación por la sesión en vivo con los motores elegidos en
  `bootstrap` y da una tabla:
  - error por palabra (WER, con jiwer y texto normalizado) en voz limpia y en voz difícil;
  - palabras inventadas en las grabaciones sin voz;
  - latencia por trozo (p50 y p95);
  - factor de tiempo real.
- **Umbrales** en `tests/audio/umbrales.toml`, por combinación de motores. `just check` los hace cumplir y nombra la
  grabación, la métrica, el valor y el umbral que se pasó. Un motor registrado pero no disponible (modelo sin
  descargar) se salta con el motivo, nunca en silencio.
- **Adaptador `adapters/audio/wav_file.py`** del puerto `AudioSource`: lee un WAV de 16 kHz mono en trozos de 100 ms.
  También sirve para probar la aplicación sin micrófono.
- **`EngineUnavailableError`** en `core`: lo lanza la fábrica de un motor que no puede cargarse. El banco salta ese
  motor y la aplicación podrá explicarlo.
- **jiwer** como dependencia de desarrollo.

## Capabilities

### New Capabilities

- `banco-de-audio`: grabaciones de referencia, métricas, ejecución por motores y umbrales.

### Modified Capabilities

Ninguna: el adaptador de WAV y `EngineUnavailableError` cumplen los requisitos de `arquitectura` que ya existen (un
adaptador más y su batería de contrato).

## Fuera del alcance

- **Voces reales** (Alejandro u otras personas, con su permiso). Una grabación de una persona es un dato personal en
  el repositorio, así que irá en su propio cambio con ADR y aprobación.
- **Umbrales de motores reales:** el banco arranca sin ninguno. El cambio `transcripcion` añade el de Parakeet tras
  medirlo, y `deteccion-de-voz` el de Silero.
- **Medición sostenida de una hora y con dos flujos a la vez:** es del cambio `transcripcion`.
- **Latencia de extremo a extremo con audio en tiempo real:** el banco mide el tiempo de transcripción de cada trozo.
  El retraso del detector se medirá cuando exista Silero.
- **Voces en inglés y mezcla de idiomas.**

## Impact

- Ficheros nuevos:
  - `tests/audio/`: unos 3 MB de WAV, el manifiesto y los umbrales;
  - `scripts/banco/`;
  - `src/meeting_copilot/adapters/audio/wav_file.py`;
  - `core/errors.py`;
  - las pruebas correspondientes.
- `pyproject.toml`, `uv.lock` (jiwer) y `justfile` (`banco` y `banco-generar`) son configuración de las barreras: el
  gancho del agente pide confirmación.
- `docs/licencias.md` anota jiwer y el uso de las voces de Windows.
