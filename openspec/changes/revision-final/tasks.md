## 1. Panel y archivo

- [ ] 1.1 `_halt` recibe las frases en cola de la parada antes de seguir, y Salir pregunta si la parada trae frases (se comprueba con `just test -k "salir or parar"`, con voz sin pausa final en las fuentes falsas)
- [ ] 1.2 Si Guardar falla al salir o se cancela tras la parada, el panel queda como parado (se comprueba con la misma prueba: botón Empezar y Configuración activa)
- [ ] 1.3 Borrar desde Reuniones el fichero de la reunión abierta la deja sin guardar (se comprueba con `just test -k borrar`)
- [ ] 1.4 `EngineUnavailableError` al empezar sale como aviso (se comprueba con `just test -k empezar`)

## 2. Motores

- [ ] 2.1 Motores `fake` solo con el audio falso; con audio real y sin modelos, la reunión no empieza y avisa (se comprueba con `just test -k bootstrap`)
- [ ] 2.2 Aviso de modelo que falta en la aplicación empaquetada: volver a descomprimir el `.zip`, en todos los idiomas (se comprueba con `just test -k "idiomas or notices"`, con `sys.frozen` simulado)

## 3. Fase 2 fuera

- [ ] 3.1 Quitar el selector y los textos del modelo de texto, `TextGenerator`, `ChatMessage`, `Role`, `EngineKind.GENERATOR`, `adapters/llm`, `GENERATORS`, `EngineChoice.llm`, `build_text_generator`, `Options.generators`, su batería y su entrada en `.importlinter` (se comprueba con `just check` y `grep -ri "generator\|fase 2" src`)

## 4. Configuración y empaquetado

- [ ] 4.1 La configuración se escribe con `fsync` antes de sustituir el fichero (se comprueba con `just test -k settings`)
- [ ] 4.2 El paquete excluye PyYAML, charset-normalizer y `numpy.f2py` (se comprueba construyendo y con `build\copiloto\PYZ-00.toc`)
- [ ] 4.3 `just ejecutable` borra al empezar el `.zip` de la misma versión (se comprueba con `just test -k empaquetar`)

## 5. Documentación

- [ ] 5.1 Docs al día: `docs/plan.md` (versión final), ADR 0012 (modelos dentro del `.exe`), notas en `docs/decisiones.md`, README (latencia medida, pie de la captura), AGENTS.md (fase 2, ficheros protegidos), `openspec/config.yaml`, `docs/licencias.md`, `pyproject.toml` (descripción) y `CHANGELOG.md` (se comprueba leyéndolos en el PR)
- [ ] 5.2 Versión 1.0.1, `.zip` construido de nuevo y una reunión de prueba con el `.exe` (se comprueba a mano)
- [ ] 5.3 `just check` en verde y revisión del subagente `revisor` (se comprueba con la salida en el PR)
