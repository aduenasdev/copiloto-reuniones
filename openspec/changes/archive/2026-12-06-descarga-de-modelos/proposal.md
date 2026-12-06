# Proposal: descarga-de-modelos

## Why

Los motores reales de la fase 1 (Silero y Parakeet v3) necesitan sus modelos en disco. El ADR 0001 permite una sola
conexión fuera del equipo: descargarlos con una orden explícita, desde un único módulo. Sin este cambio, el cambio
`transcripcion` tendría que dejar descargar a onnx-asr por su cuenta, que es justo lo que la barrera «100 % local»
quiere impedir.

Nivel de especificación: decisión aprobada antes de programar. Toca la red. ADR:
[docs/adr/0006-descarga-de-modelos.md](../../../docs/adr/0006-descarga-de-modelos.md).

## What Changes

- **Familia de adaptadores `adapters/models/`:**
  - `catalog.py`: Parakeet v3 int8 y Silero VAD, con repositorio, revisión fijada y ficheros con tamaño y SHA-256;
  - `store.py`: carpeta local, estado (falta, completo o dañado) y verificación;
  - `download.py`: el único módulo con red, con `urllib.request`, solo HTTPS a `huggingface.co` y `*.hf.co`,
    verificación del hash mientras baja y escritura atómica;
  - `cli.py`: las órdenes.
- **Órdenes:**
  - `just modelos`: estado de cada modelo;
  - `just modelos descargar <modelo>|todos`: dice qué baja, cuánto ocupa y adónde va, y comprueba el espacio libre;
  - `just modelos verificar`: recalcula los hashes de lo descargado.
- **Barreras:**
  - `tests/test_local_only.py` permite `urllib.request` solo en `meeting_copilot.adapters.models.download`;
  - `.importlinter` añade `adapters.models` a las familias independientes.
- **Documentación:** ADR 0006, `docs/licencias.md` (cita de Parakeet y licencia de Silero), `AGENTS.md` y
  `docs/plan.md`.

## Capabilities

### New Capabilities

- `descarga-de-modelos`: cómo y desde dónde se descargan y se verifican los modelos, y la garantía de que es la
  única conexión hacia fuera.

### Modified Capabilities

- `barreras`: el requisito «Nada sale del equipo en las pruebas» pasa a nombrar la única excepción permitida.

## Fuera del alcance

- **Los adaptadores de Silero y Parakeet**, que usarán estos modelos, y `HF_HUB_OFFLINE=1` en `bootstrap`: van en
  `deteccion-de-voz` y `transcripcion`.
- **Whisper small de respaldo:** su modelo se añadirá al catálogo cuando haga falta.
- **Reanudar una descarga cortada:** se vuelve a empezar el fichero. Con 670 MB y la escritura atómica es aceptable.
- **Borrar modelos desde la orden:** basta con borrar la carpeta, y `just modelos` dice dónde está.
- **Proxy con autenticación y certificados propios:** se usa la configuración estándar de `urllib`.

## Impact

- Ficheros nuevos en `src/meeting_copilot/adapters/models/` y sus pruebas.
- `justfile` (`modelos`), `.importlinter` y `tests/test_local_only.py` son configuración de las barreras: el gancho
  del agente pide confirmación.
- Sin dependencias nuevas: solo la librería estándar.
- La primera descarga baja unos 673 MB a `%LOCALAPPDATA%\meeting-copilot\modelos\`.
