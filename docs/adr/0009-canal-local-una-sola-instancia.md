# 0009. Canal local para «una sola instancia» del panel

- Estado: aceptada (aprobada por Alejandro el 7-dic-2026)
- Fecha: 2026-12-07
- Decide: Alejandro Dueñas
- Desarrolla: ADR 0001 (todo local) y ADR 0006 (la única excepción de red)
- Nota (8-dic-2026): dos copias abiertas a la vez podían quedarse las dos, porque Windows deja varias tuberías con el mismo nombre. Desde la 1.0.2, un mutex con nombre de Windows (`CreateMutexW`, local, sin red) decide cuál es la primera; la tubería solo lleva el aviso «muéstrate».

## Contexto

El panel tiene que abrirse una sola vez: si se lanza `just panel` con el programa ya escondido en la bandeja, la
segunda copia debe mostrar la ventana que ya estaba y terminar (spec `panel`). Para eso las dos copias tienen que
hablarse.

Qt lo resuelve con `QLocalServer` y `QLocalSocket`, que en Windows son una tubería con nombre: un canal entre
procesos del propio equipo, que no pasa por la pila de red ni puede salir de él. Pero están en `PySide6.QtNetwork`,
el mismo módulo que `QTcpSocket` o `QNetworkAccessManager`, que sí son red.

Hasta ahora la barrera «100 % local» (`tests/test_local_only.py`) no miraba `PySide6.QtNetwork`. El cambio
`configuracion` la amplía para que lo vigile, y hace falta decidir qué parte se permite.

## Decisión

1. **`PySide6.QtNetwork` cuenta como red** en la barrera, igual que `socket` o `urllib.request`. También
   `PySide6.QtWebEngineCore` y `PySide6.QtWebSockets`.
2. **Única excepción:** `from PySide6.QtNetwork import QLocalServer, QLocalSocket`, por su nombre y nada más.
   - Solo puede importarlo `meeting_copilot.ui.single_instance`.
   - Cualquier otra clase de ese módulo, `import PySide6.QtNetwork` o `from PySide6 import QtNetwork` hacen fallar la
     barrera.
3. **El canal es solo del usuario:**
   - el nombre lleva un resumen SHA-256 del usuario de Windows;
   - el servidor usa `UserAccessOption`, así que otro usuario del equipo no puede conectarse;
   - el único mensaje es `show`, que no lleva datos de la reunión.
4. **Las pruebas lo hacen cumplir:**
   - `test_canal_local_de_qt_si_y_red_de_qt_no`;
   - `test_el_canal_local_solo_lo_usa_una_sola_instancia`.

   Ensanchar la lista pide otro ADR.

## Consecuencias

- El panel no abre dos copias que compitan por el micrófono ni dos iconos en la bandeja.
- La barrera queda más estricta que antes: hoy nada de `QtNetwork` podía entrar sin que se notara.
- La regla de AGENTS.md («`adapters/models/download.py` es el único módulo con red») sigue siendo cierta: el canal
  local no es red. AGENTS.md lo dice con una línea.

## Alternativas descartadas

- **Un mutex con nombre de Windows (ctypes):** detecta la segunda copia, pero no puede pedir a la primera que se
  muestre. Haría falta otro canal igualmente.
- **Un fichero de bloqueo y `QFileSystemWatcher`:** escribe en disco en cada arranque y deja el fichero si el
  programa se cuelga.
- **`multiprocessing.connection`:** importa `socket`, que la barrera ya prohíbe.
- **No impedir la segunda copia:** dos sesiones abrirían los mismos dispositivos y habría dos iconos en la bandeja.
