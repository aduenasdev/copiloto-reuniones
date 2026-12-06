# Proposal: arquitectura-hexagonal

## Why

Las capas de la base (`ui` → `app` → `audio` | `transcription` → `core`) separan el código por tecnología, pero no por
contrato: el caso de uso importaría Parakeet o PyAudioWPatch directamente. Cambiar el motor de voz (Parakeet por
Whisper u otro que salga), el detector de voz o el modelo de texto de la fase 2 (Ollama, llama.cpp, LM Studio…)
obligaría a tocar la lógica de la aplicación. Todavía no hay código de la aplicación, así que ahora fijar la
arquitectura no cuesta nada, y después costaría mucho.

Nivel de especificación: cambio de OpenSpec, con el ADR 0005. No toca privacidad, audio en disco, red ni secretos. El
diseño lo aprobó Alejandro el 6-dic-2026.

## What Changes

- **BREAKING (estructura):** desaparecen los paquetes `meeting_copilot.audio` y `meeting_copilot.transcription`, que
  estaban vacíos. La aplicación pasa a ser hexagonal (puertos y adaptadores):
  - `core`: el dominio (`model.py`) y los puertos (`ports.py`), como `typing.Protocol`, sin E/S;
  - `app`: los casos de uso, que solo conocen `core`;
  - `adapters/<puerto>/`: una implementación por fichero (`audio`, `vad`, `asr`, `llm`, `storage`). Cada una solo
    conoce `core`;
  - `ui`: el adaptador de entrada; conoce `app` y `core`, nunca `adapters`;
  - `bootstrap.py`: la raíz de composición, la única que elige los adaptadores (por nombre) y los inyecta.
- Puertos: `AudioSource`, `VoiceActivityDetector`, `SpeechRecognizer`, `TextGenerator`, `TranscriptSink` y
  `SessionListener`.
- Caso de uso `LiveSession`: une las fuentes, el detector de voz y el motor de voz en un hilo aparte, etiqueta cada
  frase como Yo u Otros y avisa a quien escucha. Un fallo del motor no para la sesión.
- Adaptadores falsos de cada puerto (`fake.py`), que permiten probar la aplicación entera sin modelos ni micrófono.
- Pruebas de contrato en `tests/contracts/`: la misma batería pasa por cada adaptador de un puerto. Un motor nuevo
  entra cuando la pasa.
- Contratos de arquitectura, nuevos en `.importlinter` y en `tests/test_architecture.py`:
  - capas;
  - adaptadores independientes entre sí;
  - `core` solo importa la librería estándar y numpy;
  - solo `ui` importa PySide6.
- numpy entra como dependencia de ejecución, para el tipo del audio en `core`.
- `AGENTS.md`, `openspec/config.yaml`, `docs/plan.md` y el ADR 0005 describen la nueva estructura.

## Capabilities

### New Capabilities

- `arquitectura`: reglas de dependencia entre las partes de la aplicación, raíz de composición y contrato común de los
  adaptadores de cada puerto.
- `sesion-en-vivo`: cómo el caso de uso convierte el audio de las dos fuentes en una transcripción etiquetada.

### Modified Capabilities

Ninguna.

## Fuera del alcance

- **Adaptadores reales:**
  - PyAudioWPatch, Silero, Parakeet y Whisper llegan cada uno en su cambio de la fase 1 (`docs/plan.md`);
  - el adaptador de modelo de texto llega en la fase 2. Usará la API de chat compatible con OpenAI, solo contra
    `127.0.0.1`. Meterá una librería de red, así que necesitará su propio ADR de red local, la aprobación de
    Alejandro y una entrada limitada a `adapters/llm` en `tests/test_local_only.py`.
- **La política de corte del detector de voz** (pausas de 0,7 s o 15 s como máximo): es del cambio
  `deteccion-de-voz`.
- **El caso de uso «Sugerir»** (fase 2) y el guardado real de la transcripción (cambio `panel`).
- **Configuración en TOML con pydantic-settings:** de momento, `bootstrap` recibe la elección de adaptadores como
  argumento.
- **Plugins o *entry points*:** un registro en `bootstrap.py` basta.

## Impact

- Se borran `src/meeting_copilot/audio/` y `src/meeting_copilot/transcription/`, y se crean `core/model.py`,
  `core/ports.py`, `app/live_session.py`, `adapters/` y `bootstrap.py`.
- `.importlinter`, `pyproject.toml`, `uv.lock`, `AGENTS.md` y `openspec/config.yaml` son configuración de las
  barreras: el gancho del agente pide confirmación para tocarlos.
- Cada cambio de la fase 1 queda como «un adaptador más su paso de la batería de contrato».
