# Design: banco-de-audio

## Contexto

El portátil tiene dos voces en español: Sabina (mujer) y Raúl (hombre), las dos es-MX. Sabina está en SAPI y en
OneCore; Raúl, solo en OneCore. Todavía no hay motores reales: el banco nace con los falsos, y cada cambio de la
fase 1 añade el umbral de su motor.

## Decisiones

### Voces por WinRT desde PowerShell

`Windows.Media.SpeechSynthesis` (OneCore) llega a las dos voces y ya entrega WAV de 16 kHz, mono y 16 bits (comprobado
el 6-dic-2026), así que no hace falta remuestrear. `System.Speech` (SAPI) no ve a Raúl. El script
`scripts/banco/tts.ps1` recibe la voz, el texto y el fichero de salida. Si falta la voz, falla, y Python lo comprueba
antes de escribir nada.

### Grabaciones y su composición

Cada grabación lleva 0,5 s de silencio al principio y al final, como en una llamada.

| Grabación | Tipo | Cómo se hace |
|---|---|---|
| `limpio-sabina` | limpio | Sabina, una frase |
| `limpio-raul` | limpio | Raúl, una frase |
| `pausas` | limpio | Sabina, 1,5 s de silencio y Raúl |
| `largo` | limpio | Sabina, tres frases seguidas (más de 15 s) |
| `voz-con-ruido` | dificil | Raúl más ruido rosa a 10 dB de relación señal-ruido |
| `solapado` | dificil | Sabina y Raúl, que empieza 1 s antes de que ella acabe |
| `voz-baja` | dificil | Sabina, 20 dB más baja |
| `silencio` | sin-voz | 8 s de ceros |
| `ruido` | sin-voz | 8 s de ruido rosa a −40 dBFS (valor eficaz) |

La referencia de `solapado` son las dos frases en orden de inicio. La relación señal-ruido de `voz-con-ruido` se mide
sobre la voz, sin los silencios de los bordes. El ruido rosa se genera con numpy (ruido blanco con
semilla fija, filtrado por FFT), así que no hay grabaciones de terceros ni licencias de ruido. Los textos son de
reunión y no llevan cifras, para que «quince» frente a «15» no cuente como error.

### Manifiesto generado y con hash

`banco.toml` lo escribe `just banco-generar`, nunca a mano, y lleva el SHA-256 de cada WAV. Así:
- la prueba de integridad detecta un WAV cambiado o huérfano;
- si una actualización de Windows cambia las voces, el diff del manifiesto lo deja ver.

Se escribe sin librería de TOML: solo cadenas, números y listas, con el escape de JSON, que es compatible con las
cadenas básicas de TOML. Se lee con `tomllib`.

### Dónde vive el código

- `scripts/banco/generar.py` y `tts.ps1`: herramienta de desarrollo, fuera de la aplicación.
- `scripts/banco/evaluar.py`: métricas, ejecución y CLI. Usa `bootstrap`, `LiveSession` y el adaptador de WAV, pero
  no forma parte del paquete, así que no tiene que cumplir las capas.
- `adapters/audio/wav_file.py`: es un adaptador real del puerto, útil también para probar la aplicación sin
  micrófono. Solo lee. La aplicación sigue sin escribir audio.

### Cómo se mide

`evaluar` construye la sesión a mano, con las mismas fábricas de `bootstrap` (`pick`), para envolver el motor en
`TimedRecognizer`. Este mide con `time.perf_counter()` cada llamada a `transcribe`.
- El motor se crea una vez por ejecución, porque cargar un modelo cuesta segundos.
- Cada grabación es una sesión nueva con un reloj fijo en 0.
- La hipótesis de cada grabación son sus frases unidas con espacios.
- El WER se calcula por tipo y no por grabación: jiwer recibe las listas de referencias e hipótesis, y así las
  grabaciones largas pesan más.
- La latencia p50/p95 se toma sobre todos los trozos de todas las grabaciones.

### Umbrales en `just check`

`tests/test_banco.py` parametriza una prueba con las entradas de `umbrales.toml`. Con el fichero vacío, pytest da un
salto explícito («got empty parameter set»), que es lo que se quiere hasta que llegue el primer motor real. Una entrada
con un nombre fuera del registro falla por el `ValueError` de `bootstrap`. Un motor que lanza
`EngineUnavailableError` produce un `pytest.skip` con su mensaje.

### Nada pasa en silencio

- Los errores que avisa la sesión (detector o motor) se cuentan en el informe; uno solo hace fallar la comprobación y
  `just banco`. Si no, un motor que falla en cada trozo daría «cero palabras inventadas».
- Una métrica sin medir (`None`) es un fallo, no un aprobado.
- `umbrales.toml` se lee de forma estricta: una clave desconocida o un campo que falta es un error al recoger las
  pruebas. Así nunca queda una lista vacía por una errata.
- `missing_cases` comprueba también el tipo de cada grabación obligatoria.

### Normalización del texto

Minúsculas, sin signos de puntuación (categoría Unicode `P*`, que incluye «¿» y «¡») y con los espacios unificados.
Las tildes se conservan, porque «esta» y «está» son palabras distintas.

## Riesgos

- **La voz sintética es más fácil que una real:** sin acentos variados, eco, compresión de la videollamada ni
  muletillas. Los umbrales serán optimistas hasta que haya voces reales (fuera del alcance).
- **Una actualización de Windows puede cambiar las voces.** Regenerar el banco cambia los hashes; el diff lo muestra,
  y los umbrales se revisan en ese mismo cambio.
- **El repositorio crece unos 3 MB.** Es aceptable sin Git LFS. Si el banco pasa de unos 20 MB, se decide en su propio
  cambio.
