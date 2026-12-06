# Proposal: captura

## Why

La sesión en vivo ya funciona con fuentes falsas y con WAV, pero todavía no oye una reunión de verdad. Hace falta el
adaptador real del puerto `AudioSource`: el micrófono (Yo) y lo que suena por la salida (Otros), con WASAPI.

El estudio dejó tres trampas probadas en este equipo (`docs/estudio.md`, apartado 4):

- el *loopback* solo entrega datos mientras suena algo, así que hay que leer por *callback*;
- una salida silenciada entrega silencio absoluto, así que hay que dejar elegir la salida y avisar;
- WASAPI compartido solo da el formato del dispositivo (aquí, 48 kHz estéreo), así que hay que remuestrear a 16 kHz
  mono.

Nivel de especificación: cambio de OpenSpec. Captura audio, pero no lo guarda en disco ni lo saca del equipo. La
decisión de capturar micrófono y salida con PyAudioWPatch, sin audio en disco, ya está aprobada en
`docs/decisiones.md` (40 y 51). El aviso visible de «escuchando» va en el cambio `panel`. No hay ADR propio porque estas decisiones y el ADR 0001
(todo local) ya lo cubren. Si Alejandro lo prefiere, se escribe uno antes de fusionar: el PR lo pregunta.

## What Changes

- **Dominio y puertos (`core`):**
  - `AudioDevice`, con nombre, tipo (micrófono o salida) y si es el predeterminado;
  - puerto `AudioDevices`, que lista los dispositivos y abre la fuente de uno;
  - error `AudioDeviceError` con un mensaje en español para quien usa la herramienta.
- **Adaptadores (`adapters/audio/`):**
  - `resample.py`: mezcla a mono y remuestreo a 16 kHz por bloques, solo con numpy, sin cortes entre bloques;
  - `wasapi.py`: dispositivos y fuentes con PyAudioWPatch en modo *callback*, detrás de una interfaz mínima que las
    pruebas sustituyen;
  - `fake.py`: dispositivos falsos, para las pruebas y para el panel sin hardware.
- **Sesión en vivo (`app`):** `SessionListener` gana `on_warning`, para avisos que no son fallos, y la sesión avisa
  cuando una fuente entrega 3 s seguidos de silencio absoluto (todo ceros), que es lo que llega de una salida o un
  micrófono silenciados.
- **Raíz de composición:** registro `AUDIO_DEVICES` (`wasapi` y `fake`) y `EngineChoice.audio`.
- **Orden `just captura`:** lista los dispositivos y, con `--segundos N`, escucha el micrófono y la salida y escribe
  en la consola el nivel de cada segundo. Nada va a disco.
- **Dependencia:** PyAudioWPatch (MIT), solo en Windows, con stubs de tipos propios en `typings/`.

## Capabilities

### New Capabilities

- `captura`: dispositivos, fuentes WASAPI de micrófono y salida, remuestreo y la orden de diagnóstico.

### Modified Capabilities

- `sesion-en-vivo`: nuevo requisito «Aviso de fuente silenciada».

## Fuera del alcance

- **Elegir los dispositivos en una ventana y guardarlos en la configuración:** van en `panel`. Aquí se eligen por
  nombre, y por defecto se usan los predeterminados de Windows.
- **Cambiar de dispositivo con la sesión en marcha y la desconexión en caliente:** si un dispositivo desaparece,
  su fuente deja de entregar trozos y la sesión sigue con la otra. El aviso en pantalla va en `panel`.
- **Leer si la salida está silenciada en el mezclador de Windows (pycaw):** se detecta por el resultado, el silencio
  absoluto, y así sirve también para el micrófono.
- **Cancelar el eco de los altavoces en el micrófono:** con auriculares no hace falta, y es la condición de la
  fase 1.
- **Otros sistemas operativos.**

## Impact

- Ficheros nuevos en `src/meeting_copilot/adapters/audio/`, `typings/pyaudiowpatch/` y `scripts/captura.py`, con
  sus pruebas.
- Cambian `core/model.py`, `core/ports.py`, `core/errors.py`, `app/live_session.py` y `bootstrap.py`.
- `pyproject.toml`, `uv.lock` y `justfile` son configuración de las barreras: el gancho del agente pide confirmación.
- La dependencia nueva no abre conexiones: `tests/test_local_only.py` lo sigue vigilando.
