# 0011. onnx-asr sin su descarga de Hugging Face

- Estado: aceptada (aprobada por Alejandro el 7-dic-2026)
- Fecha: 2026-12-07
- Decide: Alejandro Dueñas

## Contexto

El cambio `transcripcion` mete onnx-asr 0.12 para ejecutar Parakeet v3 (ADR 0002). La aplicación es 100 % local
(ADR 0001) y solo `adapters/models/download.py` usa la red (ADR 0006). onnx-asr trae su propia descarga:

- `onnx_asr/resolver.py` importa `huggingface_hub` (`hf_hub_download` y `snapshot_download`) **dentro de la función**,
  solo si hace falta descargar;
- `huggingface_hub` no es una dependencia obligatoria: llega con el extra `hub` (`onnx-asr[hub]`);
- si se le da una carpeta que existe, onnx-asr se pone en modo sin conexión y no intenta descargar; si la carpeta no
  existe y hay nombre de modelo, intenta bajarlo de Hugging Face.

Comprobado en el código de la rueda `onnx_asr-0.12.0-py3-none-any.whl` el 7-dic-2026. Sus otras dependencias son
numpy y, con el extra `cpu`, onnxruntime, que ya está y cuya telemetría se apaga (ADR 0010).

## Decisión

1. **onnx-asr sin extras:** `onnx-asr>=0.12,<0.13` en `pyproject.toml`; onnxruntime ya es dependencia directa. Sin
   `hub`, `huggingface_hub` no se instala y la descarga de onnx-asr no puede funcionar: falla con `ImportError` antes
   de abrir ninguna conexión.
2. **Solo la carpeta verificada:** `bootstrap.py` da al adaptador la carpeta de Parakeet solo si está completa y cumple
   el SHA-256 del catálogo, igual que con Silero. El adaptador comprueba que existe antes de llamar a onnx-asr, para que
   nunca entre en su camino de descarga.
3. **`HF_HUB_OFFLINE=1`** en `bootstrap.py`, al cargar el módulo, por si `huggingface_hub` acabara instalado por otra
   dependencia.
4. **Barreras nuevas** (`tests/test_local_only.py` y `tests/test_architecture.py`):
   - `huggingface_hub` no está instalado en el entorno: si una dependencia lo trae, `just check` falla;
   - solo `meeting_copilot.adapters.asr.parakeet` importa `onnx_asr`.

## Consecuencias

- La excepción de red de ADR 0006 no se ensancha: el único módulo con red sigue siendo `download.py`.
- Una actualización de onnx-asr que haga obligatorio `huggingface_hub`, o que descargue con otra librería, rompe
  `just check` o pide revisar este ADR. Por eso la versión queda por debajo de 0.13.
- `onnx-asr[hub]` y `onnx-asr[gpu]` no se pueden usar sin otro ADR.

## Alternativas descartadas

- **Ejecutar Parakeet con onnxruntime directamente, como Silero:** habría que copiar el preprocesado (espectrograma
  mel) y la decodificación TDT. Es mucho más código propio y propenso a errores, y onnx-asr es MIT y está tipado.
- **Instalar `onnx-asr[cpu,hub]` y confiar en `HF_HUB_OFFLINE`:** deja una librería de red instalada y depende de una
  variable de entorno.
