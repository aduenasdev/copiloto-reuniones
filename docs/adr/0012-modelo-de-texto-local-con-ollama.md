# 0012. Modelo de texto local con Ollama, solo por 127.0.0.1

- Estado: aceptada (aprobada por Alejandro el 7-dic-2026)
- Fecha: 2026-12-07
- Decide: Alejandro Dueñas

## Contexto

El cambio `resumen` adelanta de la fase 2 el puerto `TextGenerator`: al parar una reunión, un modelo de texto local
resume las decisiones y las tareas. Para eso la aplicación tiene que hablar con un servidor de modelos en el propio
equipo, y eso es red, aunque sea local. Hoy la única excepción de red es `adapters/models/download.py` (ADR 0006), y
`PySide6.QtNetwork` solo se usa para la tubería local de una sola instancia (ADR 0009).

Ollama es la opción elegida en `docs/decisiones.md` (punto 47). Comprobado en su documentación el 7-dic-2026:

- **Dirección:** escucha por defecto en `127.0.0.1:11434`.
- **Contexto:**
  - la API compatible con OpenAI (`/v1/chat/completions`) no deja fijar el contexto, que por defecto es de 4096 tokens;
  - si el texto no cabe, Ollama recorta el centro y solo lo avisa en su log, así que se perdería media reunión sin
    que nadie lo note;
  - su API propia (`/api/chat`) sí acepta `options.num_ctx` y `think: false`, y entrega la respuesta a trozos, un JSON
    por línea.
- **Modelos «cloud»:** Ollama puede ejecutar modelos en ollama.com, que es mandar el texto fuera. Se apaga con
  `OLLAMA_NO_CLOUD=1`.
- **Logs:** Ollama solo guarda el cuerpo de las peticiones si se activa `OLLAMA_DEBUG_LOG_REQUESTS`. Por defecto no lo
  hace.
- **Red propia:** Ollama es un programa aparte, con su propia red: descarga modelos con `ollama pull` y busca
  actualizaciones. Eso queda fuera de la aplicación, igual que el instalador de Windows.

## Decisión

1. **Un adaptador, `adapters/llm/ollama.py`,** con la API propia de Ollama (`/api/chat`, con `stream`, `think: false`,
   `options.num_ctx` y `temperature`) y `/api/tags` para saber si el modelo está.
2. **Solo `http.client` de la librería estándar,** sin `requests`, `httpx` ni el paquete `ollama`.
3. **Solo `127.0.0.1`:**
   - la dirección y el puerto son constantes del módulo, no configuración;
   - la aplicación no lee `OLLAMA_HOST`;
   - el adaptador se niega a conectar con otra dirección;
   - no hay HTTPS ni proxy: `http.client` no los usa si no se le piden.
4. **Ningún modelo remoto:**
   - el modelo es un nombre fijo del registro de `bootstrap`, revisado en el PR;
   - antes de usarlo, el adaptador comprueba en `/api/tags` que es local: sin `remote_host` y con tamaño en disco;
   - si no lo es, sale como no disponible;
   - la documentación pide además `OLLAMA_NO_CLOUD=1`.
5. **La excepción de red se ensancha en un módulo, y solo uno:**
   - `tests/test_local_only.py` permite `http.client` en `meeting_copilot.adapters.llm.ollama` y en ningún otro;
   - solo `bootstrap` importa ese módulo;
   - las pruebas del adaptador usan un servidor falso en `127.0.0.1`, y `pytest-socket` ya bloquea lo demás.
6. **Logs sin texto:** el adaptador registra el modelo, los tokens y los tiempos, nunca los mensajes ni la respuesta.

## Consecuencias

- El texto de la reunión sale de la aplicación hacia otro programa del mismo equipo. Sigue sin salir del equipo, salvo
  que el usuario configure Ollama para escuchar o ejecutar fuera, y eso queda dicho en el README.
- Hay que instalar Ollama y descargar el modelo con `ollama pull`, fuera de la aplicación. Sin Ollama, el resumen sale
  como no disponible, con lo que falta, y todo lo demás funciona igual.
- Otro servidor (llama.cpp server, LM Studio o Foundry Local) sería otro adaptador y otro ADR.
- Ensanchar esta excepción (otra dirección, otro módulo u otra librería) pide otro ADR.

## Alternativas descartadas

- **API compatible con OpenAI:** no fija el contexto y recorta sin avisar.
- **El paquete `ollama` de Python:** trae `httpx` y su pila de red completa, para dos peticiones.
- **Cargar el modelo dentro de la aplicación** (llama-cpp-python u onnxruntime-genai): una dependencia nativa pesada y
  propia, la carga en el proceso del panel y otra medición. Se puede reconsiderar si Ollama da problemas.
- **`PySide6.QtNetwork`:** la red quedaría en la interfaz, y el puerto es de `adapters`.
