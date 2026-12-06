# Design: descarga-de-modelos

## Contexto

ADR 0006. Datos comprobados el 6-dic-2026 en la API de Hugging Face y en el código de onnx-asr 0.12. Si la carpeta
que recibe `load_model(..., path)` existe, onnx-asr carga sin red; si no existe, descarga con `huggingface_hub`.

## Decisiones

### Estructura

```
adapters/models/
  catalog.py   ModelSpec(id, name, license, repo, revision, files), ModelFile(name, size, sha256); CATALOG
  store.py     models_root(), model_dir(spec), status(spec), verify(spec) -> problemas, sin red
  download.py  download(spec, root, opener) -> ruta; el único módulo con urllib.request
  cli.py       estado | descargar <id>|todos | verificar
  __main__.py  python -m meeting_copilot.adapters.models
```

`adapters.models` es una familia más, independiente de las demás. Los adaptadores de Silero y Parakeet no la
importan. `bootstrap` le pide la carpeta verificada (`store.model_dir`) y se la pasa al adaptador de voz, así que la
independencia se mantiene.

### Catálogo

| id | Repositorio | Revisión | Ficheros (tamaño, SHA-256) |
|---|---|---|---|
| `parakeet-v3` | `istupakov/parakeet-tdt-0.6b-v3-onnx` | `8f23f0c03c8761650bdb5b40aaf3e40d2c15f1ce` | `config.json` (97, `666903c7…`), `encoder-model.int8.onnx` (652 183 999, `6139d2fa…`), `decoder_joint-model.int8.onnx` (18 202 004, `eea7483e…`), `vocab.txt` (93 939, `d5854467…`) |
| `silero` | `istupakov/silero-vad-onnx` | `b3e3ee3cce4c11ceb63b1a0b229d916069c1ddf6` | `config.json` (30, `1094039d…`), `silero_vad.onnx` (2 327 524, `1a153a22…`), `LICENSE.txt` (1 075, `2e63e9a3…`) |

Los hashes completos van en `catalog.py`. Los de los ficheros LFS salen de la API (`lfs.sha256`). Los de `config.json`,
`vocab.txt` y `LICENSE.txt` se calcularon descargándolos en esa revisión.

### Descarga

- **URL:** `https://huggingface.co/<repo>/resolve/<revisión>/<fichero>`.
- **Redirecciones:** un `HTTPRedirectHandler` propio valida cada `Location` con `allowed(url)` antes de seguirla:
  esquema `https` y host `huggingface.co` o terminado en `.hf.co`. Resuelve las rutas relativas, porque
  `/api/resolve-cache/...` aparece en los ficheros pequeños.
- **Lectura:** en trozos de 1 MiB a `<fichero>.parcial` dentro de `<revisión>.parcial/`, con el SHA-256 y el tamaño
  calculados sobre la marcha y un *timeout* de 30 s por lectura.
- **Al terminar cada fichero:** si el tamaño o el hash no cuadran, se borra `<revisión>.parcial/` entera y se lanza
  `DownloadError` nombrando el fichero. Una excepción a mitad (corte, *timeout*) hace lo mismo.
- **Al terminar todos:** `os.replace` de `<revisión>.parcial` a `<revisión>`. Una carpeta final que exista siempre
  está completa.
- **Progreso:** una línea por fichero con el porcentaje cada 5 %, en `stderr`, sin depender de una terminal
  interactiva.
- **Pruebas:** la función recibe un `opener` (por defecto, el seguro) y una función `allowed`. Las pruebas pasan un
  `allowed` que también acepta `http://127.0.0.1` y levantan `http.server` en un hilo. Así se prueban sin red:
  - el hash equivocado;
  - el corte a mitad;
  - las redirecciones prohibidas;
  - las cabeceras.

### Cabeceras

`urllib` no manda cookies salvo que se instale un `HTTPCookieProcessor`, y no se instala. El opener se construye con
`build_opener` y solo los manejadores necesarios. La cabecera es `User-Agent: meeting-copilot/<versión>`. Sin
`Authorization`: el token de Hugging Face, si existe en el equipo, no se lee.

### Estado sin red

`status`:
- devuelve «completo» si la carpeta final existe y cada fichero tiene el tamaño del catálogo;
- devuelve «dañado» si la carpeta existe pero algo no cuadra;
- devuelve «falta» en el resto de casos.

Recalcular 670 MB de SHA-256 tarda varios segundos, así que solo lo hace `verificar` (y la descarga). El arranque de
la aplicación solo mira el tamaño.

### Barrera de red

`ALLOWED = {"meeting_copilot.adapters.models.download": frozenset({"urllib.request"})}` en `test_local_only.py`. Una
prueba nueva comprueba que la excepción no se ha ensanchado:
- la entrada es solo esa;
- el módulo no importa nada más de la lista de red;
- ningún otro módulo de la aplicación importa `adapters.models.download`, salvo `cli.py`.

## Riesgos

- **Hugging Face cambia el CDN** a un host fuera de `*.hf.co`. La descarga falla con un mensaje claro, y se amplía la
  lista en un PR que se revisa.
- **El autor borra o reescribe la revisión.** La descarga falla por hash o con un 404. Se elige otra revisión en un
  PR.
- **670 MB con una conexión lenta** sin reanudar: la descarga vuelve a empezar el fichero. Se reconsidera si molesta.
