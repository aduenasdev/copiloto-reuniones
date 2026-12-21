# Licencias de modelos y proyectos de referencia

Comprobado el 21-dic-2026. Antes de añadir un modelo o una librería, se anota aquí.

| Componente | Uso | Licencia | Obligación |
|---|---|---|---|
| Parakeet TDT 0.6B v3 (NVIDIA) | Motor de voz; se descarga la conversión ONNX int8 de `istupakov/parakeet-tdt-0.6b-v3-onnx` | CC-BY-4.0 | Citar a NVIDIA y el modelo: va en el README, en `just modelos` y en `LICENCIAS.txt` del `.zip` (ver «Atribuciones») |
| Silero VAD | Detección de voz; se descarga `istupakov/silero-vad-onnx`, que trae su `LICENSE.txt` | MIT | Conservar el aviso de copyright (va en la carpeta descargada) |
| PySide6 / Qt 6 (paquete `pyside6-essentials`: QtCore, QtGui, QtWidgets, QtSvg y QtNetwork) | Interfaz | LGPL-3.0 | Usar Qt como librería sin modificarla y permitir sustituirla |
| pytest-qt | Pruebas de la interfaz (desarrollo) | MIT | Conservar el aviso de copyright |
| Sora (The Sora Project Authors) | Fuente de los títulos del panel, dentro del paquete (`ui/fonts/Sora.ttf`) | SIL OFL 1.1 | Distribuir la licencia con la fuente (`ui/fonts/OFL-Sora.txt`) y no venderla sola |
| Atkinson Hyperlegible Next (The Atkinson Hyperlegible Next Project Authors) | Fuente del texto del panel, dentro del paquete (`ui/fonts/AtkinsonHyperlegibleNext.ttf`) | SIL OFL 1.1 | Distribuir la licencia con la fuente (`ui/fonts/OFL-AtkinsonHyperlegibleNext.txt`) y no venderla sola |
| Iconos del panel (`ui/icons/`) | Interfaz | Propios del proyecto | Ninguna: dibujados para este repositorio |
| PyInstaller (6) | Construye el `.exe` (desarrollo); su cargador va dentro del `.exe` | GPL-2.0 con excepción para programas empaquetados | Ninguna para el `.exe`: la excepción permite distribuirlo con cualquier licencia |
| PyAudioWPatch | Captura | MIT | Conservar el aviso de copyright |
| onnxruntime (1.32) | Ejecución de los modelos | MIT | Conservar el aviso de copyright. Trae telemetría: se apaga y se vigila; aun así puede dejar un evento de uso del motor (versión y tiempos, nunca audio ni texto) a la telemetría de Windows, que lo envía o no según su configuración de datos de diagnóstico (ADR 0010) |
| onnx-asr (0.12, sin extras) | Ejecución de Parakeet | MIT | Conservar el aviso de copyright. Trae una descarga de Hugging Face que no puede funcionar sin `huggingface_hub` (ADR 0011) |
| Natively | Solo referencia | AGPL-3.0 | No copiar código |
| jiwer | Error por palabra en el banco de audio (desarrollo) | Apache-2.0 | Conservar el aviso y la licencia |
| Piper 1.9.2 (`piper-tts`) | Genera el banco de audio (`just banco-generar`, desarrollo), en su propio entorno con `uvx` | GPL-3.0-or-later | Ninguna: no se importa ni se distribuye; solo se ejecuta como programa aparte |
| Voz `es_ES-davefx-medium` (Piper) | Grabaciones sintéticas del banco de audio | Datos CC0; ajustada desde `rdh` (CC0) | Ninguna |
| Voz `es_MX-ald-medium` (Piper) | Grabaciones sintéticas del banco de audio | Datos Unlicense; ajustada desde `rdh` (CC0) | Ninguna |

## Redistribución en el `.exe`

El `.zip` de la versión 1.0.0 (`just ejecutable`) redistribuye los dos modelos, sin cambios, en `modelos\` junto al
`.exe`, con la carpeta de Silero y su `LICENSE.txt` tal cual. CC-BY-4.0 y MIT lo permiten citando la autoría: el
`.zip` lleva `LICENCIAS.txt` con las atribuciones de abajo, la carpeta `licencias\` con los ficheros de licencia y
avisos de copyright que trae cada librería (PySide6, shiboken6, onnxruntime, onnx-asr, PyAudioWPatch y numpy) y los
`OFL-*.txt` de las fuentes. PySide6 no trae el texto de la LGPL-3.0: `LICENCIAS.txt` da su enlace oficial. Las DLL de Qt van sin modificar en `_internal\` y se pueden sustituir (LGPL-3.0).

## Atribuciones

Texto que acompaña a los modelos descargados (`just modelos`) y que va en `LICENCIAS.txt` dentro del `.zip`:

- «Parakeet TDT 0.6B v3», de NVIDIA, con licencia CC-BY-4.0
  (<https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3>). Se usa la conversión a ONNX int8 de istupakov, sin
  otros cambios.
- «Silero VAD», de Silero Team, con licencia MIT (<https://github.com/snakers4/silero-vad>).

Las revisiones exactas y los SHA-256 están en `src/meeting_copilot/adapters/models/catalog.py`.

El código del repositorio tiene licencia MIT (`LICENSE`). Las voces del banco se comprobaron el 21-dic-2026 en sus
`MODEL_CARD` de `rhasspy/piper-voices` (revisión `496a42ec`).
