# Design: captura

## Contexto

El puerto `AudioSource` ya existe (ADR 0005): `start(on_frame, clock)` entrega trozos `AudioFrame` de 16 kHz mono en
float32, desde otro hilo y sin bloquear, con la hora del reloj común de la sesión. `LiveSession` solo encola lo que le
llega. El prototipo del estudio (`D:\tmp\bench-voz\estudio-groq\prueba_captura2.py`) ya capturó en este equipo el
*loopback* de los altavoces Realtek a 48 kHz estéreo con PyAudioWPatch en modo *callback*.

## Decisiones

### 1. Dispositivos en el núcleo, PyAudio solo en el adaptador

- `core/model.py`:
  - `DeviceKind`, con los valores `MICROFONO` y `SALIDA`;
  - `AudioDevice(name, kind, is_default)`;
  - `speaker_for(kind)`: el micrófono es Yo y la salida, Otros.
- `core/ports.py`: `AudioDevices`, con `devices() -> list[AudioDevice]` y `open(device) -> AudioSource`.
- El panel listará y elegirá dispositivos con este puerto sin conocer el adaptador.
- **El nombre identifica al dispositivo**, y no el índice de PortAudio, que cambia al enchufar o desenchufar algo.
  `open` vuelve a enumerar y busca por tipo y nombre. Si no lo encuentra, lanza `AudioDeviceError`, que dice qué
  dispositivo falta.
- Solo se listan los dispositivos de la API WASAPI. MME y DirectSound repiten los mismos con otros nombres.
- Las salidas se listan con su nombre de salida, sin el sufijo « [Loopback]» que añade PyAudioWPatch.

### 2. Una interfaz mínima entre `wasapi.py` y PyAudioWPatch

`wasapi.py` no llama a `pyaudiowpatch` directamente: usa un `Protocol` privado con lo que necesita.

- `PyAudioLike` es la librería: `get_host_api_info_by_type`, `get_device_info_by_index`, `get_device_count`,
  `get_default_wasapi_loopback`, `open` y `terminate`.
- `StreamLike` es un flujo: `start_stream`, `stop_stream` y `close`.
- La fábrica por defecto importa `pyaudiowpatch` cuando se usa, no al importar el módulo.
- Las pruebas pasan una fábrica falsa que llama al *callback* con bloques de 48 kHz estéreo, o de 44,1 kHz, o de un
  solo canal. Así se prueba todo sin tarjeta de sonido.
- `pyaudiowpatch` no trae tipos. Para que pyright `strict` no los dé por desconocidos, se añade un stub
  `typings/pyaudiowpatch/__init__.pyi` con lo que se usa. No se desactiva ninguna regla. pyright busca stubs en
  `typings/` por defecto.

### 3. Formato y bloque

- El flujo se abre así:
  - `paFloat32`, que PortAudio convierte, así que no hay que escalar enteros;
  - los canales y la frecuencia por defecto del dispositivo, porque WASAPI compartido no acepta otros;
  - bloques de 100 ms.
- Con 100 ms, el panel tiene niveles diez veces por segundo, y el retraso que añade la captura está muy por debajo
  de los 2 s de la fase 1.
- El *callback* hace solo tres cosas: convierte el bloque, lo remuestrea y llama a `on_frame`. Siempre devuelve
  `paContinue`.
- Si algo lanza una excepción dentro del *callback*, se registra solo su tipo y el flujo sigue. Una excepción que
  saliera hacia PortAudio pararía el flujo sin avisar.

### 4. Remuestreo propio con numpy

- `Resampler(rate_in, channels)` tiene estado y recibe bloques intercalados de cualquier tamaño.
  1. Mezcla a mono con la media de los canales.
  2. Pasa un filtro paso bajo FIR (sinc con ventana de Hann, 127 coeficientes, corte en 7,2 kHz) con las últimas
     muestras del bloque anterior como historia. Así no hay saltos entre bloques.
  3. Remuestrea a 16 kHz interpolando linealmente en posiciones fraccionarias, con la fase guardada entre bloques.
- Sirve para cualquier frecuencia de entrada (48 kHz, 44,1 kHz, 16 kHz…). La salida es float32 y sin `NaN`.
- La entrada de ceros da salida de ceros exactos, y eso es lo que permite el aviso de silencio (decisión 6).
- **Alternativas:**
  - `soxr` es de más calidad, pero es LGPL y una dependencia binaria más;
  - `scipy.signal.resample_poly` pesa decenas de MB y no guarda estado entre bloques.
- Para un motor de voz basta con un paso bajo decente: la voz útil está por debajo de 4 kHz. Las pruebas miden que
  un tono de 1 kHz se conserva y que uno de 12 kHz se atenúa al menos 30 dB.

### 5. Hora de cada trozo

- `start = clock() - duración del trozo`, porque el *callback* llega cuando el bloque acaba de llenarse.
- Para que las horas de una fuente nunca vayan hacia atrás por el jitter del sistema, se usa
  `max(start, fin del trozo anterior)`.
- Si la salida no entrega nada mientras no suena nada, el reloj sigue corriendo y el trozo siguiente lleva su hora
  real. Por eso el puerto pide el reloj y no contar muestras.

### 6. Aviso de silencio absoluto en la sesión, no en la fuente

- Una salida silenciada en Windows entrega bloques de ceros exactos. Un micrófono silenciado también. Un micrófono
  real con la sala callada nunca da ceros exactos, porque siempre hay algo de ruido.
- `LiveSession` cuenta, por fuente, las muestras seguidas de trozos todo a cero (en muestras enteras: sumar 0,1 s
  treinta veces no da 3,0). Al llegar a 3 s avisa una vez a quien escucha con un método nuevo de
  `SessionListener`, `on_warning`, porque no es un fallo y el banco no debe contarlo como error: «La fuente Otros
  solo entrega silencio absoluto: ¿está silenciada la salida o el micrófono, o es otro dispositivo?».
- La cuenta se reinicia en cuanto llega un trozo con algo distinto de cero. Si el silencio vuelve, se avisa otra
  vez.
- Vale para cualquier adaptador, y no cambia el puerto `AudioSource`.

### 7. `just captura`, la prueba con hardware

- Es un script en `scripts/captura.py`, como los del banco: no forma parte de la aplicación.
- Sin argumentos, lista los dispositivos y marca los predeterminados.
- Con `--segundos N`, escucha N segundos el micrófono y la salida elegidos (`--microfono` y `--salida`, por nombre;
  por defecto, los predeterminados) y escribe por segundo el nivel de cada fuente y cuántas muestras de 16 kHz
  llegaron. Así se comprueba a mano el remuestreo, el *loopback* y el aviso de silencio.
- No escribe audio en disco.

## Riesgos

- **El *loopback* de un dispositivo HDMI silenciado** (el monitor de este equipo) entrega ceros. Es el caso que
  cubre el aviso.
- **El jitter del *callback*** puede llegar a decenas de milisegundos. Es irrelevante para frases de segundos.
- **Dos dispositivos con el mismo nombre** (por ejemplo, dos micrófonos USB iguales): se abre el primero. Si pasa,
  se resuelve en `panel` con un identificador del sistema además del nombre.
- **`stop()` desde `on_frame`** se bloquearía, porque el *callback* tiene el cerrojo mientras entrega. La sesión
  nunca lo hace: solo encola.
- **Calidad del remuestreo frente a soxr:** si la medición de `transcripcion` empeora con audio capturado frente al
  banco, se revisa aquí.
