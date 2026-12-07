## Why

El alcance del proyecto queda cerrado en capturar los dos audios, transcribir y guardar el texto (decisión de
Alejandro del 7-dic-2026). Hoy solo se abre con `uv`, `just` y el repositorio, y los modelos se bajan con una orden de
desarrollo. Hace falta una versión final que se abra con doble clic en cualquier Windows, sin instalar nada y sin red.

## What Changes

- Un `.exe` de Windows hecho con PyInstaller en modo carpeta (`Copiloto de reuniones\Copiloto de reuniones.exe` con
  sus librerías al lado), sin consola, y un `.zip` con esa carpeta para repartirlo.
- Los modelos (Parakeet v3 int8 y Silero) van dentro, en `modelos\` junto al `.exe`, copiados de la carpeta local ya
  verificada y comprobados otra vez por SHA-256 al empaquetar. El `.exe` no descarga nada.
- Con la aplicación empaquetada, la carpeta de modelos por defecto es la de al lado del `.exe`, si está. La variable
  `MEETING_COPILOT_MODELOS` sigue mandando, y sin carpeta al lado se usa `%LOCALAPPDATA%` como ahora.
- El `.zip` lleva las licencias y las atribuciones de los modelos (CC-BY-4.0 de Parakeet: citar a NVIDIA).
- Orden nueva: `just ejecutable` construye la carpeta y el `.zip` en `dist\`.
- PyInstaller entra como dependencia de desarrollo.

## Out of scope

- Instalador (MSI o similar), firma del `.exe`, actualizaciones automáticas.
- Mac y Linux.
- El resumen y la fase 2 (aparcados).
- Una descarga de modelos desde el `.exe`: si se borra `modelos\`, la aplicación avisa de que faltan, como ahora.

## Capabilities

### New Capabilities

- `ejecutable`: la versión empaquetada para Windows, qué lleva y cómo se construye.

### Modified Capabilities

- `descarga-de-modelos`: la carpeta de modelos por defecto con la aplicación empaquetada.

## Impact

- `src/meeting_copilot/adapters/models/store.py` (`models_root`).
- `packaging/` (receta de PyInstaller), `scripts/empaquetar.py`, `justfile`, `pyproject.toml` y `uv.lock`.
- `README.md`, `docs/licencias.md` y `AGENTS.md`.
- Privacidad: sin cambios. El `.exe` no abre conexiones ni lleva el módulo de descarga.
