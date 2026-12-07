## 1. Medición previa (Ollama instalado a mano por Alejandro)

- [ ] 1.1 Tres transcripciones de prueba en `tests/resumen/` (10, 30 y 60 minutos), escritas a mano, sin personas reales, con una lista de decisiones y tareas conocidas (se comprueba leyéndolas en el PR)
- [ ] 1.2 `scripts/resumen/medir.py`: velocidad al leer y al escribir, tiempo total y memoria con un modelo de Ollama, sin guardar el texto en ningún log (se comprueba con `just test -k medir`, con un servidor falso)
- [ ] 1.3 Medir Qwen3.5 4B y Gemma 4 E4B y puntuar a mano aciertos e inventos; anotar la tabla y el ganador en `design.md`, y `num_ctx` si cambia (se comprueba con la tabla en el PR)

## 2. Núcleo y barreras

- [x] 2.1 `Meeting.summary`, `Meeting.summary_model`, `Settings.generator` (`"none"` por defecto) y los avisos `SERVER_MISSING` y `MODEL_REMOTE` en `core` (se comprueba con `just test -k model`)
- [x] 2.2 Barrera de red en `tests/test_local_only.py`: `http.client` solo en `adapters.llm.ollama` y ese módulo solo en `bootstrap`, con pruebas que la hacen fallar (se comprueba con `just test -k local_only`)

## 3. Adaptador de Ollama

- [x] 3.1 `OllamaGenerator`: `/api/chat` a trozos con `think: false`, `num_ctx` y temperatura, `close()` que corta la conexión, `ValueError` con otra dirección y logs sin texto (se comprueba con `just test -k ollama`, con un servidor falso en `127.0.0.1`)
- [x] 3.2 Disponibilidad con `/api/tags` y 1 s de espera: servidor cerrado, modelo que falta y modelo remoto (se comprueba con `just test -k ollama`)
- [ ] 3.3 Registro en `bootstrap` (el ganador de 1.3 y el falso al final), y la batería de `tests/contracts/` para `TextGenerator` (se comprueba con `just test -k contracts`; el modelo real se salta si Ollama no está)

## 4. Caso de uso

- [x] 4.1 `Summarizer` en `app/summary.py`: hilo propio, instrucciones, formato de la transcripción, avisos a trozos, cancelar y fallo con aviso (se comprueba con `just test -k summary`, con el generador falso)
- [x] 4.2 Por partes: estimación de tokens, corte por frases, resúmenes parciales y unión, con el progreso (se comprueba con `just test -k summary`: escenario «Tres partes»)

## 5. Archivo y configuración

- [x] 5.1 Markdown con resumen: cabecera, apartados, lectura y ficheros de antes (se comprueba con `just test -k archive`: «Guardar con resumen», «Resumen que parece una frase» y «Fichero de antes»)
- [x] 5.2 `generator` en la configuración TOML, con la de antes leída como «Ninguno» (se comprueba con `just test -k settings`)
- [x] 5.3 `SessionSetup`: predeterminado del modelo de texto, sin el falso, y un modelo de texto que falta no impide empezar (se comprueba con `just test -k setup`)

## 6. Interfaz

- [x] 6.1 Selector del modelo de texto activo con «Ninguno», y textos nuevos en `Texts` y en todos los idiomas, sin símbolos que las fuentes no tienen (se comprueba con `just test -k "config or idiomas"`)
- [x] 6.2 Zona del resumen: estado, texto en vivo, plegar y Cancelar; cancelar al empezar otra reunión y «sin guardar» cuando el resumen llega después de guardar (se comprueba con `just test -k panel`)
- [x] 6.3 Lista de reuniones con el resumen encima y notificación de la bandeja (se comprueba con `just test -k "meetings or tray"`)

## 7. Documentación

- [x] 7.1 README (instalar Ollama, `ollama pull`, `OLLAMA_NO_CLOUD=1`, y que Ollama tiene su propia red), `docs/plan.md`, `AGENTS.md` y `docs/licencias.md` con la licencia del modelo elegido (se comprueba leyéndolos en el PR)

## 8. Prueba a mano

- [ ] 8.1 `just panel` con Parakeet y el modelo elegido: una reunión de unos 10 minutos, parar, ver el resumen escribirse, guardar y abrirlo en la lista; y lo mismo con Ollama cerrado (se comprueba a mano, con capturas en el PR)

## 9. Cierre

- [ ] 9.1 `just check` en verde y revisión del subagente `revisor` (se comprueba con la salida de `just check` en el PR)
