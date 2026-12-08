# 0005. Arquitectura hexagonal: puertos y adaptadores

- Estado: aceptada
- Fecha: 2026-12-06
- Decide: Alejandro Dueñas (cambio `arquitectura-hexagonal`)
- Sustituye: las capas `ui` → `app` → `audio` | `transcription` → `core` del cambio `base-del-proyecto`
- Nota (8-dic-2026): la fase 2 quedó fuera del alcance y su puerto `TextGenerator` salió del código; las familias de adaptadores son `audio`, `vad`, `asr`, `models`, `settings` y `storage`.

## Contexto

Los motores locales cambian rápido. Hoy son Parakeet v3 (ADR 0002) y Silero, y para la fase 2 se miden Qwen3.5 4B y
Gemma 4 E4B con Ollama, pero en meses puede haber otros mejores: Whisper acelerado en la gráfica Intel, Nemotron en
streaming, otro servidor local de modelos… Con capas por tecnología, el caso de uso importaría cada motor
directamente, y cambiarlo obligaría a tocar la lógica de la sesión.

## Decisión

Puertos y adaptadores:

- `core`: el dominio y los puertos, como `typing.Protocol`. Solo librería estándar y numpy.
- `app`: los casos de uso, que solo conocen `core`.
- `adapters/<familia>/`: las implementaciones de los puertos. Cada familia (`audio`, `vad`, `asr`, `llm` y `storage`)
  solo conoce `core` y no conoce a las demás.
- `ui`: el adaptador de entrada; conoce `app` y `core`, nunca `adapters`. Es el único que importa PySide6.
- `bootstrap.py`: la raíz de composición. Elige cada adaptador por nombre en un registro y lo inyecta.

Todos los adaptadores de un puerto pasan la misma batería de contrato (`tests/contracts/`), y la calidad de cada
motor la mide el banco de audio.

Para los modelos de texto, un único adaptador hablará la API de chat compatible con OpenAI, que comparten Ollama,
llama.cpp server, LM Studio y Foundry Local, siempre contra `127.0.0.1`. Ese adaptador llegará con su propio ADR,
porque mete una librería de red.

## Consecuencias

- Añadir o cambiar un motor es escribir un adaptador, registrarlo en `bootstrap` y pasar la batería. Ni `app` ni `ui`
  se tocan.
- La aplicación entera se prueba con adaptadores falsos, sin modelos, micrófono ni red.
- La concurrencia vive solo en `LiveSession`, y la interfaz recibe los avisos por `SessionListener`. Así `app` no
  depende de Qt.
- Los contratos se comprueban en dos sitios:
  - entre paquetes, con import-linter (`.importlinter`);
  - las librerías externas, con `tests/test_architecture.py`.
- Hay más ficheros que con capas planas.

## Alternativas descartadas

- **Mantener las capas por tecnología:** más simple hoy, pero cada cambio de motor tocaría `app`.
- **Clases base abstractas (`abc.ABC`):** obligan a heredar de `core`. `Protocol` comprueba lo mismo con pyright
  estricto y sin jerarquías.
- **Plugins por *entry points*:** descubren adaptadores instalados aparte, cosa que aquí no hace falta, y un import
  dinámico esquivaría la barrera «100 % local».
- **Un adaptador por servidor de modelos de texto** (uno para Ollama, otro para llama.cpp…): la API compatible con
  OpenAI los cubre todos con uno solo.
