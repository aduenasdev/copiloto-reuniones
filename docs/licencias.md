# Licencias de modelos y proyectos de referencia

Comprobado el 7-dic-2026. Antes de añadir un modelo o una librería, se anota aquí.

| Componente | Uso | Licencia | Obligación |
|---|---|---|---|
| Parakeet TDT 0.6B v3 (NVIDIA) | Motor de voz; se descarga la conversión ONNX int8 de `istupakov/parakeet-tdt-0.6b-v3-onnx` | CC-BY-4.0 | Citar a NVIDIA y el modelo en la aplicación y en la documentación (ver «Atribuciones») |
| Silero VAD | Detección de voz; se descarga `istupakov/silero-vad-onnx`, que trae su `LICENSE.txt` | MIT | Conservar el aviso de copyright (va en la carpeta descargada) |
| Whisper y faster-whisper | Motor de respaldo | MIT | Conservar el aviso de copyright |
| PySide6 / Qt 6 (paquete `pyside6-essentials`: QtCore, QtGui, QtWidgets, QtSvg y QtNetwork) | Interfaz | LGPL-3.0 | Usar Qt como librería sin modificarla y permitir sustituirla |
| pytest-qt | Pruebas de la interfaz (desarrollo) | MIT | Conservar el aviso de copyright |
| Sora (The Sora Project Authors) | Fuente de los títulos del panel, dentro del paquete (`ui/fonts/Sora.ttf`) | SIL OFL 1.1 | Distribuir la licencia con la fuente (`ui/fonts/OFL-Sora.txt`) y no venderla sola |
| Atkinson Hyperlegible Next (The Atkinson Hyperlegible Next Project Authors) | Fuente del texto del panel, dentro del paquete (`ui/fonts/AtkinsonHyperlegibleNext.ttf`) | SIL OFL 1.1 | Distribuir la licencia con la fuente (`ui/fonts/OFL-AtkinsonHyperlegibleNext.txt`) y no venderla sola |
| Iconos del panel (`ui/icons/`) | Interfaz | Propios del proyecto | Ninguna: dibujados para este repositorio |
| PyInstaller (6) | Construye el `.exe` (desarrollo); su cargador va dentro del `.exe` | GPL-2.0 con excepción para programas empaquetados | Ninguna para el `.exe`: la excepción permite distribuirlo con cualquier licencia |
| PyAudioWPatch | Captura | MIT | Conservar el aviso de copyright |
| onnxruntime (1.32) | Ejecución de los modelos | MIT | Conservar el aviso de copyright. Trae telemetría: se apaga y se vigila (ADR 0010) |
| onnx-asr (0.12, sin extras) | Ejecución de Parakeet | MIT | Conservar el aviso de copyright. Trae una descarga de Hugging Face que no puede funcionar sin `huggingface_hub` (ADR 0011) |
| pyannote community-1 (fase 3) | Separar voces | CC-BY-4.0, con acceso protegido en Hugging Face | Citar y aceptar sus condiciones con una cuenta |
| Qwen (fase 2) | Respuestas | Apache-2.0 | Conservar el aviso y la licencia |
| Gemma (fase 2) | Respuestas | Términos de uso de Gemma | Revisar sus términos antes de distribuir |
| Natively | Solo referencia | AGPL-3.0 | No copiar código |
| jiwer | Error por palabra en el banco de audio (desarrollo) | Apache-2.0 | Conservar el aviso y la licencia |
| Voces de Windows (Sabina y Raúl, OneCore) | Grabaciones sintéticas del banco de audio | Parte de la licencia de Windows | Solo como datos de prueba de este repositorio privado; antes de publicarlo o distribuir las grabaciones, revisar los términos de Microsoft |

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

El repositorio es privado y no lleva licencia propia: todos los derechos reservados.
