# 0006. Descarga explícita de modelos: el único módulo con red

- Estado: aceptada (aprobada por Alejandro el 6-dic-2026, antes de programar)
- Fecha: 2026-12-06
- Decide: Alejandro Dueñas
- Desarrolla: ADR 0001 (todo local) y la decisión 48 de `docs/decisiones.md`
- Nota (8-dic-2026): la versión final lleva los modelos dentro del `.exe` (ADR 0012); desde el código, esta decisión sigue igual.

## Contexto

Los motores locales necesitan sus modelos en disco: Parakeet TDT 0.6B v3 int8 (unos 670 MB) y Silero VAD (2,3 MB).
El ADR 0001 permite una sola excepción a «nada sale del equipo»: descargarlos con una orden explícita, desde un único
módulo.

Hay un riesgo concreto. onnx-asr descarga el modelo por su cuenta, con `huggingface_hub`, si la carpeta que recibe no
existe; si existe, carga sin red (comprobado en onnx-asr 0.12, `resolver.py`, el 6-dic-2026). Un adaptador descuidado
abriría una conexión sin que nadie lo pidiera.

Datos comprobados en la API de Hugging Face el 6-dic-2026:

| Modelo | Repositorio y revisión | Ficheros | Tamaño | Licencia |
|---|---|---|---|---|
| Parakeet v3 int8 | `istupakov/parakeet-tdt-0.6b-v3-onnx` @ `8f23f0c0…` | `config.json`, `encoder-model.int8.onnx`, `decoder_joint-model.int8.onnx`, `vocab.txt` | 670,5 MB | CC-BY-4.0 |
| Silero VAD | `istupakov/silero-vad-onnx` @ `b3e3ee3c…` | `config.json`, `silero_vad.onnx`, `LICENSE.txt` | 2,3 MB | MIT |

Los ficheros grandes redirigen al CDN de Hugging Face (`us.aws.cdn.hf.co`).

## Decisión

1. **Orden explícita.** Solo `just modelos descargar <modelo>` descarga. La aplicación en marcha nunca descarga.
   - Si falta un modelo, su adaptador lanza `EngineUnavailableError` con la orden que lo arregla.
   - El adaptador solo pasa a onnx-asr una carpeta que ya existe y que está verificada.
   - Por si acaso, `bootstrap` fija `HF_HUB_OFFLINE=1` al arrancar. Esto llega con el cambio `transcripcion`.
2. **Un solo módulo con red:** `meeting_copilot/adapters/models/download.py`.
   - Usa solo la librería estándar (`urllib.request`), sin `huggingface_hub` ni `requests`.
   - Es la única entrada de `ALLOWED` en `tests/test_local_only.py`.
3. **Catálogo fijado en el código.** Cada modelo lleva:
   - el repositorio y la revisión exacta (un *commit*, nunca `main`);
   - la lista de ficheros con su tamaño y su SHA-256.

   Cambiar de modelo o de revisión es un PR que se revisa.
4. **Verificación y escritura atómica.** Cada fichero se comprueba con su SHA-256 mientras se descarga, en una carpeta
   `.parcial`. Solo cuando todo cuadra se renombra a la carpeta final. Si un hash no cuadra, se borra lo descargado
   y la orden falla.
5. **Destinos cerrados.** Solo HTTPS a `huggingface.co` y a `*.hf.co`, también en las redirecciones. Cualquier otro
   host o esquema aborta la descarga.
6. **Sin datos del usuario.** Las peticiones no llevan token, cookies, datos del equipo ni del usuario: solo un
   `User-Agent` genérico, `meeting-copilot/<versión>`. Hugging Face ve la IP y qué fichero público se baja, nada más.
7. **Dónde se guardan:** `%LOCALAPPDATA%\meeting-copilot\modelos\<modelo>\<revisión>\`. La variable
   `MEETING_COPILOT_MODELOS` cambia la carpeta raíz, para pruebas y desarrollo.
8. **Antes de descargar**, la orden dice:
   - qué baja, cuánto ocupa, de dónde y adónde va;
   - si hay espacio libre suficiente; si no lo hay, se para.

## Consecuencias

- La primera instalación necesita red una vez, unos 670 MB. Después todo funciona sin conexión, y se puede comprobar
  con la red desactivada.
- La barrera «100 % local» sigue siendo automática:
  - `test_local_only.py` permite red solo en `download.py`;
  - las pruebas de la descarga usan un servidor en `127.0.0.1`, porque `pytest-socket` bloquea lo demás.
- Si el equipo tiene un proxy configurado (`HTTPS_PROXY`), la descarga pasa por él: el proxy ve a qué host se
  conecta, pero no el contenido, porque TLS va de punta a punta con Hugging Face y los hashes se comprueban igual.
- Actualizar un modelo pide cambiar la revisión y los hashes en un PR. No hay descargas de «la última versión».
- Hay que citar a NVIDIA y Parakeet (CC-BY-4.0) en la aplicación y en `docs/licencias.md`. Silero baja con su licencia.

## Alternativas descartadas

- **Dejar que onnx-asr descargue con `huggingface_hub`:** mete una librería de red grande en la aplicación, no fija
  hashes propios y descarga sin que nadie lo pida si la carpeta no existe.
- **Incluir los modelos en el instalador o en el repositorio:** 670 MB en git o en cada instalación. Queda para el
  empaquetado, como opción.
- **Descargar sin hashes, confiando en HTTPS:** HTTPS protege el camino, pero no garantiza que el fichero publicado
  sea el que se revisó.
