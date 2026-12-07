"""Carpeta local de modelos: dónde están, en qué estado y si sus hashes cuadran. Sin red."""

from __future__ import annotations

import hashlib
import os
import sys
from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path

from meeting_copilot.adapters.models.catalog import ModelSpec

ENV_ROOT = "MEETING_COPILOT_MODELOS"
BUNDLED_DIR = "modelos"
"""Carpeta de los modelos junto al `.exe` en la versión empaquetada."""
PARTIAL_SUFFIX = ".parcial"
_CHUNK = 1 << 20


class Status(StrEnum):
    FALTA = "falta"
    COMPLETO = "completo"
    DANADO = "dañado"


def bundled_root() -> Path | None:
    """`modelos\\` junto al `.exe` si la aplicación está empaquetada (spec `ejecutable`)."""
    if not getattr(sys, "frozen", False):
        return None
    return Path(sys.executable).resolve().parent / BUNDLED_DIR


def models_root(env: Mapping[str, str] | None = None, bundled: Path | None = None) -> Path:
    """La carpeta de modelos, en este orden:

    1. `MEETING_COPILOT_MODELOS`, si está;
    2. con la aplicación empaquetada, `modelos\\` junto al `.exe`, si existe (`bundled_root`);
    3. `%LOCALAPPDATA%\\meeting-copilot\\modelos`.

    `bundled` existe para las pruebas; por defecto es `bundled_root()`.
    """
    env = os.environ if env is None else env
    if env.get(ENV_ROOT):
        return Path(env[ENV_ROOT])
    bundled = bundled_root() if bundled is None else bundled
    if bundled is not None and bundled.is_dir():
        return bundled
    local = env.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "meeting-copilot" / "modelos"


def model_dir(spec: ModelSpec, root: Path) -> Path:
    return root / spec.id / spec.revision


def partial_dir(spec: ModelSpec, root: Path) -> Path:
    return root / spec.id / f"{spec.revision}{PARTIAL_SUFFIX}"


def status(spec: ModelSpec, root: Path) -> Status:
    """Estado por existencia y tamaño, sin hashes: es lo que mira la aplicación al arrancar."""
    folder = model_dir(spec, root)
    if not folder.is_dir():
        return Status.FALTA
    for file in spec.files:
        path = folder / file.name
        if not path.is_file() or path.stat().st_size != file.size:
            return Status.DANADO
    return Status.COMPLETO


def ready_dir(spec: ModelSpec, root: Path) -> Path | None:
    """La carpeta del modelo si está completo; si no, `None`."""
    return model_dir(spec, root) if status(spec, root) is Status.COMPLETO else None


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def verify(spec: ModelSpec, root: Path) -> list[str]:
    """Problemas de un modelo descargado: ficheros que faltan, tamaños y hashes que no cuadran."""
    folder = model_dir(spec, root)
    if not folder.is_dir():
        return [f"{spec.id}: no está descargado"]
    problems: list[str] = []
    for file in spec.files:
        path = folder / file.name
        if not path.is_file():
            problems.append(f"{spec.id}: falta {file.name}")
        elif path.stat().st_size != file.size:
            problems.append(
                f"{spec.id}: {file.name} mide {path.stat().st_size} bytes y no {file.size}"
            )
        elif file_sha256(path) != file.sha256:
            problems.append(f"{spec.id}: el SHA-256 de {file.name} no cuadra")
    return problems
