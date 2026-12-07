"""Configuración común de las pruebas.

- La interfaz se prueba sin abrir ventanas.
- Cada prueba ve una carpeta de modelos vacía, para que los resultados no dependan de lo que haya
  descargado en el equipo (con Silero descargado, sería el detector por defecto). Las que necesitan
  un modelo real piden `real_models`, que usa la carpeta de verdad.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from meeting_copilot.adapters.models.store import ENV_ROOT, models_root

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

REAL_MODELS = models_root()
"""La carpeta de modelos del equipo, leída antes de que ninguna prueba la cambie."""


@pytest.fixture(autouse=True)
def empty_models(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path_factory.mktemp("modelos")
    monkeypatch.setenv(ENV_ROOT, str(folder))
    return folder


@pytest.fixture
def real_models(monkeypatch: pytest.MonkeyPatch) -> Path:
    """La carpeta de modelos de verdad, en lugar de la vacía."""
    monkeypatch.setenv(ENV_ROOT, str(REAL_MODELS))
    return REAL_MODELS
